from __future__ import annotations

import asyncio
import platform
from pathlib import Path
from tempfile import TemporaryFile

from fastapi import APIRouter

from ..config import get_settings
from ..database import db_status
from ..models.ollama_client import list_models, model_installed
from ..rag import vector_store
from ..rag.embeddings import embedder_status
from ..telemetry.logger import logging_failures
from ..state import STARTUP

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health():
    return await asyncio.to_thread(_health_snapshot, await list_models())


def _health_snapshot(models: dict):
    s = get_settings()
    vs = vector_store.status()
    storage = Path(s.storage_dir)
    try:
        with TemporaryFile(dir=storage) as probe:
            probe.write(b"ok")
            probe.flush()
        writable = True
    except OSError:
        writable = False
    required = ["user_docs", "rbi_kb"]
    db = db_status()
    small_ok = model_installed(models, s.small_model)
    large_ok = model_installed(models, s.large_model)
    return {
        "backend": {"status": "ok", "python": platform.python_version(), "demo_mode": s.demo_mode},
        "ollama": {**models, "small_model": s.small_model, "small_installed": small_ok,
                   "large_model": s.large_model, "large_installed": large_ok,
                   "setup_hint": None if (small_ok and large_ok) else
                   f"ollama pull {s.small_model} && ollama pull {s.large_model}"},
        "database": {**db, "logging_failures": logging_failures(),
                     "is_mysql": db.get("backend") == "mysql",
                     "warning": None if db.get("backend") == "mysql" else
                     "MySQL is not connected; telemetry is going to the local SQLite fallback."},
        "chromadb": {**vs, "required_collections_present": all(c in vs.get("collections", {}) for c in required)},
        "embedder": embedder_status(),
        "storage": {"path": str(storage), "writable": writable},
        "knowledge_base": STARTUP.get("rbi_kb"),
        "external_sources": STARTUP.get("external"),
        "startup": {k: v for k, v in STARTUP.items() if k not in ("rbi_kb", "external")},
    }
