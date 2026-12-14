"""Turns a completed evaluation run into Markdown tables matching the paper (Tables III–VI).

    python scripts/results_to_tables.py                      # newest results/*.json
    python scripts/results_to_tables.py results/eval-....json > tables.md

Refuses routing-only runs for Tables IV/V (they contain no measured quality or resource data).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = {"fixed_small": "Fixed Small Qwen", "fixed_large": "Fixed Large Qwen", "threshold": "Threshold-based routing",
         "tools_rag_rules": "Routing with tools and RAG", "full": "Full cost-aware router"}
ROUTES = [("deterministic_tool", "Deterministic tool"), ("small_qwen", "Direct Small Qwen"),
          ("large_qwen", "Direct Large Qwen"), ("rag_generation", "Retrieval-supported generation"),
          ("refusal_abstention", "Refusal or abstention")]


def v(x, unit=""):
    return "—" if x is None else f"{x}{unit}"


def main():
    files = sorted((ROOT / "results").glob("eval-*.json"), key=lambda p: p.stat().st_mtime)
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else (files[-1] if files else None)
    if not path or not path.exists():
        sys.exit("No results file found.")
    r = json.loads(path.read_text(encoding="utf-8"))
    res, env = r["results"], r.get("environment", {})
    out = [f"# Results — {r['run_id']}", "",
           f"Dataset `{r['dataset_file']}` ({r['queries']} queries × {r['repeats']} repeats), mode **{r['mode']}**, "
           f"finished {r.get('finished_at')}. {r.get('dataset_note', '')}", ""]

    out += ["## Table III. Hardware and software environment", "", "| Item | Value |", "|---|---|",
            f"| Processor | {env.get('cpu')} ({env.get('physical_cores')} physical / {env.get('logical_cores')} logical cores) |",
            f"| GPU | {env.get('gpu')} |", f"| RAM | {env.get('ram_gb')} GB |", f"| OS | {env.get('os')} |",
            f"| Power | {env.get('power')} |", f"| Python / Ollama | {env.get('python')} / {env.get('ollama_version')} |"]
    for m in env.get("ollama_models") or []:
        out.append(f"| Model {m.get('name')} | {m.get('parameter_size')} parameters, {m.get('quantization')} |")
    pk = env.get("packages", {})
    out += [f"| Embedding / ChromaDB | all-MiniLM-L6-v2 (sentence-transformers {pk.get('sentence-transformers')}) / ChromaDB {pk.get('chromadb')} |",
            f"| Telemetry database | {env.get('telemetry_backend')} (SQLAlchemy {pk.get('sqlalchemy')}, PyMySQL {pk.get('pymysql')}) |", ""]

    if r["mode"] != "full":
        out += ["**Routing-only run:** Tables IV and V need a full run with models.", ""]
    else:
        out += ["## Table IV. Quality metrics", "",
                "| Baseline | Routing accuracy | Answer quality (token F1, proxy) | Numerical correctness | Evidence support | Refusal precision / recall |",
                "|---|---|---|---|---|---|"]
        for b, m in res.items():
            out.append(f"| {LABEL.get(b, b)} | {v(m['routing_accuracy_pct'], '%')} | {v(m.get('answer_token_f1_mean'))} | "
                       f"{v(m.get('numerical_correctness_pct'), '%')} (n={m.get('numerical_items')}) | "
                       f"{v(m.get('evidence_support_pct'), '%')} (n={m.get('evidence_items')}) | "
                       f"{v(m.get('refusal_precision_pct'), '%')} / {v(m.get('refusal_recall_pct'), '%')} |")
        out += ["", "## Table V. Efficiency and system behaviour", "",
                "| Baseline | Median latency | p95 latency | Median peak RAM (RSS) | Median peak VRAM (device) | CPU time (proxy, total s) | Unnecessary large-model calls | Routing overhead (median) | Failure rate |",
                "|---|---|---|---|---|---|---|---|---|"]
        for b, m in res.items():
            flag = "" if m.get("valid_for_comparison", True) else " ⚠ fallback runs"
            out.append(f"| {LABEL.get(b, b)}{flag} | {v(m.get('median_latency_ms'), ' ms')} | {v(m.get('p95_latency_ms'), ' ms')} | "
                       f"{v(m.get('median_peak_ram_mb'), ' MB')} | {v(m.get('median_peak_vram_mb'), ' MB')} | {v(m.get('total_cpu_seconds'))} | "
                       f"{v(m.get('unnecessary_large_model_calls'))} ({v(m.get('unnecessary_large_model_calls_pct'), '%')}) | "
                       f"{v(m.get('routing_overhead_ms_median'), ' ms')} | {v(m.get('failure_rate_pct'), '%')} |")
        out.append("")
    out += ["## Table VI. Routing accuracy by expected outcome", "",
            "| Expected outcome | " + " | ".join(LABEL.get(b, b) for b in res) + " |",
            "|---|" + "---|" * len(res)]
    for key, name in ROUTES:
        out.append(f"| {name} | " + " | ".join(v(m.get("routing_accuracy_by_expected", {}).get(key), "%") for m in res.values()) + " |")
    out += ["", f"_{r.get('fairness_note', '')}_"]
    print("\n".join(out))


if __name__ == "__main__":
    main()
