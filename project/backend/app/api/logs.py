from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, or_, select

from ..database import QueryLog, TraceStep, session_scope
from ..telemetry.logger import query_row_to_dict, subscribe, unsubscribe
from .sse import sse_response

router = APIRouter(prefix="/api", tags=["logs"])


@router.get("/logs")
def list_logs(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
              decision: Optional[str] = None, status: Optional[str] = None, baseline: Optional[str] = None,
              source: Optional[str] = Query("live", description="live | eval | all"),
              q: Optional[str] = Query(None, description="text search in query and reason"),
              run_id: Optional[str] = None):
    with session_scope() as s:
        if s is None:
            return {"items": [], "total": 0, "page": page, "page_size": page_size, "database": "unavailable"}
        stmt = select(QueryLog)
        if decision:
            stmt = stmt.where(QueryLog.decision == decision)
        if status:
            stmt = stmt.where(QueryLog.status == status)
        if baseline:
            stmt = stmt.where(QueryLog.baseline == baseline)
        if source and source != "all":
            stmt = stmt.where(QueryLog.source == source)
        if run_id:
            stmt = stmt.where(QueryLog.run_id == run_id)
        if q:
            like = f"%{q}%"
            stmt = stmt.where(or_(QueryLog.query.like(like), QueryLog.routing_reason.like(like)))
        total = s.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = s.scalars(stmt.order_by(QueryLog.timestamp.desc()).offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [query_row_to_dict(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/logs/stream")
async def stream_logs(request: Request):
    """SSE: emits a 'log' event for every new live query as soon as it is written."""
    async def gen():
        q = subscribe()
        try:
            yield {"event": "ready", "data": {"ok": True}}
            while True:
                if await request.is_disconnected():
                    break
                try:
                    row = await asyncio.wait_for(q.get(), timeout=15)
                    yield {"event": "log", "data": row}
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": {}}
        finally:
            unsubscribe(q)
    return sse_response(gen())


@router.get("/logs/{query_id}")
def get_log(query_id: str):
    with session_scope() as s:
        if s is None:
            raise HTTPException(503, "Database unavailable")
        row = s.get(QueryLog, query_id)
        if row is None:
            raise HTTPException(404, "Not found")
        steps = s.scalars(select(TraceStep).where(TraceStep.query_id == query_id).order_by(TraceStep.step_number)).all()
        d = query_row_to_dict(row)
        d["traceSteps"] = [{"stepNumber": t.step_number, "phase": t.phase, "name": t.step_name, "status": t.status,
                            "durationMs": t.duration_ms, "description": (t.details or {}).get("description"),
                            "details": t.details} for t in steps]
        return d
