"""Deterministic financial tools. The Assistant and the Tools page both use these functions."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..financial.common import FinancialInputError
from ..financial.compound_interest import calculate_compound_interest
from ..financial.emi import calculate_emi
from ..financial.simple_interest import calculate_simple_interest
from ..schemas.routing import CompoundInterestBody, EmiBody, SimpleInterestBody

router = APIRouter(prefix="/api/tools", tags=["tools"])


def _run(fn, *args):
    try:
        return fn(*args)
    except FinancialInputError as exc:
        raise HTTPException(422, str(exc))


@router.post("/emi")
def emi(body: EmiBody):
    return _run(calculate_emi, body.principal, body.annual_rate_pct, body.tenure_months)


@router.post("/simple-interest")
def simple_interest(body: SimpleInterestBody):
    return _run(calculate_simple_interest, body.principal, body.annual_rate_pct, body.tenure_months)


@router.post("/compound-interest")
def compound_interest(body: CompoundInterestBody):
    return _run(calculate_compound_interest, body.principal, body.annual_rate_pct, body.tenure_months,
                body.periods_per_year)
