"""Async Ollama client: streaming chat, model listing, warm-up.

All timing and token figures come from Ollama's own response metadata
(total_duration, load_duration, prompt_eval_duration, eval_duration, prompt_eval_count,
eval_count). Nothing is estimated. If Ollama does not report a field it stays None.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import AsyncIterator, Dict, List, Optional

import httpx

from ..config import get_settings


class OllamaError(RuntimeError):
    pass


@dataclass
class GenerationStats:
    model: str
    total_ms: Optional[float] = None
    load_ms: Optional[float] = None
    prompt_eval_ms: Optional[float] = None
    eval_ms: Optional[float] = None
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    tokens_per_sec: Optional[float] = None
    wall_ms: Optional[float] = None
    done_reason: Optional[str] = None

    def as_dict(self) -> Dict[str, object]:
        return dict(self.__dict__)


@dataclass
class GenerationResult:
    text: str
    stats: GenerationStats
    status: str = "SUCCESS"            # SUCCESS | MODEL_ERROR | CANCELLED | TIMEOUT
    error: Optional[str] = None
    tokens: List[str] = field(default_factory=list)


def _ns_to_ms(v: Optional[int]) -> Optional[float]:
    return round(v / 1e6, 2) if isinstance(v, (int, float)) and v else None


def _timeout() -> httpx.Timeout:
    s = get_settings()
    return httpx.Timeout(s.request_timeout_s, connect=s.connect_timeout_s)


async def list_models() -> Dict[str, object]:
    """Returns installed models (GET /api/tags) and loaded models (GET /api/ps)."""
    s = get_settings()
    out: Dict[str, object] = {"connected": False, "installed": [], "loaded": [], "error": None,
                              "host": s.ollama_host}
    try:
        async with httpx.AsyncClient(base_url=s.ollama_host, timeout=httpx.Timeout(4.0, connect=2.0)) as c:
            tags = (await c.get("/api/tags")).json()
            out["installed"] = [
                {"name": m.get("name") or m.get("model"),
                 "size_bytes": m.get("size"),
                 "parameter_size": (m.get("details") or {}).get("parameter_size"),
                 "quantization": (m.get("details") or {}).get("quantization_level"),
                 "family": (m.get("details") or {}).get("family"),
                 "digest": (m.get("digest") or "")[:12]}
                for m in tags.get("models", [])
            ]
            try:
                ps = (await c.get("/api/ps")).json()
                out["loaded"] = [m.get("name") or m.get("model") for m in ps.get("models", [])]
            except Exception:   # older Ollama versions
                out["loaded"] = []
            try:
                out["version"] = (await c.get("/api/version")).json().get("version")
            except Exception:
                out["version"] = None
            out["connected"] = True
    except Exception as exc:   # noqa: BLE001
        out["error"] = f"{exc.__class__.__name__}: {exc}"
    return out


def model_installed(models_info: Dict[str, object], tag: str) -> bool:
    """Exact tag match (``qwen2.5:7b`` also matches ``qwen2.5:7b`` only, never any '7b' model)."""
    names = {str(m.get("name")) for m in models_info.get("installed", [])}  # type: ignore[union-attr]
    if tag in names:
        return True
    if ":" not in tag and f"{tag}:latest" in names:
        return True
    return False


async def stream_chat(model: str, messages: List[Dict[str, str]],
                      options: Optional[Dict[str, object]] = None) -> AsyncIterator[Dict[str, object]]:
    """Yields {'type': 'token', 'text': ...} chunks and finally {'type': 'done', 'result': GenerationResult}.

    Cancellation: if the consumer stops iterating (client disconnect), the HTTP stream is
    closed, which aborts generation inside Ollama.
    """
    s = get_settings()
    opts = {"temperature": s.temperature, "seed": s.seed, "num_predict": s.num_predict}
    if options:
        opts.update(options)
    payload = {"model": model, "messages": messages, "stream": True, "options": opts,
               "keep_alive": s.keep_alive}
    stats = GenerationStats(model=model)
    parts: List[str] = []
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(base_url=s.ollama_host, timeout=_timeout()) as client:
            async with client.stream("POST", "/api/chat", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode("utf-8", "ignore")[:300]
                    raise OllamaError(f"Ollama HTTP {resp.status_code}: {body}")
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise OllamaError(str(data["error"]))
                    piece = (data.get("message") or {}).get("content") or ""
                    if piece:
                        parts.append(piece)
                        yield {"type": "token", "text": piece}
                    if data.get("done"):
                        stats.total_ms = _ns_to_ms(data.get("total_duration"))
                        stats.load_ms = _ns_to_ms(data.get("load_duration"))
                        stats.prompt_eval_ms = _ns_to_ms(data.get("prompt_eval_duration"))
                        stats.eval_ms = _ns_to_ms(data.get("eval_duration"))
                        stats.tokens_in = data.get("prompt_eval_count")
                        stats.tokens_out = data.get("eval_count")
                        stats.done_reason = data.get("done_reason")
                        if stats.tokens_out and data.get("eval_duration"):
                            stats.tokens_per_sec = round(stats.tokens_out / (data["eval_duration"] / 1e9), 2)
        stats.wall_ms = round((time.perf_counter() - t0) * 1000, 2)
        yield {"type": "done", "result": GenerationResult(text="".join(parts).strip(), stats=stats)}
    except httpx.TimeoutException as exc:
        stats.wall_ms = round((time.perf_counter() - t0) * 1000, 2)
        yield {"type": "done", "result": GenerationResult(text="".join(parts).strip(), stats=stats,
                                                          status="TIMEOUT", error=f"Ollama timeout: {exc}")}
    except (httpx.HTTPError, OllamaError, json.JSONDecodeError) as exc:
        stats.wall_ms = round((time.perf_counter() - t0) * 1000, 2)
        yield {"type": "done", "result": GenerationResult(text="", stats=stats, status="MODEL_ERROR",
                                                          error=f"{exc.__class__.__name__}: {exc}")}


async def chat(model: str, messages: List[Dict[str, str]],
               options: Optional[Dict[str, object]] = None) -> GenerationResult:
    """Non-streaming convenience wrapper around stream_chat."""
    result: Optional[GenerationResult] = None
    async for ev in stream_chat(model, messages, options):
        if ev["type"] == "done":
            result = ev["result"]  # type: ignore[assignment]
    assert result is not None
    return result


async def warm_up(model: str) -> GenerationResult:
    """Loads a model into memory before timed measurements (one-token generation)."""
    return await chat(model, [{"role": "user", "content": "Reply with OK."}], {"num_predict": 1})
