"""Reproducible benchmark runner.

Protocol (paper §IV-F):
  * same query set, hardware, model tags and decoding settings for every baseline;
  * warm-up request for each model before any timed query;
  * each query repeated N times (3–5); medians are reported;
  * every query is logged to query_logs with source='eval', the run_id and the baseline name;
  * hardware/software environment and the full configuration are stored with the run.

Two modes:
  full          models are executed; all metrics are measured. Refuses to start if a model needed by
                the selected baselines is not installed (no silent fallback, no stubs).
  routing_only  routing decisions only (dry run, no model calls). Results are labelled routing_only and
                contain only routing accuracy and refusal metrics.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from filelock import FileLock

from ..config import REPO_ROOT, get_settings
from ..database import EvalItem, EvalRun, session_scope
from ..financial.parser import detect_calculation_type
from ..models import ollama_client
from ..rag.evidence_validation import validate_grounded_answer
from ..router.execution import RouteRequest, route_once
from ..state import EVAL_JOBS
from ..telemetry.metrics import environment
from ..telemetry.resource_monitor import is_local_ollama
from .baselines import BASELINE_INFO, FAIRNESS_NOTE
from .datasets import load_evaluation_dataset
from .metrics import effective_route, numeric_correct, summarise, token_f1

log = logging.getLogger("router.eval")
RESULTS_DIR = REPO_ROOT / "results"


def benchmark_lock() -> FileLock:
    return FileLock(Path(get_settings().storage_dir) / "benchmark.lock", timeout=0)


def _stratified(items: List[Dict[str, object]], limit: int) -> List[Dict[str, object]]:
    """A pilot subset that covers every expected outcome: round-robin over outcomes, dataset order within each."""
    groups: Dict[str, List[Dict[str, object]]] = {}
    for it in items:
        groups.setdefault(str(it["expected_route"]), []).append(it)
    out: List[Dict[str, object]] = []
    while len(out) < min(limit, len(items)):
        for g in groups.values():
            if g and len(out) < limit:
                out.append(g.pop(0))
    return out


def _needed_models(baselines: List[str]) -> List[str]:
    s = get_settings()
    need = set()
    for b in baselines:
        if b in ("fixed_small", "threshold", "tools_rag_rules", "full") or b.startswith("ablate"):
            need.add(s.small_model)
        if b in ("fixed_large", "threshold", "full") or b.startswith("ablate"):
            need.add(s.large_model)
    return sorted(need)


async def preflight(baselines: List[str], routing_only: bool) -> Dict[str, object]:
    info = await ollama_client.list_models()
    if routing_only:
        return {"ok": True, "models": info}
    missing = [m for m in _needed_models(baselines) if not ollama_client.model_installed(info, m)]
    if not info.get("connected"):
        return {"ok": False, "error": f"Ollama is not reachable ({info.get('error')}). Start Ollama, or run with "
                                      "routing_only=true to measure routing decisions only.", "models": info}
    if missing:
        return {"ok": False, "error": f"Models not installed: {', '.join(missing)}. Run: " +
                                      " && ".join(f"ollama pull {m}" for m in missing), "models": info}
    return {"ok": True, "models": info}


def _item_from_result(run_id: str, baseline: str, rep: int, q: Dict[str, object], r: Dict[str, object],
                      large: str, routing_only: bool) -> Dict[str, object]:
    actual = effective_route(r.get("decision"), r.get("status"))
    expected = q["expected_route"]
    answer = r.get("response") or ""
    ev_ok = None
    if not routing_only and r.get("decision") == "rag_generation" and r.get("status") in ("SUCCESS", "DEGRADED_FALLBACK"):
        chunks = r.get("retrievedChunks") or []
        # Validate the model's own text: the response may end with system-added notes (freshness, cache date,
        # user-document caveat) whose dates are not claims by the model.
        model_text = answer.split("\n\nNote: ")[0]
        ev_ok = bool(validate_grounded_answer(model_text, chunks, query=q["query"])["valid"]) if chunks else False
    m = r.get("metrics") or {}
    return {
        "run_id": run_id, "baseline": baseline, "repeat": rep, "query_id": q["query_id"], "query_log_id": r.get("queryId"),
        "expected_route": expected, "actual_route": actual, "status": r.get("status"),
        "route_correct": actual == expected,
        "has_numeric_reference": q.get("expected_numeric") not in (None, "", "null"),
        "numeric_correct": None if routing_only or q.get("numeric_scoring_exclusion") else numeric_correct(
            answer, q.get("expected_numeric"), q.get("reference_answer") or "",
            calculation_type=detect_calculation_type(q["query"]) if expected == "deterministic_tool" else None,
        ),
        "evidence_supported": ev_ok,
        "refusal_correct": (actual == "refusal_abstention") == (expected == "refusal_abstention"),
        "large_model_called": any(a.get("model") == large for a in (r.get("attempts") or [])),
        "total_ms": m.get("total_ms"), "routing_ms": m.get("routing_ms"), "peak_ram_mb": m.get("peak_ram_mb"),
        "peak_vram_mb": m.get("peak_vram_mb"),
        "cpu_seconds": m.get("cpu_seconds"), "tokens_per_sec": m.get("tokens_per_sec"),
        "answer": answer[:4000], "answer_f1": None if routing_only else token_f1(answer, q.get("reference_answer") or ""),
    }


async def run_evaluation(baselines: List[str], dataset: str = "dev", repeats: int = 3, routing_only: bool = False,
                         limit: Optional[int] = None, run_id: Optional[str] = None) -> Dict[str, object]:
    settings = get_settings()
    run_id = run_id or f"eval-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    data = load_evaluation_dataset(dataset)
    queries = _stratified(data["items"], limit) if limit else data["items"]
    job = EVAL_JOBS.setdefault(run_id, {})
    job.update(run_id=run_id, status="RUNNING", done=0, total=len(queries) * repeats * len(baselines),
               started_at=dt.datetime.now().isoformat(timespec="seconds"), cancel=False)

    try:
        pf = await preflight(baselines, routing_only)
        env = environment(pf.get("models"))
        env["resource_metrics_scope"] = "local" if is_local_ollama(settings.ollama_host) else "remote_unavailable"
        from ..database import DB
        env["telemetry_backend"] = DB.backend
        config = {**settings.model_dump(exclude={"mysql_password", "database_url"}), "fairness_note": FAIRNESS_NOTE}
        with session_scope() as s:
            if s is not None:
                s.merge(EvalRun(run_id=run_id, status="RUNNING", mode="routing_only" if routing_only else "full",
                                dataset=data["file"], split=dataset, baselines=baselines, repeats=repeats,
                                config=json.loads(json.dumps(config, default=str)), environment=env))
        if not pf["ok"]:
            job.update(status="FAILED", error=pf["error"])
            _finish(run_id, "FAILED", None, pf["error"])
            return {"run_id": run_id, "status": "FAILED", "error": pf["error"]}

        warmups = {}
        if not routing_only:
            for model in _needed_models(baselines):
                w = await ollama_client.warm_up(model)
                warmups[model] = {"status": w.status, "load_ms": w.stats.load_ms, "error": w.error}

        per_baseline: Dict[str, List[Dict[str, object]]] = {b: [] for b in baselines}
        for rep in range(repeats):
            for b in baselines:
                for q in queries:
                    if job.get("cancel"):
                        raise asyncio.CancelledError()
                    r = await route_once(RouteRequest(query=q["query"], attached_docs=q["attached_docs"], mode=b,
                                                      run_id=run_id, expected_route=q["expected_route"],
                                                      source="eval", dry_run=routing_only))
                    item = _item_from_result(run_id, b, rep, q, r, settings.large_model, routing_only)
                    per_baseline[b].append(item)
                    with session_scope() as s:
                        if s is not None:
                            s.add(EvalItem(**{k: v for k, v in item.items() if k in EvalItem.__table__.columns}))
                    job["done"] += 1

        results = {
            "run_id": run_id, "mode": "routing_only" if routing_only else "full", "measured": not routing_only,
            "dataset": dataset, "dataset_file": data["file"], "dataset_note": data["note"], "queries": len(queries),
            "repeats": repeats, "baselines": baselines, "baseline_info": {b: BASELINE_INFO.get(b, {}) for b in baselines},
            "fairness_note": FAIRNESS_NOTE, "warmups": warmups, "environment": env,
            "results": {b: summarise(items, settings.large_model, routing_only) for b, items in per_baseline.items()},
            "finished_at": dt.datetime.now().isoformat(timespec="seconds"),
        }
        RESULTS_DIR.mkdir(exist_ok=True)
        (RESULTS_DIR / f"{run_id}.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
        _finish(run_id, "COMPLETED", results, None)
        job.update(status="COMPLETED")
        return results
    except asyncio.CancelledError:
        job.update(status="CANCELLED")
        _finish(run_id, "CANCELLED", None, "cancelled")
        return {"run_id": run_id, "status": "CANCELLED"}
    except Exception as exc:   # noqa: BLE001
        job.update(status="FAILED", error=str(exc))
        _finish(run_id, "FAILED", None, str(exc))
        log.exception("Evaluation %s failed", run_id)
        return {"run_id": run_id, "status": "FAILED", "error": str(exc)}


def _finish(run_id: str, status: str, results: Optional[Dict[str, object]], error: Optional[str]) -> None:
    with session_scope() as s:
        if s is None:
            return
        run = s.get(EvalRun, run_id)
        if run is None:
            return
        run.status, run.finished_at, run.error = status, dt.datetime.now(), error
        if results is not None:
            run.results = json.loads(json.dumps(results, default=str))
