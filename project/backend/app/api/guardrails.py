from __future__ import annotations

from fastapi import APIRouter

from ..rag import ingestion
from ..router.guardrails import check_guardrails, guardrail_catalogue, load_anchors, load_rules
from ..schemas.routing import GuardrailCheckBody

router = APIRouter(prefix="/api", tags=["guardrails"])


@router.get("/guardrails")
def guardrails():
    return {"rules": guardrail_catalogue(), "raw_rules": load_rules(), "finance_anchors": load_anchors()}


@router.post("/guardrails/check")
def check(body: GuardrailCheckBody):
    """Evaluates guardrails only (no routing, no model call, not logged)."""
    r = check_guardrails(body.query, body.attached_docs,
                         is_document_indexed=lambda n: bool(ingestion.resolve_user_doc_ids([n])))
    return r.as_dict()
