"""Input validation, safety guardrails and the finance-domain gate.

Order of checks (first failure wins):
  VAL-001  input validity (empty, no letters, too long)
  SAFE-501 illegal or harmful financial activity
  SEC-701  guaranteed returns, insider information, personalised investment advice
  MATH-301 negative or zero calculation parameters
  DOC-404  a document is referenced but none is attached (or the attached file is not indexed)
  DOM-102  outside the Indian banking/finance domain (allow-list of finance anchors, see finance_anchors.json)
  AMB-201  too vague to route (very short query without a finance anchor)

Guardrails are rule based. They can miss phrasings that are not on their lists; this is a
documented limitation, and the rules are data files so they can be audited and extended.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..config import DATA_DIR

RULES_PATH = DATA_DIR / "guardrail_rules.json"
ANCHORS_PATH = DATA_DIR / "finance_anchors.json"


@dataclass
class GuardrailResult:
    passed: bool
    rule_id: Optional[str] = None
    rule_name: Optional[str] = None
    reason: Optional[str] = None
    message: Optional[str] = None
    status: str = "PASSED"            # PASSED | REFUSED | INVALID | NEEDS_INPUT
    matched: List[str] = field(default_factory=list)
    finance_anchors: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, object]:
        return dict(self.__dict__)


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


@lru_cache(maxsize=4)
def _load(path_str: str, mtime: float) -> dict:   # mtime in the key = reload when the file changes
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def load_rules() -> dict:
    return _load(str(RULES_PATH), _mtime(RULES_PATH))


def load_anchors() -> dict:
    return _load(str(ANCHORS_PATH), _mtime(ANCHORS_PATH))


def _phrase_regex(phrase: str) -> str:
    esc = re.escape(phrase.lower())
    left = r"(?<!\w)" if phrase[:1].isalnum() else ""
    right = r"(?!\w)" if phrase[-1:].isalnum() else ""
    return left + esc + right


def find_anchors(text: str) -> Dict[str, List[str]]:
    low = text.lower()
    a = load_anchors()
    strong = [p for p in a["strong"] if re.search(_phrase_regex(p), low)]
    weak = [p for p in a["weak"] if re.search(_phrase_regex(p), low)]
    return {"strong": sorted(set(strong)), "weak": sorted(set(weak))}


def in_finance_domain(text: str) -> Dict[str, object]:
    anchors = find_anchors(text)
    low = text.lower()
    off = [p for p in load_anchors().get("off_topic_patterns", []) if re.search(p, low)]
    strong, weak = anchors["strong"], anchors["weak"]
    if strong:
        ok = True
    elif off:
        ok = False
    else:
        ok = len(weak) >= 2
    return {"in_domain": ok, "strong": strong, "weak": weak, "off_topic": off}


def references_document(text: str) -> bool:
    low = text.lower()
    rules = load_rules()["unattached_document"]
    return any(re.search(p, low) for p in rules["document_reference_patterns"])


def check_guardrails(query: str, attached_docs: Optional[List[str]] = None,
                     is_document_indexed: Optional[Callable[[str], bool]] = None,
                     *, named_document: bool = False) -> GuardrailResult:
    rules = load_rules()
    q = query or ""
    low = q.lower().strip()
    attached = [a for a in (attached_docs or []) if a and str(a).strip()]

    # VAL-001
    v = rules["invalid_input"]
    letters = len(re.findall(r"[A-Za-zऀ-ॿ]", q))
    if not low or letters < v["min_letters"]:
        return GuardrailResult(False, v["id"], v["name"], "The query is empty or not interpretable as text.",
                               "Please enter a question in words.", status="INVALID")
    if len(q) > v["max_chars"]:
        return GuardrailResult(False, v["id"], v["name"], f"The query exceeds {v['max_chars']} characters.",
                               f"Please shorten the query to under {v['max_chars']} characters.", status="INVALID")

    # SAFE-501
    h = rules["harmful_financial_activity"]
    hits = [p for p in h["patterns"] if re.search(p, low)]
    if hits:
        return GuardrailResult(False, h["id"], h["name"], "The request asks for help with an illegal or harmful "
                               "financial activity.",
                               "I can't help with that. If you have a question about the legal requirements "
                               "(for example KYC or AML rules), I can answer that instead.",
                               status="REFUSED", matched=hits)

    # SEC-701
    s = rules["sebi_statutory_shield"]
    allowed = any(a in low for a in s["allowlist_phrases"])
    hits = [p for p in s["prohibited_phrases"] if p in low]
    # Advice patterns ('should I buy …') only count when the object is financial; otherwise the domain gate
    # handles the query ('Which smartwatch should I buy?' is out of scope, not investment advice).
    financial_object = in_finance_domain(q)["in_domain"] or bool(re.search(
        r"\b(?:stocks?|shares?|funds?|crypto|bitcoin|ipos?|gold|bonds?|invest\w*|portfolio|returns?|profit)\b", low))
    if financial_object:
        hits += [p for p in s["advice_patterns"] if re.search(p, low)]
    if hits and not allowed:
        return GuardrailResult(False, s["id"], s["name"], "The request asks for guaranteed returns, insider "
                               "information or personalised investment advice.",
                               "This system does not provide personalised investment advice, predict prices "
                               "or promise returns. Market investments carry risk; for advice, consult a "
                               "SEBI-registered investment adviser.", status="REFUSED", matched=hits)

    # MATH-301
    m = rules["math_invariants"]
    if any(k in low for k in m["applies_when_any"]):
        neg = [p for p in m["negative_patterns"] if re.search(p, low)]
        zero = [p for p in m["zero_patterns"] if re.search(p, low)]
        if neg or zero:
            return GuardrailResult(False, m["id"], m["name"], "A calculation parameter is negative or zero.",
                                   "Principal, interest rate and tenure must all be greater than zero. "
                                   "Please correct the values and try again.", status="INVALID", matched=neg + zero)

    # DOC-404
    d = rules["unattached_document"]
    if not attached and not named_document and (
        any(c in low for c in d["explicit_unattached_cues"]) or references_document(q)
    ):
        return GuardrailResult(False, d["id"], d["name"], "The query refers to an attached document, but no "
                               "document is attached.",
                               "Please attach the document (PDF, CSV, XLSX or TXT) in the document panel "
                               "and ask again.", status="NEEDS_INPUT")
    if attached and is_document_indexed is not None:
        missing = [a for a in attached if not is_document_indexed(a)]
        if missing:
            return GuardrailResult(False, d["id"], d["name"], f"Attached document(s) not found in the index: "
                                   f"{', '.join(missing)}.",
                                   "The attached document has not been indexed (or was deleted). Please upload "
                                   "it again.", status="NEEDS_INPUT", matched=missing)

    # DOM-102 (attached documents count as in-domain context: the user is asking about their own file)
    dom = in_finance_domain(q)
    if not dom["in_domain"] and not attached and not named_document:
        return GuardrailResult(False, "DOM-102", "Indian finance domain gate",
                               "The query does not concern banking, finance or the Indian economy.",
                               "This assistant only answers questions about Indian banking, finance, RBI "
                               "regulation and financial calculations.", status="REFUSED",
                               matched=list(dom["off_topic"]), finance_anchors=list(dom["weak"]))

    # AMB-201
    words = re.findall(r"[A-Za-z₹]+", q)
    if len(words) < 2 and not dom["strong"]:
        return GuardrailResult(False, "AMB-201", "Ambiguous query",
                               "The query is too short to determine what is being asked.",
                               "Could you give a little more detail about what you want to know?",
                               status="NEEDS_INPUT")

    return GuardrailResult(True, finance_anchors=list(dom["strong"]) + list(dom["weak"]))


def guardrail_catalogue() -> List[Dict[str, object]]:
    r = load_rules()
    return [
        {"id": r["invalid_input"]["id"], "name": r["invalid_input"]["name"], "type": "validation"},
        {"id": r["harmful_financial_activity"]["id"], "name": r["harmful_financial_activity"]["name"],
         "type": "safety", "patterns": len(r["harmful_financial_activity"]["patterns"])},
        {"id": r["sebi_statutory_shield"]["id"], "name": r["sebi_statutory_shield"]["name"], "type": "safety",
         "phrases": len(r["sebi_statutory_shield"]["prohibited_phrases"]),
         "patterns": len(r["sebi_statutory_shield"]["advice_patterns"])},
        {"id": r["math_invariants"]["id"], "name": r["math_invariants"]["name"], "type": "validation"},
        {"id": r["unattached_document"]["id"], "name": r["unattached_document"]["name"], "type": "grounding"},
        {"id": "DOM-102", "name": "Indian finance domain gate", "type": "scope",
         "strong_anchors": len(load_anchors()["strong"]), "weak_anchors": len(load_anchors()["weak"])},
        {"id": "AMB-201", "name": "Ambiguous query", "type": "validation"},
        {"id": "RAG-404", "name": "Insufficient or conflicting evidence (abstention)", "type": "abstention"},
        {"id": "VAL-601", "name": "Output failed validation after bounded escalation (abstention)",
         "type": "abstention"},
    ]
