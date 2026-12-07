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


def test_expense_edit_sends_one_atomic_operation_with_split_and_owner(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    def open_period(*_): return None
    async def valid_category(*_): return None
    db = RPCDB()
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "require_open_period", open_period)
    monkeypatch.setattr(server, "validate_expense_category", valid_category)
    monkeypatch.setattr(server, "db", db)
    body = server.PersonalTransactionUpdateIn(description="Compra corrigida", occurred_on=date(2026, 12, 5),
        amount=120, scope="mixed", personal_amount=80, family_amount=40, category_id="cat-a")
    result = asyncio.run(server.update_personal_transaction("expense", "tx-1", body, {}))
    name, args = db.calls[0]
    assert name == "operate_personal_financial_transaction"
    assert args["p_actor_user_id"] == args["p_owner_user_id"] == "user-a"
    assert args["p_personal_amount"] == 80 and args["p_family_amount"] == 40
    assert result["action"] == "update"


def test_expense_edit_rejects_invalid_split_before_database_call(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    def open_period(*_): return None
    async def valid_category(*_): return None
    db = RPCDB()
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "require_open_period", open_period)
    monkeypatch.setattr(server, "validate_expense_category", valid_category)
    monkeypatch.setattr(server, "db", db)
    body = server.PersonalTransactionUpdateIn(description="Compra", occurred_on=date(2026, 12, 5),
        amount=120, scope="mixed", personal_amount=80, family_amount=30)
    with pytest.raises(server.HTTPException) as exc:
        asyncio.run(server.update_personal_transaction("expense", "tx-1", body, {}))
    assert exc.value.status_code == 400
    assert db.calls == []


def test_transaction_delete_routes_through_owner_audited_rpc(monkeypatch):
    async def scope(_): return "family-a", "user-a"
    db = RPCDB()
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", db)
    result = asyncio.run(server.delete_personal_transaction("income", "tx-1", {}))
    name, args = db.calls[0]
    assert name == "operate_personal_financial_transaction"
    assert args["p_action"] == "delete"
    assert args["p_actor_user_id"] == "user-a"
    assert result["action"] == "delete"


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

