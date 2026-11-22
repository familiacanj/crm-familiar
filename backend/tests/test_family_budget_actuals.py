"""Shared family actuals must appear in budget/report category totals once."""
import os
import sys
from pathlib import Path

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server import compute_month, family_budget_actuals


YEAR = 2026
MONTH = 11
WATER = "cat-water"
LIGHT = "cat-light"
MARKET = "cat-market"


def _categories():
    return [
        {"category_id": WATER, "name": "Água", "icon": "water", "kind": "fixed", "default_value": 155},
        {"category_id": LIGHT, "name": "Luz", "icon": "flash", "kind": "fixed", "default_value": 0},
        {"category_id": MARKET, "name": "Mercado", "icon": "cart", "kind": "variable", "default_value": 0},
    ]


def test_family_expenses_flow_to_category_actuals_without_private_rows_or_duplicates():
    movements = [
        {"kind": "cash_contribution", "amount": 2000, "occurred_on": "2026-11-05", "category_id": None},
        {"kind": "direct_family_expense", "amount": 280, "occurred_on": "2026-11-22", "category_id": LIGHT},
        {"kind": "direct_family_expense", "amount": 60, "occurred_on": "2026-11-22", "category_id": MARKET},
        {"kind": "family_cash_expense", "amount": 155, "occurred_on": "2026-11-10", "category_id": WATER},
        {"kind": "direct_family_expense", "amount": 999, "occurred_on": "2026-12-01", "category_id": LIGHT},
    ]
    paid_bills = [{"category_id": WATER, "year": YEAR, "month": MONTH}]
    actuals = family_budget_actuals(
        movements, paid_bills, _categories(), {(MONTH, WATER): 155}, YEAR,
    )

    assert actuals[(MONTH, WATER)] == 155  # cash movement + paid flag is one payment
    assert actuals[(MONTH, LIGHT)] == 280  # member-paid family expense reaches Luz
    assert actuals[(MONTH, MARKET)] == 60  # household purchase is shared
    assert (MONTH, "private") not in actuals  # private rows are never accepted here
    assert actuals[(12, LIGHT)] == 999  # annual map keeps the next month for annual reports

    month = compute_month(
        MONTH,
        [{"member_id": "member-a", "name": "Pessoa", "default_income": 2000}],
        _categories(),
        {(MONTH, WATER): 155},
        actuals,
    )
    fixed = {row["id"]: row for row in month["sections"]["fixed"]}
    variable = {row["id"]: row for row in month["sections"]["variable"]}

    assert fixed[WATER]["value"] == 155  # planned value remains separate
    assert fixed[WATER]["actual_value"] == 155
    assert fixed[LIGHT]["value"] == 0
    assert fixed[LIGHT]["actual_value"] == 280
    assert variable[MARKET]["actual_value"] == 60
    assert all(row["actual_value"] == 0 for row in month["sections"]["fixed"] if row["id"] not in {WATER, LIGHT})
    assert month["totals"]["expenses"] == 155  # planned total is unchanged
    assert month["totals"]["actual_expenses"] == 495  # 155 + 280 + 60, once each


def test_family_cash_payment_and_direct_member_payment_keep_different_cash_semantics():
    actuals = family_budget_actuals(
        [{"kind": "direct_family_expense", "amount": 280, "occurred_on": "2026-11-22", "category_id": LIGHT}],
        [], _categories(), {}, YEAR,
    )
    month = compute_month(MONTH, [], _categories(), {}, actuals)
    assert month["totals"]["actual_expenses"] == 280
    assert month["totals"]["actual_balance"] == -280
    assert actuals[(MONTH, LIGHT)] == 280

