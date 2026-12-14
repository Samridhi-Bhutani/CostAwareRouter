"""Approved external official sources: allow-list, fetcher and offline cache.

Behaviour
  * Only URLs whose host is in approved_sources.json:allowed_domains are ever requested.
  * Each fetched page is converted to text and saved to storage/external_cache/<page_id>.json with
    url, fetched_at, publication_date (if a date is found on the page), http status and text.
  * The text is indexed into the external_cache Chroma collection (one document per page version).
  * Online: a page is refetched when its cache is older than EXTERNAL_CACHE_MAX_AGE_DAYS.
  * Offline or fetch failure: the last cached copy is used and every answer that relies on it
    states the fetch date ("cached copy from …"). With no cache, external retrieval reports
    'unavailable' and the router abstains instead of guessing.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx

from ..config import DATA_DIR, get_settings
from . import vector_store
from .ingestion import index_document

log = logging.getLogger("router.external")
CATALOGUE_PATH = DATA_DIR / "approved_sources.json"
USER_AGENT = "CostAwareRouter-ResearchPrototype/1.0 (+local academic project)"


def catalogue() -> Dict[str, object]:
    return json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))


def all_pages() -> List[Dict[str, object]]:
    pages = []
    for src in catalogue()["sources"]:
        for p in src["pages"]:
            pages.append({**p, "source_id": src["id"], "publisher": src["authority"], "source_name": src["name"]})
    return pages


def is_allowed(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    allowed = [d.lower() for d in catalogue()["allowed_domains"]]
    return any(host == d or host.endswith("." + d) for d in allowed)


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "iframe"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "td", "th"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n" if tag not in ("td", "th") else " | ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(raw: str) -> str:
    p = _TextExtractor()
    p.feed(raw)
    text = html.unescape("".join(p.parts))
    lines = [re.sub(r"[ \t\xa0|]+", " ", ln).strip(" |") for ln in text.splitlines()]
    out, prev = [], None
    for ln in lines:
        if len(ln) < 2 or ln == prev:
            continue
        out.append(ln)
        prev = ln
    return "\n".join(out)


_DATE_PATTERNS = [
    r"\b(?:Date|Dated|Last Updated|Updated on|As on)\s*[:\-]?\s*([A-Z][a-z]{2,8}\.?\s+\d{1,2},\s+\d{4})",
    r"\b(?:Date|Dated|Last Updated|Updated on|As on)\s*[:\-]?\s*(\d{1,2}[-/ ][A-Za-z]{3,9}[-/ ]\d{4})",
    r"\b([A-Z][a-z]{2,8}\s+\d{1,2},\s+20\d\d)\b",
]


def find_publication_date(text: str) -> Optional[str]:
    for pat in _DATE_PATTERNS:
        m = re.search(pat, text)
        if m:
            raw = m.group(1).replace(".", "")
            for fmt in ("%B %d, %Y", "%b %d, %Y", "%d-%b-%Y", "%d %B %Y", "%d %b %Y", "%d/%b/%Y", "%d-%B-%Y"):
                try:
                    return dt.datetime.strptime(raw, fmt).date().isoformat()
                except ValueError:
                    continue
    return None


def _cache_dir() -> Path:
    d = Path(get_settings().external_cache_dir())
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_cache(page_id: str) -> Optional[Dict[str, object]]:
    path = _cache_dir() / f"{page_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:   # noqa: BLE001
        return None


def _cache_age_days(entry: Dict[str, object]) -> float:
    try:
        fetched = dt.datetime.fromisoformat(str(entry["fetched_at"]))
        return (dt.datetime.now() - fetched).total_seconds() / 86400
    except Exception:   # noqa: BLE001
        return 1e9


async def fetch_page(page: Dict[str, object], force: bool = False) -> Dict[str, object]:
    """Returns the cache entry for a page, fetching it when allowed and needed."""
    settings = get_settings()
    cached = read_cache(str(page["id"]))
    fresh_enough = cached and _cache_age_days(cached) <= settings.external_cache_max_age_days
    if settings.external_offline_only or (fresh_enough and not force):
        if cached:
            cached["served_from"] = "cache"
            return cached
        return {"page_id": page["id"], "url": page["url"], "status": "unavailable",
                "error": "offline mode and no cached copy"}
    url = str(page["url"])
    if not is_allowed(url):
        return {"page_id": page["id"], "url": url, "status": "blocked", "error": "host not in allow-list"}
    try:
        async with httpx.AsyncClient(timeout=settings.external_fetch_timeout_s, follow_redirects=True,
                                     headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url)
        if not is_allowed(str(resp.url)):
            raise httpx.HTTPError(f"redirected outside allow-list to {resp.url}")
        resp.raise_for_status()
        text = html_to_text(resp.text) if "html" in resp.headers.get("content-type", "html") else resp.text
        if len(text) < 200:
            raise httpx.HTTPError("page returned too little text")
        entry = {"page_id": page["id"], "url": url, "final_url": str(resp.url), "title": page.get("title"),
                 "publisher": page.get("publisher"), "source_id": page.get("source_id"),
                 "fetched_at": dt.datetime.now().isoformat(timespec="seconds"),
                 "publication_date": find_publication_date(text), "http_status": resp.status_code,
                 "status": "fetched", "text": text}
        (_cache_dir() / f"{page['id']}.json").write_text(json.dumps(entry, ensure_ascii=False, indent=1),
                                                         encoding="utf-8")
        _index_entry(entry)
        entry["served_from"] = "network"
        return entry
    except Exception as exc:   # noqa: BLE001  network down, timeout, HTTP error -> offline fallback
        log.info("External fetch failed for %s: %s", url, exc)
        if cached:
            cached["served_from"] = "cache (network fetch failed)"
            cached["fetch_error"] = f"{exc.__class__.__name__}: {exc}"
            return cached
        return {"page_id": page["id"], "url": url, "status": "unavailable",
                "error": f"{exc.__class__.__name__}: {exc}"}


def _index_entry(entry: Dict[str, object]) -> None:
    data = str(entry["text"]).encode("utf-8")
    # Remove previous versions of this page so stale copies do not compete with the new one.
    vector_store.delete_where("external_cache", {"page_id": entry["page_id"]})
    res = index_document(filename=f"{entry['page_id']}.html", data=data, collection="external_cache",
                         title=str(entry.get("title") or entry["page_id"]), source_url=str(entry["url"]),
                         publisher=str(entry.get("publisher") or ""),
                         publication_date=str(entry.get("publication_date") or ""),
                         source_type="external_official",
                         sections=[{"text": str(entry["text"]), "locator": "Web page", "kind": "text"}])
    # Tag chunks with page_id and fetch time for freshness reporting.
    coll = vector_store.get_collection("external_cache")
    got = coll.get(where={"doc_id": res["doc_id"]}, include=["metadatas"])
    if got.get("ids"):
        metas = [{**m, "page_id": entry["page_id"], "fetched_at": entry["fetched_at"]} for m in got["metadatas"]]
        coll.update(ids=got["ids"], metadatas=metas)


def ensure_cache_indexed() -> int:
    """Indexes cached pages that are on disk but missing from Chroma (e.g. after a store reset)."""
    n = 0
    for page in all_pages():
        entry = read_cache(str(page["id"]))
        if entry and vector_store.count_where("external_cache", {"page_id": entry["page_id"]}) == 0:
            try:
                _index_entry(entry)
                n += 1
            except Exception as exc:   # noqa: BLE001
                log.warning("Could not index cached page %s: %s", page["id"], exc)
    return n


def relevant_pages(query: str, limit: int = 3) -> List[Dict[str, object]]:
    low = query.lower()
    scored = []
    for p in all_pages():
        score = sum(1 for t in p.get("topics", []) if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", low))
        if score:
            scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    pages = [p for _, p in scored[:limit]]
    if not pages:
        pages = [p for p in all_pages() if p["id"] == "rbi-home-current-rates"]
    return pages


async def refresh(pages: Optional[List[Dict[str, object]]] = None, force: bool = True) -> List[Dict[str, object]]:
    out = []
    for p in pages or all_pages():
        e = await fetch_page(p, force=force)
        out.append({k: v for k, v in e.items() if k != "text"})
    return out


def cache_summary() -> List[Dict[str, object]]:
    rows = []
    for p in all_pages():
        e = read_cache(str(p["id"]))
        rows.append({"page_id": p["id"], "title": p.get("title"), "url": p["url"], "source": p["source_name"],
                     "cached": bool(e), "fetched_at": e.get("fetched_at") if e else None,
                     "publication_date": e.get("publication_date") if e else None,
                     "chars": len(e.get("text", "")) if e else 0,
                     "age_days": round(_cache_age_days(e), 2) if e else None})
    return rows
