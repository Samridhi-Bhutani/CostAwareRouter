"""Persistent embedded ChromaDB store (no separate server).

Collections (cosine distance, configured at creation with metadata {"hnsw:space": "cosine"}):
  user_docs       documents uploaded by the user
  rbi_kb          official RBI publications in local_documents/rbi_kb (manifest.json)
  external_cache  pages fetched from approved external official sources (cached for offline use)

Each collection records the embedding model that produced its vectors. If the active
embedder differs (for example the TF-IDF fallback was used once), the collection is rebuilt
instead of silently mixing incompatible vectors.
"""
from __future__ import annotations

import logging
import math
import threading
from pathlib import Path
from typing import Dict, List, Optional

import chromadb

from ..config import get_settings
from .embeddings import embed, embedder_name

log = logging.getLogger("router.vector_store")

COLLECTIONS = ("user_docs", "rbi_kb", "external_cache")


class _Store:
    client = None
    collections: Dict[str, object] = {}
    error: Optional[str] = None
    rebuilt: List[str] = []
    lock = threading.RLock()


_ST = _Store()


def get_client():
    with _ST.lock:
        if _ST.client is None:
            path = get_settings().resolved_chroma_dir()
            Path(path).mkdir(parents=True, exist_ok=True)
            _ST.client = chromadb.PersistentClient(path=path)
        return _ST.client


def get_collection(name: str):
    if name not in COLLECTIONS:
        raise ValueError(f"Unknown collection {name}")
    with _ST.lock:
        if name in _ST.collections:
            return _ST.collections[name]
        client = get_client()
        emb = embedder_name()
        coll = client.get_or_create_collection(name=name, metadata={"hnsw:space": "cosine", "embedding_model": emb})
        meta = coll.metadata or {}
        if meta.get("embedding_model") not in (None, emb) or meta.get("hnsw:space", "cosine") != "cosine":
            log.warning("Collection %s was built with %s; rebuilding for %s.", name, meta.get("embedding_model"), emb)
            client.delete_collection(name)
            coll = client.create_collection(name=name, metadata={"hnsw:space": "cosine", "embedding_model": emb})
            _ST.rebuilt.append(name)
        _ST.collections[name] = coll
        return coll


def reset_cache() -> None:
    with _ST.lock:
        _ST.client = None
        _ST.collections = {}


def upsert_chunks(collection: str, ids: List[str], texts: List[str], metadatas: List[Dict[str, object]],
                  batch: int = 64) -> int:
    coll = get_collection(collection)
    clean = [{k: ("" if v is None else v) for k, v in m.items()} for m in metadatas]
    for i in range(0, len(ids), batch):
        coll.upsert(ids=ids[i:i + batch], documents=texts[i:i + batch],
                    embeddings=embed(texts[i:i + batch]), metadatas=clean[i:i + batch])
    return len(ids)


def delete_where(collection: str, where: Dict[str, object]) -> int:
    coll = get_collection(collection)
    found = coll.get(where=where, include=[])
    ids = found.get("ids", [])
    if ids:
        coll.delete(ids=ids)
    return len(ids)


def count_where(collection: str, where: Optional[Dict[str, object]] = None) -> int:
    coll = get_collection(collection)
    if not where:
        return coll.count()
    return len(coll.get(where=where, include=[]).get("ids", []))


def get_chunks(collection: str, ids: List[str]) -> Dict[str, Dict[str, object]]:
    if not ids:
        return {}
    coll = get_collection(collection)
    res = coll.get(ids=ids, include=["documents", "metadatas"])
    return {i: {"text": d, "metadata": m} for i, d, m in zip(res["ids"], res["documents"], res["metadatas"])}


def query(collection: str, text: str, n: int, where: Optional[Dict[str, object]] = None,
          *, where_document: Optional[Dict[str, object]] = None) -> List[Dict[str, object]]:
    coll = get_collection(collection)
    total = coll.count()
    if total == 0:
        return []
    kwargs = {"query_embeddings": embed([text]), "n_results": max(1, min(n, total)),
              "include": ["documents", "metadatas", "distances"]}
    if where:
        kwargs["where"] = where
    if where_document:
        kwargs["where_document"] = where_document
    try:
        res = coll.query(**kwargs)
    except Exception as exc:   # noqa: BLE001  e.g. where-filter matches nothing
        log.info("query on %s failed: %s", collection, exc)
        return []
    out = []
    for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]):
        try:
            sim = 1.0 - float(dist)
            sim = 0.0 if math.isnan(sim) else max(0.0, min(1.0, sim))
        except (TypeError, ValueError):
            sim = 0.0
        out.append({"id": cid, "text": doc or "", "metadata": meta or {}, "similarity": round(sim, 4),
                    "collection": collection})
    return out


def status() -> Dict[str, object]:
    st: Dict[str, object] = {"path": get_settings().resolved_chroma_dir(), "mode": "embedded-persistent",
                             "initialised": False, "collections": {}, "error": None, "rebuilt": list(_ST.rebuilt)}
    try:
        get_client()
        for name in COLLECTIONS:
            c = get_collection(name)
            st["collections"][name] = {"count": c.count(), "space": (c.metadata or {}).get("hnsw:space"),
                                       "embedding_model": (c.metadata or {}).get("embedding_model")}
        st["initialised"] = True
    except Exception as exc:   # noqa: BLE001
        st["error"] = f"{exc.__class__.__name__}: {exc}"
    return st
