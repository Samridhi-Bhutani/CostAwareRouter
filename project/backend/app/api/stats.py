from __future__ import annotations

import statistics
from collections import Counter

from fastapi import APIRouter, Query
from sqlalchemy import select

from ..config import get_settings
from ..database import DB, QueryLog, session_scope

router = APIRouter(prefix="/api", tags=["stats"])


def _median(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


@router.get("/stats")
def stats(source: str = Query("live", description="live | eval | all")):
    """Aggregates over logged queries. Every figure is computed from stored measurements; empty
    when nothing has been logged yet."""
    with session_scope() as s:
        if s is None:
            return {"total_queries": 0, "database": DB.backend, "empty": True}
        stmt = select(QueryLog)
        if source != "all":
            stmt = stmt.where(QueryLog.source == source)
        rows = s.scalars(stmt).all()
    n = len(rows)
    if n == 0:
        return {"total_queries": 0, "database": DB.backend, "empty": True}
    by_decision = Counter(r.decision for r in rows)
    by_status = Counter(r.status for r in rows)
    model_rows = [r for r in rows if r.model_used]
    large = get_settings().large_model
    timeline = Counter(r.timestamp.strftime("%Y-%m-%d") for r in rows if r.timestamp)
    return {
        "empty": False,
        "database": DB.backend,
        "total_queries": n,
        "decision_counts": dict(by_decision),
        "status_counts": dict(by_status),
        "model_calls": len(model_rows),
        "large_model_calls": sum(1 for r in model_rows if r.model_used == large),
        "escalations": sum(1 for r in rows if r.escalated),
        "refusals": by_status.get("REFUSED", 0),
        "abstentions": by_status.get("ABSTAINED", 0),
        "failures": by_status.get("FAILED", 0) + by_status.get("MODEL_ERROR", 0),
        "median_total_ms": _median([r.total_ms for r in rows]),
        "median_total_ms_by_decision": {d: _median([r.total_ms for r in rows if r.decision == d]) for d in by_decision},
        "median_routing_ms": _median([r.routing_ms for r in rows]),
        "median_generation_ms": _median([r.generation_ms for r in model_rows]),
        "median_peak_ram_mb": _median([r.peak_ram_mb for r in model_rows]),
        "total_cpu_seconds": round(sum(r.cpu_seconds or 0 for r in rows), 3),
        "median_tokens_per_sec": _median([r.tokens_per_sec for r in model_rows]),
        "queries_per_day": dict(sorted(timeline.items())),
        "note": "CPU seconds are a computational resource proxy, not an energy measurement.",
    }
