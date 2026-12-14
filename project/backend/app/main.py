"""FastAPI application entry point.

Run (from the repository root):
    python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import (configuration, documents, evaluation, guardrails, health, logs, retrieval, routing, stats, tools)
from .config import REPO_ROOT, get_settings
from .database import init_db
from .state import STARTUP

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("router.main")

SAMPLE_DOC = REPO_ROOT / "local_documents" / "Sample_Retail_Home_Loan_Agreement.pdf"


def _startup_indexing() -> None:
    """Loads the embedder and syncs the knowledge base. Runs in a worker thread so the API is
    responsive immediately; /api/health shows progress."""
    from .rag import ingestion, source_registry
    from .rag.embeddings import embedder_status
    STARTUP["phase"] = "loading embedder"
    STARTUP["embedder"] = embedder_status()
    STARTUP["phase"] = "syncing RBI knowledge base"
    try:
        STARTUP["rbi_kb"] = ingestion.sync_rbi_knowledge_base()
    except Exception as exc:   # noqa: BLE001
        STARTUP["rbi_kb"] = {"healthy": False, "error": str(exc)}
    if SAMPLE_DOC.exists():
        try:
            r = ingestion.index_document(filename=SAMPLE_DOC.name, data=SAMPLE_DOC.read_bytes(), collection="user_docs",
                                         title="Sample Retail Home Loan Agreement (synthetic sample)",
                                         source_type="user_upload")
            STARTUP["sample_document"] = {"doc_id": r["doc_id"], "chunks": r["chunk_count"]}
        except Exception as exc:   # noqa: BLE001
            STARTUP["sample_document"] = {"error": str(exc)}
    try:
        n = source_registry.ensure_cache_indexed()
        STARTUP["external"] = {"cache_pages_indexed_now": n, "cache": source_registry.cache_summary()}
    except Exception as exc:   # noqa: BLE001
        STARTUP["external"] = {"error": str(exc)}
    STARTUP["phase"] = "ready"
    STARTUP["ready_at"] = dt.datetime.now().isoformat(timespec="seconds")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
    STARTUP["database_backend"] = init_db()
    STARTUP["started_at"] = dt.datetime.now().isoformat(timespec="seconds")
    task = asyncio.get_running_loop().run_in_executor(None, _startup_indexing)
    app.state.startup_task = task
    yield


app = FastAPI(title="Cost-Aware Local Model Router", version="2.0.0", lifespan=lifespan,
              description="Routes Indian finance queries to deterministic tools, Small/Large Qwen (Ollama), "
                          "retrieval-grounded generation, or refusal/abstention, with full telemetry.")

app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])

for r in (health.router, routing.router, logs.router, stats.router, documents.router, retrieval.router, tools.router,
          guardrails.router, configuration.router, evaluation.router):
    app.include_router(r)


@app.get("/")
def root():
    return {"name": "Cost-Aware Local Model Router API", "docs": "/docs", "health": "/api/health"}
