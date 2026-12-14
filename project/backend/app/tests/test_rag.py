"""Ingestion, duplicate detection, retrieval relevance and the external-source cache (offline)."""
import io
import json

import pytest

from backend.app.rag import ingestion, retrieval, source_registry, vector_store


def test_rbi_kb_indexed():
    assert vector_store.count_where("rbi_kb") > 0


def test_retrieval_relevance_and_scores():
    r = retrieval.retrieve("What did the RBI say about pre-payment charges on floating rate loans to individuals?")
    assert r["chunks"], r
    top = r["chunks"][0]
    assert "pre-payment" in top["content"].lower()
    assert 0.0 <= top["relevanceScore"] <= 1.0 and top["label"] == "S1"
    assert r["sequence"][0]["collection"] == "rbi_kb"


def test_policy_change_is_not_a_conflict():
    r = retrieval.retrieve("By how much was the CRR reduced in December 2024?")
    assert r["signal"]["conflict"] is None


def test_period_coverage():
    r = retrieval.retrieve("What was the repo rate in December 2024?", period={"month": "dec", "year": "2024"})
    assert r["signal"]["period_covered"] is True
    r = retrieval.retrieve("What was the repo rate in February 2021?", period={"month": "feb", "year": "2021"})
    assert r["signal"]["period_covered"] in (False, None)


def test_txt_ingestion_duplicate_and_delete():
    data = b"Sanction letter. Loan amount Rs 25,00,000. Interest rate 8.9% floating. Tenure 240 months. " * 5
    a = ingestion.index_document(filename="letter.txt", data=data, collection="user_docs")
    b = ingestion.index_document(filename="letter_copy.txt", data=data, collection="user_docs")
    assert not a["duplicate"] and b["duplicate"] and a["doc_id"] == b["doc_id"]
    assert ingestion.is_user_document_indexed("letter.txt")
    r = retrieval.retrieve("What is the tenure in the sanction letter?", [a["doc_id"]])
    assert r["chunks"][0]["sourceCollection"] == "user_docs"
    assert ingestion.delete_document(a["doc_id"])["chunks_removed"] > 0
    assert not ingestion.is_user_document_indexed(a["doc_id"])


def test_csv_row_groups_repeat_headers():
    rows = "Month,WALR (%),WADTDR (%)\n" + "\n".join(f"2024-{m:02d},{9 + m / 100:.2f},{6 + m / 100:.2f}" for m in range(1, 13))
    ftype, sections = ingestion.extract_sections("rates.csv", rows.encode())
    assert ftype == "CSV" and all("Columns: Month | WALR (%) | WADTDR (%)" in s["text"] for s in sections)


def test_xlsx_sheet_and_headers():
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Rates"
    ws.append(["Bank", "MCLR 1Y (%)"])
    ws.append(["Bank A", 8.95])
    buf = io.BytesIO()
    wb.save(buf)
    _, sections = ingestion.extract_sections("rates.xlsx", buf.getvalue())
    assert "Sheet 'Rates'" in sections[0]["text"] and "MCLR 1Y (%)" in sections[0]["text"]


def test_unsupported_type_rejected():
    with pytest.raises(ingestion.IngestionError):
        ingestion.extract_sections("x.docx", b"abc")


def test_allow_list():
    assert source_registry.is_allowed("https://www.rbi.org.in/Scripts/x.aspx")
    assert source_registry.is_allowed("https://dbie.rbi.org.in/")
    assert not source_registry.is_allowed("https://rbi.org.in.evil.example.com/")
    assert not source_registry.is_allowed("https://example.com/")


def test_frontend_catalogue_matches_allow_list():
    cat = source_registry.catalogue()
    for src in cat["sources"]:
        for page in src["pages"]:
            assert source_registry.is_allowed(page["url"]), page["url"]


@pytest.mark.asyncio
async def test_offline_uses_cache_then_abstains_without_cache():
    page = source_registry.all_pages()[0]
    entry = await source_registry.fetch_page(page)          # EXTERNAL_OFFLINE_ONLY=true and no cache yet
    assert entry["status"] == "unavailable"
    cache = source_registry._cache_dir() / f"{page['id']}.json"
    cache.write_text(json.dumps({"page_id": page["id"], "url": page["url"], "title": "RBI home",
                                 "publisher": "Reserve Bank of India", "fetched_at": "2026-01-01T10:00:00",
                                 "publication_date": "2026-01-01", "status": "fetched",
                                 "text": "Current Rates. Policy Repo Rate 5.50%. Standing Deposit Facility Rate 5.25%. " * 10}),
                     encoding="utf-8")
    entry = await source_registry.fetch_page(page)
    assert entry["served_from"] == "cache" and "5.50%" in entry["text"]
    source_registry.ensure_cache_indexed()
    r = retrieval.retrieve("What is the current policy repo rate?", include_external=True, recency=True)
    assert any(c["sourceCollection"] == "external_cache" for c in r["chunks"])
    assert any("cached copy" in n for n in r["notes"])
def test_attachment_only_retrieval_never_searches_other_collections(monkeypatch):
    searched = []

    def search(collection, query, n, where, floor):
        searched.append((collection, where))
        return {"candidates": 0, "best": None, "passing": []}

    monkeypatch.setattr(retrieval, "_search", search)
    monkeypatch.setattr(retrieval, "embedder_status", lambda: {})
    result = retrieval.retrieve("What does my attachment say?", ["attached"],
                                include_external=True, attachments_only=True)
    assert searched == [("user_docs", {"doc_id": "attached"})]
    assert result["chunks"] == []


def test_annual_line_item_search_prefers_attached_table(monkeypatch):
    narrative = {"id": "narrative", "collection": "user_docs", "similarity": 0.78,
                 "text": "In 2023, Acme's net sales were affected by the divestiture.",
                 "metadata": {"doc_id": "annual", "doc_name": "annual.pdf", "locator": "Page 7"}}
    table = {**narrative, "id": "table", "similarity": 0.53,
             "text": "Amounts in millions\n2023 2022 2021\nNet sales $ 190 $ 180 $ 175",
             "metadata": {**narrative["metadata"], "locator": "Page 42"}}
    monkeypatch.setattr(retrieval, "_search", lambda *args: {
        "candidates": 1, "best": 0.78, "passing": [narrative],
    })

    def query(collection, text, n, where, *, where_document):
        assert collection == "user_docs" and where == {"doc_id": "annual"}
        assert text == "net sales 2023"
        return [narrative, table]

    monkeypatch.setattr(retrieval.vector_store, "query", query)
    monkeypatch.setattr(retrieval, "embedder_status", lambda: {})
    result = retrieval.retrieve("What were Acme’s net sales in 2023?", ["annual"], top_k=1,
                                floor=0.46, attachments_only=True)
    assert result["chunks"][0]["pageOrSection"] == "Page 42"


def test_high_similarity_cannot_override_a_missing_attachment_topic(monkeypatch):
    good = {"id": "agreement", "collection": "user_docs", "similarity": 0.35,
            "text": "The effective interest rate at sanction was variable.",
            "metadata": {"doc_id": "agreement", "doc_name": "agreement.pdf"}}
    unrelated = {**good, "id": "paper", "similarity": 0.85,
                 "text": "TAT-QA evaluates numerical reasoning from hybrid tables."}
    monkeypatch.setattr(retrieval, "_search", lambda *args: {
        "candidates": 2, "best": 0.85, "passing": [unrelated, good],
    })
    monkeypatch.setattr(retrieval, "embedder_status", lambda: {})
    result = retrieval.retrieve("What effective interest rate at sanction is specified?", ["agreement"],
                                attachments_only=True)
    assert [c["chunkId"] for c in result["chunks"]] == ["agreement"]


def test_dated_retrieval_prioritizes_passages_that_mention_the_requested_month(monkeypatch):
    def hit(chunk_id, similarity, content):
        return {"id": chunk_id, "collection": "rbi_kb", "similarity": similarity, "text": content,
                "metadata": {"doc_id": "release", "doc_name": "release.pdf"}}

    candidates = [
        hit("oct", 0.91, "Average lending rates on fresh loans in October 2024 were 9.54%."),
        hit("dec", 0.86, "Average lending rates on fresh loans in December 2024 were 9.50%."),
        hit("nov", 0.72, "Average lending rates on fresh loans in November 2024 were 9.40%."),
    ]
    monkeypatch.setattr(retrieval, "_search", lambda *args: {
        "best": 0.91, "candidates": len(candidates), "passing": candidates,
    })
    monkeypatch.setattr(retrieval, "embedder_status", lambda: {})
    result = retrieval.retrieve("What were the average lending rates on fresh loans in November 2024?",
                                period={"month": "nov", "year": "2024"})
    assert [c["chunkId"] for c in result["chunks"]] == ["nov"]
    assert result["signal"]["period_covered"]
    assert result["signal"]["best_relevant_similarity"] == 0.72
