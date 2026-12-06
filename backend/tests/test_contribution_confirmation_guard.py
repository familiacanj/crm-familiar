import asyncio
import os

import pytest
from fastapi import HTTPException

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


@pytest.mark.parametrize("role", ["owner", "admin", "member"])
def test_legacy_contribution_materialization_cannot_credit_family(monkeypatch, role):
    async def scope(user):
        return "family-fake", "user-fake", {"role": role}

    class NoRpc:
        async def rpc(self, *args, **kwargs):
            raise AssertionError("legacy contribution RPC must not run")

    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "db", NoRpc())
    with pytest.raises(HTTPException) as exc:
        asyncio.run(server.materialize_family_contribution_rules(2026, 12, {}))
    assert exc.value.status_code == 403
