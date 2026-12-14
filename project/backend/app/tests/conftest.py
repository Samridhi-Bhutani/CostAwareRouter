"""Test configuration.

Every test session uses a temporary storage directory, a temporary SQLite database and a small
fixture knowledge base, so tests never touch the real Chroma store, MySQL or the network.

Language-model calls are replaced by ``FakeModel`` ONLY inside tests. This exercises streaming,
validation, escalation, abstention and logging without Ollama. It is never used by the
application or by the evaluation runner, and no reported result comes from it.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="router_tests_"))
_KB = _TMP / "rbi_kb"
_KB.mkdir()
(_KB / "MPC_Dec2024.txt").write_text(
    "Monetary Policy Statement, December 6, 2024. The Monetary Policy Committee decided to keep the policy repo "
    "rate unchanged at 6.50 per cent. The standing deposit facility rate remains at 6.25 per cent and the marginal "
    "standing facility rate and the Bank Rate at 6.75 per cent. The cash reserve ratio (CRR) of all banks is reduced "
    "by 50 basis points to 4.0 per cent of net demand and time liabilities, in two tranches. " * 3, encoding="utf-8")
(_KB / "Prepayment_2025.txt").write_text(
    "Reserve Bank of India directions on pre-payment charges on loans, July 2, 2025. Regulated entities shall not "
    "levy pre-payment charges on floating rate loans sanctioned to individuals for purposes other than business. "
    "This applies to all floating rate term loans irrespective of the source of funds. " * 3, encoding="utf-8")
(_KB / "manifest.json").write_text(json.dumps([
    {"filename": "MPC_Dec2024.txt", "title": "Monetary Policy Statement December 2024", "date": "2024-12-06",
     "url": "https://www.rbi.org.in/"},
    {"filename": "Prepayment_2025.txt", "title": "Pre-payment charges on loans", "date": "2025-07-02",
     "url": "https://www.rbi.org.in/"},
]), encoding="utf-8")

os.environ.update({
    "STORAGE_DIR": str(_TMP / "storage"),
    "DATABASE_URL": f"sqlite:///{_TMP / 'test.sqlite3'}",
    "RBI_KB_DIR": str(_KB),
    "UPLOADS_DIR": str(_TMP / "uploads"),
    "EXTERNAL_OFFLINE_ONLY": "true",
    "OLLAMA_HOST": "http://127.0.0.1:9",          # nothing listens here: real Ollama is never contacted
    "SMALL_MODEL": "qwen2.5:1.5b",
    "LARGE_MODEL": "qwen2.5:7b",
    "COMPLEXITY_THRESHOLD": "60",
    "HIGH_SIMILARITY_THRESHOLD": "0.68",
    "LOW_SIMILARITY_THRESHOLD": "0.46",
})


@pytest.fixture(scope="session", autouse=True)
def _session_setup():
    from backend.app.config import reset_settings_cache
    reset_settings_cache()
    from backend.app.database import init_db
    init_db()
    from backend.app.rag.ingestion import sync_rbi_knowledge_base
    sync_rbi_knowledge_base()
    yield
    shutil.rmtree(_TMP, ignore_errors=True)


class FakeModel:
    """Scripted replacement for ollama_client.stream_chat, used only in tests."""

    def __init__(self, replies, installed=("qwen2.5:1.5b", "qwen2.5:7b")):
        self.replies = list(replies)          # list of (model_prefix or None, text)
        self.calls = []
        self.installed = list(installed)

    async def stream_chat(self, model, messages, options=None):
        from backend.app.models.ollama_client import GenerationResult, GenerationStats
        self.calls.append(model)
        text = self.replies.pop(0) if self.replies else "OK"
        if text == "__ERROR__":
            yield {"type": "done", "result": GenerationResult(text="", stats=GenerationStats(model=model),
                                                              status="MODEL_ERROR", error="simulated failure")}
            return
        for word in text.split(" "):
            yield {"type": "token", "text": word + " "}
        st = GenerationStats(model=model, total_ms=10.0, load_ms=1.0, prompt_eval_ms=2.0, eval_ms=7.0,
                             tokens_in=20, tokens_out=len(text.split()), tokens_per_sec=50.0, done_reason="stop")
        yield {"type": "done", "result": GenerationResult(text=text, stats=st)}

    async def models_info(self, max_age_s=5.0):
        return {"connected": True, "installed": [{"name": n} for n in self.installed], "loaded": []}


@pytest.fixture
def fake_model(monkeypatch):
    def make(replies, installed=("qwen2.5:1.5b", "qwen2.5:7b")):
        fm = FakeModel(replies, installed)
        from backend.app.models import ollama_client
        from backend.app.router import execution
        monkeypatch.setattr(ollama_client, "stream_chat", fm.stream_chat)
        monkeypatch.setattr(execution, "models_info", fm.models_info)
        return fm
    return make
