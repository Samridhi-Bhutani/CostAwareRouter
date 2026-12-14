"""Embedding model: sentence-transformers/all-MiniLM-L6-v2 (384-d), used for every collection.

Loading order: local cache first (works offline); if absent, a normal load (downloads the
weights once). If both fail and ALLOW_TFIDF_FALLBACK is true, a hashed TF-IDF embedder is used
so the application still starts. That fallback is reported in /api/health and in every
retrieval result, and the vector store refuses to mix vectors from different embedders.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from typing import Dict, List, Optional

import numpy as np

from ..config import get_settings

log = logging.getLogger("router.embeddings")


class HashedTfidfEmbedder:
    name = "hashed-tfidf-384 (fallback)"
    dim = 384

    def encode(self, texts: List[str], **_) -> np.ndarray:
        out = []
        for text in texts:
            vec = np.zeros(self.dim, dtype=np.float32)
            for w in re.findall(r"\b\w+\b", text.lower()):
                vec[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1.0
            low = text.lower()
            for i in range(len(low) - 2):
                vec[int(hashlib.md5(low[i:i + 3].encode()).hexdigest(), 16) % self.dim] += 0.35
            n = np.linalg.norm(vec)
            out.append(vec / n if n > 1e-9 else vec)
        return np.array(out)


class _State:
    model = None
    name: Optional[str] = None
    is_real = False
    error: Optional[str] = None
    lock = threading.Lock()


_S = _State()


def get_embedder():
    with _S.lock:
        if _S.model is not None:
            return _S.model
        settings = get_settings()
        model_id = settings.embedding_model
        try:
            from sentence_transformers import SentenceTransformer
            try:
                _S.model = SentenceTransformer(model_id, local_files_only=True)
            except Exception:   # noqa: BLE001  not cached yet -> try a normal (downloading) load
                _S.model = SentenceTransformer(model_id)
            _S.name = f"sentence-transformers/{model_id}"
            _S.is_real = True
        except Exception as exc:   # noqa: BLE001
            _S.error = f"{exc.__class__.__name__}: {exc}"
            if not settings.allow_tfidf_fallback:
                raise
            log.warning("Embedding model unavailable (%s); using hashed TF-IDF fallback.", _S.error)
            _S.model = HashedTfidfEmbedder()
            _S.name = HashedTfidfEmbedder.name
            _S.is_real = False
        return _S.model


def embed(texts: List[str]) -> List[List[float]]:
    model = get_embedder()
    vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False) if _S.is_real else model.encode(texts)
    return np.asarray(vecs, dtype=np.float32).tolist()


def embedder_name() -> str:
    get_embedder()
    return _S.name or "unknown"


def embedder_status() -> Dict[str, object]:
    try:
        get_embedder()
    except Exception as exc:   # noqa: BLE001
        return {"name": None, "is_real": False, "error": str(exc)}
    return {"name": _S.name, "is_real": _S.is_real, "error": _S.error,
            "warning": None if _S.is_real else "all-MiniLM-L6-v2 is NOT active; retrieval uses a TF-IDF fallback."}
