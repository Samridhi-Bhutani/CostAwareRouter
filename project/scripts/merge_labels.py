"""Merges two independent annotators' route labels for the frozen test set.

Workflow
  1. Export the unlabelled queries for each annotator:
         python scripts/merge_labels.py export
     -> local_documents/annotation/annotator_A.csv and annotator_B.csv (query_id, query, attached_docs, label)
  2. Each annotator fills the 'label' column independently with one of:
         deterministic_tool, small_qwen, large_qwen, rag_generation, refusal_abstention
     (see local_documents/annotation/GUIDELINES.md).
  3. Merge and compute agreement:
         python scripts/merge_labels.py merge
     -> writes label_a, label_b, agreement and Cohen's kappa into test_queries.json; items where the two labels
        differ get needs_adjudication=true and an empty final_label.
  4. Resolve disagreements by discussion and set final_label (adjudicated_by, adjudication_note) for those items:
         python scripts/merge_labels.py adjudicate adjudication.csv     (columns: query_id, final_label, note)
Only items with a final_label are used by the evaluation runner (dataset name "test").
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / "local_documents" / "test_queries.json"
ANN = ROOT / "local_documents" / "annotation"
ROUTES = ["deterministic_tool", "small_qwen", "large_qwen", "rag_generation", "refusal_abstention"]


def cohens_kappa(a, b):
    n = len(a)
    if n == 0:
        return None
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(a) | set(b))
    return 1.0 if pe == 1 else round((po - pe) / (1 - pe), 4)


def load():
    return json.loads(TEST.read_text(encoding="utf-8"))


def save(d):
    TEST.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")


def export():
    d = load()
    ANN.mkdir(exist_ok=True)
    for who in ("A", "B"):
        path = ANN / f"annotator_{who}.csv"
        if path.exists():
            print(f"Keeping existing worksheet {path}")
            continue
        with path.open("x", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["query_id", "query", "attached_docs", "label"])
            for q in d["queries"]:
                w.writerow([q["query_id"], q["query"], ";".join(q.get("attached_docs") or []), ""])
        print(f"Wrote {path}")


def _read(path, queries):
    labels = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            query_id = row["query_id"]
            if query_id not in queries or query_id in labels:
                sys.exit(f"{path.name}: unknown or duplicate ID {query_id}")
            original = queries[query_id]
            if row["query"] != original["query"] or row["attached_docs"] != ";".join(original["attached_docs"]):
                sys.exit(f"{path.name}: frozen query or attachment changed for {query_id}")
            labels[query_id] = row["label"].strip()
    return labels


def merge():
    d = load()
    queries = {q["query_id"]: q for q in d["queries"]}
    a, b = _read(ANN / "annotator_A.csv", queries), _read(ANN / "annotator_B.csv", queries)
    bad = [(k, v) for k, v in list(a.items()) + list(b.items()) if v and v not in ROUTES]
    if bad:
        sys.exit(f"Invalid labels: {bad[:5]}")
    la, lb = [], []
    for q in d["queries"]:
        pair = a.get(q["query_id"], ""), b.get(q["query_id"], "")
        if pair != (q.get("label_a"), q.get("label_b")) or not all(pair):
            q.pop("adjudicated_by", None)
            q.pop("adjudication_note", None)
            q["final_label"] = ""
        q["label_a"], q["label_b"] = pair
        q["needs_adjudication"] = None
        if q["label_a"] and q["label_b"]:
            la.append(q["label_a"])
            lb.append(q["label_b"])
            agree = q["label_a"] == q["label_b"]
            q["needs_adjudication"] = not agree and not q.get("adjudicated_by")
            q["final_label"] = q["label_a"] if agree else q.get("final_label", "") if q.get("adjudicated_by") else ""
    d["annotation"] = {"merged_at": dt.datetime.now().isoformat(timespec="seconds"), "labelled_by_both": len(la),
                       "raw_agreement": round(sum(x == y for x, y in zip(la, lb)) / len(la), 4) if la else None,
                       "cohens_kappa": cohens_kappa(la, lb),
                       "needs_adjudication": sum(1 for q in d["queries"] if q.get("needs_adjudication"))}
    save(d)
    print(json.dumps(d["annotation"], indent=2))


def adjudicate(path):
    d = load()
    queries = {q["query_id"]: q for q in d["queries"]}
    seen = set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            query_id = row["query_id"]
            q = queries.get(query_id)
            if query_id in seen or not q or not q.get("label_a") or not q.get("label_b"):
                sys.exit(f"Adjudication requires two reviewer labels and a unique query ID: {query_id}")
            label, note = row["final_label"].strip(), row.get("note", "").strip()
            if label not in ROUTES or not note:
                sys.exit(f"Adjudication requires a valid route and a note: {query_id}")
            seen.add(query_id)
            q["final_label"], q["adjudicated_by"], q["adjudication_note"] = label, "discussion", note
            q["needs_adjudication"] = False
    if "annotation" in d:
        d["annotation"]["needs_adjudication"] = sum(q.get("needs_adjudication") is True for q in d["queries"])
    save(d)
    print("Adjudication applied.")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"export": export, "merge": merge}.get(cmd, lambda: adjudicate(sys.argv[2]) if cmd == "adjudicate" else sys.exit(__doc__))()
