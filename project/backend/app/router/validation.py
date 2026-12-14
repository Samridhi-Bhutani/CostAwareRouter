"""Observable output validation (no reliance on model self-reported confidence).

Direct (non-retrieval) answers fail validation when:
  * the model call failed, timed out or returned nothing,
  * the answer is very short for the question (< 25 characters),
  * generation stopped at the token limit (done_reason == 'length'),
  * the model declares it cannot answer ("I don't know", "I cannot provide" …),
  * more than 20% of the letters are not Latin/Devanagari (language drift seen in small models).
Answers that state RBI-specific figures without retrieval are not failed, but carry a visible
note that the figures were not verified against sources.

Tool outputs are validated by independent recomputation inside the tool.
Retrieval answers are validated by rag.evidence_validation.
"""
from __future__ import annotations

import re
from typing import Dict, Optional

_INABILITY = re.compile(
    r"\b(?:i\s+(?:do\s+not|don't)\s+know|i\s+(?:am|'m)\s+not\s+sure|i\s+cannot\s+(?:provide|answer|help)|"
    r"i\s+can't\s+(?:provide|answer|help)|unable\s+to\s+(?:provide|answer)|as\s+an\s+ai(?:\s+language\s+model)?|"
    r"i\s+do\s+not\s+have\s+(?:access|enough|real-time)|i\s+don't\s+have\s+(?:access|enough|real-time))\b", re.I)
_RBI_FIGURE = re.compile(r"\b(?:rbi|reserve bank|repo|crr|slr|msf|sdf|gnpa|crar|inflation)\b[^.]{0,80}?\d+(?:\.\d+)?\s*%",
                         re.I)


def validate_direct_answer(text: str, status: str, done_reason: Optional[str] = None) -> Dict[str, object]:
    issues = []
    t = (text or "").strip()
    if status != "SUCCESS":
        issues.append(f"model call status {status}")
    if not t:
        issues.append("empty answer")
    elif len(t) < 25:
        issues.append("answer too short")
    if done_reason == "length":
        issues.append("answer truncated at the token limit")
    if _INABILITY.search(t):
        issues.append("model stated it cannot answer")
    letters = re.findall(r"[^\W\d_]", t)
    if letters:
        foreign = [c for c in letters if not re.match(r"[A-Za-zÀ-ɏऀ-ॿ]", c)]
        if len(foreign) / len(letters) > 0.2:
            issues.append("answer is mostly not in English")
    financial_issue = None
    if re.search(r"\bfixed deposits?\s+(?:do not|don't|cannot|can't|never)\s+"
                 r"(?:compound\b|earn compound(?:ed)? interest\b)", t, re.I):
        financial_issue = "Fixed deposits can compound interest under cumulative product terms."
    if re.search(r"\b(?:higher|rising)\s+(?:interest\s+)?rates?\b", t, re.I) and re.search(
        r"\b(?:if|when|with)\b[^.\n]{0,60}\bemi\s+(?:(?:is\s+)?kept|stays?|remains?)\s+"
        r"(?:fixed|constant|unchanged)[^.;\n]{0,40}\btenure\s+(?:will\s+|would\s+)?"
        r"(?:likely\s+)?(?:shorten|decrease)\b", t, re.I
    ):
        financial_issue = "With a higher rate and fixed EMI, tenure generally extends if EMI covers interest."
    if financial_issue:
        issues.append(financial_issue)
    warnings = []
    if _RBI_FIGURE.search(t):
        warnings.append("This answer states RBI or policy figures that were not checked against retrieved "
                        "sources; verify them on rbi.org.in.")
    return {"valid": not issues, "financial_fact_error": bool(financial_issue), "issues": issues, "warnings": warnings,
            "reason": "; ".join(issues) if issues else "Passed observable checks."}
