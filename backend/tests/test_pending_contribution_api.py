import asyncio
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


def test_decision_rejects_member_before_rpc(monkeypatch):
    async def manager(_user):
        raise HTTPException(403, "not manager")
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.decide_contribution(str(uuid4()), server.ContributionDecisionIn(decision="confirmed"), {}))
    assert exc.value.status_code == 403


def test_direct_receipt_rejects_nonmanager_before_rpc(monkeypatch):
    async def manager(_user):
        raise HTTPException(403, "not manager")
    async def rpc(*_args):
        raise AssertionError("RPC must not execute for an ordinary member")
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "db", SimpleNamespace(rpc=rpc))
    body = server.DirectContributionIn(contributor_id="member-fake", amount=20, description="QA", idempotency_key="qa")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.record_direct_contribution(body, {}))
    assert exc.value.status_code == 403


def test_notification_mark_read_scopes_to_recipient_and_family(monkeypatch):
    async def scope(_user): return "family-fake", "user-fake", {}
    calls = []
    class Events:
        async def update_one(self, filters, update):
            calls.append((filters, update))
            return SimpleNamespace(matched_count=1)
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(contribution_events=Events()))
    event_id = str(uuid4())
    assert asyncio.run(server.read_contribution_notification(event_id, {})) == {"ok": True}
    assert calls[0][0] == {"event_id": event_id, "family_id": "family-fake", "recipient_id": "user-fake"}


def test_rejection_requires_reason_and_decision_passes_actor(monkeypatch):
    async def manager(_user):
        return "family-fake", "manager-fake", {}
    calls = []
    async def rpc(name, body):
        calls.append((name, body))
        return [{"status": "confirmed"}]
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "db", SimpleNamespace(rpc=rpc))
    key = str(uuid4())
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.decide_contribution(key, server.ContributionDecisionIn(decision="rejected", reason="  "), {}))
    assert exc.value.status_code == 400
    assert calls == []
    result = asyncio.run(server.decide_contribution(key, server.ContributionDecisionIn(decision="confirmed"), {}))
    assert result["status"] == "confirmed"
    assert calls[0][0] == "decide_family_contribution"
    assert calls[0][1]["p_manager_id"] == "manager-fake"
    assert calls[0][1]["p_family_id"] == "family-fake"


@pytest.mark.parametrize("role,expected_owner", [("owner", None), ("admin", None), ("member", "user-fake")])
def test_pending_list_limits_family_and_member(monkeypatch, role, expected_owner):
    async def scope(_user):
        return "family-fake", "user-fake", {"role": role}
    class Query:
        def sort(self, *_args): return self
        async def to_list(self, _limit): return []
    class Collection:
        def find(self, filters, _projection):
            assert filters.get("contributor_id") == expected_owner
            assert filters["family_id"] == "family-fake"
            assert filters["status"] == "pending"
            return Query()
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(pending_family_contributions=Collection()))
    assert asyncio.run(server.list_pending_contributions({})) == []
