import asyncio
import os
from datetime import date

import pytest

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


class FakeDB:
    def __init__(self, tables): self.tables = tables
    def __getattr__(self, table): return FakeCollection(self.tables.get(table, []))
    async def _select(self, table, filters, _projection, sorts, limit, offset=0):
        def matches(row):
            for key, value in filters.items():
                if isinstance(value, dict):
                    actual = str(row.get(key))
                    if "$gte" in value and actual < str(value["$gte"]): return False
                    if "$lt" in value and actual >= str(value["$lt"]): return False
                elif row.get(key) != value: return False
            return True
        rows = [dict(row) for row in self.tables.get(table, []) if matches(row)]
        for field, direction in reversed(sorts): rows.sort(key=lambda row: row[field], reverse=direction < 0)
        return rows[offset:offset + limit]


class FakeQuery:
    def __init__(self, rows): self.rows = rows
    def sort(self, *_args): return self
    async def to_list(self, limit=100): return [dict(row) for row in self.rows[:limit]]


class FakeCollection:
    def __init__(self, rows): self.rows = rows
    def find(self, filters=None, *_args):
        filters = filters or {}
        def matches(row):
            for key, value in filters.items():
                if isinstance(value, dict) and "$in" in value:
                    if row.get(key) not in value["$in"]: return False
                elif row.get(key) != value: return False
            return True
        return FakeQuery([row for row in self.rows if matches(row)])


def test_personal_statement_is_private_paginated_and_pending_not_confirmed(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "local_today", lambda: date(2026, 12, 6))
    tables = {"personal_income_transactions": [
        {"family_id": "family-a", "owner_user_id": "user-a", "transaction_id": f"income-{i:04}", "occurred_on": "2026-12-01", "amount": 10, "description": "mine"} for i in range(510)
    ] + [{"family_id": "family-a", "owner_user_id": "user-b", "transaction_id": "private", "occurred_on": "2026-12-01", "amount": 999, "description": "secret"}],
        "pending_family_contributions": [{"family_id": "family-a", "contributor_id": "user-a", "contribution_id": "pending", "requested_on": "2026-11-30", "amount": 20, "description": "pending", "status": "pending"}]}
    monkeypatch.setattr(server, "db", FakeDB(tables))
    page = asyncio.run(server.personal_statement(2026, 12, offset=500, limit=20, user={}))
    assert len(page["items"]) == 11
    assert page["next_offset"] is None
    assert not any(row.get("description") == "secret" for row in page["items"])
    assert next(row for row in page["items"] if row["id"] == "pending")["status"] == "pending"


@pytest.mark.parametrize("role,expected_pending", [("member", False), ("admin", True)])
def test_family_statement_hides_private_description_and_pending_from_member(monkeypatch, role, expected_pending):
    async def scope(_): return "family-a", "user-a", {"role": role}
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "local_today", lambda: date(2026, 12, 6))
    monkeypatch.setattr(server, "db", FakeDB({
        "family_financial_movements": [{"family_id": "family-a", "movement_id": "one", "kind": "direct_family_expense", "created_by_user_id": "user-b", "occurred_on": "2026-12-03", "amount": 15, "description": "private mixed purchase"},
            {"family_id": "family-a", "movement_id": "two", "kind": "personal_to_family_transfer", "created_by_user_id": "user-b", "occurred_on": "2026-12-02", "amount": 20, "description": "private transfer"}],
        "pending_family_contributions": [{"family_id": "family-a", "contributor_id": "user-b", "contribution_id": "pending", "requested_on": "2026-12-01", "amount": 20, "description": "private pending", "status": "pending"}],
    }))
    page = asyncio.run(server.family_statement(2026, 12, offset=0, limit=50, user={}))
    assert all("private" not in row["description"] for row in page["items"])
    assert any(row["status"] == "pending" for row in page["items"]) == expected_pending


def test_family_statement_includes_paid_bills_without_double_counting_cash_expense(monkeypatch):
    async def scope(_): return "family-a", "user-a", {"role": "member"}
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "local_today", lambda: date(2026, 12, 6))
    monkeypatch.setattr(server, "load", lambda *_: asyncio.sleep(0, result=([], [
        {"category_id": "water", "name": "Água", "default_value": 140},
        {"category_id": "light", "name": "Luz", "default_value": 280},
    ], {(12, "water"): 150})))
    monkeypatch.setattr(server, "db", FakeDB({
        "categories": [
            {"family_id": "family-a", "category_id": "water", "name": "Água", "default_value": 140},
            {"family_id": "family-a", "category_id": "light", "name": "Luz", "default_value": 280},
        ],
        "family_financial_movements": [{"family_id": "family-a", "movement_id": "cash", "kind": "family_cash_expense", "category_id": "light", "occurred_on": "2026-12-02", "amount": 280}],
        "bill_payments": [
            {"family_id": "family-a", "category_id": "water", "year": 2026, "month": 12, "paid_at": "2026-12-03T12:00:00Z"},
            {"family_id": "family-a", "category_id": "light", "year": 2026, "month": 12, "paid_at": "2026-12-02T12:00:00Z"},
        ],
    }))
    page = asyncio.run(server.family_statement(2026, 12, offset=0, limit=50, user={}))
    bills = [row for row in page["items"] if row["kind"] == "bill_payment"]
    assert len(bills) == 1
    assert bills[0]["description"] == "Conta paga: Água"
    assert bills[0]["amount"] == 150
    assert not any(row["kind"] == "bill_payment" and "Luz" in row["description"] for row in page["items"])


def test_family_budget_prefers_month_entry_to_archived_recurring_default(monkeypatch):
    class Collection(FakeCollection):
        def __init__(self, rows): super().__init__(rows)
    monkeypatch.setattr(server, "db", type("DB", (), {
        "members": Collection([{"family_id": "family-a", "member_id": "member-a", "name": "Pessoa", "default_income": 3000, "order": 1}]),
        "categories": Collection([{"family_id": "family-a", "category_id": "water", "name": "Água", "kind": "fixed", "icon": "water", "default_value": 400, "order": 1}]),
        "entries": Collection([{"family_id": "family-a", "year": 2025, "month": 10, "ref_id": "water", "value": 125}]),
        "recurring_default_history": Collection([
            {"family_id": "family-a", "ref_type": "category", "ref_id": "water", "year": 2025, "month": 9, "value": 300},
            {"family_id": "family-a", "ref_type": "category", "ref_id": "water", "year": 2025, "month": 10, "value": 250},
        ]),
    })())
    members, categories, effective = asyncio.run(server.load("family-a", 2025))
    assert effective[(9, "water")] == 300
    assert effective[(10, "water")] == 125
    september = server.compute_month(9, members, categories, effective)
    october = server.compute_month(10, members, categories, effective)
    assert september["sections"]["fixed"][0]["value"] == 300
    assert october["sections"]["fixed"][0]["value"] == 125
