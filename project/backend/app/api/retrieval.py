from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..rag import ingestion, retrieval, source_registry
from ..router.guardrails import references_document
from ..schemas.routing import RetrieveBody

router = APIRouter(prefix="/api", tags=["retrieval"])


@router.post("/retrieve")
async def retrieve(body: RetrieveBody):
    """Runs retrieval only (no generation) and returns chunks with their real similarity scores."""
    ids = await asyncio.to_thread(ingestion.resolve_user_doc_ids, body.attached_docs) if body.attached_docs else []
    attachments_only = references_document(body.query)
    if body.include_external and not attachments_only:
        for page in source_registry.relevant_pages(body.query):
            await source_registry.fetch_page(page)
        await asyncio.to_thread(source_registry.ensure_cache_indexed)
    return await asyncio.to_thread(retrieval.retrieve, body.query, ids, body.include_external, False, body.top_k,
                                   attachments_only=attachments_only)


@router.get("/sources")
def sources():
    """Approved external source catalogue (the same list the fetcher enforces) and cache state."""
    cat = source_registry.catalogue()
    return {"allowed_domains": cat["allowed_domains"], "sources": cat["sources"], "cache": source_registry.cache_summary()}


@router.post("/sources/refresh")
async def refresh_sources():
    """Fetches every catalogued page now (falls back to cached copies when offline)."""
    results = await source_registry.refresh(force=True)
    await asyncio.to_thread(source_registry.ensure_cache_indexed)
    return {"results": results}
