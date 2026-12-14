"""Calibrates the complexity threshold θ and the retrieval similarity thresholds on the DEV set only.

For each dev query the guardrail result, features and retrieval signal are computed once (real
all-MiniLM-L6-v2 embeddings against the real index); the routing decision is then re-evaluated for
every threshold combination on a grid. The combination with the highest dev routing accuracy is
written to backend/calibration.json (read automatically by the backend) and documented in
CALIBRATION.md, together with the accuracy the chosen thresholds give on the other datasets.

Queries that would go to external sources are scored as abstentions (external fetches are not
simulated during calibration). No language model is called.

Usage (from the repository root, backend stopped or running — it opens the same Chroma store):
    python scripts/calibrate.py
    python scripts/calibrate.py --check heldout bench150_test
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.config import BACKEND_DIR, get_settings          # noqa: E402
from backend.app.database import init_db                          # noqa: E402
from backend.app.evaluation.datasets import load_dataset          # noqa: E402
from backend.app.rag import ingestion, retrieval                  # noqa: E402
from backend.app.router import decide as D                        # noqa: E402
from backend.app.router.complexity import complexity_score        # noqa: E402
from backend.app.router.features import extract_features          # noqa: E402
from backend.app.router.guardrails import check_guardrails        # noqa: E402


def precompute(items):
    rows = []
    for it in items:
        ids = ingestion.resolve_user_doc_ids(it["attached_docs"]) if it["attached_docs"] else []
        g = check_guardrails(it["query"], it["attached_docs"], lambda n: bool(ingestion.resolve_user_doc_ids([n])))
        f = extract_features(it["query"], ids)
        sig = None
        if g.passed:
            pre = D.pre_decision(f, complexity_score(f, 60), "full", get_settings())
            if pre.requires_retrieval and pre.status is None:
                sig = retrieval.retrieve(it["query"], ids, False, bool(f.recency_cues), None, None, f.period)["signal"]
        rows.append({"item": it, "guard": g, "features": f, "signal": sig})
    return rows


def route(row, theta, high, low):
    if not row["guard"].passed:
        return "refusal_abstention"
    s = get_settings().model_copy(update={"high_similarity_threshold": high, "low_similarity_threshold": low,
                                          "complexity_threshold": theta})
    f = row["features"]
    comp = complexity_score(f, theta)
    d = D.pre_decision(f, comp, "full", s)
    if d.status in ("NEEDS_INPUT", "ABSTAINED"):
        return "refusal_abstention"
    if d.requires_retrieval and row["signal"] is not None:
        d = D.post_retrieval(f, comp, "full", s, row["signal"])
        if d.stage == "external" or d.status == "ABSTAINED":
            return "refusal_abstention"
    return d.path


def accuracy(rows, theta, high, low):
    ok = sum(1 for r in rows if route(r, theta, high, low) == r["item"]["expected_route"])
    return ok / len(rows) if rows else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="dev")
    ap.add_argument("--check", nargs="*", default=["heldout", "bench150_dev", "bench150_test"])
    args = ap.parse_args()
    init_db()
    ingestion.sync_rbi_knowledge_base()
    dev = precompute(load_dataset(args.dataset)["items"])
    thetas = [x for x in range(30, 82, 2)]
    highs = [round(0.55 + 0.01 * i, 2) for i in range(0, 26)]
    lows = [round(0.36 + 0.02 * i, 2) for i in range(0, 12)]
    best = None
    for theta, high, low in product(thetas, highs, lows):
        if low >= high:
            continue
        acc = accuracy(dev, theta, high, low)
        # tie-break toward the defaults (fewer surprises): smallest distance to θ=60, 0.68, 0.46
        key = (round(acc, 6), -abs(theta - 60) / 100 - abs(high - 0.68) - abs(low - 0.46))
        if best is None or key > best[0]:
            best = (key, theta, high, low, acc)
    _, theta, high, low, acc = best
    checks = {}
    for name in args.check:
        try:
            rows = precompute(load_dataset(name)["items"])
            checks[name] = {"n": len(rows), "routing_accuracy": round(accuracy(rows, theta, high, low), 4)}
        except Exception as exc:   # noqa: BLE001
            checks[name] = {"error": str(exc)}
    out = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "fitted_on": args.dataset, "n": len(dev),
        "thresholds": {"complexity_threshold": float(theta), "high_similarity_threshold": high,
                       "low_similarity_threshold": low, "similarity_threshold": get_settings().similarity_threshold},
        "dev_routing_accuracy": round(acc, 4),
        "other_datasets": checks,
        "grid": {"theta": [thetas[0], thetas[-1], 2], "high": [highs[0], highs[-1], 0.01], "low": [lows[0], lows[-1], 0.02]},
        "embedder": retrieval.embedder_status().get("name"),
        "note": "Routing accuracy without model calls; queries sent to external sources are scored as abstentions. "
                "The other datasets were inspected during development, so they are not blind test sets.",
    }
    (BACKEND_DIR / "calibration.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    md = [
        "# Threshold calibration", "",
        f"Generated {out['generated_at']} by `scripts/calibrate.py`, fitted on **{args.dataset}** ({len(dev)} queries), "
        f"embedder `{out['embedder']}`.", "",
        "| Threshold | Value |", "|---|---|",
        f"| complexity θ | {theta} |", f"| high similarity | {high} |", f"| low similarity | {low} |",
        f"| similarity floor | {out['thresholds']['similarity_threshold']} |", "",
        f"Dev routing accuracy at these values: **{acc:.1%}**.", "",
        "| Dataset | n | Routing accuracy |", "|---|---|---|",
    ] + [f"| {k} | {v.get('n', '-')} | {v.get('routing_accuracy', v.get('error'))} |" for k, v in checks.items()] + [
        "", "Caveats:", "",
        "- These are routing decisions only; no model was called, so they say nothing about answer quality.",
        "- Queries the full router would send to external sources are counted as abstentions here.",
        "- The routing rules were developed while looking at all of these datasets, so none of them is a blind test. "
        "Report final results on the frozen, independently labelled `local_documents/test_queries.json`.",
    ]
    (ROOT / "CALIBRATION.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
