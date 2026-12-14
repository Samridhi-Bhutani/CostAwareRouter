"""Server-Sent Events helpers."""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Dict

from fastapi.responses import StreamingResponse


def _default(o: Any):
    return str(o)


def format_sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=_default, ensure_ascii=False)}\n\n"


def sse_response(gen: AsyncIterator[Dict[str, Any]]) -> StreamingResponse:
    async def body():
        async for ev in gen:
            yield format_sse(ev["event"], ev["data"])
    return StreamingResponse(body(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})
