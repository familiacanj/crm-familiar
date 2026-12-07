import asyncio
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


class Query:
    def __init__(self, rows): self.rows = rows
    def sort(self, *_args): return self
    def skip(self, *_args): return self
    async def to_list(self, limit=1000): return self.rows[:limit]


class Collection:
    def __init__(self, rows=None, one=None): self.rows = rows or []; self.one = one; self.calls = []
    def find(self, filters, projection=None):
        self.calls.append((filters, projection))
        return Query(self.rows)
    async def find_one(self, filters, projection=None):
        self.calls.append((filters, projection))
        return self.one
    async def update_one(self, filters, update, upsert=False):
        self.calls.append((filters, update, upsert))
        return SimpleNamespace(matched_count=1)


class RPCDB:
    def __init__(self): self.calls = []
    async def rpc(self, name, args):
        self.calls.append((name, args))
        return [{"request_id": "00000000-0000-4000-8000-000000000031", "status": "pending"}]


def test_personal_member_can_submit_only_family_share_and_reason(monkeypatch):
    async def scope(_): return "family-a", "member-a"
    db = RPCDB()
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", db)
    body = server.FamilyExpenseCorrectionRequestIn(requested_family_amount=25, reason="A família pagou parte menor.")
    result = asyncio.run(server.request_family_expense_correction("expense-1", body, {}))
    assert result["status"] == "pending"
    assert db.calls == [("request_family_expense_change", {
        "p_family_id": "family-a", "p_owner_user_id": "member-a", "p_transaction_id": "expense-1",
        "p_new_family_amount": 25, "p_reason": "A família pagou parte menor.",
    })]


def test_family_manager_queue_omits_private_transaction_description_and_personal_amount(monkeypatch):
    async def manager(_): return "family-a", "admin-a", {"role": "admin"}
    requests = Collection([{
        "request_id": "request-1", "owner_user_id": "member-a", "transaction_id": "expense-1",
        "source_family_amount": 60, "requested_family_amount": 20, "reason": "Rateio incorreto.",
        "status": "pending", "requested_at": "2026-12-07T12:00:00Z", "personal_amount": 40,
        "total_amount": 100, "description": "Private purchase detail",
    }])
    db = SimpleNamespace(
        family_financial_change_requests=requests,
        profiles=Collection([{"user_id": "member-a", "name": "Integrante"}]),
        personal_expense_transactions=Collection([{"transaction_id": "expense-1", "occurred_on": "2026-12-07", "category_id": "category-1", "description": "Private purchase detail", "personal_amount": 40}]),
        categories=Collection([{"category_id": "category-1", "name": "Água"}]),
    )
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "db", db)
    result = asyncio.run(server.list_family_expense_corrections({}))
    assert result[0]["owner_name"] == "Integrante"
    assert result[0]["category_name"] == "Água"
    assert result[0]["source_family_amount"] == 60
    assert "personal_amount" not in result[0] and "total_amount" not in result[0] and "description" not in result[0]


def test_rejecting_manager_decision_requires_reason_and_uses_family_scoped_rpc(monkeypatch):
    async def manager(_): return "family-a", "admin-a", {"role": "admin"}
    db = RPCDB()
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "db", db)
    request_id = "00000000-0000-4000-8000-000000000031"
    with pytest.raises(server.HTTPException) as error:
        body = server.FamilyExpenseCorrectionDecisionIn(decision="rejected")
        asyncio.run(server.decide_family_expense_correction(request_id, body, {}))
    assert error.value.status_code == 400
    body = server.FamilyExpenseCorrectionDecisionIn(decision="rejected", reason="Comprovante não confere.")
    asyncio.run(server.decide_family_expense_correction(request_id, body, {}))
    assert db.calls[0] == ("decide_family_expense_change", {
        "p_family_id": "family-a", "p_manager_id": "admin-a", "p_request_id": request_id,
        "p_decision": "rejected", "p_reason": "Comprovante não confere.",
    })


def test_direct_edit_of_family_linked_expense_is_blocked_before_rpc(monkeypatch):
    async def scope(_): return "family-a", "member-a"
    db = SimpleNamespace(personal_expense_transactions=Collection(one={"family_amount": 50}))
    monkeypatch.setattr(server, "require_personal_scope", scope)
    monkeypatch.setattr(server, "db", db)
    body = server.PersonalTransactionUpdateIn(description="Expense", occurred_on="2026-12-07", amount=100,
                                               scope="mixed", personal_amount=50, family_amount=50)
    with pytest.raises(server.HTTPException) as error:
        asyncio.run(server.update_personal_transaction("expense", "expense-1", body, {}))
    assert error.value.status_code == 409


def test_correction_notification_is_read_only_by_its_recipient(monkeypatch):
    async def scope(_): return "family-a", "member-a", {"role": "member"}
    events = Collection(one={"event_id": "00000000-0000-4000-8000-000000000032"})
    reads = Collection()
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(family_financial_change_events=events, notification_reads=reads))
    result = asyncio.run(server.mark_notification_read("financial_change:00000000-0000-4000-8000-000000000032", {}))
    assert result == {"ok": True}
    assert events.calls[0][0] == {"event_id": "00000000-0000-4000-8000-000000000032", "family_id": "family-a", "recipient_user_id": "member-a"}
    assert reads.calls[0][0] == {"reader_user_id": "member-a", "notification_id": "financial_change:00000000-0000-4000-8000-000000000032"}
