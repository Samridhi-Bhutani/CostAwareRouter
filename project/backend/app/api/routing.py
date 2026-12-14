from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..router.decide import MODES
from ..router.execution import RouteRequest, route_once, run_route
from ..schemas.routing import RouteRequestBody
from .sse import sse_response

router = APIRouter(prefix="/api", tags=["routing"])


def _req(body: RouteRequestBody) -> RouteRequest:
    if body.mode not in MODES:
        raise HTTPException(400, f"Unknown mode '{body.mode}'. Valid: {', '.join(MODES)}")
    if not body.dry_run and body.mode != "full":
        raise HTTPException(400, "Live requests use full routing. Use /api/eval/run to execute baseline modes.")
    return RouteRequest(query=body.query, attached_docs=body.attached_docs, mode=body.mode,
                        complexity_threshold=body.complexity_threshold, expected_route=body.expected_route,
                        dry_run=body.dry_run, log=not body.dry_run)


@router.post("/route/stream")
async def route_stream(body: RouteRequestBody):
    """SSE stream of trace_step, token, result and error events. Closing the connection cancels generation."""
    return sse_response(run_route(_req(body)))


@router.post("/route")
async def route(body: RouteRequestBody):
    """Same pipeline without streaming; returns the final RoutingResult."""
    return await route_once(_req(body))
