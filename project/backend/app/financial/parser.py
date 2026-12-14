"""Parameter extraction for the deterministic financial tools.

Rules (no hidden defaults):
  * Principal: an amount with ₹/Rs/INR, or a lakh/crore/thousand/k amount, or a bare number >= 1,000
    that is not the rate or the tenure.
  * Rate: must carry a unit: '%', 'percent', 'per cent' or 'p.a.'. A bare 'at 8' is not accepted.
  * Tenure: must carry a unit (years, months, or both). 'for 5' without a unit is reported missing.
  * Compounding frequency: only explicit words ('compounded quarterly', 'monthly compounding',
    'annually', ...). Words like '30 months' never set the compounding frequency.
All values are returned as Decimal. Missing values are listed; nothing is assumed.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

_NUM = r"\d[\d,]*(?:\.\d+)?"

_DENOM = {
    "lakh": Decimal("100000"), "lakhs": Decimal("100000"), "lac": Decimal("100000"), "lacs": Decimal("100000"),
    "l": Decimal("100000"),
    "crore": Decimal("10000000"), "crores": Decimal("10000000"), "cr": Decimal("10000000"),
    "thousand": Decimal("1000"), "k": Decimal("1000"),
    "million": Decimal("1000000"), "mn": Decimal("1000000"),
}

FREQUENCIES = {
    "annually": (1, "Annually (1/yr)"), "yearly": (1, "Annually (1/yr)"), "annual": (1, "Annually (1/yr)"),
    "half-yearly": (2, "Half-yearly (2/yr)"), "half yearly": (2, "Half-yearly (2/yr)"),
    "semi-annually": (2, "Half-yearly (2/yr)"), "semi-annual": (2, "Half-yearly (2/yr)"),
    "semiannually": (2, "Half-yearly (2/yr)"),
    "quarterly": (4, "Quarterly (4/yr)"),
    "monthly": (12, "Monthly (12/yr)"),
    "daily": (365, "Daily (365/yr)"),
}
_FREQ_WORDS = "|".join(sorted((re.escape(k) for k in FREQUENCIES), key=len, reverse=True))
_FREQ_PATTERNS = [
    rf"compounded\s+({_FREQ_WORDS})",
    rf"compounding\s+(?:is\s+)?({_FREQ_WORDS})",
    rf"({_FREQ_WORDS})\s+compound(?:ing|ed)?",
    rf"compounded\s+(?:on\s+an?\s+)?({_FREQ_WORDS})\s+basis",
    rf"compound\s+interest\s*,?\s*({_FREQ_WORDS})",
]


def _dec(s: str) -> Optional[Decimal]:
    try:
        return Decimal(s.replace(",", ""))
    except (InvalidOperation, AttributeError):
        return None


def parse_rate(q: str) -> Optional[Decimal]:
    m = re.search(rf"({_NUM})\s*(?:%|percent\b|per\s*cent\b|pc\b)", q, re.I)
    if not m:
        m = re.search(rf"({_NUM})\s*(?:p\.?\s*a\.?)(?!\w)", q, re.I)
    return _dec(m.group(1)) if m else None


def parse_tenure(q: str) -> Dict[str, Optional[Decimal]]:
    """Returns {'years': Decimal|None, 'months': Decimal|None (total months)}."""
    yr = r"(?:years?|yrs?|y\b|saal|sal\b|varsh|baras)"           # includes common Hindi/Hinglish forms
    mo = r"(?:months?|mos?\b|mths?\b|mahin[ae]y?|maheene)"
    m = re.search(rf"({_NUM})\s*-?\s*{yr}\s*(?:and\s*|,\s*)?({_NUM})\s*-?\s*{mo}", q, re.I)
    if m:
        years, months = _dec(m.group(1)), _dec(m.group(2))
        if years is not None and months is not None:
            total = years * 12 + months
            return {"months": total, "years": total / 12}
    m = re.search(rf"({_NUM})\s*-?\s*{mo}", q, re.I)
    if m:
        months = _dec(m.group(1))
        if months is not None:
            return {"months": months, "years": months / 12}
    m = re.search(rf"({_NUM})\s*-?\s*{yr}", q, re.I)
    if m:
        years = _dec(m.group(1))
        if years is not None:
            return {"months": years * 12, "years": years}
    return {"months": None, "years": None}


def parse_principal(q: str, exclude: List[Decimal]) -> Optional[Decimal]:
    denoms = "|".join(sorted((re.escape(k) for k in _DENOM), key=len, reverse=True))
    # 1. Currency-marked amount, optional denomination: ₹9,50,000 | Rs 32 lakh | INR 1.2 crore
    m = re.search(rf"(?:₹|\brs\.?|\binr)\s*({_NUM})\s*({denoms})?\b", q, re.I) or \
        re.search(rf"\b({_NUM})\s*({denoms})?\s*(?:rupees?|rupaye|rupaiye|rupaya|rs\.?|inr)\b", q, re.I)
    if m:
        base = _dec(m.group(1))
        if base is not None:
            mult = _DENOM.get((m.group(2) or "").lower(), Decimal(1))
            return base * mult
    # 2. Denominated amount without a currency marker: 32 lakh, 1.5 crore, 400k
    m = re.search(rf"\b({_NUM})\s*({denoms})\b", q, re.I)
    if m and (m.group(2) or "").lower() not in ("l", "y"):
        base = _dec(m.group(1))
        if base is not None:
            return base * _DENOM[m.group(2).lower()]
    # 3. 'loan of 500000', 'principal of 2,00,000', 'amount of 50000'
    m = re.search(rf"(?:loan|principal|amount|deposit|investment|sum)\s+(?:of\s+)?({_NUM})", q, re.I)
    if m:
        v = _dec(m.group(1))
        if v is not None and v not in exclude:
            return v
    # 4. Any bare number >= 1,000 that is not the rate or the tenure
    for tok in re.findall(rf"(?<![\d.])({_NUM})", q):
        v = _dec(tok)
        if v is not None and v >= 1000 and v not in exclude:
            return v
    return None


def parse_frequency(q: str) -> Optional[Dict[str, object]]:
    """Compounding frequency. Explicit phrases first ('compounded quarterly'); otherwise, in a compound-interest
    query, a standalone frequency word ('... at 6% annually ...') is taken as the compounding frequency.
    'per annum' / 'p.a.' describe the rate, not the compounding, and are ignored."""
    low = q.lower()
    for pat in _FREQ_PATTERNS:
        m = re.search(pat, low)
        if m:
            freq, label = FREQUENCIES[m.group(1)]
            return {"per_year": freq, "label": label}
    m = re.search(rf"(?<![\w-])({_FREQ_WORDS})(?![\w-])", low)
    if m and m.group(1) not in ("annual",):
        freq, label = FREQUENCIES[m.group(1)]
        return {"per_year": freq, "label": label, "inferred_from": f"'{m.group(1)}' in a compound-interest query"}
    return None


def detect_calculation_type(q: str) -> Optional[str]:
    low = q.lower()
    if re.search(r"\bsimple\s+interest\b|\bsimple\b.*\binterest\b|\binterest\b.*\bsimple\b|\bs\.?i\.?\b(?=.*\d)", low):
        return "simple_interest"
    if re.search(r"\bcompound(?:ed|ing)?\b|\bc\.?i\.?\b(?=.*\d)|\bmaturity\s+(?:amount|value)\b|"
                 r"\bamount\s+after\b|\bwhat\s+will\s+.*\bgrow\s+to\b|\bfuture\s+value\b", low):
        return "compound_interest"
    if re.search(r"\bemi\b|\binstal+ments?\b|\bmonthly\s+(?:outgo|payment|repayment|outflow)\b|"
                 r"\bequated\s+monthly\b|\bmonthly\s+(?:loan\s+)?(?:amount|cost)\b|"
                 r"\b(?:total\s+)?interest\s+(?:will\s+i\s+pay|payable|outgo)\b|"
                 r"\bhow\s+much\s+(?:total\s+)?interest\b.*\bloan\b|\brepay(?:ment)?\b.*\bloan\b", low):
        return "emi"
    return None


def parse_financial_parameters(q: str) -> Dict[str, object]:
    calc_type = detect_calculation_type(q)
    rate = parse_rate(q)
    tenure = parse_tenure(q)
    exclude = [x for x in (rate, tenure["years"], tenure["months"]) if x is not None]
    principal = parse_principal(q, exclude)
    freq = parse_frequency(q) if calc_type == "compound_interest" else None

    missing: List[str] = []
    if principal is None:
        missing.append("principal (amount in ₹)")
    if rate is None:
        missing.append("annual interest rate (%)")
    if tenure["months"] is None:
        missing.append("tenure (years or months)")
    if calc_type == "compound_interest" and freq is None:
        missing.append("compounding frequency (annually, half-yearly, quarterly, monthly or daily)")

    return {
        "calculation_type": calc_type,
        "principal": principal,
        "annual_rate_pct": rate,
        "tenure_months": tenure["months"],
        "tenure_years": tenure["years"],
        "compounding": freq,
        "missing": missing,
        "is_complete": not missing and calc_type is not None,
    }
