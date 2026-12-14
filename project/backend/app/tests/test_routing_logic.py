"""Complexity scoring, features and two-stage routing decisions (no models, no retrieval)."""
import pytest

from backend.app.config import get_settings
from backend.app.router import decide as D
from backend.app.router.complexity import complexity_score
from backend.app.router.features import extract_features


def plan(q, mode="full", th=None, attached=None):
    f = extract_features(q, attached or [])
    c = complexity_score(f, th)
    return f, c, D.pre_decision(f, c, mode, get_settings())


def test_definition_scores_below_analysis():
    _, c1, _ = plan("What is a savings account?")
    _, c2, _ = plan("Analyse how a sustained increase in the cash reserve ratio would affect credit creation, "
                    "deposit pricing and the transmission of repo rate changes")
    assert c1["score"] < 60 <= c2["score"]


def test_threshold_extremes():
    f, c, d = plan("What is a savings account?", th=0)
    assert c["is_complex"] and d.requires_retrieval
    assert D.post_retrieval(f, c, "full", get_settings(), {"chunks": 0}).path == "large_qwen"
    _, c, d = plan("Analyse the transmission of repo rate changes and evaluate the trade-offs", th=100)
    assert not c["is_complex"]


@pytest.mark.parametrize("q,path,status", [
    ("Calculate EMI for ₹5,00,000 at 10% for 5 years", "deterministic_tool", None),
    ("Calculate EMI at 10% for 3 years", "deterministic_tool", "NEEDS_INPUT"),
    ("What is meant by rupee depreciation?", "rag_generation", None),
    ("Explain how commercial banks manage asset-liability duration mismatch during an interest rate tightening "
     "cycle and why it matters for net interest margins", "rag_generation", None),
    ("What does the RBI say about prepayment charges on floating rate loans?", "rag_generation", None),
])
def test_pre_decision(q, path, status):
    _, _, d = plan(q)
    assert d.path == path and d.status == status, d.reason


def test_tenure_alone_is_not_a_calculation():
    _, _, d = plan("Analyse how repo rate hikes affect home loan EMI over a 2-year tightening cycle")
    assert d.path != "deterministic_tool"


def test_every_decision_has_alternative_and_reason():
    for q in ("Calculate EMI for ₹5,00,000 at 10% for 5 years", "What is meant by rupee depreciation?"):
        f, comp, d = plan(q)
        if d.requires_retrieval:
            d = D.post_retrieval(f, comp, "full", get_settings(), {"chunks": 0})
        assert d.reason and d.alternative and d.alternative_reason


def test_general_analysis_can_use_strong_evidence_without_a_named_publication():
    d = _post("Analyze how rising rates affect bank liquidity and deposit costs.",
              {"best_similarity": 0.91, "best_relevant_similarity": 0.7, "chunks": 2})
    assert d.path == "rag_generation" and d.target_tier == "large"


@pytest.mark.parametrize("mode,path", [("fixed_small", "small_qwen"), ("fixed_large", "large_qwen")])
def test_fixed_baselines_ignore_tools(mode, path):
    _, _, d = plan("Calculate EMI for ₹5,00,000 at 10% for 5 years", mode=mode)
    assert d.path == path


def test_threshold_baseline_has_no_tools_or_retrieval():
    _, _, d = plan("Calculate EMI for ₹5,00,000 at 10% for 5 years", mode="threshold")
    assert d.path in ("small_qwen", "large_qwen") and not d.requires_retrieval and not d.escalation_allowed


def _post(q, signal, mode="full", attached=None):
    f = extract_features(q, attached or [])
    c = complexity_score(f)
    return D.post_retrieval(f, c, mode, get_settings(), signal)


def test_post_retrieval_rag_on_strong_evidence():
    d = _post("What does the RBI say about prepayment charges on floating rate loans?",
              {"best_similarity": 0.72, "chunks": 2})
    assert d.path == "rag_generation" and d.alternative


def test_post_retrieval_conflict_abstains():
    d = _post("What is the repo rate in December 2024?", {"best_similarity": 0.8, "chunks": 3,
                                                          "conflict": "repo rate: 6.5% vs 6.25%"})
    assert d.path == "refusal_abstention" and d.status == "ABSTAINED"


def test_post_retrieval_period_not_covered_abstains():
    d = _post("What was the WALR on fresh rupee loans in February 2024?",
              {"best_similarity": 0.72, "chunks": 3, "period_covered": False})
    assert d.path == "refusal_abstention"


def test_full_routing_requests_a_document_when_indexed_evidence_is_missing():
    d = _post("What does the RBI master direction say about credit card billing cycles?",
              {"best_similarity": 0.30, "chunks": 0})
    assert d.status == "NEEDS_INPUT"
    f = extract_features("What does the RBI master direction say about credit card billing cycles?")
    d2 = D.after_external(f, complexity_score(f), "full", get_settings(), {"best_similarity": 0.2, "chunks": 0})
    assert d2.path == "refusal_abstention"


def test_relevant_user_document_uses_lower_evidence_threshold():
    d = _post("What is the penalty clause in my uploaded loan agreement?",
              {"best_similarity": 0.49, "chunks": 2, "user_doc_chunks": 2}, attached=["doc1"])
    assert d.path == "rag_generation"


def test_weak_attachment_abstains_before_generation():
    d = _post("What is the penalty clause in my uploaded loan agreement?",
              {"best_similarity": 0.35, "chunks": 2, "user_doc_chunks": 2}, attached=["doc1"])
    assert d.path == "refusal_abstention" and d.status == "ABSTAINED"


def test_attachment_missing_requested_period_never_falls_back_to_direct_generation():
    d = _post("What was the rate in September 2024?",
              {"best_similarity": 0.4, "chunks": 1, "user_doc_chunks": 1, "period_covered": False},
              attached=["doc1"])
    assert d.path == "refusal_abstention" and d.status == "ABSTAINED"


def test_tools_rag_rules_fixed_order():
    d = _post("What is the role of NABARD?", {"best_similarity": 0.30, "chunks": 1}, mode="tools_rag_rules")
    assert d.path == "rag_generation" and d.target_tier == "small"
    d = _post("What is the role of NABARD?", {"best_similarity": 0.10, "chunks": 0}, mode="tools_rag_rules")
    assert d.path == "small_qwen"
