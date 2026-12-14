"""Simple interest. SI = P × R × T / 100 with T in years (T = months / 12)."""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from .common import ROUNDING_RULE, fmt, inr, money, to_decimal, validate


def calculate_simple_interest(principal, annual_rate_pct, tenure_months) -> Dict[str, object]:
    P = to_decimal(principal, "principal")
    R = to_decimal(annual_rate_pct, "annual interest rate")
    months = to_decimal(tenure_months, "tenure in months")
    validate(P, R, months)
    T = months / Decimal(12)
    si = P * R * T / Decimal(100)
    amount = P + si
    return {
        "tool": "simple_interest",
        "tool_name": "Simple Interest Calculator",
        "inputs": {"principal_inr": fmt(P), "annual_rate_pct": fmt(R), "tenure_months": fmt(months),
                   "tenure_years": fmt(T.quantize(Decimal('1e-6'))),
                   "rate_unit": "percent per annum", "time_unit": "years (months / 12)"},
        "formula": "SI = P × R × T / 100;  A = P + SI",
        "substituted": f"SI = {fmt(P)} × {fmt(R)} × {fmt(T.quantize(Decimal('1e-6')))} / 100",
        "outputs": {"simple_interest": str(money(si)), "maturity_amount": str(money(amount))},
        "display": {"simple_interest": inr(si), "maturity_amount": inr(amount)},
        "primary_value": str(money(si)),
        "rounding_rule": ROUNDING_RULE,
        "verified_by_recomputation": money(P * R * months / Decimal(1200)) == money(si),
    }
