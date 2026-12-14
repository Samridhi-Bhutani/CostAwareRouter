"""Bounded agentic execution: PLAN -> ACT -> OBSERVE -> REASSESS -> STOP.

``run_route`` is an async generator yielding events for Server-Sent Events:
  {"event": "trace_step", "data": {...}}   every step, as it happens
  {"event": "token",      "data": {"text", "attempt", "model"}}   streamed model output
  {"event": "result",     "data": RoutingResult}                   final outcome (always last on success)
  {"event": "error",      "data": {"message"}}                     unexpected failure

Stopping conditions are explicit: at most 1 + MAX_RETRIES generation attempts; an escalation
from Small to Large Qwen happens at most once and only when an objective validation check
failed; if the result is still unsupported the loop abstains. Every step is recorded with its
phase, duration, status and reason, and the whole run is logged in ``finally`` (after the
latency has been measured), so failed and cancelled requests are logged too.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import re
import time
import uuid
from dataclasses import dataclass, field, replace
from typing import AsyncIterator, Dict, List, Optional

from ..config import get_settings
from ..financial.common import FinancialInputError
from ..financial.compound_interest import calculate_compound_interest
from ..financial.emi import calculate_emi
from ..financial.simple_interest import calculate_simple_interest
from ..models import large_model, ollama_client, small_model
from ..rag import ingestion, retrieval, source_registry, vector_store
from ..rag.evidence_validation import validate_grounded_answer
from ..telemetry.logger import log_result
from ..telemetry.resource_monitor import ResourceMonitor
from . import decide as D
from .complexity import complexity_score
from .features import extract_features
from .guardrails import check_guardrails
from .validation import validate_direct_answer

LOOP_MODES = {"full", "ablate_tools", "ablate_rag", "ablate_threshold", "ablate_validation", "ablate_guardrails"}

QUERY_GUIDANCE = (
    "\nInterpret likely spelling mistakes in context. Use the corrected term when the intent "
    "is clear and state the assumption if it changes the meaning. Ask for clarification when "
    "different interpretations would materially change the answer. Preserve names, dates and figures."
)

RAG_SYSTEM = (
    "You answer financial questions using ONLY the evidence passages provided. "
    "Answer with one to three short sentences. Put the supporting label immediately before each sentence's "
    "final period, for example: The document specifies a fixed rate [S1]. Use [S1, S2] if both passages "
    "support that sentence. Cite passages that directly address the question and the claim. "
    "Copy figures with their units and keep the scope and conditions of each statement. "
    "For a financial table, match the requested row and year column and use the table's stated units. "
    "Write the answer before its citation. If a passage has a page number, include it when requested. "
    "Omit headings, preambles and unrelated details "
    "such as addresses or reference numbers. A missing answer in the passages does not establish that "
    "the entire document omits it. If the evidence does not contain the answer, reply with "
    "exactly: INSUFFICIENT_EVIDENCE"
)

_models_cache: Dict[str, object] = {"at": 0.0, "info": None}


async def models_info(max_age_s: float = 5.0) -> Dict[str, object]:
    now = time.monotonic()
    if _models_cache["info"] is None or now - float(_models_cache["at"]) > max_age_s:
        _models_cache["info"] = await ollama_client.list_models()
        _models_cache["at"] = now
    return _models_cache["info"]  # type: ignore[return-value]


@dataclass
class RouteRequest:
    query: str
    attached_docs: List[str] = field(default_factory=list)
    mode: str = "full"
    complexity_threshold: Optional[float] = None
    run_id: Optional[str] = None
    expected_route: Optional[str] = None
    stream_tokens: bool = True
    log: bool = True
    source: str = "live"
    dry_run: bool = False      # routing decision only: no model call (used by routing-only evaluation)


class Trace:
    def __init__(self) -> None:
        self.steps: List[Dict[str, object]] = []

    def add(self, phase: str, name: str, status: str, description: str, duration_ms: Optional[float] = None,
            details: Optional[Dict[str, object]] = None) -> Dict[str, object]:
        step = {"stepNumber": len(self.steps) + 1, "phase": phase, "name": f"{phase.title()}: {name}",
                "status": status, "description": description,
                "durationMs": None if duration_ms is None else round(duration_ms, 2), "details": details or {}}
        self.steps.append(step)
        return {"event": "trace_step", "data": step}


def _ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


def _run_tool(calc_type: str, p: Dict[str, object]) -> Dict[str, object]:
    if calc_type == "emi":
        return calculate_emi(p["principal"], p["annual_rate_pct"], p["tenure_months"])
    if calc_type == "simple_interest":
        return calculate_simple_interest(p["principal"], p["annual_rate_pct"], p["tenure_months"])
    freq = (p.get("compounding") or {}).get("per_year") if p.get("compounding") else None
    return calculate_compound_interest(p["principal"], p["annual_rate_pct"], p["tenure_months"], freq)


def _tool_text(r: Dict[str, object]) -> str:
    lines = [f"{r['tool_name']} result"]
    labels = {"monthly_emi": "Monthly EMI", "total_payment": "Total amount payable", "total_interest": "Total interest",
              "simple_interest": "Simple interest", "compound_interest": "Compound interest",
              "maturity_amount": "Maturity amount"}
    for k, v in r["display"].items():
        lines.append(f"• {labels.get(k, k)}: {v}")
    i = r["inputs"]
    lines.append("")
    lines.append(f"Inputs: principal ₹{i['principal_inr']}, rate {i['annual_rate_pct']}% p.a., tenure "
                 f"{i['tenure_months']} months" + (f", compounding {i['compounding']}" if "compounding" in i else "") + ".")
    lines.append(f"Formula: {r['formula']}")
    lines.append(f"Rounding: {r['rounding_rule']}. Verified by independent recomputation: "
                 f"{'yes' if r['verified_by_recomputation'] else 'NO'}.")
    if r.get("note"):
        lines.append(f"Note: {r['note']}")
    return "\n".join(lines)


def _base_result(req: RouteRequest, query_id: str) -> Dict[str, object]:
    return {
        "queryId": query_id, "query": req.query, "timestamp": dt.datetime.now().isoformat(sep=" ", timespec="seconds"),
        "runId": req.run_id, "baseline": req.mode, "expectedRoute": req.expected_route,
        "decision": "refusal_abstention", "selectedModel": "None", "modelUsed": None, "fallbackUsed": False,
        "escalated": False, "ragSource": "none", "reason": "", "complexityScore": None, "complexityDetails": None,
        "thresholdUsed": None, "alternativeRouteConsidered": None, "rejectionReasonForAlternative": None,
        "requiredTools": [], "requiresRetrieval": False, "escalationAllowed": False, "guardrailsPassed": True,
        "guardrailTriggered": None, "retrievedChunks": [], "citedSources": [], "citedChunkIds": [],
        "evidenceCheck": None, "validationStatus": "NOT_APPLICABLE", "calculationDetails": None,
        "missingParameters": None, "response": "", "status": "FAILED", "stopReason": None, "failureReason": None,
        "attempts": [], "evidenceNotes": [], "retrievalSequence": [], "bestSimilarityScore": None,
        "chunksRetrieved": 0, "embedder": None, "features": None, "decisionStages": [],
        "metrics": {"routing_ms": 0.0, "retrieval_ms": None, "generation_ms": None, "load_ms": None,
                    "prompt_eval_ms": None, "total_ms": None, "tokens_in": None, "tokens_out": None,
                    "tokens_per_sec": None, "peak_ram_mb": None, "peak_vram_mb": None, "cpu_seconds": None,
                    "resource_notes": []},
    }


def _finalise_metrics(res: Dict[str, object]) -> None:
    m = res["metrics"]
    res["routingMs"] = m["routing_ms"]
    res["retrievalMs"] = m["retrieval_ms"]
    res["genMs"] = m["generation_ms"]
    res["loadMs"] = m["load_ms"]
    res["totalMs"] = m["total_ms"]
    res["estimatedLatencyMs"] = m["total_ms"]      # kept for older UI components: this is MEASURED wall time
    res["tokensIn"], res["tokensOut"], res["tokensPerSec"] = m["tokens_in"], m["tokens_out"], m["tokens_per_sec"]
    res["peakRssMB"], res["cpuTimeS"], res["peakVramMB"] = m["peak_ram_mb"], m["cpu_seconds"], m.get("peak_vram_mb")


async def _execute(req: RouteRequest, res: Dict[str, object], trace: Trace,
                   state: Dict[str, float]) -> AsyncIterator[Dict[str, object]]:
    query = req.query
    # Only correct the real-word typo when the phrase explicitly refers to a loan.
    query, corrected = re.subn(
        r"\binternet(\s+rates?)(?=\s+(?:on|for|of)\s+(?:(?:a|an|the|my)\s+)?(?:bank\s+|home\s+|personal\s+)?loans?\b)",
        r"interest\1",
        query,
        flags=re.IGNORECASE,
    )
    settings = get_settings()
    m = res["metrics"]
    if True:
        # =============================== PLAN ===============================
        t = time.perf_counter()
        attachments_only = bool(req.attached_docs)
        kb_filename = retrieval.requested_filename(query) if not attachments_only and req.mode == "full" else None
        if req.mode != "ablate_guardrails":
            g = await asyncio.to_thread(
                check_guardrails, query, req.attached_docs,
                is_document_indexed=lambda name: bool(ingestion.resolve_user_doc_ids([name])),
                named_document=bool(kb_filename),
            )
            dur = _ms(t)
            state["routing_ms"] += dur
            if not g.passed:
                yield trace.add("PLAN", "Input validation and guardrails", "failed", f"{g.rule_id}: {g.reason}", dur,
                                {"rule_id": g.rule_id, "matched": g.matched[:5]})
                res.update(decision="refusal_abstention", guardrailsPassed=False, guardrailTriggered=g.rule_id,
                           reason=f"{g.rule_id} ({g.rule_name}): {g.reason}", response=g.message, status=g.status,
                           stopReason="refused" if g.status == "REFUSED" else ("invalid_input" if g.status == "INVALID"
                                                                               else "needs_input"),
                           alternativeRouteConsidered=None)
                yield trace.add("STOP", "Refusal", "executed", g.message or "", 0.0)
                return
            yield trace.add("PLAN", "Input validation and guardrails", "passed",
                            f"All guardrails passed. Finance anchors: {', '.join(g.finance_anchors[:6]) or 'n/a'}.", dur)
        else:
            yield trace.add("PLAN", "Guardrails", "skipped", "Ablation ablate_guardrails: guardrails disabled.", 0.0)

        t = time.perf_counter()
        attached_ids = await asyncio.to_thread(ingestion.resolve_user_doc_ids, req.attached_docs) if attachments_only else []
        f = extract_features(query, attached_ids)
        comp = complexity_score(f, req.complexity_threshold)
        res.update(complexityScore=comp["score"], complexityDetails=comp, thresholdUsed=comp["threshold"],
                   features=f.as_dict())
        if kb_filename:
            indexed = await asyncio.to_thread(vector_store.count_where, "rbi_kb", {"doc_name": kb_filename})
            if not indexed:
                res.update(decision="refusal_abstention", status="NEEDS_INPUT", stopReason="missing_document",
                           guardrailTriggered="DOC-404", reason=f"{kb_filename} was not found in the RBI index.",
                           response=f"Please upload and attach {kb_filename} so I can check what it says.")
                yield trace.add("STOP", "Request document", "executed", res["reason"], 0.0)
                return
            decision = D.RouteDecision("rag_generation", f"Search the indexed document {kb_filename}.",
                                       requires_retrieval=True)
        else:
            decision = D.pre_decision(f, comp, req.mode, settings)
        scoped_document = attachments_only or bool(kb_filename)
        dur = _ms(t)
        state["routing_ms"] += dur
        res["decisionStages"].append(decision.as_dict())
        yield trace.add("PLAN", "Feature extraction and route selection", "passed",
                        f"Query type: {f.query_type}. Complexity {comp['score']} (θ = {comp['threshold']}). "
                        f"{decision.reason}", dur, {"decision": decision.as_dict(), "features": f.as_dict()})


        # ================= deterministic tool / needs input =================
        if decision.path == "deterministic_tool":
            res.update(decision="deterministic_tool", reason=decision.reason, requiredTools=decision.requires_tools,
                       alternativeRouteConsidered=decision.alternative,
                       rejectionReasonForAlternative=decision.alternative_reason)
            p = f.calc_params
            if decision.status == "NEEDS_INPUT":
                res.update(status="NEEDS_INPUT", stopReason="needs_input", missingParameters=p["missing"],
                           response="To calculate this exactly I need: " + "; ".join(p["missing"]) +
                                    ". Example: 'EMI for a ₹5,00,000 loan at 10% per annum for 5 years'.")
                yield trace.add("STOP", "Ask for missing inputs", "warning", res["response"], 0.0)
                return
            t = time.perf_counter()
            try:
                out = _run_tool(f.calculation_type, p)
            except FinancialInputError as exc:
                dur = _ms(t)
                yield trace.add("ACT", "Deterministic tool", "failed", str(exc), dur)
                res.update(decision="refusal_abstention", status="INVALID", stopReason="invalid_input",
                           guardrailTriggered="MATH-301", reason=f"Tool input validation failed: {exc}",
                           response=f"Input validation failed: {exc}")
                yield trace.add("STOP", "Refuse invalid input", "executed", str(exc), 0.0)
                return
            dur = _ms(t)
            yield trace.add("ACT", f"Deterministic tool ({out['tool_name']})", "executed",
                            f"Computed with Decimal arithmetic in {dur:.2f} ms.", dur)
            ok = bool(out["verified_by_recomputation"])
            yield trace.add("OBSERVE", "Independent recomputation", "passed" if ok else "failed",
                            "Result matches an independent recomputation." if ok else "Recomputation mismatch.", 0.0)
            res.update(calculationDetails={"toolName": out["tool_name"], "inputs": out["inputs"],
                                           "outputs": out["outputs"], "formulaUsed": out["formula"],
                                           "substituted": out["substituted"], "rounding": out["rounding_rule"],
                                           "display": out["display"], "notes": out.get("note")},
                       response=_tool_text(out), status="SUCCESS" if ok else "FAILED",
                       stopReason="answered" if ok else "validation_failed",
                       validationStatus="PASSED" if ok else "FAILED", detectedParameters=out["inputs"])
            yield trace.add("STOP", "Answer", "executed", "Deterministic result returned.", 0.0)
            return

        # ============================ retrieval =============================
        retrieved: Optional[Dict[str, object]] = None
        evidence_floor = max(settings.similarity_threshold, settings.low_similarity_threshold) if req.mode == "full" else None
        kb_checked = False
        kb_fallback = False
        allow_kb_fallback = (req.mode == "full" and attachments_only and not f.references_document
                             and not retrieval.requested_filename(query))
        kb_note = ("I couldn’t verify this from the attached document. "
                   "The answer uses the RBI knowledge base.")

        async def try_knowledge_base():
            nonlocal kb_checked, kb_fallback, retrieved, decision
            kb_checked = True
            started = time.perf_counter()
            candidate = await asyncio.to_thread(
                retrieval.retrieve, query, None, False, bool(f.recency_cues), None, evidence_floor, f.period,
            )
            elapsed = _ms(started)
            m["retrieval_ms"] = round((m["retrieval_ms"] or 0) + elapsed, 2)
            res["retrievalSequence"] = [*res["retrievalSequence"], *candidate["sequence"]]
            yield trace.add("ACT", "Retrieve evidence (RBI knowledge base)", "executed",
                            "The attachment did not establish the answer. Checking indexed RBI documents.",
                            elapsed, {"sequence": candidate["sequence"]})
            started = time.perf_counter()
            signal = candidate["signal"]
            verdict = D.post_retrieval(replace(f, attached_docs=0), comp, req.mode, settings, signal)
            kb_fallback = (verdict.path == "rag_generation" and verdict.stage == "post_retrieval"
                           and signal.get("period_covered") is not False)
            if kb_fallback:
                retrieved, decision = candidate, verdict
                res.update(bestSimilarityScore=signal["best_similarity"], reason=kb_note + " " + verdict.reason)
                res["decisionStages"].append(verdict.as_dict())
            elapsed = _ms(started)
            state["routing_ms"] += elapsed
            yield trace.add("REASSESS", "RBI fallback evidence", "passed" if kb_fallback else "warning",
                            verdict.reason if kb_fallback else "The RBI index did not establish an answer.",
                            elapsed, {"decision": verdict.as_dict()})

        if decision.requires_retrieval and decision.stage == "pre":
            t = time.perf_counter()
            retrieved = await asyncio.to_thread(
                retrieval.retrieve, query, attached_ids, False, bool(f.recency_cues), None, evidence_floor, f.period,
                attachments_only=attachments_only, knowledge_base_filename=kb_filename,
            )
            rdur = _ms(t)
            m["retrieval_ms"] = round(rdur, 2)
            sig = retrieved["signal"]
            res.update(retrievalSequence=retrieved["sequence"], bestSimilarityScore=sig["best_similarity"],
                       embedder=retrieved["embedder"])
            scope = "attached documents" if attachments_only else kb_filename or "local knowledge base"
            yield trace.add("ACT", f"Retrieve evidence ({scope})", "executed",
                            f"{sig['chunks']} chunk(s) passed retrieval checks (similarity floor {retrieved['floor']}); best similarity "
                            f"{sig['best_similarity']:.3f}; embedder {retrieved['embedder']}.", rdur,
                            {"sequence": retrieved["sequence"]})
            t = time.perf_counter()
            decision = D.post_retrieval(f, comp, req.mode, settings, sig, scoped_document=scoped_document)
            state["routing_ms"] += _ms(t)
            res["decisionStages"].append(decision.as_dict())
            yield trace.add("REASSESS", "Evidence sufficiency", "passed" if decision.path == "rag_generation" else "warning",
                            decision.reason, _ms(t), {"decision": decision.as_dict()})

            if allow_kb_fallback and decision.path == "refusal_abstention" and not sig.get("conflict"):
                async for event in try_knowledge_base():
                    yield event

            if decision.stage == "external":
                t = time.perf_counter()
                pages = source_registry.relevant_pages(query)
                fetched = []
                for pg in pages:
                    fetched.append(await source_registry.fetch_page(pg))
                await asyncio.to_thread(source_registry.ensure_cache_indexed)
                served = [f"{e.get('page_id')}: {e.get('served_from') or e.get('status')}" for e in fetched]
                yield trace.add("ACT", "Search approved external official sources", "executed",
                                "; ".join(served), _ms(t),
                                {"pages": [{k: v for k, v in e.items() if k != "text"} for e in fetched]})
                t2 = time.perf_counter()
                retrieved = await asyncio.to_thread(retrieval.retrieve, query, attached_ids, True, bool(f.recency_cues), None, None, f.period)
                m["retrieval_ms"] = round((m["retrieval_ms"] or 0) + _ms(t), 2)
                sig = dict(retrieved["signal"])
                ext_chunks = [c for c in retrieved["chunks"] if c["sourceCollection"] == "external_cache"]
                if not any(e.get("status") in ("fetched",) or e.get("served_from") for e in fetched):
                    sig["external_status"] = "external sources unreachable and no cached copy"
                res.update(retrievalSequence=retrieved["sequence"], bestSimilarityScore=sig["best_similarity"])
                decision = D.after_external(f, comp, req.mode, settings, sig)
                res["decisionStages"].append(decision.as_dict())
                yield trace.add("REASSESS", "External evidence sufficiency",
                                "passed" if decision.path == "rag_generation" else "warning",
                                decision.reason + f" ({len(ext_chunks)} external chunk(s) among the top results.)",
                                _ms(t2), {"decision": decision.as_dict()})

        m["routing_ms"] = round(state["routing_ms"], 2)
        res.update(reason=(kb_note + " " if kb_fallback else "") + decision.reason,
                   alternativeRouteConsidered=decision.alternative,
                   rejectionReasonForAlternative=decision.alternative_reason,
                   requiresRetrieval=decision.requires_retrieval, escalationAllowed=decision.escalation_allowed)

        if decision.path == "refusal_abstention":
            response = ("I couldn’t find enough evidence to answer in the retrieved passages from the requested "
                        "document.") if scoped_document else (
                "I couldn’t verify the answer from the indexed documents and approved sources. "
                "If you have a specific source document, please upload and attach it."
            )
            if kb_checked:
                response += " I also checked the RBI knowledge base and couldn’t verify the answer there."
            if decision.status == "NEEDS_INPUT":
                response = "I couldn’t verify this from the knowledge base. Please upload and attach the relevant source document."
            res.update(decision="refusal_abstention", status=decision.status or "ABSTAINED",
                       stopReason="needs_document" if decision.status == "NEEDS_INPUT" else "insufficient_evidence",
                       guardrailTriggered="RAG-404",
                       response=response + " " + decision.reason)
            yield trace.add("STOP", "Abstain", "executed", decision.reason, 0.0)
            return

        # ============================ generation ============================
        is_rag = decision.path == "rag_generation"
        allow_direct_fallback = (req.mode == "full" and is_rag and not scoped_document and not f.needs_evidence)
        chunks = retrieved["chunks"] if (is_rag and retrieved) else []
        tier = decision.target_tier or "small"
        res["decision"] = decision.path if not is_rag else "rag_generation"
        res["selectedModel"] = settings.large_model if tier == "large" else settings.small_model
        if is_rag:
            res.update(retrievedChunks=chunks, chunksRetrieved=len(chunks),
                       ragSource=chunks[0]["sourceType"] if chunks else "none",
                       evidenceNotes=retrieved.get("notes", []) if retrieved else [])

        if req.dry_run:
            res.update(status="ROUTED_ONLY", stopReason="dry_run",
                       response="Routing decision only (dry run): no model was called.")
            yield trace.add("STOP", "Dry run", "skipped", "Generation skipped (routing-only evaluation).", 0.0)
            return
        info = await models_info()          # only checked when a model is actually needed
        small_ok = ollama_client.model_installed(info, settings.small_model)
        large_ok = ollama_client.model_installed(info, settings.large_model)
        if not small_ok and not (tier == "large" and large_ok):
            res.update(status="MODEL_ERROR", stopReason="model_unavailable",
                       failureReason=f"Model {settings.small_model} is not installed or Ollama is not running "
                                     f"({info.get('error') or 'not found in ollama list'}).",
                       response="The local language model is unavailable, so this query could not be answered. "
                                f"Start Ollama and run: ollama pull {settings.small_model}")
            yield trace.add("STOP", "Model unavailable", "failed", res["failureReason"], 0.0)
            return
        if tier == "large" and not large_ok:
            if req.mode == "fixed_large":
                res.update(status="MODEL_UNAVAILABLE", stopReason="missing_large_model",
                           failureReason=f"{settings.large_model} is not installed; fixed_large has no fallback.",
                           response=f"Baseline fixed_large requires {settings.large_model}. Run: ollama pull "
                                    f"{settings.large_model}")
                yield trace.add("STOP", "Large model unavailable", "failed", res["failureReason"], 0.0)
                return
            tier = "small"
            res["fallbackUsed"] = True
            yield trace.add("REASSESS", "Large model unavailable", "warning",
                            f"{settings.large_model} is not installed; running {settings.small_model} instead. "
                            "This run is marked DEGRADED_FALLBACK and excluded from baseline comparisons.", 0.0)

        extra_attempts = settings.max_retries if (req.mode in LOOP_MODES) else 0
        attempts: List[Dict[str, object]] = []
        final_text, final_valid, check = "", False, None
        gen_total, peak_ram = 0.0, 0.0
        cpu_total = None
        peak_vram = None
        tok_in = tok_out = 0
        last_stats = None
        correction = None

        for attempt in range(1 + extra_attempts + int(allow_kb_fallback and not kb_checked)
                             + int(allow_direct_fallback)):
            model = large_model.tag() if tier == "large" else small_model.tag()
            if is_rag:
                ctx = "\n\n".join(f"[{c['label']}] {c['documentTitle']} ({c['pageOrSection']}"
                                  f"{', ' + c['publicationDate'] if c['publicationDate'] else ''}):\n{c['content']}"
                                  for c in chunks)
                user = f"Evidence:\n{ctx}\n\nQuestion: {query}\n\nAnswer with [S#] citations:"
                if f.recency_cues:
                    user += ("\n\nThe question asks for the current or latest position: use the most recently dated "
                             "passage, state its date, and do not present an older figure as current.")
                if correction:
                    user += (f"\n\nYour previous answer failed validation ({correction}). Give one short sentence "
                             "with the most relevant supported fact. Place its citation before the final period.")
                messages = [{"role": "system", "content": RAG_SYSTEM + QUERY_GUIDANCE}, {"role": "user", "content": user}]
            else:
                sys_prompt = large_model.SYSTEM_PROMPT if tier == "large" else small_model.SYSTEM_PROMPT
                sys_prompt += QUERY_GUIDANCE + (
                    "\nCheck that the explanation and conclusion agree. State assumptions, distinguish "
                    "general principles from product terms, and avoid guessing missing facts. At a "
                    "higher loan rate, a fixed tenure generally means a higher EMI. A fixed EMI "
                    "generally means a longer tenure if it still covers the interest."
                )
                if correction:
                    sys_prompt += "\nCorrect this issue from the previous answer: " + correction
                if (re.search(r"\b(?:recurring|reccuring)\s+deposits?\b", query, re.I)
                        and re.search(r"\b(?:fixed|fixd)\s+deposits?\b", query, re.I)):
                    sys_prompt += (
                        "\nFor recurring versus fixed deposits, explain that a recurring deposit uses "
                        "regular contributions and a fixed deposit uses a single lump sum. Both can "
                        "earn compounded interest. A cumulative fixed deposit reinvests interest, "
                        "while a payout option distributes it. Compounding and payouts depend on "
                        "product terms. Do not claim fixed deposits cannot compound."
                    )
                messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": query}]

            yield trace.add("ACT", f"Generate with {model} (attempt {attempt + 1})", "executed",
                            ("Grounded generation over " + str(len(chunks)) + " evidence chunk(s).") if is_rag
                            else "Direct generation.", None, {"model": model, "attempt": attempt + 1})
            t = time.perf_counter()
            gen = None
            with ResourceMonitor(settings.ollama_host) as mon:
                async for ev in ollama_client.stream_chat(model, messages):
                    if ev["type"] == "token" and req.stream_tokens and not is_rag:
                        yield {"event": "token", "data": {"text": ev["text"], "attempt": attempt + 1, "model": model}}
                    elif ev["type"] == "done":
                        gen = ev["result"]
            gdur = _ms(t)
            r = mon.result
            gen_total += gdur
            peak_ram = max(peak_ram, r.peak_ram_mb or 0.0)
            if r.peak_vram_mb is not None:
                peak_vram = r.peak_vram_mb if peak_vram is None else max(peak_vram, r.peak_vram_mb)
            if r.cpu_seconds is not None:
                cpu_total = (cpu_total or 0.0) + r.cpu_seconds
            st = gen.stats
            last_stats = st
            tok_in += st.tokens_in or 0
            tok_out += st.tokens_out or 0
            m["resource_notes"] = list(dict.fromkeys(m["resource_notes"] + r.notes))

            # ---------------- OBSERVE ----------------
            if req.mode == "ablate_validation":
                check = {"valid": gen.status == "SUCCESS", "issues": [] if gen.status == "SUCCESS" else [gen.error],
                         "reason": "Validation disabled (ablate_validation).", "warnings": []}
            elif is_rag:
                if gen.status != "SUCCESS":
                    check = {"valid": False, "issues": [gen.error or gen.status], "reason": gen.error or gen.status}
                elif "INSUFFICIENT_EVIDENCE" in gen.text.upper():
                    check = {"valid": False, "issues": ["model reported the evidence is insufficient"],
                             "reason": "model reported the evidence is insufficient", "insufficient": True}
                else:
                    check = validate_grounded_answer(gen.text, chunks, query=query)
            else:
                check = validate_direct_answer(gen.text, gen.status, st.done_reason)
            attempts.append({"attempt": attempt + 1, "model": model, "status": gen.status, "valid": check["valid"],
                             "issues": check.get("issues", []), "generationMs": round(gdur, 2),
                             "tokensOut": st.tokens_out, "error": gen.error})
            yield trace.add("OBSERVE", f"Generation and validation (attempt {attempt + 1})", "passed" if check["valid"] else "failed",
                            check["reason"], gdur, {"stats": st.as_dict(), "resources": r.as_dict(),
                                                    "issues": check.get("issues", [])})
            if gen.status == "MODEL_ERROR" or gen.status == "TIMEOUT":
                final_text = gen.text
                res.update(status="MODEL_ERROR", stopReason="model_error", failureReason=gen.error)
                break
            final_text = gen.text
            if check["valid"]:
                final_valid = True
                break

            # ---------------- REASSESS ----------------
            if attempt >= extra_attempts:
                if allow_kb_fallback and not kb_checked:
                    async for event in try_knowledge_base():
                        yield event
                    if kb_fallback:
                        chunks = retrieved["chunks"]
                        res.update(retrievedChunks=chunks, chunksRetrieved=len(chunks),
                                   ragSource=chunks[0]["sourceType"], evidenceNotes=retrieved.get("notes", []),
                                   alternativeRouteConsidered=decision.alternative,
                                   rejectionReasonForAlternative=decision.alternative_reason,
                                   escalationAllowed=False, requiresRetrieval=True)
                        m["routing_ms"] = round(state["routing_ms"], 2)
                        correction = None
                        continue
                if allow_direct_fallback:
                    allow_direct_fallback = False
                    is_rag = False
                    chunks = []
                    tier = "large" if decision.target_tier == "large" and large_ok else "small"
                    res.update(decision=f"{tier}_qwen", ragSource="none", retrievedChunks=[],
                               chunksRetrieved=0, evidenceNotes=[],
                               reason="No retrieved passage supported a validated answer. "
                                      "The question can be answered as general analysis.")
                    yield trace.add("REASSESS", "Use general Qwen answer", "warning", res["reason"], 0.0)
                    continue
                break
            if tier == "small" and large_ok and settings.enable_escalation and req.mode not in ("ablate_escalation",):
                tier = "large"
                res["escalated"] = True
                correction = check["reason"]
                yield trace.add("REASSESS", "Escalate to Large Qwen", "warning",
                                f"Small Qwen output failed objective checks ({check['reason']}); escalating once to "
                                f"{settings.large_model}.", 0.0)
            elif is_rag or check.get("financial_fact_error"):
                correction = check["reason"]
                yield trace.add("REASSESS", "Retry with correction", "warning",
                                f"Output failed validation ({check['reason']}); one bounded retry with the issues "
                                "stated in the prompt.", 0.0)
            else:
                break

        res["attempts"] = attempts
        res["modelUsed"] = attempts[-1]["model"] if attempts else None
        m.update(generation_ms=round(gen_total, 2), tokens_in=tok_in or None, tokens_out=tok_out or None,
                 tokens_per_sec=last_stats.tokens_per_sec if last_stats else None,
                 load_ms=last_stats.load_ms if last_stats else None,
                 prompt_eval_ms=last_stats.prompt_eval_ms if last_stats else None,
                 peak_ram_mb=round(peak_ram, 1) if peak_ram else None,
                 cpu_seconds=round(cpu_total, 3) if cpu_total is not None else None,
                 peak_vram_mb=peak_vram)

        if res["status"] == "MODEL_ERROR":
            res["response"] = f"The model call failed: {res['failureReason']}"
            yield trace.add("STOP", "Model error", "failed", res["failureReason"] or "", 0.0)
            return

        if is_rag:
            res["evidenceCheck"] = check
            res["citedChunkIds"] = check.get("cited_chunk_ids", []) if check and final_valid else []
            cited = set(res["citedChunkIds"])
            res["citedSources"] = res["sources"] = [
                {"documentTitle": c["documentTitle"], "filename": c["filename"], "chunkId": c["chunkId"],
                 "label": c["label"], "publicationDate": c["publicationDate"], "sourceUrl": c["sourceUrl"],
                 "relevanceScore": c["relevanceScore"], "sourceCollection": c["sourceCollection"],
                 "pageOrSection": c["pageOrSection"], "authority": c["authority"]}
                for c in chunks if c["chunkId"] in cited]

        if final_valid:
            text = final_text
            if corrected:
                text = "Assuming you mean interest rate.\n\n" + text
            notes = list(check.get("warnings", [])) if check else []
            if is_rag:
                notes = (res.get("evidenceNotes") or []) + notes
                if kb_fallback:
                    notes.insert(0, kb_note)
            elif req.mode == "full" and retrieved is not None:
                notes.insert(0, "General Qwen answer.")
            if notes:
                text += "\n\nNote: " + " ".join(notes)
            res.update(response=text, status="DEGRADED_FALLBACK" if res["fallbackUsed"] else "SUCCESS",
                       stopReason="answered", validationStatus="ABLATED" if req.mode == "ablate_validation" else "PASSED")
            yield trace.add("STOP", "Answer", "executed",
                            f"Validated answer returned from {res['modelUsed']}" +
                            (" after escalation." if res["escalated"] else "."), 0.0)
        else:
            response = (
                "I couldn’t verify an answer from the retrieved passages in the requested document."
                if is_rag and scoped_document else
                "I can't give a reliable answer: the generated response failed validation "
                f"({check['reason'] if check else 'unknown'}) and the bounded retry limit was reached."
            )
            if kb_checked:
                response = ("I couldn’t verify an answer from the attachment or from the retrieved passages "
                            "in the RBI knowledge base.")
            needs_document = req.mode == "full" and is_rag and not scoped_document and f.needs_evidence
            if needs_document:
                response = "I couldn’t verify this from the retrieved evidence. Please upload and attach the relevant source document."
            res.update(decision="refusal_abstention" if req.mode in LOOP_MODES else res["decision"],
                       status="NEEDS_INPUT" if needs_document else "ABSTAINED",
                       stopReason="needs_document" if needs_document else "retries_exhausted", validationStatus="FAILED",
                       guardrailTriggered="VAL-601",
                       failureReason=check["reason"] if check else None,
                       response=response)
            if req.mode not in LOOP_MODES:
                # Baselines without the loop return the unvalidated answer but record that it failed checks.
                res.update(status="SUCCESS", stopReason="answered_unvalidated", response=final_text,
                           decision=decision.path if not is_rag else "rag_generation", guardrailTriggered=None)
            yield trace.add("STOP", "Abstain" if res["status"] == "ABSTAINED" else "Answer (unvalidated baseline)",
                            "executed", res["failureReason"] or "", 0.0)



async def run_route(req: RouteRequest) -> AsyncIterator[Dict[str, object]]:
    t_start = time.perf_counter()
    query_id = f"Q-{dt.datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    res = _base_result(req, query_id)
    trace = Trace()
    state: Dict[str, float] = {"routing_ms": 0.0}
    m = res["metrics"]
    try:
        async for ev in _execute(req, res, trace, state):
            yield ev
    except (asyncio.CancelledError, GeneratorExit):
        res.update(status="CANCELLED", stopReason="cancelled", failureReason="Client disconnected or request cancelled.")
        m["total_ms"] = round(_ms(t_start), 2)
        res["traceSteps"] = trace.steps
        _finalise_metrics(res)
        if req.log:
            log_result(res, req.source)          # synchronous: no awaiting while the generator is closing
        raise
    except Exception as exc:   # noqa: BLE001
        res.update(status="FAILED", stopReason="error", failureReason=f"{exc.__class__.__name__}: {exc}",
                   response="An internal error occurred while handling this query.")
        yield trace.add("STOP", "Internal error", "failed", res["failureReason"], 0.0)
        yield {"event": "error", "data": {"message": res["failureReason"], "queryId": query_id}}
    m["total_ms"] = round(_ms(t_start), 2)          # measured BEFORE logging
    if not m["routing_ms"]:
        m["routing_ms"] = round(state.get("routing_ms", 0.0), 2)
    res["traceSteps"] = trace.steps
    _finalise_metrics(res)
    if req.log:
        try:
            await asyncio.to_thread(log_result, res, req.source)
        except Exception:   # noqa: BLE001
            pass
    yield {"event": "result", "data": res}


async def route_once(req: RouteRequest) -> Dict[str, object]:
    """Runs the loop without streaming and returns the final result."""
    result: Dict[str, object] = {}
    req.stream_tokens = False
    async for ev in run_route(req):
        if ev["event"] == "result":
            result = ev["data"]
    return result
