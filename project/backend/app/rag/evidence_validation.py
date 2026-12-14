"""Evidence validation for retrieval-grounded answers.

The prompt labels each retrieved chunk [S1], [S2] … and requires the model to cite those labels.
Checks:
  1. At least one citation is present.
  2. Every cited label maps to a retrieved chunk ID (no invented sources).
  3. Material quantities must occur with a compatible unit in chunks cited by the same sentence.
An answer that fails any check is 'unsupported'; the loop then escalates once or abstains.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Dict, List, Set, Tuple

_CITE = re.compile(r"\[\s*(S\d+(?:\s*,\s*S\d+)*)\s*\]", re.I)
_CLAIM_BREAK = re.compile(r"(?<=[.!?])(?<!\bRs\.)(?<!\bp\.)[ \t]+|\n+", re.I)
_TRAILING_CITE = re.compile(r"([.!?])([ \t]+(?:\[\s*S\d+(?:\s*,\s*S\d+)*\s*\][ \t]*)+)", re.I)
_PAGE_REF = re.compile(r"\b(?:page\s+|p\.\s*)(\d+)\b", re.I)
_DATE = r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})"
_CONTEXT_WORDS = set(
    "about according answer attached claim could details document does evidence explain file find "
    "found from have here just mention much please provide question report should shown shows "
    "specifies specified state stated stays stayed stood summarize tell that their them these "
    "this those uploaded used what when where which would your fell kept reduced".split()
)


def topic_terms(text: str) -> set[str]:
    """Extract content words for a conservative topic-overlap check."""
    words = re.findall(r"[^\W_]+", re.sub(r"\bpre[-–]payment\b", "prepayment", text, flags=re.I))
    return {
        word.lower().rstrip("s") for word in words
        if (len(word) >= 4 or (len(word) >= 2 and word.isupper()))
        and any(char.isalpha() for char in word) and word.lower() not in _CONTEXT_WORDS
    }


def shares_topic(terms: set[str], passage: str) -> bool:
    return len(terms & topic_terms(passage)) >= min(2, len(terms))


def question_topic_terms(question: str) -> set[str]:
    question = re.sub(r'["`]([^"`/\\]+\.(?:pdf|csv|xlsx|txt))["`]|[\w.-]+\.(?:pdf|csv|xlsx|txt)\b',
                      " ", question, flags=re.I)
    return topic_terms(question)
_DOCUMENT_ABSENCE = re.compile(
    r"\b(?:not\s+(?:explicitly\s+)?(?:specified|stated|mentioned|provided|stated anywhere|given)|"
    r"(?:does not|doesn't)\s+(?:specify|state|mention|provide|give)|"
    r"no\s+mention\s+of)\b",
    re.I,
)
_BANK_AGGREGATE = re.compile(r"\b(?:scheduled commercial banks?|SCBs?)\b", re.I)
_BANK_SUBGROUP = re.compile(
    r"\b(?:select(?:ed)?\s+(?:\d+\s+)?(?:major\s+)?(?:SCBs?|banks?)|"
    r"\d+\s+(?:major\s+)?SCBs?|(?:public sector|private sector|foreign)\s+banks?|PSBs?|PVBs?)\b", re.I,
)
_BANK_RATIOS = (
    re.compile(r"\b(?:CET1|common equity tier 1)\b", re.I),
    re.compile(r"\b(?:PCR|provisioning coverage ratio)\b", re.I),
    re.compile(r"\b(?:CRAR|capital to risk.weighted assets ratio)\b", re.I),
)
_NUM = re.compile(
    rf"(?<![\w.])(?:(?P<date>{_DATE})(?!\d)|"
    r"(?P<currency>₹|\bINR\b|\bRs\.?(?=\s|\d))?\s*"
    r"(?P<number>[+-]?\d+(?:,\d+)*(?:\.\d+)?)"
    r"(?:\s*(?P<unit>%|(?:per\s*cent|percent|crores?|lakhs?|bps|basis\s+points?)\b))?)",
    re.I,
)


def _norm(num: str) -> str:
    n = num.replace(",", "")
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n


def _unit(raw_unit: str | None, rupee: str | None) -> str:
    u = (raw_unit or "").lower()
    if u in ("%",) or "cent" in u:
        return "%"
    if u in ("bps",) or "basis" in u:
        return "bps"
    scale = u.rstrip("s")
    if scale in ("crore", "lakh"):
        return ("₹ " if rupee else "") + scale
    return "₹" if rupee else ""


def number_tokens(text: str) -> List[Tuple[str, str]]:
    out = []
    for m in _NUM.finditer(text or ""):
        date, rupee, num, unit = m.group("date", "currency", "number", "unit")
        out.append((date, "date") if date else (_norm(num), _unit(unit, rupee)))
    return out


def material_numbers(text: str) -> List[Tuple[str, str]]:
    """Numbers that state a fact: anything with a unit, or plain numbers of two or more digits."""
    out = []
    for n, u in number_tokens(text):
        if not u and re.fullmatch(r"\d", n):      # list markers, 'two reasons' style small integers
            continue
        out.append((n, u))
    return out


def _canonical_quantity(token: Tuple[str, str]) -> tuple:
    number, unit = token
    if unit == "date":
        return unit, number
    scale = {"lakh": 100_000, "crore": 10_000_000}
    suffix = unit.rsplit(" ", 1)[-1]
    if suffix in scale:
        return ("₹" if unit.startswith("₹") else "scaled"), Decimal(number) * scale[suffix]
    return unit, Decimal(number)


def _matches_aggregate_bank_ratio(query: str, claim: str, passages: List[str]) -> bool:
    """Check the population of percentage claims for explicit aggregate RBI bank ratios."""
    if not _BANK_AGGREGATE.search(query) or _BANK_SUBGROUP.search(query):
        return True
    ratios = [ratio for ratio in _BANK_RATIOS if ratio.search(query)]
    rates = {Decimal(n) for n, unit in number_tokens(claim) if unit == "%"}
    if not ratios or not rates:
        return True
    if _BANK_SUBGROUP.search(claim):
        return False
    supported = set()
    for passage in passages:
        for statement in _CLAIM_BREAK.split(" ".join(passage.split())):
            first_rate = next((m for m in _NUM.finditer(statement)
                               if _unit(m["unit"], m["currency"]) == "%"), None)
            if first_rate is None:
                continue
            subject = statement[:first_rate.start()]
            if not _BANK_AGGREGATE.search(subject) or _BANK_SUBGROUP.search(subject):
                continue
            labelled = [(match.start(), ratio) for ratio in _BANK_RATIOS if (match := ratio.search(statement))]
            values = [Decimal(n) for n, unit in number_tokens(statement) if unit == "%"]
            if len(labelled) == 1 and labelled[0][1] in ratios:
                supported.update(values)
            elif len(labelled) == len(values) and re.search(r"\brespectively\b", statement, re.I):
                supported.update(value for (_, ratio), value in zip(sorted(labelled), values) if ratio in ratios)
    return rates <= supported


def validate_grounded_answer(answer: str, chunks: List[Dict[str, object]], *, query: str = "") -> Dict[str, object]:
    labels = {str(c["label"]).upper(): c for c in chunks}
    cited: List[str] = []
    for m in _CITE.finditer(answer or ""):
        for lab in re.split(r"\s*,\s*", m.group(1).upper()):
            if lab not in cited:
                cited.append(lab)
    invalid = [c for c in cited if c not in labels]
    valid = [c for c in cited if c in labels]
    evidence = {label: {_canonical_quantity(token) for token in number_tokens(str(labels[label]["content"]))}
                for label in valid}
    prose = _CITE.sub(" ", answer or "")
    unsupported: Set[str] = set()
    uncited_claim = False
    population_mismatch = False
    unsupported_absence = False
    irrelevant_evidence = False
    wrong_page = False
    question_terms = question_topic_terms(query)
    scoped_answer = _TRAILING_CITE.sub(lambda match: f"{match[2].rstrip()}{match[1]} ", answer or "")
    for claim in _CLAIM_BREAK.split(scoped_answer):
        claim_labels = {label.strip().upper() for match in _CITE.finditer(claim)
                        for label in match.group(1).split(",")}
        claim_prose = _CITE.sub(" ", claim)
        matched_labels = [label for label in claim_labels if label in labels]
        cited_pages = {
            match[1] for label in matched_labels
            if (match := _PAGE_REF.search(str(labels[label].get("pageOrSection", ""))))
        }
        wrong_page |= any(page not in cited_pages for page in _PAGE_REF.findall(claim_prose))
        claim_prose = _PAGE_REF.sub(" ", claim_prose)
        claim_terms = topic_terms(claim_prose)
        if query and matched_labels and claim_terms:
            relevant = []
            for label in matched_labels:
                passage = str(labels[label]["content"])
                if shares_topic(question_terms, passage) and shares_topic(claim_terms, passage):
                    relevant.append(label)
            irrelevant_evidence |= len(relevant) != len(matched_labels)
            matched_labels = relevant
        context = set().union(*(evidence[label] for label in matched_labels))
        passages = [str(labels[label]["content"]) for label in matched_labels]
        if _DOCUMENT_ABSENCE.search(claim_prose):
            unsupported_absence = True
        if query and not _matches_aggregate_bank_ratio(query, claim_prose, passages):
            population_mismatch = True
        if re.search(r"[^\W\d_]{2,}", claim_prose) and not claim_labels:
            uncited_claim = True
        for number, unit in material_numbers(claim_prose):
            if _canonical_quantity((number, unit)) not in context:
                unsupported.add(number + (unit if unit == "%" else f" {unit}" if unit else ""))
    unsupported_numbers = sorted(unsupported)

    issues = []
    prose = _PAGE_REF.sub(" ", prose)
    words = re.findall(r"[A-Za-z\u0900-\u097F]{2,}", prose)
    if not (answer or "").strip():
        issues.append("empty answer")
    elif not words and not material_numbers(prose):
        issues.append("answer has no content besides citations")
    elif len(words) < 5:
        # A short numeric lookup still needs relevant cited evidence and passes the checks below.
        if not (material_numbers(prose) and question_terms and valid and all(
            shares_topic(question_terms, str(labels[label]["content"])) for label in valid
        )):
            issues.append("answer too short to validate")
    if not cited:
        issues.append("no [S#] citation")
    if invalid:
        issues.append(f"cited sources not retrieved: {', '.join(invalid)}")
    if wrong_page:
        issues.append("page number does not match the cited passage")
    if cited and uncited_claim:
        issues.append("sentence without a citation")
    if unsupported_numbers:
        issues.append(f"numbers not found in cited evidence: {', '.join(unsupported_numbers[:6])}")
    if population_mismatch:
        issues.append("cited figures do not establish the requested scheduled commercial bank population")
    if unsupported_absence:
        issues.append("retrieved passages cannot establish that information is absent from the entire document")
    if irrelevant_evidence:
        issues.append("a cited passage does not match the question and the claim it is cited for")
    return {
        "valid": not issues,
        "citations": cited,
        "valid_citations": valid,
        "invalid_citations": invalid,
        "cited_chunk_ids": [labels[c]["chunkId"] for c in valid],
        "unsupported_numbers": unsupported_numbers,
        "issues": issues,
        "reason": "; ".join(issues) if issues else "All citations map to retrieved chunks and all numbers are supported.",
    }
