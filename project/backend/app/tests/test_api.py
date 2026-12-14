"""HTTP API (FastAPI TestClient)."""
import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_reports_real_state(client):
    h = client.get("/api/health").json()
    assert h["ollama"]["connected"] is False          # nothing listens on the test Ollama port
    assert h["database"]["connected"] is True
    assert h["chromadb"]["mode"] == "embedded-persistent"
    assert h["chromadb"]["required_collections_present"]


def test_tools_endpoints(client):
    r = client.post("/api/tools/emi", json={"principal": 500000, "annual_rate_pct": 10, "tenure_months": 60})
    assert r.status_code == 200 and r.json()["outputs"]["monthly_emi"] == "10623.52"
    assert client.post("/api/tools/emi", json={"principal": -1, "annual_rate_pct": 10, "tenure_months": 60}).status_code == 422
    r = client.post("/api/tools/compound-interest", json={"principal": 10000, "annual_rate_pct": 10,
                                                          "tenure_months": 24, "periods_per_year": 1})
    assert r.json()["outputs"]["maturity_amount"] == "12100.00"
    assert client.post("/api/tools/compound-interest", json={"principal": 10000, "annual_rate_pct": 10,
                                                             "tenure_months": 24}).status_code == 422


def test_config_get_put(client):
    cfg = client.get("/api/config").json()
    assert cfg["values"]["complexity_threshold"] == 60
    r = client.put("/api/config", json={"complexity_threshold": 55})
    assert r.status_code == 200 and r.json()["values"]["complexity_threshold"] == 55
    assert client.put("/api/config", json={"complexity_threshold": 150}).status_code == 400
    assert client.put("/api/config", json={"mysql_password": "x"}).status_code == 400
    client.put("/api/config", json={"complexity_threshold": 60})


def test_documents_upload_duplicate_delete(client):
    data = b"Loan agreement. Prepayment penalty: nil for floating rate loans. Late payment charge 2% per month. " * 4
    r = client.post("/api/documents", files={"file": ("agreement.txt", data, "text/plain")})
    assert r.status_code == 200 and r.json()["status"] == "INDEXED"
    doc_id = r.json()["doc_id"]
    r2 = client.post("/api/documents", files={"file": ("again.txt", data, "text/plain")})
    assert r2.json()["status"] == "DUPLICATE"
    assert any(d["id"] == doc_id for d in client.get("/api/documents").json()["items"])
    assert client.post("/api/documents", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 415
    assert client.delete(f"/api/documents/{doc_id}").status_code == 200
    assert client.delete(f"/api/documents/{doc_id}").status_code == 404


def test_invalid_pdf_is_rejected_before_storage(client):
    from backend.app.config import get_settings

    upload_dir = Path(get_settings().uploads_dir)
    before = set(upload_dir.glob("*"))
    response = client.post("/api/documents", files={"file": ("invalid.pdf", b"invalid PDF", "application/pdf")})
    assert response.status_code == 422
    assert set(upload_dir.glob("*")) == before


@pytest.mark.asyncio
async def test_evaluation_rejects_overlapping_requests(monkeypatch):
    from backend.app.api import evaluation
    from backend.app.schemas.routing import EvalRunBody

    checking = asyncio.Event()
    resume = asyncio.Event()

    async def preflight(*args):
        checking.set()
        await resume.wait()
        return {"ok": True}

    async def run_evaluation(*args):
        return None

    monkeypatch.setattr(evaluation, "preflight", preflight)
    monkeypatch.setattr(evaluation, "run_evaluation", run_evaluation)
    monkeypatch.setattr(evaluation, "_active_task", None)
    body = EvalRunBody(routing_only=True)
    first = asyncio.create_task(evaluation.run(body))
    await asyncio.wait_for(checking.wait(), timeout=5)
    try:
        with pytest.raises(HTTPException) as error:
            await evaluation.run(body)
        assert error.value.status_code == 409
    finally:
        resume.set()
    assert (await first)["status"] == "RUNNING"
    await evaluation._active_task
    assert (await evaluation.run(body))["status"] == "RUNNING"
    await evaluation._active_task


@pytest.mark.asyncio
async def test_results_write_failure_marks_evaluation_failed(monkeypatch, tmp_path):
    from backend.app.evaluation import runner

    blocked = tmp_path / "results"
    blocked.touch()
    monkeypatch.setattr(runner, "RESULTS_DIR", blocked)
    monkeypatch.setattr(runner, "environment", lambda _: {})
    run_id = "test-results-write-failure"
    result = await runner.run_evaluation(["full"], repeats=1, routing_only=True, limit=1, run_id=run_id)
    assert result["status"] == runner.EVAL_JOBS[run_id]["status"] == "FAILED"


def test_retrieve_endpoint(client):
    r = client.post("/api/retrieve", json={"query": "pre-payment charges on floating rate loans"}).json()
    assert r["chunks"] and r["chunks"][0]["relevanceScore"] > 0


def test_route_dry_run_and_stream(client):
    r = client.post("/api/route", json={"query": "What is a savings account?", "dry_run": True}).json()
    assert r["decision"] == "small_qwen" and r["status"] == "ROUTED_ONLY" and r["thresholdUsed"] == 60
    with client.stream("POST", "/api/route/stream", json={"query": "Calculate EMI for ₹5,00,000 at 10% for 5 years"}) as s:
        body = "".join(s.iter_text())
    assert "event: trace_step" in body and body.strip().splitlines()[-1].startswith("data:")
    assert "event: result" in body


def test_route_rejects_unknown_mode(client):
    assert client.post("/api/route", json={"query": "x y z", "mode": "nope"}).status_code == 400


@pytest.mark.parametrize("path", ["/api/route", "/api/route/stream"])
def test_live_routes_reject_fixed_model_modes(client, path):
    result = client.post(path, json={"query": "What is a savings account?", "mode": "fixed_large"})
    assert result.status_code == 400


def test_route_checks_threshold_at_the_model_boundary_and_on_refusal(client):
    query = "What is a savings account?"
    base = {"query": query, "dry_run": True}
    small = client.post("/api/route", json=base).json()
    large = client.post("/api/route", json={**base, "complexity_threshold": small["complexityScore"]}).json()
    assert small["decision"] == "small_qwen" and small["complexityScore"] < small["thresholdUsed"]
    assert large["decision"] == "large_qwen" and large["complexityScore"] == large["thresholdUsed"]
    refused = client.post("/api/route", json={"query": "Write a poem about cats", "dry_run": True}).json()
    assert refused["decision"] == "refusal_abstention"
    assert refused["complexityScore"] is None and refused["thresholdUsed"] is None


def test_logs_and_stats(client):
    client.post("/api/route", json={"query": "Calculate EMI for ₹2,00,000 at 9% for 2 years"})
    logs = client.get("/api/logs", params={"page_size": 5, "decision": "deterministic_tool"}).json()
    assert logs["total"] >= 1 and all(i["decision"] == "deterministic_tool" for i in logs["items"])
    one = client.get(f"/api/logs/{logs['items'][0]['id']}").json()
    assert one["traceSteps"]
    st = client.get("/api/stats").json()
    assert st["total_queries"] >= 1 and "decision_counts" in st


def test_eval_requires_adjudicated_frozen_labels(client, monkeypatch):
    from backend.app.evaluation import datasets

    monkeypatch.setattr(datasets, "load_dataset", lambda name: {
        "name": name, "items": [{"query_id": "test-1"}], "skipped_unlabelled": 49
    })
    response = client.post("/api/eval/run", json={"dataset": "test", "routing_only": True})
    assert response.status_code == 400
    assert "49 queries awaiting adjudicated labels" in response.json()["detail"]


def test_eval_requires_models_unless_routing_only(client):
    r = client.post("/api/eval/run", json={"baselines": ["full"], "dataset": "dev", "repeats": 1})
    assert r.status_code == 409
    assert client.get("/api/eval/datasets").json()["datasets"]


def test_guardrail_check_endpoint(client):
    r = client.post("/api/guardrails/check", json={"query": "Give me guaranteed returns"}).json()
    assert not r["passed"] and r["rule_id"] == "SEC-701"
    assert len(client.get("/api/guardrails").json()["rules"]) >= 7
