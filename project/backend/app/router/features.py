"""Interpretable query features used by the complexity score and the routing decision.

Evidence-related cues are split into three groups:
  institution cues  mention a regulator or body (RBI, MPC, governor, norms). On their own they do NOT
                    make a question need documents ("What is the SDF introduced by RBI?" is a concept).
  document cues     name a publication, data release or regulatory text (FSR, master direction, circular,
                    WALR, 'according to …'). These make retrieval the expected path.
  regulatory verbs  ask what a body said/decided/requires ("what does RBI say about …"). Together with an
                    institution cue they also make retrieval the expected path.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from ..financial.parser import parse_financial_parameters
from .guardrails import find_anchors, references_document

DEFINITION_OPENINGS = (
    "what is ", "what are ", "what's ", "what is meant by ", "what do you mean by ", "what does the term ",
    "define ", "briefly define ", "definition of ", "meaning of ", "explain what ", "explain the term ",
    "explain the purpose of ", "explain the concept of ", "what is the difference between ", "difference between ",
    "what is the full form of ", "what is the function of ", "what is the role of ", "what does ",
)
POLITE_PREFIXES = ("can you ", "could you ", "please ", "kindly ")

ANALYSIS_CUES = [
    "analyse", "analyze", "analize", "analysis", "evaluate", "assess", "examine", "critically", "compare", "contrast",
    "discuss", "synthesize", "synthesise", "implication", "implications", "trade-off", "trade-offs", "tradeoff",
    "interact", "interacts", "interplay", "impact of", "effect of", "effects of", "affect", "affects", "consequences",
    "mechanism", "transmission", "drivers", "underlying", "why do", "why does", "why is", "why are", "how would",
    "how might", "how does", "how do", "what if", "scenario", "pros and cons", "advantages and disadvantages",
    "risks each", "systemic", "structural", "spillover", "dilemma", "across a", "over the cycle", "rate cycle",
    "versus", " vs ", "differs from", "compared to", "complicates", "impedes", "resilience",
]

INSTITUTION_CUES = ["rbi", "reserve bank", "mpc", "monetary policy committee", "governor", "central bank",
                    "norms", "guidelines", "regulator", "sebi"]

DOCUMENT_CUES = [
    "financial stability report", "fsr", "master direction", "master circular", "circular", "press release",
    "notification", "monetary policy statement", "governor's statement", "governors statement", "policy statement",
    "statement on developmental and regulatory policies", "resolution", "lending and deposit rates",
    "sectoral deployment", "bulletin", "dbie", "foreclosure charge", "foreclosure charges", "prepayment charge",
    "prepayment charges", "pre-payment charges", "walr", "wadtdr", "according to", "as per", "rbi data",
    "official data", "fbil", "release", "report", "vote", "projection", "projections", "survey",
    "regulatory rule", "regulation", "regulations", "rules regarding", "prepayment penalty", "prepayment penalties",
    "penal charges", "directive",
]

# Cues that name a specific publication. For analytical questions only these (or a period / attached document)
# justify retrieval; generic data-series words such as 'lending and deposit rates' do not.
NAMED_PUBLICATION_CUES = [
    "financial stability report", "fsr", "master direction", "master circular", "circular", "press release",
    "notification", "monetary policy statement", "governor's statement", "governors statement", "policy statement",
    "statement on developmental and regulatory policies", "mpc resolution", "bulletin", "dbie", "according to",
    "as per", "survey", "report",
]

REGULATORY_VERBS = ["say", "says", "said", "state", "states", "stated", "stipulate", "stipulates", "mandate",
                    "mandates", "require", "requires", "prescribe", "prescribes", "rules", "decision", "decide",
                    "decided", "announce", "announced", "reported", "report", "conclude", "concluded", "permit",
                    "permits", "allow", "allows", "cap", "limit", "issued", "issue", "introduced"]

RECENCY_CUES = ["latest", "current", "currently", "today", "now", "recent", "recently", "this year",
                "this month", "as of", "newest", "most recent", "present"]

MONTHS = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
CALC_VERBS = re.compile(r"\b(?:calculate|compute|find|work\s+out|how\s+much|what\s+will\s+be|what\s+would\s+be|"
                        r"kitn[ai]|kitne|nikalo|batao|calculate\s+kar|total\s+interest|monthly\s+outgo)\b", re.I)


def _has_any(low: str, cues: List[str]) -> List[str]:
    found = []
    for c in cues:
        s = c.strip()
        pat = (r"(?<!\w)" + re.escape(s) + r"(?!\w)") if s[:1].isalnum() else re.escape(c)
        if re.search(pat, low):
            found.append(s)
    return found


def query_period(text: str) -> Optional[Dict[str, str]]:
    """Month and year named in the query, e.g. {'month': 'feb', 'year': '2024'}."""
    m = re.search(rf"\b({MONTHS})\b[\s,.-]*((?:19|20)\d\d)\b", text.lower())
    if not m:
        return None
    return {"month": m.group(1)[:3], "year": m.group(2)}


@dataclass
class QueryFeatures:
    text: str
    word_count: int
    sub_questions: int
    calculation_type: Optional[str]
    calc_params: Dict[str, object]
    has_calc_params: bool
    explicit_calc_request: bool
    is_definition: bool
    analysis_cues: List[str]
    opens_with_analysis: bool
    institution_cues: List[str]
    document_cues: List[str]
    regulatory_verbs: List[str]
    recency_cues: List[str]
    has_date_reference: bool
    period: Optional[Dict[str, str]]
    is_historical_fact: bool
    references_document: bool
    attached_docs: int
    has_numbers: bool
    finance_strong: List[str] = field(default_factory=list)
    query_type: str = "concept"

    @property
    def kb_cues(self) -> List[str]:
        return self.institution_cues + self.document_cues

    @property
    def document_anchor(self) -> bool:
        """The query names a publication, a period, or an attached document."""
        return bool(self.document_cues or self.has_date_reference or (self.references_document and self.attached_docs))

    @property
    def publication_anchor(self) -> bool:
        """Stricter anchor used for analytical questions: a named publication, a period or an attached document."""
        named = [c for c in self.document_cues if c in NAMED_PUBLICATION_CUES]
        return bool(named or self.period or (self.references_document and self.attached_docs))

    @property
    def needs_evidence(self) -> bool:
        """The answer must come from documents rather than model memory."""
        named = [c for c in self.document_cues if c in NAMED_PUBLICATION_CUES]
        return bool((self.references_document and self.attached_docs)
                    or (self.document_cues and not self.opens_with_analysis)
                    or (named and self.opens_with_analysis)
                    or (self.institution_cues and self.regulatory_verbs and not self.is_definition
                        and not self.opens_with_analysis)
                    or (self.recency_cues and _ratey(self.text))
                    or self.period
                    or (self.is_historical_fact and self.has_date_reference))

    def as_dict(self) -> Dict[str, object]:
        d = asdict(self)
        d["needs_evidence"] = self.needs_evidence
        d["document_anchor"] = self.document_anchor
        d["calc_params"] = {k: (str(v) if v is not None and not isinstance(v, (list, dict, bool)) else v)
                            for k, v in self.calc_params.items()}
        return d


def _ratey(text: str) -> bool:
    return bool(re.search(r"\b(?:repo|rate|rates|inflation|crr|slr|msf|sdf|mclr|eblr|walr|wadtdr|gnpa|npa|yield)\b",
                          text.lower()))


def extract_features(query: str, attached_docs: Optional[List[str]] = None) -> QueryFeatures:
    q = " ".join((query or "").split())
    low = q.lower()
    stripped = low
    for p in POLITE_PREFIXES:
        if stripped.startswith(p):
            stripped = stripped[len(p):]
    params = parse_financial_parameters(q)
    calc_type = params["calculation_type"]
    # A tenure alone ('over a 2-year cycle') is not a calculation request: require an amount or a rate.
    has_params = any(params[k] is not None for k in ("principal", "annual_rate_pct"))
    analysis = _has_any(low, ANALYSIS_CUES)
    opens_analysis = bool(re.match(
        r"(?:analy[sz]e|analize|evaluate|assess|examine|critically|compare|contrast|discuss|synthesi[sz]e|"
        r"provide\s+(?:a|an)\s+(?:structural\s+|detailed\s+|critical\s+)?analysis|"
        r"explain\s+(?:how|why|the\s+(?:economic\s+|transmission\s+)?mechanism|the\s+(?:monetary|fiscal))|"
        r"why\b|how\s+(?:would|might|does|do|will|can|could|has|have))", stripped))
    inst = _has_any(low, INSTITUTION_CUES)
    docs = _has_any(low, DOCUMENT_CUES)
    verbs = _has_any(low, REGULATORY_VERBS)
    recency = _has_any(low, RECENCY_CUES)
    date_ref = bool(re.search(rf"\b{MONTHS}\b[\s,.-]*(?:19|20)\d\d\b|\b(?:19|20)\d\d\b|\bq[1-4]\s*(?:fy)?\s*\d{{2,4}}\b|"
                              rf"\bfy\s*\d{{2,4}}", low))
    historical = bool(re.match(r"(?:what|how\s+much|how\s+many|which|by\s+how\s+(?:much|many))\s+(?:was|were|did)\b"
                               r"|by\s+how\s+many\b", stripped))
    doc_ref = references_document(q)
    is_def = (stripped.startswith(DEFINITION_OPENINGS) and not docs and not recency and not date_ref
              and not doc_ref and not opens_analysis and calc_type is None
              and not (inst and verbs and re.search(r"\b(?:say|says|state|states|stipulate|mandate[sd]?|require[sd]?|"
                                                   r"prescribe[sd]?|rules?|decided?|announced|issued)\b", low)))
    explicit_calc = bool(CALC_VERBS.search(q))
    sub_q = max(q.count("?"), 1 if q.strip() else 0)
    sub_q = max(sub_q, len(re.findall(r"\b(?:and|also)\s+(?:how|why|what|whether|which|discuss|explain)\b", low)) + 1)

    if calc_type and (has_params or (explicit_calc and not doc_ref and not opens_analysis)):
        qtype = "calculation"
    elif doc_ref and attached_docs:
        qtype = "user_document"
    elif (docs and not opens_analysis) or (inst and verbs and not is_def and not opens_analysis) or (recency and _ratey(q)) or (historical and date_ref):
        qtype = "policy_or_data_lookup"
    elif analysis and (opens_analysis or len(analysis) >= 2):
        qtype = "multi_step_reasoning"
    elif is_def:
        qtype = "definition"
    else:
        qtype = "concept"

    return QueryFeatures(
        text=q, word_count=len(q.split()), sub_questions=sub_q, calculation_type=calc_type,
        calc_params=params, has_calc_params=has_params, explicit_calc_request=explicit_calc, is_definition=is_def,
        analysis_cues=analysis, opens_with_analysis=opens_analysis, institution_cues=inst, document_cues=docs,
        regulatory_verbs=verbs, recency_cues=recency, has_date_reference=date_ref, period=query_period(q),
        is_historical_fact=historical, references_document=doc_ref, attached_docs=len(attached_docs or []),
        has_numbers=bool(re.search(r"\d", q)), finance_strong=find_anchors(q)["strong"], query_type=qtype,
    )
