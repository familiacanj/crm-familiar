"""Authentication regressions: retained identities, concurrent startup and outages."""
import asyncio
import os
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from starlette.requests import Request

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class Profiles:
    def __init__(self, rows=(), race=None):
        self.rows = deepcopy(list(rows))
        self.race = race

    async def find_one(self, filters, *_):
        return next((dict(row) for row in self.rows if row["user_id"] == filters["user_id"]), None)

    async def insert_one(self, values):
        if self.race:
            self.rows.append(dict(self.race))
            raise server.SupabaseDBError("duplicate primary key")
        self.rows.append(dict(values))

    async def update_one(self, filters, update):
        row = next(row for row in self.rows if row["user_id"] == filters["user_id"])
        row.update(update["$set"])


def setup_auth(monkeypatch, profiles, status=200, failure=None):
    original_client = httpx.AsyncClient

    def upstream(request):
        if failure:
            raise failure("upstream unavailable", request=request)
        return httpx.Response(status, json={
            "id": "new-id", "email": "same@example.test",
            "user_metadata": {"full_name": "Google Name"},
        })

    monkeypatch.setattr(server.httpx, "AsyncClient", lambda **kw: original_client(
        transport=httpx.MockTransport(upstream), **kw,
    ))
    class Memberships:
        def find(self, filters, *_):
            assert filters == {"user_id": "new-id"}
            async def to_list(_limit):
                return []
            return SimpleNamespace(to_list=to_list)
    monkeypatch.setattr(server, "db", SimpleNamespace(profiles=profiles, family_memberships=Memberships()))
    return Request({"type": "http", "path": "/api/auth/me", "headers": [(b"authorization", b"Bearer valid-test-token")]})


def test_recreated_account_never_inherits_old_profile_or_history(monkeypatch):
    old = {"user_id": "old-id", "email": "same@example.test", "name": "Historical", "family_id": "old-family", "family_role": "owner"}
    profiles = Profiles([old])
    request = setup_auth(monkeypatch, profiles)
    user = asyncio.run(server.get_user(request))
    assert user["user_id"] == "new-id"
    assert not user.get("family_id")
    assert user["memberships"] == []
    assert profiles.rows[0] == old
    assert len(profiles.rows) == 2
    again = asyncio.run(server.get_user(request))
    assert again["user_id"] == "new-id"
    assert len(profiles.rows) == 2


def test_concurrent_profile_creation_recovers_same_id_without_resetting_name(monkeypatch):
    winner = {"user_id": "new-id", "email": "same@example.test", "name": "Chosen Name", "family_id": None}
    profiles = Profiles(race=winner)
    user = asyncio.run(server.get_user(setup_auth(monkeypatch, profiles)))
    assert user["name"] == "Chosen Name"
    assert len(profiles.rows) == 1


def test_failed_insert_does_not_recover_different_identity_by_email(monkeypatch):
    profiles = Profiles(race={"user_id": "old-id", "email": "same@example.test"})
    request = setup_auth(monkeypatch, profiles)
    with pytest.raises(server.SupabaseDBError):
        asyncio.run(server.get_user(request))


@pytest.mark.parametrize("status", [429, 500, 503, 526])
def test_upstream_outage_does_not_invalidate_session(monkeypatch, status):
    profiles = Profiles()
    request = setup_auth(monkeypatch, profiles, status=status)
    with pytest.raises(HTTPException) as error:
        asyncio.run(server.get_user(request))
    assert error.value.status_code == 503
    assert profiles.rows == []


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ReadTimeout])
def test_network_and_tls_errors_are_recoverable(monkeypatch, failure):
    request = setup_auth(monkeypatch, Profiles(), failure=failure)
    with pytest.raises(HTTPException) as error:
        asyncio.run(server.get_user(request))
    assert error.value.status_code == 503


def test_invalid_session_stays_unauthorized(monkeypatch):
    request = setup_auth(monkeypatch, Profiles(), status=401)
    with pytest.raises(HTTPException) as error:
        asyncio.run(server.get_user(request))
    assert error.value.status_code == 401
