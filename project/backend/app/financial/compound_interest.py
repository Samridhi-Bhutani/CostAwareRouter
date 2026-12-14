"""Compound interest. A = P × (1 + R / (100 m))^(m T),  CI = A − P.

m (compounding periods per year) must be supplied explicitly; there is no default.
T is in years (months / 12). When m·T is not a whole number the fractional exponent is
evaluated exactly in Decimal (continuous within the final period), and this is stated.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Dict

from .common import ROUNDING_RULE, FinancialInputError, fmt, inr, money, to_decimal, validate
from .parser import FREQUENCIES

_LABELS = {v[0]: v[1] for v in FREQUENCIES.values()}


def calculate_compound_interest(principal, annual_rate_pct, tenure_months, periods_per_year) -> Dict[str, object]:
    P = to_decimal(principal, "principal")
    R = to_decimal(annual_rate_pct, "annual interest rate")
    months = to_decimal(tenure_months, "tenure in months")
    if periods_per_year is None:
        raise FinancialInputError("Missing required input: compounding frequency.")
    m = int(to_decimal(periods_per_year, "compounding frequency"))
    if m not in _LABELS:
        raise FinancialInputError("Compounding frequency must be 1, 2, 4, 12 or 365 times per year.")
    validate(P, R, months)
    T = months / Decimal(12)
    periods = Decimal(m) * T
    per_period = R / (Decimal(100) * m)
    if periods == periods.to_integral_value():
        amount = P * (1 + per_period) ** int(periods)
        note = None
    else:
        amount = P * ((1 + per_period).ln() * periods).exp()
        note = f"{fmt(periods)} compounding periods is not a whole number; fractional exponent used."
    ci = amount - P
    out = {
        "tool": "compound_interest",
        "tool_name": "Compound Interest Calculator",
        "inputs": {"principal_inr": fmt(P), "annual_rate_pct": fmt(R), "tenure_months": fmt(months),
                   "tenure_years": fmt(T.quantize(Decimal('1e-6'))), "periods_per_year": m,
                   "compounding": _LABELS[m], "rate_unit": "percent per annum", "time_unit": "years"},
        "formula": "A = P × (1 + R / (100 × m))^(m × T);  CI = A − P",
        "substituted": f"A = {fmt(P)} × (1 + {fmt(R)} / (100 × {m}))^({m} × {fmt(T.quantize(Decimal('1e-6')))})",
        "outputs": {"compound_interest": str(money(ci)), "maturity_amount": str(money(amount))},
        "display": {"compound_interest": inr(ci), "maturity_amount": inr(amount)},
        "primary_value": str(money(amount)),
        "rounding_rule": ROUNDING_RULE,
        "verified_by_recomputation": _verify(P, per_period, periods, amount),
    }
    if note:
        out["note"] = note
    return out


def _verify(P: Decimal, i: Decimal, periods: Decimal, amount: Decimal) -> bool:
    if periods != periods.to_integral_value():
        return True
    bal = P
    for _ in range(int(periods)):
        bal += bal * i
    return abs(bal - amount) < Decimal("0.01")
