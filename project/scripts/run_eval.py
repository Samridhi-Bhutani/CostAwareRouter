"""Command-line benchmark runner (same code path as POST /api/eval/run).

Examples (from the repository root, with Ollama running and both models pulled):
    python scripts/run_eval.py --dataset dev --repeats 3
    python scripts/run_eval.py --dataset test --repeats 5 --baselines fixed_small fixed_large threshold tools_rag_rules full
    python scripts/run_eval.py --dataset dev --routing-only        # no model calls: routing metrics only
Results: results/<run_id>.json and the eval_runs / eval_items tables.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from filelock import Timeout

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.database import init_db                     # noqa: E402
from backend.app.evaluation.runner import benchmark_lock, run_evaluation    # noqa: E402
from backend.app.rag import ingestion                        # noqa: E402
from backend.app.router.decide import BASELINES              # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="dev")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--baselines", nargs="*", default=BASELINES)
    ap.add_argument("--routing-only", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    try:
        with benchmark_lock():
            print("Telemetry backend:", init_db())
            print("Knowledge base:", json.dumps({k: v for k, v in ingestion.sync_rbi_knowledge_base().items() if k != 'indexed'}))
            res = asyncio.run(run_evaluation(a.baselines, a.dataset, a.repeats, a.routing_only, a.limit))
    except Timeout:
        sys.exit("An evaluation run is already in progress.")
    if res.get("status") == "FAILED":
        sys.exit(f"Evaluation not started: {res.get('error')}")
    for b, m in res["results"].items():
        print(f"\n[{b}] n={m['n']} routing={m['routing_accuracy_pct']}%"
              + ("" if a.routing_only else f" numeric={m.get('numerical_correctness_pct')}% evidence={m.get('evidence_support_pct')}%"
                 f" median_latency={m.get('median_latency_ms')}ms unnecessary_large={m.get('unnecessary_large_model_calls')}"
                 f" failures={m.get('failure_rate_pct')}%"))
    print(f"\nSaved results/{res['run_id']}.json")


if __name__ == "__main__":
    main()
