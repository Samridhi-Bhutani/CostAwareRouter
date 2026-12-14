from __future__ import annotations

import asyncio
import re
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from sqlalchemy import select

from ..config import get_settings
from ..database import DocumentRecord, session_scope
from ..rag import ingestion, vector_store

router = APIRouter(prefix="/api", tags=["documents"])


def _record_dict(r: DocumentRecord) -> dict:
    return {"id": r.id, "name": r.filename, "title": r.title, "type": r.file_type, "collection": r.collection,
            "sourceType": {"user_docs": "user_upload", "rbi_kb": "rbi_knowledge_base",
                           "external_cache": "external_official"}.get(r.collection, r.collection),
            "sourceUrl": r.source_url, "publisher": r.publisher, "publicationDate": r.publication_date,
            "uploadDate": r.uploaded_at.isoformat(sep=" ", timespec="seconds") if r.uploaded_at else None,
            "sizeKB": round((r.size_bytes or 0) / 1024, 1), "chunksCount": r.chunk_count,
            "indexingStatus": r.status, "error": r.error}


@router.get("/documents")
def list_documents(collection: str | None = None):
    with session_scope() as s:
        if s is None:
            return {"items": [], "database": "unavailable"}
        stmt = select(DocumentRecord)
        if collection:
            stmt = stmt.where(DocumentRecord.collection == collection)
        rows = s.scalars(stmt.order_by(DocumentRecord.collection, DocumentRecord.publication_date.desc())).all()
        items = [_record_dict(r) for r in rows]
    for it in items:   # chunk counts come from the vector store, the source of truth for retrieval
        try:
            it["chunksCount"] = vector_store.count_where(it["collection"], {"doc_id": it["id"]})
        except Exception:   # noqa: BLE001
            pass
    return {"items": items}


@router.get("/documents/{doc_id}/chunks")
def document_chunks(doc_id: str, limit: int = 5):
    for coll in ("user_docs", "rbi_kb", "external_cache"):
        got = vector_store.get_collection(coll).get(where={"doc_id": doc_id}, include=["documents", "metadatas"],
                                                    limit=limit)
        if got.get("ids"):
            return {"collection": coll, "chunks": [{"id": i, "text": d, "locator": (m or {}).get("locator")}
                                                   for i, d, m in zip(got["ids"], got["documents"], got["metadatas"])]}
    raise HTTPException(404, "Document not found")


@router.post("/documents")
async def upload_document(file: UploadFile = File(...)):
    settings = get_settings()
    name = Path(file.filename or "upload").name
    if Path(name).suffix.lower() not in ingestion.SUPPORTED:
        raise HTTPException(415, "Unsupported file type. Supported: PDF, CSV, XLSX, TXT.")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB.")
    if not data:
        raise HTTPException(400, "Empty file.")
    try:
        _, sections = await asyncio.to_thread(ingestion.extract_sections, name, data)
    except ingestion.IngestionError as exc:
        raise HTTPException(422, str(exc)) from exc
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    up = Path(settings.uploads_dir)
    up.mkdir(parents=True, exist_ok=True)
    doc_id = ingestion.doc_id_for(data)
    (up / f"{doc_id}_{safe}").write_bytes(data)          # kept so the index can be rebuilt; stays local
    try:
        res = await asyncio.to_thread(ingestion.index_document, filename=name, data=data, collection="user_docs",
                                      title=name, source_type="user_upload", sections=sections)
    except ingestion.IngestionError as exc:
        raise HTTPException(422, str(exc))
    return {"status": "DUPLICATE" if res["duplicate"] else "INDEXED", **res}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    res = ingestion.delete_document(doc_id)
    if res["chunks_removed"] == 0 and not res["record_removed"]:
        raise HTTPException(404, "No user document with that ID (RBI knowledge base documents cannot be deleted here).")
    up = Path(get_settings().uploads_dir)
    for p in up.glob(f"{doc_id}_*"):
        p.unlink(missing_ok=True)
    return res
