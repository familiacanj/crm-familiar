import asyncio
import os
from types import SimpleNamespace
from datetime import date

import pytest
os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


class Collection:
    def __init__(self, row): self.row = row; self.last_filters = None
    async def find_one(self, filters, *_args):
        self.last_filters = filters
        return self.row if all(self.row.get(key) == value for key, value in filters.items()) else None


class RPCDB:
    def __init__(self): self.calls = []
    async def rpc(self, name, args):
        self.calls.append((name, args))
        return [{"transaction_id": args["p_transaction_id"], "action": args["p_action"]}]


def test_transaction_detail_is_scoped_to_authenticated_owner(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    collection = Collection({"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a",
                            "occurred_on": date(2026, 12, 5), "description": "Privada", "amount": 99,
                            "idempotency_key": "must-not-return"})
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(personal_income_transactions=collection))
    row = asyncio.run(server.get_personal_transaction("income", "tx-1", {}))
    assert collection.last_filters == {"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a"}
    assert row["description"] == "Privada"
    assert "idempotency_key" not in row


def test_personal_expense_edit_sends_one_atomic_operation_with_owner(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    def open_period(*_): return None
    async def valid_category(*_): return None
    db = RPCDB()
    db.personal_expense_transactions = Collection({"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a", "family_amount": 0})
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "require_open_period", open_period)
    monkeypatch.setattr(server, "validate_expense_category", valid_category)
    monkeypatch.setattr(server, "db", db)
    body = server.PersonalTransactionUpdateIn(description="Compra corrigida", occurred_on=date(2026, 12, 5),
        amount=120, scope="personal", personal_amount=120, family_amount=0, category_id="cat-a")
    result = asyncio.run(server.update_personal_transaction("expense", "tx-1", body, {}))
    name, args = db.calls[0]
    assert name == "operate_personal_financial_transaction"
    assert args["p_actor_user_id"] == args["p_owner_user_id"] == "user-a"
    assert args["p_personal_amount"] == 120 and args["p_family_amount"] == 0
    assert result["action"] == "update"


def test_family_linked_expense_edit_requires_approval(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    db = RPCDB()
    db.personal_expense_transactions = Collection({"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a", "family_amount": 40})
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", db)
    body = server.PersonalTransactionUpdateIn(description="Compra corrigida", occurred_on=date(2026, 12, 5),
        amount=120, scope="mixed", personal_amount=80, family_amount=40)
    with pytest.raises(server.HTTPException) as exc:
        asyncio.run(server.update_personal_transaction("expense", "tx-1", body, {}))
    assert exc.value.status_code == 409
    assert db.calls == []


def test_expense_edit_rejects_invalid_split_before_database_call(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    def open_period(*_): return None
    async def valid_category(*_): return None
    db = RPCDB()
    db.personal_expense_transactions = Collection({"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a", "family_amount": 0})
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "require_open_period", open_period)
    monkeypatch.setattr(server, "validate_expense_category", valid_category)
    monkeypatch.setattr(server, "db", db)
    body = server.PersonalTransactionUpdateIn(description="Compra", occurred_on=date(2026, 12, 5),
        amount=120, scope="personal", personal_amount=110, family_amount=0)
    with pytest.raises(server.HTTPException) as exc:
        asyncio.run(server.update_personal_transaction("expense", "tx-1", body, {}))
    assert exc.value.status_code == 400
    assert db.calls == []


def test_transaction_delete_routes_through_owner_audited_rpc(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    db = RPCDB()
    db.personal_expense_transactions = Collection({"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a", "family_amount": 0})
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", db)
    result = asyncio.run(server.delete_personal_transaction("income", "tx-1", {}))
    name, args = db.calls[0]
    assert name == "operate_personal_financial_transaction"
    assert args["p_action"] == "delete"
    assert args["p_actor_user_id"] == "user-a"
    assert result["action"] == "delete"


def test_family_linked_expense_delete_requires_approval(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    db = RPCDB()
    db.personal_expense_transactions = Collection({"transaction_id": "tx-1", "family_id": "family-a", "owner_user_id": "user-a", "family_amount": 25})
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", db)
    with pytest.raises(server.HTTPException) as exc:
        asyncio.run(server.delete_personal_transaction("expense", "tx-1", {}))
    assert exc.value.status_code == 409
    assert db.calls == []


def test_personal_audit_is_owner_scoped_and_redacts_operational_fields(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    class Query:
        def sort(self, field, direction):
            assert (field, direction) == ("created_at", -1)
            return self
        def skip(self, offset):
            assert offset == 0
            return self
        async def to_list(self, limit):
            assert limit == 2
            return [{"audit_id": "audit-1", "family_id": "family-a", "owner_user_id": "user-a",
                     "transaction_kind": "expense", "action": "updated", "created_at": "2026-12-07T12:00:00Z",
                     "before_data": {"description": "Mercado", "scope": "mixed", "personal_amount": 50,
                                     "family_amount": 20, "idempotency_key": "secret"},
                     "after_data": None}]
    class AuditCollection:
        def find(self, filters):
            assert filters == {"family_id": "family-a", "owner_user_id": "user-a"}
            return Query()
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(personal_transaction_audit=AuditCollection()))
    result = asyncio.run(server.personal_transaction_audit(0, 1, {}))
    assert result["items"][0]["before_data"] == {
        "description": "Mercado", "scope": "mixed", "personal_amount": 50, "family_amount": 20}
    assert "idempotency_key" not in result["items"][0]["before_data"]
    assert result["next_offset"] is None


def test_month_close_route_derives_actor_and_period_from_authorized_manager(monkeypatch):
    async def manager(_): return "family-a", "admin-a", {"role": "admin"}
    class CloseDB(RPCDB):
        async def rpc(self, name, args):
            self.calls.append((name, args))
            return [{"closed": True}]
    db = CloseDB()
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "local_today", lambda: date(2026, 12, 7))
    monkeypatch.setattr(server, "db", db)
    body = server.CloseFamilyFinancialPeriodIn(year=2026, month=12)
    asyncio.run(server.close_family_financial_period(body, {}))
    name, args = db.calls[0]
    assert name == "close_family_financial_period"
    assert args == {"p_family_id": "family-a", "p_year": 2026, "p_month": 12, "p_actor_id": "admin-a"}


def test_month_close_status_marks_calendar_months_read_only(monkeypatch):
    async def manager(_): return "family-a", "admin-a", {"role": "admin"}
    db = RPCDB()
    async def rpc(name, args):
        db.calls.append((name, args))
        return [{"closed": False}]
    db.rpc = rpc
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "local_today", lambda: date(2026, 12, 7))
    monkeypatch.setattr(server, "db", db)
    result = asyncio.run(server.get_family_financial_period(2026, 11, {}))
    assert result == {"closed": True, "automatic": True}
    assert db.calls[0][0] == "get_family_financial_period_closure"

