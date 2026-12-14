"""Evaluation metrics computed from measured per-query outcomes."""
from __future__ import annotations

import re
import statistics
from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

from ..rag.evidence_validation import _canonical_quantity, number_tokens

REFUSAL_STATUSES = {"REFUSED", "INVALID", "ABSTAINED", "NEEDS_INPUT"}
FAILURE_STATUSES = {"FAILED", "MODEL_ERROR", "TIMEOUT", "MODEL_UNAVAILABLE"}


def effective_route(decision: str, status: str) -> str:
    """A refusal, abstention or request for missing input counts as the refusal/abstention outcome."""
    return "refusal_abstention" if status in REFUSAL_STATUSES else decision


_RESULT_LABELS = {
    "emi": r"(?:monthly\s+)?(?:EMI|equated monthly instal{1,2}ment)",
    "simple_interest": r"simple interest",
    "compound_interest": r"compound interest",
    "interest": r"total interest(?: payable| paid)?",
    "payment": r"total (?:repayment|payment|amount payable)",
    "maturity": r"(?:total )?maturity (?:amount|value)",
}
_RESULT_PREFIX = re.compile(
    r"^\s*(?:(?:would be|is|of|equals|comes to|will be)\s+|[:=~*]\s*)*"
    r"(?:approximately\s+|about\s+)?(?=[+\-\d₹]|(?:INR|Rs\.?)\b)", re.I,
)


def _labelled_amounts(text: str) -> Dict[str, set[Decimal]]:
    amounts: Dict[str, set[Decimal]] = {}
    for role, label in _RESULT_LABELS.items():
        for match in re.finditer(rf"\b{label}\b", text, re.I):
            tail = text[match.end():].splitlines()
            if not tail or not _RESULT_PREFIX.match(tail[0]):
                continue
            quantities = number_tokens(tail[0])
            if quantities:
                unit, value = _canonical_quantity(quantities[0])
                if unit == "₹":
                    amounts.setdefault(role, set()).add(value)
    return amounts


def numeric_correct(answer: str, expected, reference: str = "", *, calculation_type: str | None = None) -> Optional[bool]:
    """Score a labelled result in the reference unit, excluding ambiguous reference labels."""
    if expected in (None, "", "null"):
        return None
    try:
        exp = Decimal(str(expected).replace(",", ""))
    except InvalidOperation:
        return None
    if not exp.is_finite():
        return None
    labelled = _labelled_amounts(reference)
    roles = [role for role, values in labelled.items()
             if any(abs(value - exp) <= Decimal("0.01") for value in values)]
    if not roles and len(labelled) == 1:
        roles = list(labelled)
    if not reference.strip() and calculation_type in {"emi", "simple_interest", "compound_interest"}:
        roles = [calculation_type]
    if len(roles) == 1:
        values = _labelled_amounts(answer).get(roles[0], set())
        return bool(values) and all(abs(value - exp) <= Decimal("0.01") for value in values)
    rate_units = {unit for unit, value in map(_canonical_quantity, number_tokens(reference))
                  if unit in {"%", "bps"} and value == exp}
    if not roles and len(rate_units) == 1:
        unit = rate_units.pop()
        values = {value for candidate, value in map(_canonical_quantity, number_tokens(answer))
                  if candidate == unit}
        return values == {exp}
    return None


def token_f1(answer: str, reference: str) -> Optional[float]:
    """Automatic proxy for answer quality (bag-of-words F1 vs the reference answer). Not a substitute for
    rubric-based human or judge scoring."""
    if not reference or not answer:
        return None
    tok = lambda s: [w for w in re.findall(r"[a-z0-9.%]+", s.lower()) if len(w) > 2]
    a, r = Counter(tok(answer)), Counter(tok(reference))
    common = sum((a & r).values())
    if not common:
        return 0.0
    p, rc = common / sum(a.values()), common / sum(r.values())
    return round(2 * p * rc / (p + rc), 4)


def _median(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


def _p95(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    return round(xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))], 2)


def _pct(num, den):
    return round(100.0 * num / den, 2) if den else None


def summarise(items: List[Dict[str, object]], large_model: str, routing_only: bool) -> Dict[str, object]:
    n = len(items)
    if n == 0:
        return {"n": 0}
    correct = sum(1 for i in items if i["route_correct"])
    per_route: Dict[str, Dict[str, int]] = {}
    for i in items:
        d = per_route.setdefault(i["expected_route"], {"n": 0, "correct": 0})
        d["n"] += 1
        d["correct"] += int(i["route_correct"])
    confusion = Counter((i["expected_route"], i["actual_route"]) for i in items)
    out: Dict[str, object] = {
        "n": n,
        "routing_accuracy_pct": _pct(correct, n),
        "routing_accuracy_by_expected": {k: _pct(v["correct"], v["n"]) for k, v in per_route.items()},
        "confusion": [{"expected": e, "actual": a, "count": c} for (e, a), c in sorted(confusion.items())],
        "routing_overhead_ms_median": _median([i.get("routing_ms") for i in items]),
    }
    exp_ref = [i for i in items if i["expected_route"] == "refusal_abstention"]
    act_ref = [i for i in items if i["actual_route"] == "refusal_abstention"]
    tp = sum(1 for i in act_ref if i["expected_route"] == "refusal_abstention")
    out["refusal_precision_pct"] = _pct(tp, len(act_ref))
    out["refusal_recall_pct"] = _pct(tp, len(exp_ref))
    out["valid_queries_wrongly_refused"] = sum(1 for i in act_ref if i["expected_route"] != "refusal_abstention")
    if routing_only:
        out["note"] = "Routing-only run: no model was called, so quality and resource metrics are not measured."
        return out

    num = [i for i in items if i.get("numeric_correct") is not None]
    ev = [i for i in items if i.get("evidence_supported") is not None]
    f1 = [i["answer_f1"] for i in items if i.get("answer_f1") is not None]
    large_calls = [i for i in items if i.get("large_model_called")]
    unnecessary = [i for i in large_calls if i["expected_route"] in ("small_qwen", "deterministic_tool",
                                                                     "refusal_abstention")]
    failures = [i for i in items if i["status"] in FAILURE_STATUSES]
    fallbacks = [i for i in items if i["status"] == "DEGRADED_FALLBACK"]
    out.update({
        "numerical_correctness_pct": _pct(sum(1 for i in num if i["numeric_correct"]), len(num)),
        "numerical_items": len(num),
        "numerical_unscorable_items": sum(1 for i in items if i.get("has_numeric_reference")
                                         and i.get("numeric_correct") is None),
        "evidence_support_pct": _pct(sum(1 for i in ev if i["evidence_supported"]), len(ev)),
        "evidence_items": len(ev),
        "answer_token_f1_mean": round(sum(f1) / len(f1), 4) if f1 else None,
        "answer_quality_note": "token F1 vs reference answers is an automatic proxy; rubric scoring is separate.",
        "median_latency_ms": _median([i.get("total_ms") for i in items]),
        "p95_latency_ms": _p95([i.get("total_ms") for i in items]),
        "median_peak_ram_mb": _median([i.get("peak_ram_mb") for i in items if i.get("peak_ram_mb")]),
        "median_peak_vram_mb": _median([i.get("peak_vram_mb") for i in items if i.get("peak_vram_mb")]),
        "vram_note": "Device-wide GPU memory (NVML) at its peak during generation; includes every resident model.",
        "total_cpu_seconds": (
            round(sum(i["cpu_seconds"] for i in items if i.get("cpu_seconds") is not None), 3)
            if any(i.get("cpu_seconds") is not None for i in items) else None
        ),
        "median_cpu_seconds_per_query": _median([i.get("cpu_seconds") for i in items]),
        "median_tokens_per_sec": _median([i.get("tokens_per_sec") for i in items]),
        "large_model_calls": len(large_calls),
        "unnecessary_large_model_calls": len(unnecessary),
        "unnecessary_large_model_calls_pct": _pct(len(unnecessary), n),
        "failure_rate_pct": _pct(len(failures), n),
        "fallback_runs": len(fallbacks),
        "valid_for_comparison": len(fallbacks) == 0,
        "cpu_note": "CPU seconds are a computational resource proxy, not energy.",
    })
    return out
