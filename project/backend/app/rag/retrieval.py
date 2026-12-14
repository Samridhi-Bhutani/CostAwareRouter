"""Retrieval with a fixed search sequence and evidence assessment.

Search sequence (a sequence, not an authority ranking):
  1. user_docs        only documents attached to this query
  2. rbi_kb           official RBI publications
  3. external_cache   approved external official sources (only when the router asks for it)

Each retrieved chunk is assessed for
  relevance   cosine similarity (1 − cosine distance) against the acceptance floor
  authority   official (RBI KB / approved external) vs user-supplied (not independently verified)
  date        publication date; for 'latest/current' questions older evidence is flagged
  consistency the same named measure (e.g. 'repo rate') stated with different values by sources
              of the same date is reported as a conflict, so the router can abstain
  sufficiency at least one chunk above the floor; the router applies the high/low thresholds
"""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from typing import Dict, List, Optional

from .evidence_validation import question_topic_terms, shares_topic

from ..config import get_settings
from . import vector_store
from .embeddings import embedder_status

AUTHORITY = {"rbi_kb": ("official", 1.0), "external_cache": ("official-external", 0.95),
             "user_docs": ("user-supplied (not independently verified)", 0.6)}
SOURCE_TYPE = {"rbi_kb": "rbi_knowledge_base", "external_cache": "external_official", "user_docs": "user_upload"}

_MEASURES = {
    "repo rate": r"(?:policy\s+)?repo\s+rate", "reverse repo rate": r"reverse\s+repo\s+rate",
    "standing deposit facility": r"standing\s+deposit\s+facility|\bsdf\b", "marginal standing facility": r"marginal\s+standing\s+facility|\bmsf\b",
    "bank rate": r"\bbank\s+rate", "crr": r"\bcrr\b|cash\s+reserve\s+ratio", "slr": r"\bslr\b|statutory\s+liquidity\s+ratio",
    "gnpa ratio": r"\bgnpa\b|gross\s+non-performing", "crar": r"\bcrar\b",
}


def _measures(text: str) -> Dict[str, set]:
    """All values stated for each named measure in a chunk (a chunk can legitimately state an old and a new value)."""
    out: Dict[str, set] = {}
    low = text.lower()
    for name, pat in _MEASURES.items():
        vals = set(re.findall(rf"(?:{pat})[^.%\n]{{0,40}}?(\d{{1,2}}(?:\.\d{{1,2}})?)\s*(?:%|per\s*cent)", low))
        if vals:
            out[name] = {v.rstrip("0").rstrip(".") if "." in v else v for v in vals}
    return out


_MONTH_NAMES = {"jan": "january", "feb": "february", "mar": "march", "apr": "april", "may": "may", "jun": "june",
                "jul": "july", "aug": "august", "sep": "september", "oct": "october", "nov": "november",
                "dec": "december"}


def period_mentioned(text: str, period: Dict[str, str]) -> bool:
    """True if the text names the month and year (January 2024, Jan 2024, Jan-24, end-January 2024, Sept 2024 …)."""
    low = text.lower()
    full = _MONTH_NAMES.get(period["month"], period["month"])
    forms = {full, period["month"]} | ({"sept"} if period["month"] == "sep" else set())
    months = "|".join(sorted(forms, key=len, reverse=True))
    year, yy = period["year"], period["year"][2:]
    return bool(re.search(rf"\b(?:{months})\.?[\s,.'-]*(?:\d{{1,2}},?\s*)?(?:{year}|'?{yy}\b)", low))


def _to_chunk(hit: Dict[str, object], label: str) -> Dict[str, object]:
    meta = hit["metadata"]
    coll = hit["collection"]
    auth, weight = AUTHORITY[coll]
    return {
        "id": hit["id"], "label": label, "chunkId": hit["id"],
        "documentTitle": meta.get("doc_title") or meta.get("doc_name"),
        "filename": meta.get("doc_name"), "docId": meta.get("doc_id"),
        "sourceType": SOURCE_TYPE[coll], "sourceCollection": coll,
        "sourceUrl": meta.get("source_url") or "", "publisher": meta.get("publisher") or "",
        "publicationDate": meta.get("publication_date") or "", "fetchedAt": meta.get("fetched_at") or "",
        "relevanceScore": hit["similarity"], "pageOrSection": meta.get("locator") or "",
        "authority": auth, "authorityWeight": weight, "content": hit["text"],
    }


def _search(collection: str, query: str, n: int, where: Optional[Dict[str, object]], floor: float) -> Dict[str, object]:
    hits = vector_store.query(collection, query, max(n * 8, 24), where)
    best = max((h["similarity"] for h in hits), default=None)
    passing = [hit for hit in hits if hit["similarity"] >= floor]
    return {"best": best, "passing": passing, "candidates": len(hits)}


_NAMED_FILE = re.compile(r'["`]([^"`/\\]+\.(?:pdf|csv|xlsx|txt))["`]|(?<![\w.])([\w.-]+\.(?:pdf|csv|xlsx|txt))\b', re.I)

_YEAR_LOOKUP = re.compile(
    r"\b(?:what|how much)\s+(?:was|were|is|are)\s+(?:the\s+)?"
    r"(?:[^,?.]+?['’]s\s+)?([a-z][a-z -]{2,50}?)\s+(?:in|for)\s+((?:19|20)\d{2})\b",
    re.I,
)
_YEAR_COLUMNS = re.compile(r"\b(?:19|20)\d{2}\*?\s+(?:19|20)\d{2}\b")


def _table_candidates(query: str, where: Dict[str, object], n: int, floor: float) -> List[Dict[str, object]]:
    match = _YEAR_LOOKUP.search(query)
    if not match:
        return []
    metric, year = match.groups()
    variants = sorted({metric, metric.lower(), metric.capitalize(), metric.title(), metric.upper()})
    hits = vector_store.query("user_docs", f"{metric} {year}", max(n * 4, 16), where,
                              where_document={"$or": [{"$contains": value} for value in variants]})
    metric_row = re.compile(rf"\b{re.escape(metric)}\s*[:|]?\s*(?:[$€£₹]\s*)?\(?\d", re.I)
    matching = [
        hit for hit in hits
        if hit["similarity"] >= floor and re.search(rf"\b{year}\b", hit["text"]) and metric_row.search(hit["text"])
    ]
    # Prefer a year header before the requested line item to mentions of a year elsewhere on the page.
    with_columns = [
        hit for hit in matching if _YEAR_COLUMNS.search(hit["text"][:metric_row.search(hit["text"]).start()])
    ]
    return with_columns or matching


def requested_filename(query: str) -> Optional[str]:
    match = _NAMED_FILE.search(query)
    return (match[1] or match[2]) if match else None


def retrieve(query: str, attached_doc_ids: Optional[List[str]] = None, include_external: bool = False,
             recency: bool = False, top_k: Optional[int] = None, floor: Optional[float] = None,
             period: Optional[Dict[str, str]] = None, *, attachments_only: bool = False,
             knowledge_base_filename: Optional[str] = None) -> Dict[str, object]:
    s = get_settings()
    top_k = top_k or s.retrieval_top_k
    floor = s.similarity_threshold if floor is None else floor
    sequence: List[Dict[str, object]] = []
    passing: List[Dict[str, object]] = []
    table_ids = set()
    best_overall = 0.0

    stages = []
    if attached_doc_ids:
        stages.append(("user_docs", {"doc_id": {"$in": list(attached_doc_ids)}} if len(attached_doc_ids) > 1
                       else {"doc_id": attached_doc_ids[0]}))
    if not attachments_only:
        stages.append(("rbi_kb", {"doc_name": knowledge_base_filename} if knowledge_base_filename else None))
        if include_external and not knowledge_base_filename:
            stages.append(("external_cache", None))

    topic = question_topic_terms(query)
    for coll, where in stages:
        r = _search(coll, query, top_k, where, floor)
        if topic:
            r["passing"] = [
                hit for hit in r["passing"] if shares_topic(topic, hit["text"])
            ]
        if coll == "user_docs" and where:
            table_hits = _table_candidates(query, where, top_k, floor)
            table_ids.update(hit["id"] for hit in table_hits)
            existing = {hit["id"] for hit in r["passing"]}
            r["passing"].extend(hit for hit in table_hits if hit["id"] not in existing)
        sequence.append({"collection": coll, "searched": True, "candidates": r["candidates"],
                         "best_similarity": r["best"], "passing": len(r["passing"])})
        if r["best"] is not None:
            best_overall = max(best_overall, r["best"])
        passing.extend(r["passing"])

    passing.sort(key=lambda h: (-h["similarity"]))
    if recency:   # for 'latest/current' questions prefer newer evidence among comparably relevant chunks
        passing.sort(key=lambda h: str(h["metadata"].get("publication_date") or h["metadata"].get("fetched_at") or ""),
                     reverse=True)
        passing.sort(key=lambda h: -round(h["similarity"], 1))   # stable: newest first within a 0.1 band
    if period:
        matching_period = [h for h in passing if period_mentioned(h["text"], period)]
        if not matching_period:
            matching_period = [
                h for h in passing if period_mentioned(str(h["metadata"].get("doc_title") or ""), period)
            ]
        if matching_period:
            passing = matching_period
    passing.sort(key=lambda hit: hit["id"] not in table_ids)
    top, per_document = [], defaultdict(int)
    for hit in passing:
        key = hit["collection"], hit["metadata"].get("doc_id")
        if per_document[key] >= s.max_chunks_per_doc:
            continue
        per_document[key] += 1
        top.append(hit)
        if len(top) == top_k:
            break
    chunks = [_to_chunk(h, f"S{i + 1}") for i, h in enumerate(top)]

    # consistency: two DIFFERENT documents with the same date that state disjoint values for the same measure
    conflict = None
    by_doc: Dict[str, Dict[str, object]] = {}
    for c in chunks:
        d = by_doc.setdefault(c["docId"], {"date": c["publicationDate"] or c["fetchedAt"][:10] or "undated",
                                           "measures": defaultdict(set)})
        for name, vals in _measures(c["content"]).items():
            d["measures"][name] |= vals
    docs = list(by_doc.items())
    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            (_, a), (_, b) = docs[i], docs[j]
            if a["date"] != b["date"] or a["date"] == "undated":
                continue
            for name in set(a["measures"]) & set(b["measures"]):
                if not (a["measures"][name] & b["measures"][name]):
                    conflict = (f"{name}: {', '.join(sorted(a['measures'][name]))}% vs "
                                f"{', '.join(sorted(b['measures'][name]))}% in two sources dated {a['date']}")
                    break
            if conflict:
                break
        if conflict:
            break

    period_covered = None
    if period and chunks:
        period_covered = any(period_mentioned(c["content"] + " " + str(c["documentTitle"]), period) for c in chunks)

    notes = []
    if recency and chunks:
        newest = max((c["publicationDate"] or c["fetchedAt"][:10] or "") for c in chunks)
        if newest:
            try:
                age = (dt.date.today() - dt.date.fromisoformat(newest[:10])).days
                if age > 180:
                    notes.append(f"The newest supporting source is dated {newest[:10]} ({age} days old); it may not "
                                 "reflect the current position.")
            except ValueError:
                pass
    for c in chunks:
        if c["sourceCollection"] == "external_cache" and c["fetchedAt"]:
            notes.append(f"{c['documentTitle']}: cached copy fetched {c['fetchedAt']}.")
        if c["sourceCollection"] == "user_docs":
            notes.append(f"{c['documentTitle']} is a user-supplied document; its contents are not independently verified.")
    notes = list(dict.fromkeys(notes))

    emb = embedder_status()
    return {
        "chunks": chunks,
        "signal": {"best_similarity": round(best_overall, 4),
                   "best_relevant_similarity": round(max((h["similarity"] for h in passing), default=0.0), 4),
                   "chunks": len(chunks),
                   "distinct_docs": len({c["docId"] for c in chunks}), "conflict": conflict,
                   "period_covered": period_covered,
                   "user_doc_chunks": sum(1 for c in chunks if c["sourceCollection"] == "user_docs"),
                   "sources": sorted({c["sourceCollection"] for c in chunks})},
        "sequence": sequence,
        "notes": notes,
        "embedder": emb.get("name"),
        "embedder_is_real": emb.get("is_real"),
        "floor": floor,
    }
