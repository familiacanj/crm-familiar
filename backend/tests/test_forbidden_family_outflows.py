import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def test_reverse_transfer_never_calls_rpc(monkeypatch):
    async def scope(_user): return ("family-a", "member-a", {"role": "member"})
    async def forbidden_rpc(*_args): pytest.fail("A função financeira não deve ser chamada")
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(rpc=forbidden_rpc))
    body = server.FamilyTransferIn(direction="family_to_personal", amount=10, occurred_on="2026-12-06", description="teste", idempotency_key="key")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.add_personal_family_transfer(body, {"user_id": "member-a"}))
    assert exc.value.status_code == 403


def test_reimbursement_payments_never_call_rpc(monkeypatch):
    async def scope(_user): return ("family-a", "admin-a", {"role": "admin"})
    async def forbidden_rpc(*_args): pytest.fail("A função financeira não deve ser chamada")
    monkeypatch.setattr(server, "require_family_manager_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(rpc=forbidden_rpc))
    user = {"user_id": "admin-a"}
    body = server.ReimbursementPaymentIn(idempotency_key="key")
    paid = server.FamilyReimbursementPaidIn(expense_movement_id="movement", idempotency_key="key")
    for call in (server.pay_family_reimbursement("reimbursement", body, user), server.record_family_reimbursement_paid(paid, user)):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(call)
        assert exc.value.status_code == 403
