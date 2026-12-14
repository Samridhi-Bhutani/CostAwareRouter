from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from ..config import RUNTIME_MUTABLE, config_sources, get_settings, update_settings
from ..router.decide import ABLATIONS, BASELINES

router = APIRouter(prefix="/api", tags=["config"])

_PUBLIC = ["small_model", "large_model", "temperature", "seed", "keep_alive", "num_predict", "complexity_threshold",
           "max_retries", "enable_escalation", "embedding_model", "similarity_threshold", "high_similarity_threshold",
           "low_similarity_threshold", "retrieval_top_k", "max_chunks_per_doc", "chunk_size", "chunk_overlap",
           "external_sources_enabled", "external_offline_only", "external_cache_max_age_days", "demo_mode",
           "max_upload_mb", "store_query_text"]


@router.get("/config")
def get_config():
    s = get_settings()
    src = config_sources()
    return {"values": {k: getattr(s, k) for k in _PUBLIC}, "complexity_weights": s.complexity_weights.model_dump(),
            "sources": {k: src.get(k) for k in _PUBLIC}, "mutable": sorted(RUNTIME_MUTABLE),
            "baselines": BASELINES, "ablations": ABLATIONS}


@router.put("/config")
def put_config(changes: Dict[str, Any]):
    try:
        update_settings(changes)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:   # pydantic validation
        raise HTTPException(422, str(exc))
    return get_config()
