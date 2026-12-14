"""Persists one query_logs row (plus trace_steps) per routed query and publishes it to live subscribers.

Called from the execution loop's ``finally`` block after the total duration has been measured,
so failures, cancellations and refusals are all recorded, and the time spent writing the log is
never counted in the measured latency. Logging errors are swallowed (and counted) so that a
database problem cannot break query answering.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import logging
from typing import Dict, List, Optional, Set

from ..config import get_settings
from ..database import QueryLog, TraceStep, session_scope

log = logging.getLogger("router.telemetry")

_subscribers: Set[asyncio.Queue] = set()
_failures = {"count": 0, "last_error": None}


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def _publish(row: Dict[str, object]) -> None:
    for q in list(_subscribers):
        try:
            q.put_nowait(row)
        except asyncio.QueueFull:
            pass


def logging_failures() -> Dict[str, object]:
    return dict(_failures)


def _ts(value: Optional[str]) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(str(value))
    except Exception:   # noqa: BLE001
        return dt.datetime.now()


def log_result(result: Dict[str, object], source: str = "live") -> bool:
    settings = get_settings()
    query_text = str(result.get("query") or "")
    if not settings.store_query_text:
        query_text = "sha256:" + hashlib.sha256(query_text.encode()).hexdigest()[:24]
    m = result.get("metrics") or {}
    row = QueryLog(
        id=result["queryId"], run_id=result.get("runId"), timestamp=_ts(result.get("timestamp")),
        query=query_text, decision=result.get("decision"), selected_model=result.get("selectedModel"),
        model_used=result.get("modelUsed"), escalated=bool(result.get("escalated")),
        rag_source=result.get("ragSource"), routing_reason=result.get("reason"),
        alternative_route=result.get("alternativeRouteConsidered"),
        complexity_score=result.get("complexityScore"), threshold_used=result.get("thresholdUsed"),
        routing_ms=m.get("routing_ms"), retrieval_ms=m.get("retrieval_ms"), generation_ms=m.get("generation_ms"),
        load_ms=m.get("load_ms"), prompt_eval_ms=m.get("prompt_eval_ms"), total_ms=m.get("total_ms"),
        tokens_in=m.get("tokens_in"), tokens_out=m.get("tokens_out"), tokens_per_sec=m.get("tokens_per_sec"),
        peak_ram_mb=m.get("peak_ram_mb"), peak_vram_mb=m.get("peak_vram_mb"), cpu_seconds=m.get("cpu_seconds"), status=result.get("status"),
        stop_reason=result.get("stopReason"), failure_reason=result.get("failureReason"),
        guardrail_triggered=result.get("guardrailTriggered"), baseline=result.get("baseline") or "full",
        expected_route=result.get("expectedRoute"), validation_status=result.get("validationStatus"),
        best_similarity=result.get("bestSimilarityScore"), chunks_retrieved=result.get("chunksRetrieved"),
        cited_chunk_ids=json.dumps(result.get("citedChunkIds") or []),
        response=str(result.get("response") or "")[:20000], source=source,
    )
    steps: List[TraceStep] = [
        TraceStep(query_id=row.id, run_id=row.run_id, step_number=s.get("stepNumber"), phase=s.get("phase"),
                  step_name=str(s.get("name"))[:160], status=s.get("status"), duration_ms=s.get("durationMs"),
                  details={"description": s.get("description"), **(s.get("details") or {})})
        for s in result.get("traceSteps") or []
    ]
    try:
        with session_scope() as session:
            if session is None:
                return False
            session.merge(row)
            session.flush()
            for st in steps:
                session.add(st)
        if source == "live":
            _publish(query_row_to_dict(row))
        return True
    except Exception as exc:   # noqa: BLE001
        _failures["count"] += 1
        _failures["last_error"] = f"{exc.__class__.__name__}: {str(exc)[:200]}"
        log.warning("Telemetry write failed: %s", _failures["last_error"])
        return False


def query_row_to_dict(r: QueryLog) -> Dict[str, object]:
    return {
        "id": r.id, "runId": r.run_id, "timestamp": r.timestamp.isoformat(sep=" ", timespec="seconds") if r.timestamp else None,
        "query": r.query, "decision": r.decision, "selectedModel": r.selected_model, "modelUsed": r.model_used,
        "escalated": bool(r.escalated), "ragSource": r.rag_source, "reason": r.routing_reason,
        "alternativeRoute": r.alternative_route, "complexityScore": r.complexity_score,
        "thresholdUsed": r.threshold_used, "routingMs": r.routing_ms, "retrievalMs": r.retrieval_ms,
        "generationMs": r.generation_ms, "loadMs": r.load_ms, "latencyMs": r.total_ms, "totalMs": r.total_ms,
        "tokensIn": r.tokens_in, "tokensOut": r.tokens_out, "tokensPerSec": r.tokens_per_sec,
        "peakRamMB": r.peak_ram_mb, "memoryMB": r.peak_ram_mb, "peakVramMB": r.peak_vram_mb, "cpuTimeS": r.cpu_seconds, "status": r.status,
        "stopReason": r.stop_reason, "failureReason": r.failure_reason, "guardrailTriggered": r.guardrail_triggered,
        "baseline": r.baseline, "expectedRoute": r.expected_route, "validationStatus": r.validation_status,
        "bestSimilarity": r.best_similarity, "chunksRetrieved": r.chunks_retrieved,
        "citedChunkIds": json.loads(r.cited_chunk_ids) if r.cited_chunk_ids else [], "response": r.response,
        "source": r.source,
        "routingAccuracyVerified": (r.expected_route == r.decision) if r.expected_route else None,
    }
