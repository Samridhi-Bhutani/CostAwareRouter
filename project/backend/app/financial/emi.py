"""Equated monthly instalment (reducing-balance amortisation).

EMI = P · r · (1 + r)^n / ((1 + r)^n − 1),  r = R / (12 × 100),  n = tenure in whole months.
For r → 0 the limit P / n would apply, but rates below 0.01% are rejected by validation.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from .common import ROUNDING_RULE, FinancialInputError, fmt, inr, money, to_decimal, validate


def calculate_emi(principal, annual_rate_pct, tenure_months) -> Dict[str, object]:
    P = to_decimal(principal, "principal")
    R = to_decimal(annual_rate_pct, "annual interest rate")
    n_dec = to_decimal(tenure_months, "tenure in months")
    validate(P, R, n_dec)
    if n_dec != n_dec.to_integral_value():
        raise FinancialInputError("EMI tenure must be a whole number of months.")
    n = int(n_dec)

    r = R / Decimal(1200)
    factor = (1 + r) ** n
    emi = P * r * factor / (factor - 1)
    total = emi * n
    interest = total - P

    return {
        "tool": "emi",
        "tool_name": "EMI Calculator",
        "inputs": {"principal_inr": fmt(P), "annual_rate_pct": fmt(R), "tenure_months": n,
                   "rate_unit": "percent per annum, monthly reducing balance", "time_unit": "months"},
        "formula": "EMI = P × r × (1 + r)^n / ((1 + r)^n − 1), where r = R / (12 × 100)",
        "substituted": f"EMI = {fmt(P)} × {fmt(r.quantize(Decimal('1e-10')))} × (1 + r)^{n} / ((1 + r)^{n} − 1)",
        "outputs": {
            "monthly_emi": str(money(emi)),
            "total_payment": str(money(total)),
            "total_interest": str(money(interest)),
            "monthly_rate": fmt(r.quantize(Decimal("1e-12"))),
            "unrounded_monthly_emi": str(emi.quantize(Decimal("1e-10"))),
        },
        "display": {
            "monthly_emi": inr(emi), "total_payment": inr(total), "total_interest": inr(interest),
        },
        "primary_value": str(money(emi)),
        "rounding_rule": ROUNDING_RULE,
        "verified_by_recomputation": _verify(P, r, n, emi),
    }


def _verify(P: Decimal, r: Decimal, n: int, emi: Decimal) -> bool:
    """Independent check: amortise the loan month by month; the balance must close to ~0."""
    balance = P
    for _ in range(n):
        balance = balance * (1 + r) - emi
    return abs(balance) < Decimal("0.01")
