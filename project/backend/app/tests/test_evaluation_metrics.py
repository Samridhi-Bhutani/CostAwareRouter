import pytest
from sqlalchemy import select

from backend.app.database import EvalItem, session_scope
from backend.app.evaluation import runner
from backend.app.evaluation.datasets import load_dataset
from backend.app.evaluation.metrics import numeric_correct


def test_numeric_correct_requires_requested_result_and_currency():
    reference = "Monthly EMI: ₹10,036.09."
    assert numeric_correct("The EMI is INR 10,036.09.", 10036.09, reference)
    assert not numeric_correct("EMI: ₹2,000. Principal: ₹10,036.09.", 10036.09, reference)
    assert not numeric_correct("EMI: 10,036.09%.", 10036.09, reference)
    assert not numeric_correct("EMI: ₹10,035.08.", 10036.09, reference)


def test_numeric_correct_checks_rate_units_and_ambiguous_references():
    assert numeric_correct("The rate was 6.5 per cent.", 6.5, "Repo rate was 6.50%.")
    assert not numeric_correct("The fee was ₹6.50.", 6.5, "Repo rate was 6.50%.")
    assert numeric_correct("The figure is 6.5.", 6.5, "6.5") is None


def test_aggregate_mclr_reference_does_not_score_bank_group_comparison():
    item = next(q for q in load_dataset("dev")["items"] if q["query_id"] == "QRY-RAG-009")
    result = {"decision": "rag_generation", "status": "SUCCESS", "response": "The aggregate MCLR was 9.00%."}
    scored = runner._item_from_result("test-run", "full", 1, item, result, "large", False)
    assert scored["route_correct"] and scored["has_numeric_reference"]
    assert scored["numeric_correct"] is None


@pytest.mark.asyncio
async def test_evaluation_persists_items_with_scoring_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "RESULTS_DIR", tmp_path)
    result = await runner.run_evaluation(["full"], repeats=1, routing_only=True, limit=1)
    with session_scope() as session:
        items = session.scalars(select(EvalItem).where(EvalItem.run_id == result["run_id"])).all()
        assert len(items) == result["queries"] == 1
