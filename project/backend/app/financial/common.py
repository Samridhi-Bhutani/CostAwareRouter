"""Shared validation and formatting for the deterministic financial tools.

Units: principal in Indian rupees (₹); rate as an annual percentage (e.g. 8.5 means 8.5% p.a.);
tenure in months (whole months for EMI). Rounding: ROUND_HALF_UP to one paisa, applied to the
final displayed values only; intermediate values keep full Decimal precision.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, getcontext
from typing import Optional

getcontext().prec = 40

PAISA = Decimal("0.01")
MIN_RATE = Decimal("0.01")
MAX_RATE = Decimal("40")
MIN_MONTHS = Decimal("1")
MAX_MONTHS = Decimal("600")
MAX_PRINCIPAL = Decimal("1000000000000")    # ₹1 lakh crore: rejects obviously malformed inputs
ROUNDING_RULE = "ROUND_HALF_UP to 1 paisa, applied to final displayed values only"


class FinancialInputError(ValueError):
    """Raised for invalid tool inputs; the message is shown to the user."""


def to_decimal(value, name: str) -> Decimal:
    if value is None:
        raise FinancialInputError(f"Missing required input: {name}.")
    try:
        d = Decimal(str(value).replace(",", ""))
    except Exception as exc:   # noqa: BLE001
        raise FinancialInputError(f"{name} is not a valid number.") from exc
    if not d.is_finite():
        raise FinancialInputError(f"{name} must be a finite number.")
    return d


def validate(principal: Decimal, rate: Decimal, months: Decimal) -> None:
    if principal <= 0:
        raise FinancialInputError("Principal must be greater than zero.")
    if principal > MAX_PRINCIPAL:
        raise FinancialInputError("Principal exceeds the supported maximum (₹1,00,000 crore).")
    if rate < MIN_RATE or rate > MAX_RATE:
        raise FinancialInputError(f"Annual interest rate {rate}% is outside the supported range "
                                  f"({MIN_RATE}%–{MAX_RATE}%).")
    if months < MIN_MONTHS or months > MAX_MONTHS:
        raise FinancialInputError(f"Tenure of {months} months is outside the supported range "
                                  f"(1–600 months, i.e. up to 50 years).")


def money(d: Decimal) -> Decimal:
    return d.quantize(PAISA, rounding=ROUND_HALF_UP)


def inr(d: Decimal) -> str:
    """Formats with Indian digit grouping: ₹12,34,567.89"""
    d = money(d)
    sign = "-" if d < 0 else ""
    whole, frac = f"{abs(d):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}₹{whole}.{frac}"


def fmt(d: Optional[Decimal]) -> Optional[str]:
    return None if d is None else format(d.normalize(), "f")
