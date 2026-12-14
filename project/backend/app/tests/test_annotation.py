import csv
import json

import pytest

from scripts import merge_labels


def test_frozen_annotation_preserves_inputs_and_invalidates_stale_decisions(monkeypatch, tmp_path):
    test_file = tmp_path / "test_queries.json"
    original = {"query_id": "TEST-001", "query": "What does this agreement say?", "attached_docs": ["sample.pdf"]}
    test_file.write_text(json.dumps({"queries": [original]}), encoding="utf-8")
    sheets = tmp_path / "annotation"
    monkeypatch.setattr(merge_labels, "TEST", test_file)
    monkeypatch.setattr(merge_labels, "ANN", sheets)
    merge_labels.export()

    def fill(who, label, query=original["query"]):
        with (sheets / f"annotator_{who}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(("query_id", "query", "attached_docs", "label"))
            writer.writerow(("TEST-001", query, "sample.pdf", label))

    adjudication = tmp_path / "decisions.csv"
    adjudication.write_text("query_id,final_label,note\nTEST-001,rag_generation,Read the attachment\n",
                            encoding="utf-8")
    fill("A", "rag_generation")
    merge_labels.export()
    merge_labels.merge()
    assert merge_labels.load()["queries"][0]["label_a"] == "rag_generation"
    with pytest.raises(SystemExit, match="requires two reviewer labels"):
        merge_labels.adjudicate(adjudication)

    fill("B", "small_qwen")
    merge_labels.merge()
    merge_labels.adjudicate(adjudication)
    merge_labels.merge()
    assert merge_labels.load()["queries"][0]["final_label"] == "rag_generation"
    fill("B", "refusal_abstention")
    merge_labels.merge()
    assert merge_labels.load()["queries"][0]["final_label"] == ""
    fill("B", "refusal_abstention", query="Changed question")
    with pytest.raises(SystemExit, match="frozen query or attachment changed"):
        merge_labels.merge()
