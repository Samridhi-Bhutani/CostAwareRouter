"""Routing decisions.

Execution outcomes (A = {a_T, a_S, a_L, a_R, a_X}):
  deterministic_tool | small_qwen | large_qwen | rag_generation | refusal_abstention

The decision is made in two stages so retrieval evidence can inform it:
  1. pre_decision   : before retrieval (tool? clarification? retrieval candidate? direct generation?)
  2. post_retrieval : after local retrieval (RAG? external sources? abstain? direct generation?)

Baselines / modes (same guardrails for all, so differences come from execution routing):
  full              complete router (tools, retrieval, external sources, threshold, escalation)
  fixed_small       every valid query -> Small Qwen (no tools, no retrieval, no escalation)
  fixed_large       every valid query -> Large Qwen (no fallback if the large model is missing)
  threshold         s(q) < θ -> Small, else Large (no tools, no retrieval, no escalation)
  tools_rag_rules   fixed rule order: tool if calculation; else RAG if any chunk passes the floor;
                    else Small Qwen (no complexity tiering, no external sources, no escalation)
  ablate_tools | ablate_rag | ablate_threshold | ablate_validation | ablate_escalation | ablate_guardrails
                    full router with one component removed
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from ..config import Settings
from .features import QueryFeatures

BASELINES = ["full", "fixed_small", "fixed_large", "threshold", "tools_rag_rules"]
ABLATIONS = ["ablate_tools", "ablate_rag", "ablate_threshold", "ablate_validation", "ablate_escalation",
             "ablate_guardrails"]
MODES = BASELINES + ABLATIONS

PATH_LABEL = {
    "deterministic_tool": "Deterministic tool",
    "small_qwen": "Small Qwen",
    "large_qwen": "Large Qwen",
    "rag_generation": "Retrieval + Qwen",
    "refusal_abstention": "Refusal / abstention",
}


@dataclass
class RouteDecision:
    path: str                              # one of PATH_LABEL keys
    reason: str
    alternative: Optional[str] = None
    alternative_reason: Optional[str] = None
    requires_tools: List[str] = field(default_factory=list)
    requires_retrieval: bool = False
    escalation_allowed: bool = False
    target_tier: Optional[str] = None      # small | large (for generation paths)
    status: Optional[str] = None           # for non-generation outcomes: NEEDS_INPUT | INVALID | ABSTAINED
    stage: str = "pre"                     # pre | post_retrieval | external

    def as_dict(self) -> Dict[str, object]:
        d = asdict(self)
        d["path_label"] = PATH_LABEL.get(self.path, self.path)
        return d


def _tier(comp: Dict[str, object], mode: str) -> str:
    if mode == "ablate_threshold":
        return "large"
    return "large" if comp["is_complex"] else "small"


def _generation_decision(f: QueryFeatures, comp: Dict[str, object], mode: str, settings: Settings,
                         stage: str, extra: str = "") -> RouteDecision:
    tier = _tier(comp, mode)
    score, th = comp["score"], comp["threshold"]
    if tier == "large":
        why = (f"Complexity {score} ≥ θ = {th}: the query needs multi-step reasoning "
               f"({', '.join(comp['breakdown']['analysis_cues'][:4]) or 'long, multi-part question'}).")
        if mode == "ablate_threshold":
            why = "Ablation ablate_threshold: complexity threshold disabled, generation always uses Large Qwen."
        alt, alt_why = "small_qwen", f"Small Qwen rejected: complexity {score} is at or above θ = {th}."
    else:
        why = f"Complexity {score} < θ = {th}: a direct answer from the small model is expected to suffice."
        alt, alt_why = "large_qwen", f"Large Qwen rejected: complexity {score} is below θ = {th}, so the extra cost is not justified."
    escalate = (tier == "small" and settings.enable_escalation and mode in ("full", "ablate_tools", "ablate_rag",
                                                                            "ablate_validation", "ablate_guardrails"))
    return RouteDecision(path=f"{tier}_qwen", reason=(extra + " " + why).strip(), alternative=alt,
                         alternative_reason=alt_why, escalation_allowed=escalate, target_tier=tier, stage=stage)


def pre_decision(f: QueryFeatures, comp: Dict[str, object], mode: str, settings: Settings) -> RouteDecision:
    score, th = comp["score"], comp["threshold"]

    if mode == "fixed_small":
        return RouteDecision("small_qwen", "Baseline fixed_small: every valid query goes to Small Qwen.",
                             target_tier="small")
    if mode == "fixed_large":
        return RouteDecision("large_qwen", "Baseline fixed_large: every valid query goes to Large Qwen.",
                             target_tier="large")
    if mode == "threshold":
        d = _generation_decision(f, comp, mode, settings, "pre")
        d.reason = f"Baseline threshold: s(q) = {score} vs θ = {th}. " + d.reason
        d.escalation_allowed = False
        return d

    retrieval_enabled = mode != "ablate_rag"
    self_contained_calculation = (mode == "full" and f.calc_params["is_complete"]
                                  and not f.references_document and not f.opens_with_analysis)
    if retrieval_enabled and f.attached_docs and not self_contained_calculation:
        tier = "small" if mode == "tools_rag_rules" else _tier(comp, mode)
        return RouteDecision("rag_generation", "An attachment was supplied. Search it for evidence before answering.",
                             requires_retrieval=True, target_tier=tier)

    tools_enabled = mode != "ablate_tools"
    calc_request = bool(f.calculation_type) and (
        f.has_calc_params or (f.explicit_calc_request and not f.references_document and not f.opens_with_analysis))
    if tools_enabled and calc_request:
        p = f.calc_params
        if not p["is_complete"]:
            return RouteDecision(
                "deterministic_tool",
                f"Calculation request ({f.calculation_type.replace('_', ' ')}) detected, but required inputs are "
                f"missing: {', '.join(p['missing'])}. The tool never assumes default values.",
                alternative="small_qwen",
                alternative_reason="Language-model arithmetic rejected: exact figures must come from the formula.",
                requires_tools=[f.calculation_type], status="NEEDS_INPUT")
        return RouteDecision(
            "deterministic_tool",
            f"Exact {f.calculation_type.replace('_', ' ')} calculation with all inputs supplied: computed with "
            "Decimal arithmetic instead of a language model.",
            alternative="small_qwen",
            alternative_reason="Small Qwen rejected: deterministic calculation reduces dependence on "
                               "LLM-generated arithmetic and costs no model inference.",
            requires_tools=[f.calculation_type])

    if mode == "tools_rag_rules":
        return RouteDecision("rag_generation", "Baseline tools_rag_rules: no calculation detected, so retrieval "
                             "is tried next (fixed rule order).", requires_retrieval=True, target_tier="small")

    direct_reasoning = f.opens_with_analysis and not f.publication_anchor and not f.needs_evidence
    if retrieval_enabled:
        return RouteDecision("rag_generation", "Retrieval candidate: checking whether indexed documents hold "
                             "relevant evidence before choosing between grounded and direct generation.",
                             requires_retrieval=True, target_tier=_tier(comp, mode))

    if f.is_definition:
        extra = "Definition-style question with no document, date or regulatory-text reference."
    elif direct_reasoning:
        extra = "Analytical question that names no document, period or data release: answered by direct reasoning."
    else:
        extra = "Retrieval disabled (ablate_rag)."
    if f.needs_evidence and not retrieval_enabled:
        extra = "Retrieval disabled (ablate_rag); the query would normally need evidence."
    return _generation_decision(f, comp, mode, settings, "pre", extra)


def post_retrieval(f: QueryFeatures, comp: Dict[str, object], mode: str, settings: Settings,
                   signal: Dict[str, object], *, scoped_document: bool = False) -> RouteDecision:
    """signal: best_similarity, chunks (count passing the floor), distinct_docs, conflict, sources."""
    best = float(signal.get("best_relevant_similarity", signal.get("best_similarity")) or 0.0)
    n = int(signal.get("chunks") or 0)
    high, low = settings.high_similarity_threshold, settings.low_similarity_threshold
    user_doc_query = bool(f.attached_docs)
    scoped_document = scoped_document or user_doc_query
    analytical = f.opens_with_analysis or f.query_type == "multi_step_reasoning"

    if scoped_document and (not n or (mode == "full" and best < low)):
        return RouteDecision("refusal_abstention", "The requested document did not supply relevant evidence.",
                             status="ABSTAINED", stage="post_retrieval")

    if mode == "tools_rag_rules":
        if n > 0:
            return RouteDecision("rag_generation", f"Baseline tools_rag_rules: {n} chunk(s) passed the similarity "
                                 f"floor ({settings.similarity_threshold}); answering from retrieved evidence with "
                                 "Small Qwen.", requires_retrieval=True, target_tier="small", stage="post_retrieval")
        return RouteDecision("small_qwen", "Baseline tools_rag_rules: no chunk passed the similarity floor; falling "
                             "back to Small Qwen (fixed rule order, no complexity tiering).",
                             target_tier="small", stage="post_retrieval")

    if signal.get("conflict"):
        return RouteDecision("refusal_abstention", "Retrieved sources state conflicting values for the same "
                             f"measure ({signal['conflict']}); abstaining instead of choosing one silently.",
                             status="ABSTAINED", stage="post_retrieval")

    if scoped_document:
        strong_evidence = n > 0
        why = f"The search was limited to the requested document and {n} chunk(s) passed the floor."
    elif analytical:
        strong_evidence = n > 0 and (best >= high or (f.publication_anchor and best >= low))
        why = f"Indexed passages support the analytical question (best relevant similarity {best:.3f})."
    else:
        strong_evidence = n > 0 and (best >= high or (best >= low and (f.document_anchor or bool(f.institution_cues))))
        why = (f"Best similarity {best:.3f} ≥ {high} (high threshold)." if best >= high else
               f"Best similarity {best:.3f} ≥ {low} (low threshold) and the query names a source, body, date or document.")

    if strong_evidence and f.period and signal.get("period_covered") is False:
        strong_evidence = False
        why = (f"Retrieved evidence does not mention the requested period ({f.period['month'].title()} "
               f"{f.period['year']}).")
        if scoped_document or f.needs_evidence:
            return RouteDecision("refusal_abstention", why + " Abstaining rather than answering from a different "
                                 "period's data.", status="NEEDS_INPUT" if mode == "full" and not scoped_document
                                 else "ABSTAINED", stage="post_retrieval")

    if strong_evidence:
        tier = _tier(comp, mode)
        return RouteDecision("rag_generation", f"Evidence found in indexed documents. {why} Generating a grounded "
                             f"answer with {tier.capitalize()} Qwen (complexity {comp['score']} vs θ {comp['threshold']}).",
                             alternative=f"{tier}_qwen",
                             alternative_reason="Direct generation rejected: the answer depends on document "
                                                "evidence, and model memory may be outdated or unsupported.",
                             requires_retrieval=True, target_tier=tier,
                             escalation_allowed=(tier == "small" and settings.enable_escalation
                                                 and mode not in ("ablate_escalation",)),
                             stage="post_retrieval")

    if f.needs_evidence:
        if mode == "full":
            return RouteDecision("refusal_abstention", "No indexed passage is relevant enough to support this question.",
                                 status="NEEDS_INPUT", stage="post_retrieval")
        if settings.external_sources_enabled:
            return RouteDecision("rag_generation", f"Local evidence insufficient (best similarity {best:.3f}); the "
                                 "query needs documentary evidence, so approved external official sources are "
                                 "searched next.", requires_retrieval=True, target_tier=_tier(comp, mode),
                                 stage="external")
        return RouteDecision("refusal_abstention", f"The query needs documentary evidence but no indexed source "
                             f"is relevant enough (best similarity {best:.3f} < {low}). Abstaining rather than "
                             "answering from model memory.", status="ABSTAINED", stage="post_retrieval")

    extra = f"No sufficiently relevant evidence (best similarity {best:.3f}) and the query does not require documents."
    return _generation_decision(f, comp, mode, settings, "post_retrieval", extra)


def after_external(f: QueryFeatures, comp: Dict[str, object], mode: str, settings: Settings,
                   signal: Dict[str, object]) -> RouteDecision:
    best = float(signal.get("best_relevant_similarity", signal.get("best_similarity")) or 0.0)
    n = int(signal.get("chunks") or 0)
    if signal.get("conflict"):
        return RouteDecision("refusal_abstention", f"External and local sources conflict ({signal['conflict']}); "
                             "abstaining.", status="ABSTAINED", stage="external")
    if f.period and signal.get("period_covered") is False:
        return RouteDecision("refusal_abstention", "The retrieved sources do not cover the requested period.",
                             status="ABSTAINED", stage="external")
    if n > 0 and best >= settings.low_similarity_threshold:
        tier = _tier(comp, mode)
        return RouteDecision("rag_generation", f"Evidence found in approved external official sources "
                             f"(best similarity {best:.3f}). Generating a grounded answer with {tier.capitalize()} Qwen.",
                             alternative=f"{tier}_qwen", alternative_reason="Direct generation rejected: evidence required.",
                             requires_retrieval=True, target_tier=tier,
                             escalation_allowed=(tier == "small" and settings.enable_escalation), stage="external")
    status_note = signal.get("external_status") or "no relevant external content"
    return RouteDecision("refusal_abstention", f"No local or external source holds sufficient evidence "
                         f"(best external similarity {best:.3f}; {status_note}). Abstaining.",
                         status="ABSTAINED", stage="external")
