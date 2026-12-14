"""Labelled evaluation datasets, normalised to one schema.

Schema of a normalised item:
  query_id, query, expected_route, reference_answer, expected_numeric, required_evidence,
  expected_refusal (bool), attached_docs (list of filenames), label_source

Available datasets (local_documents/):
  dev          router_benchmark_dataset.json   100 queries. The routing rules were developed with access
                                               to these queries, so accuracy on this set is optimistic.
  heldout      heldout_queries.json            65 queries. Labels were produced by rules, not independent
                                               annotators, and rules were adjusted after inspecting errors.
                                               Report it, but do not call it a blind test set.
  bench150_dev benchmark_150_dataset.json (train_dev split)
  bench150_test benchmark_150_dataset.json (test split)
  test         test_queries.json               FROZEN test set. Only items with an adjudicated final_label
                                               (two independent annotators; scripts/merge_labels.py) are used.
"""
from __future__ import annotations

import json
from typing import Dict, List

from ..config import REPO_ROOT

DOCS = REPO_ROOT / "local_documents"
SAMPLE_DOC = "Sample_Retail_Home_Loan_Agreement.pdf"
ROUTES = {"deterministic_tool", "small_qwen", "large_qwen", "rag_generation", "refusal_abstention"}

DATASETS = {
    "dev": {"file": "router_benchmark_dataset.json", "note": "Development set; rules tuned on it (optimistic)."},
    "heldout": {"file": "heldout_queries.json", "note": "Rule-labelled; rules were revised after inspecting errors."},
    "bench150_dev": {"file": "benchmark_150_dataset.json", "split": "train_dev", "note": "150-query benchmark, dev split."},
    "bench150_test": {"file": "benchmark_150_dataset.json", "split": "test", "note": "150-query benchmark, test split."},
    "test": {"file": "test_queries.json", "note": "Frozen test set; adjudicated two-annotator labels only."},
}


def _attach(q: str, row: Dict, route: str) -> List[str]:
    """Explicit attached_docs win. Older datasets have no such field: there, a document-referencing query is run
    with the sample loan agreement attached, EXCEPT when it is labelled refusal_abstention, because those items
    describe the 'document not attached' scenario (DOC-404). New datasets should always set attached_docs."""
    if "attached_docs" in row:
        return list(row.get("attached_docs") or [])
    if route == "refusal_abstention":
        return []
    low = q.lower()
    if any(k in low for k in ("attached", "uploaded", "sanction letter", "my loan agreement", "this agreement")):
        return [SAMPLE_DOC]
    return []


def load_dataset(name: str) -> Dict[str, object]:
    if name not in DATASETS:
        raise ValueError(f"Unknown dataset '{name}'. Available: {', '.join(DATASETS)}")
    spec = DATASETS[name]
    path = DOCS / spec["file"]
    if not path.exists():
        raise FileNotFoundError(f"{path} not found")
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw if isinstance(raw, list) else raw.get("queries", [])
    if "split" in spec:
        rows = [r for r in rows if r.get("split") == spec["split"]]
    items, skipped = [], 0
    for r in rows:
        route = r.get("final_label") if name == "test" else (r.get("target_route") or r.get("expected_route"))
        if route not in ROUTES:
            skipped += 1
            continue
        q = r["query"]
        items.append({
            "query_id": r.get("query_id") or r.get("id"),
            "query": q,
            "expected_route": route,
            "reference_answer": r.get("ground_truth_answer") or r.get("reference_answer") or "",
            "expected_numeric": r.get("expected_numeric"),
            "numeric_scoring_exclusion": r.get("numeric_scoring_exclusion"),
            "required_evidence": r.get("source_passage") or r.get("source_doc") or r.get("required_evidence"),
            "expected_refusal": route == "refusal_abstention",
            "attached_docs": _attach(q, r, route),
            "label_source": r.get("label_source") or ("two-annotator adjudicated" if name == "test" else "author-assigned"),
        })
    return {"name": name, "file": spec["file"], "note": spec["note"], "items": items, "skipped_unlabelled": skipped}


def load_evaluation_dataset(name: str) -> Dict[str, object]:
    dataset = load_dataset(name)
    if name == "test" and dataset["skipped_unlabelled"]:
        raise ValueError(f"Frozen test set has {dataset['skipped_unlabelled']} queries awaiting adjudicated labels.")
    if not dataset["items"]:
        raise ValueError(f"Dataset '{name}' has no scorable queries.")
    return dataset


def list_datasets() -> List[Dict[str, object]]:
    out = []
    for name in DATASETS:
        try:
            d = load_dataset(name)
            out.append({"name": name, "file": d["file"], "items": len(d["items"]), "note": d["note"],
                        "skipped_unlabelled": d["skipped_unlabelled"]})
        except Exception as exc:   # noqa: BLE001
            out.append({"name": name, "file": DATASETS[name]["file"], "items": 0, "error": str(exc),
                        "note": DATASETS[name]["note"]})
    return out
