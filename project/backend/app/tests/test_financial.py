"""Financial tools. Reference values were computed independently (standard amortisation tables /
closed-form formulas evaluated by hand) and agree with widely published EMI calculators."""
from decimal import Decimal

import pytest

from backend.app.financial.common import FinancialInputError, inr
from backend.app.financial.compound_interest import calculate_compound_interest
from backend.app.financial.emi import calculate_emi
from backend.app.financial.parser import parse_financial_parameters
from backend.app.financial.simple_interest import calculate_simple_interest


@pytest.mark.parametrize("p,r,n,emi", [
    (500000, 10, 60, "10623.52"),
    (1000000, 9, 60, "20758.36"),
    (3200000, "8.4", 300, "25551.98"),
    (100000, 12, 12, "8884.88"),
])
def test_emi_known_values(p, r, n, emi):
    out = calculate_emi(p, r, n)
    assert out["outputs"]["monthly_emi"] == emi
    assert out["verified_by_recomputation"] is True


def test_emi_totals_consistent():
    out = calculate_emi(500000, 10, 60)
    assert out["outputs"]["total_payment"] == "637411.34"
    assert out["outputs"]["total_interest"] == "137411.34"


def test_simple_interest():
    out = calculate_simple_interest(120000, 6, 30)
    assert out["outputs"]["simple_interest"] == "18000.00"
    assert out["outputs"]["maturity_amount"] == "138000.00"


@pytest.mark.parametrize("p,r,months,m,amount", [
    (10000, 10, 24, 1, "12100.00"),
    (200000, "7.25", 60, 4, "286452.11"),
    (100000, 12, 12, 12, "112682.50"),
])
def test_compound_interest(p, r, months, m, amount):
    assert calculate_compound_interest(p, r, months, m)["outputs"]["maturity_amount"] == amount


def test_compound_interest_requires_frequency():
    with pytest.raises(FinancialInputError):
        calculate_compound_interest(10000, 10, 24, None)


@pytest.mark.parametrize("args", [(0, 10, 12), (-5, 10, 12), (1000, 0, 12), (1000, 41, 12), (1000, 10, 0),
                                  (1000, 10, 601), (1000, 10, "12.5")])
def test_emi_rejects_invalid_inputs(args):
    with pytest.raises(FinancialInputError):
        calculate_emi(*args)


def test_missing_input_raises_not_default():
    with pytest.raises(FinancialInputError):
        calculate_emi(None, 10, 12)


def test_indian_grouping():
    assert inr(Decimal("1234567.891")) == "₹12,34,567.89"
    assert inr(Decimal("999")) == "₹999.00"


@pytest.mark.parametrize("q,ctype,p,r,months", [
    ("What will be the monthly outgo on a ₹9,50,000 vehicle loan at 8.75% for 5 years?", "emi", "950000", "8.75", "60"),
    ("EMI of ₹32 lakh home loan, 8.4%, 25 years?", "emi", "3200000", "8.4", "300"),
    ("Total interest on ₹1,20,000 at 6% simple for 30 months", "simple_interest", "120000", "6", "30"),
    ("Mera loan hai 20 lakh ka 8.5% interest par 15 saal ke liye, monthly EMI kitni banegi?", "emi", "2000000", "8.5", "180"),
    ("EMI for a loan of 5,00,000 at 10 percent for 2 years 6 months", "emi", "500000", "10", "30"),
])
def test_parser(q, ctype, p, r, months):
    out = parse_financial_parameters(q)
    assert out["calculation_type"] == ctype
    assert out["principal"] == Decimal(p) and out["annual_rate_pct"] == Decimal(r)
    assert out["tenure_months"] == Decimal(months)
    assert out["is_complete"]


def test_parser_never_assumes_units_or_frequency():
    a = parse_financial_parameters("EMI for 5 lakh at 9 for 5")
    assert a["annual_rate_pct"] is None and a["tenure_months"] is None and not a["is_complete"]
    b = parse_financial_parameters("Compound interest on ₹50,000 at 8% for 30 months")
    assert b["compounding"] is None and any("compounding" in m for m in b["missing"])
    c = parse_financial_parameters("Compound interest on ₹50,000 at 8% for 30 months compounded quarterly")
    assert c["compounding"]["per_year"] == 4
