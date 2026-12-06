import asyncio
import os
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


class FakeCollection:
    def __init__(self, match=False):
        self.match = match
        self.deleted = False

    async def find_one(self, query):
        return {"id": "synthetic"} if self.match else None

    async def delete_one(self, query):
        self.deleted = True

    async def delete_many(self, query):
        self.deleted = True

    async def update_many(self, query, update):
        pass


@pytest.mark.parametrize("linked", ["entries", "bill_payments", "family_financial_movements", "personal_expense_transactions", "personal_income_transactions"])
def test_category_with_linked_history_is_not_deleted(monkeypatch, linked):
    names = ["entries", "bill_payments", "family_financial_movements", "personal_expense_transactions", "personal_income_transactions", "categories"]
    db = SimpleNamespace(**{name: FakeCollection(name == linked) for name in names})
    monkeypatch.setattr(server, "db", db)
    async def manager(user):
        return {"family_id": "synthetic-family"}
    monkeypatch.setattr(server, "require_family_manager", manager)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.delete_category("synthetic-category", {}))
    assert exc.value.status_code == 409
    assert not db.categories.deleted
    assert not db.entries.deleted
    assert not db.bill_payments.deleted


def test_member_with_budget_history_is_not_deleted(monkeypatch):
    db = SimpleNamespace(entries=FakeCollection(True), members=FakeCollection(), categories=FakeCollection())
    monkeypatch.setattr(server, "db", db)
    async def manager(user):
        return {"family_id": "synthetic-family"}
    monkeypatch.setattr(server, "require_family_manager", manager)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.delete_member("synthetic-member", {}))
    assert exc.value.status_code == 409
    assert not db.members.deleted
