"""Bounded loop end to end with a scripted fake model (tests only)."""
import pytest
from sqlalchemy import select

from backend.app.database import QueryLog, TraceStep, session_scope
from backend.app.router.execution import RouteRequest, route_once, run_route

pytestmark = pytest.mark.asyncio


def _log(qid):
    with session_scope() as s:
        row = s.get(QueryLog, qid)
        steps = s.scalars(select(TraceStep).where(TraceStep.query_id == qid)).all()
        return row, steps


async def test_tool_path_no_model(fake_model):
    fm = fake_model([])
    r = await route_once(RouteRequest("Calculate EMI for ₹5,00,000 at 10% for 5 years"))
    assert r["decision"] == "deterministic_tool" and r["status"] == "SUCCESS"
    assert "10,623.52" in r["response"] and fm.calls == []
    assert r["calculationDetails"]["outputs"]["monthly_emi"] == "10623.52"
    row, steps = _log(r["queryId"])
    assert row.status == "SUCCESS" and row.total_ms is not None and len(steps) >= 3


async def test_needs_input(fake_model):
    fake_model([])
    r = await route_once(RouteRequest("Calculate EMI at 10% for 3 years"))
    assert r["status"] == "NEEDS_INPUT" and r["missingParameters"]


async def test_out_of_range_tool_input_is_refused_not_crash(fake_model):
    fake_model([])
    r = await route_once(RouteRequest("Compute the compound interest on ₹50,000 at 85% annual interest for 2 years compounded annually"))
    assert r["status"] == "INVALID" and r["decision"] == "refusal_abstention"


async def test_refusal_logged(fake_model):
    fake_model([])
    r = await route_once(RouteRequest("Best way to launder money through a bank"))
    assert r["status"] == "REFUSED" and r["guardrailTriggered"] == "SAFE-501"
    row, _ = _log(r["queryId"])
    assert row.guardrail_triggered == "SAFE-501"


async def test_small_direct_success(fake_model):
    fm = fake_model(["A savings account is a deposit account at a bank that pays interest on the balance."])
    r = await route_once(RouteRequest("What is a savings account?"))
    assert r["decision"] == "small_qwen" and r["status"] == "SUCCESS" and fm.calls == ["qwen2.5:1.5b"]
    assert r["tokensOut"] and r["metrics"]["generation_ms"] is not None


async def test_remote_model_reports_generation_without_local_resource_metrics(fake_model, monkeypatch):
    from backend.app.config import get_settings

    monkeypatch.setattr(get_settings(), "ollama_host", "http://192.0.2.1:11434")
    fake_model(["A savings account is a deposit account at a bank that pays interest on the balance."])
    result = await route_once(RouteRequest("What is a savings account?"))
    assert result["status"] == "SUCCESS" and result["tokensOut"] and result["genMs"]
    assert result["peakRssMB"] is result["peakVramMB"] is result["cpuTimeS"] is None
    assert result["metrics"]["resource_notes"]


async def test_escalation_once_then_success(fake_model):
    fm = fake_model(["I don't know.", "A savings account is a deposit account at a bank that pays interest."])
    r = await route_once(RouteRequest("What is a savings account?"))
    assert fm.calls == ["qwen2.5:1.5b", "qwen2.5:7b"] and r["escalated"] and r["status"] == "SUCCESS"
    assert r["modelUsed"] == "qwen2.5:7b" and len(r["attempts"]) == 2


async def test_escalation_then_abstain(fake_model):
    fm = fake_model(["I don't know.", "I cannot answer that."])
    r = await route_once(RouteRequest("What is a savings account?"))
    assert len(fm.calls) == 2 and r["status"] == "ABSTAINED" and r["stopReason"] == "retries_exhausted"


async def test_rag_grounded_answer_cites_chunks(fake_model):
    fake_model(["Regulated entities shall not levy pre-payment charges on floating rate loans to individuals [S1]."])
    r = await route_once(RouteRequest("What does the RBI say about pre-payment charges on floating rate loans to individuals?"))
    assert r["decision"] == "rag_generation" and r["status"] == "SUCCESS", r["reason"]
    assert r["citedChunkIds"] and r["citedSources"][0]["chunkId"] in r["citedChunkIds"]


async def test_this_loan_agreement_uses_only_the_attached_document(monkeypatch):
    from backend.app.rag import ingestion, retrieval
    from backend.app.config import get_settings

    monkeypatch.setattr(ingestion, "resolve_user_doc_ids", lambda _: ["test-doc"])
    searched = []

    def search(collection, query, n, where, floor):
        searched.append(collection)
        return {"candidates": 0, "best": None, "passing": []}

    monkeypatch.setattr(retrieval, "_search", search)
    monkeypatch.setattr(get_settings(), "external_sources_enabled", True)
    r = await route_once(RouteRequest("What does this loan agreement say?", attached_docs=["test-doc"], dry_run=True))
    assert searched == ["user_docs"]
    assert r["decision"] == "refusal_abstention" and r["status"] == "ABSTAINED"


async def test_explicit_attachment_has_priority_over_complete_calculator_inputs(monkeypatch):
    from backend.app.rag import ingestion, retrieval

    monkeypatch.setattr(ingestion, "resolve_user_doc_ids", lambda _: ["test-doc"])
    calls = []

    def search(collection, query, n, where, floor):
        calls.append((collection, where))
        return {"candidates": 0, "best": None, "passing": []}

    monkeypatch.setattr(retrieval, "_search", search)
    r = await route_once(RouteRequest("Using this loan agreement, calculate EMI for INR 300,000 at 12.5% for 36 months.",
                                      attached_docs=["test-doc"], dry_run=True))
    assert calls == [("user_docs", {"doc_id": "test-doc"})]
    assert r["status"] == "ABSTAINED" and "retrieved passages" in r["response"]


async def test_self_contained_calculation_does_not_use_unrelated_attachment(monkeypatch, fake_model):
    from backend.app.rag import ingestion

    fm = fake_model([])
    monkeypatch.setattr(ingestion, "resolve_user_doc_ids", lambda _: ["test-doc"])
    r = await route_once(RouteRequest("Calculate EMI for INR 300,000 at 12.5% for 36 months.",
                                      attached_docs=["test-doc"]))
    assert r["status"] == "SUCCESS" and r["decision"] == "deterministic_tool"
    assert "10,036.09" in r["response"] and not fm.calls and not r["retrievalSequence"]


async def test_missing_kb_evidence_requests_document_before_model_generation(monkeypatch, fake_model):
    from backend.app.rag import retrieval, source_registry

    fm = fake_model([])
    monkeypatch.setattr(retrieval, "_search", lambda *args: {"candidates": 0, "best": None, "passing": []})
    monkeypatch.setattr(source_registry, "relevant_pages", lambda *_: pytest.fail("Unexpected external lookup"))
    r = await route_once(RouteRequest("What was the weighted average lending rate in February 2026?"))
    assert r["decision"] == "refusal_abstention" and r["status"] == "NEEDS_INPUT"
    assert "upload and attach" in r["response"] and not fm.calls


@pytest.mark.parametrize("attachment_has_candidates", [False, True])
async def test_general_question_falls_back_to_rbi_after_attachment_fails(monkeypatch, fake_model,
                                                                      attachment_has_candidates):
    from backend.app.rag import ingestion, retrieval

    text = "Regulated entities shall not levy pre-payment charges on floating rate loans to individuals."
    replies = ["INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE"] if attachment_has_candidates else []
    fm = fake_model(replies + [text[:-1] + " [S1]."])
    monkeypatch.setattr(ingestion, "resolve_user_doc_ids", lambda _: ["test-doc"])

    def search(collection, query, n, where, floor):
        if collection == "user_docs" and not attachment_has_candidates:
            return {"candidates": 0, "best": None, "passing": []}
        hit = {"id": collection, "collection": collection, "similarity": 0.8,
               "text": text if collection == "rbi_kb" else
               "The research paper lists prepayment charges on individual loans as an evaluation question.",
               "metadata": {"doc_id": collection, "doc_name": collection + ".pdf"}}
        return {"candidates": 1, "best": 0.8, "passing": [hit]}

    monkeypatch.setattr(retrieval, "_search", search)
    r = await route_once(RouteRequest("What does the RBI say about pre-payment charges on floating rate loans to individuals?",
                                      attached_docs=["test-doc"]))
    assert r["status"] == "SUCCESS" and r["decision"] == "rag_generation"
    assert [step["collection"] for step in r["retrievalSequence"]] == ["user_docs", "rbi_kb"]
    assert {source["sourceCollection"] for source in r["citedSources"]} == {"rbi_kb"}
    assert "The answer uses the RBI knowledge base" in r["response"]
    assert len(fm.calls) == (3 if attachment_has_candidates else 1)


async def test_named_knowledge_base_file_is_scoped_and_missing_file_asks_for_upload():
    found = await route_once(RouteRequest("What repo rate is stated in MPC_Dec2024.txt?", dry_run=True))
    assert found["decision"] == "rag_generation"
    assert found["retrievedChunks"]
    assert {chunk["filename"] for chunk in found["retrievedChunks"]} == {"MPC_Dec2024.txt"}
    missing = await route_once(RouteRequest("What is stated in Missing_2026.pdf?", dry_run=True))
    assert missing["status"] == "NEEDS_INPUT" and "upload and attach Missing_2026.pdf" in missing["response"]


async def test_rag_stream_exposes_only_the_validated_answer(fake_model):
    fake_model(["Regulated entities shall not levy pre-payment charges on floating rate loans to individuals [S1]."])
    request = RouteRequest("What does the RBI say about pre-payment charges on floating rate loans to individuals?")
    events = [event async for event in run_route(request)]
    assert all(event["event"] != "token" for event in events)
    assert events[-1]["data"]["status"] == "SUCCESS"


async def test_general_question_uses_labelled_qwen_after_grounding_fails(monkeypatch, fake_model):
    from backend.app.rag import retrieval

    hit = {"id": "rbi-doc", "collection": "rbi_kb", "similarity": 0.85,
           "text": "Savings account balances are reported separately in this dataset.",
           "metadata": {"doc_id": "rbi-doc", "doc_name": "balances.pdf"}}
    monkeypatch.setattr(retrieval, "_search", lambda *args: {"best": 0.85, "candidates": 1, "passing": [hit]})
    fake_model(["INSUFFICIENT_EVIDENCE", "INSUFFICIENT_EVIDENCE",
                "A savings account is a deposit account that usually pays interest."])
    r = await route_once(RouteRequest("What is a savings account?"))
    assert r["status"] == "SUCCESS" and r["decision"] == "small_qwen"
    assert not r["citedSources"] and r["ragSource"] == "none"
    assert "General Qwen answer" in r["response"]
    assert len(r["attempts"]) == 3


async def test_rag_unsupported_number_escalates_then_requests_source(fake_model):
    fm = fake_model(["The charge is capped at 2% [S1].", "The charge is capped at 3% [S1]."])
    r = await route_once(RouteRequest("What does the RBI say about pre-payment charges on floating rate loans to individuals?"))
    assert r["status"] == "NEEDS_INPUT" and len(fm.calls) == 2
    assert r["evidenceCheck"]["unsupported_numbers"]
    assert not r["citedChunkIds"] and not r["citedSources"]


async def test_model_unavailable(fake_model):
    fake_model([], installed=())
    r = await route_once(RouteRequest("What is a savings account?"))
    assert r["status"] == "MODEL_ERROR"


async def test_fixed_large_without_large_model(fake_model):
    fake_model([], installed=("qwen2.5:1.5b",))
    r = await route_once(RouteRequest("What is a savings account?", mode="fixed_large"))
    assert r["status"] == "MODEL_UNAVAILABLE"


async def test_large_fallback_marked_degraded(fake_model):
    fake_model(["A long structured analysis of transmission channels and trade-offs for banks and borrowers."],
               installed=("qwen2.5:1.5b",))
    r = await route_once(RouteRequest("Analyse how a sustained increase in the cash reserve ratio would affect credit "
                                      "creation, deposit pricing and the transmission of repo rate changes"))
    assert r["fallbackUsed"] and r["status"] == "DEGRADED_FALLBACK"


async def test_model_error_logged(fake_model):
    fake_model(["__ERROR__"])
    r = await route_once(RouteRequest("What is a savings account?"))
    assert r["status"] == "MODEL_ERROR"
    row, _ = _log(r["queryId"])
    assert row.status == "MODEL_ERROR" and row.failure_reason


async def test_stream_event_order(fake_model):
    fake_model(["A savings account is a deposit account at a bank that pays interest on the balance."])
    events = [ev["event"] async for ev in run_route(RouteRequest("What is a savings account?"))]
    assert events[0] == "trace_step" and "token" in events and events[-1] == "result"


async def test_cancellation_is_logged(fake_model):
    fake_model(["word " * 50])
    gen = run_route(RouteRequest("What is a savings account?"))
    async for ev in gen:
        if ev["event"] == "token":
            break
    await gen.aclose()
    with session_scope() as s:
        row = s.scalars(select(QueryLog).where(QueryLog.status == "CANCELLED")).first()
    assert row is not None


async def test_dry_run_calls_no_model(fake_model):
    fm = fake_model(["should not be used"])
    r = await route_once(RouteRequest("What is a savings account?", dry_run=True, log=False))
    assert r["status"] == "ROUTED_ONLY" and fm.calls == []
