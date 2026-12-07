import asyncio
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server
from supabase_db import _filter_params


class Query:
    def __init__(self, rows): self.rows = rows; self.order = None; self.limit = None
    def sort(self, field, direction): self.order = (field, direction); return self
    def skip(self, offset): return self
    async def to_list(self, limit=1000): self.limit = limit; return self.rows[:limit]


class Collection:
    def __init__(self, rows=None): self.rows = rows or []; self.calls = []
    def find(self, filters, projection=None):
        self.calls.append((filters, projection))
        if "family_id" in filters and filters["family_id"] not in ("family-a", None):
            return Query([])
        if filters.get("status") == "published":
            candidates = [row for row in self.rows if row.get("status") == "published" and row.get("family_id") in (None, "family-a")]
        elif "reader_user_id" in filters:
            candidates = [row for row in self.rows if row.get("reader_user_id") == filters["reader_user_id"]]
        else:
            candidates = self.rows
        return Query(candidates)
    async def find_one(self, filters, projection=None):
        self.calls.append((filters, projection))
        for row in self.rows:
            if all(row.get(key) == (None if isinstance(value, dict) else value) for key, value in filters.items()):
                return row
        return None
    async def update_one(self, filters, update, upsert=False):
        self.calls.append((filters, update, upsert))
        return SimpleNamespace(matched_count=1)


class RPCDB:
    def __init__(self): self.calls = []
    async def rpc(self, name, args):
        self.calls.append((name, args))
        return [{"announcement_id": "announcement-1", "title": args["p_title"]}]


def test_central_feed_combines_contribution_and_scoped_announcements_without_foreign_family(monkeypatch):
    async def scope(_): return "family-a", "user-a", {"role": "member"}
    async def upcoming(*_args): return {"bills": [{"category_id": "bill-1", "name": "Água", "year": 2026, "month": 12, "days_left": 0, "due_date": "2026-12-07", "value": 80, "paid": False}]}
    contributions = Collection([{"event_id": "event-1", "event_type": "confirmed", "created_at": "2026-12-07T10:00:00Z", "read_at": None}])
    announcements = Collection([
        {"announcement_id": "global-1", "family_id": None, "status": "published", "title": "Geral", "body": "Todos", "published_at": "2026-12-07T11:00:00Z"},
        {"announcement_id": "family-1", "family_id": "family-a", "status": "published", "title": "Casa", "body": "Aviso", "published_at": "2026-12-07T12:00:00Z"},
        {"announcement_id": "foreign-1", "family_id": "family-b", "status": "published", "title": "Outro", "body": "Privado", "published_at": "2026-12-07T13:00:00Z"},
    ])
    reads = Collection([{"reader_user_id": "user-a", "notification_id": "announcement:global-1", "read_at": "2026-12-07T12:01:00Z"}])
    changes = Collection([{"event_id": "change-1", "event_type": "requested", "created_at": "2026-12-07T13:00:00Z"}])
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "upcoming_bills", upcoming)
    monkeypatch.setattr(server, "db", SimpleNamespace(contribution_events=contributions, platform_announcements=announcements, notification_reads=reads, family_financial_change_events=changes))
    feed = asyncio.run(server.list_notifications({}))
    assert [row["notification_id"] for row in feed] == ["financial_change:change-1", "announcement:family-1", "announcement:global-1", "contribution:event-1", "bill_due:bill-1:2026-12"]
    assert feed[2]["read_at"] == "2026-12-07T12:01:00Z"
    assert feed[3]["kind"] == "contribution" and "idempotency" not in feed[3]["body"]
    assert feed[4]["kind"] == "bill_due" and "vence hoje" in feed[4]["body"]
    assert feed[0]["kind"] == "financial_change" and feed[0]["title"] == "Correção aguardando análise"
    assert announcements.calls[0][0]["$or"] == [{"family_id": {"$exists": False}}, {"family_id": "family-a"}]


def test_mark_read_validates_announcement_visibility_and_uses_per_user_receipt(monkeypatch):
    async def scope(_): return "family-a", "user-a", {"role": "member"}
    visible = Collection([{"announcement_id": "00000000-0000-4000-8000-000000000001", "family_id": "family-a", "status": "published"}])
    reads = Collection()
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "db", SimpleNamespace(platform_announcements=visible, notification_reads=reads))
    result = asyncio.run(server.mark_notification_read("announcement:00000000-0000-4000-8000-000000000001", {}))
    assert result == {"ok": True}
    assert reads.calls[0][0] == {"reader_user_id": "user-a", "notification_id": "announcement:00000000-0000-4000-8000-000000000001"}


def test_due_bill_read_receipt_only_accepts_currently_visible_unpaid_bill(monkeypatch):
    async def scope(_): return "family-a", "user-a", {"role": "member"}
    async def upcoming(*_args): return {"bills": [{"category_id": "bill-1", "year": 2026, "month": 12, "paid": False}]}
    reads = Collection()
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "upcoming_bills", upcoming)
    monkeypatch.setattr(server, "db", SimpleNamespace(notification_reads=reads))
    result = asyncio.run(server.mark_notification_read("bill_due:bill-1:2026-12", {}))
    assert result == {"ok": True}
    assert reads.calls[0][0] == {"reader_user_id": "user-a", "notification_id": "bill_due:bill-1:2026-12"}


def test_due_bill_read_rejects_stale_or_foreign_reminder(monkeypatch):
    async def scope(_): return "family-a", "user-a", {"role": "member"}
    async def upcoming(*_args): return {"bills": []}
    monkeypatch.setattr(server, "require_family_membership_scope", scope)
    monkeypatch.setattr(server, "upcoming_bills", upcoming)
    monkeypatch.setattr(server, "db", SimpleNamespace(notification_reads=Collection()))
    with pytest.raises(server.HTTPException) as error:
        asyncio.run(server.mark_notification_read("bill_due:foreign:2026-12", {}))
    assert error.value.status_code == 404


def test_family_announcement_calls_scoped_database_operation_as_current_manager(monkeypatch):
    async def manager(_): return "family-a", "admin-a", {"role": "admin"}
    db = RPCDB()
    monkeypatch.setattr(server, "require_family_manager_scope", manager)
    monkeypatch.setattr(server, "db", db)
    body = server.AnnouncementIn(title="  Aviso  ", body="  Reunião amanhã.  ")
    asyncio.run(server.publish_family_announcement(body, {}))
    assert db.calls == [("publish_family_announcement", {"p_family_id": "family-a", "p_actor_id": "admin-a", "p_title": "Aviso", "p_body": "Reunião amanhã."})]


def test_global_announcement_is_only_routed_through_platform_superadmin_guard(monkeypatch):
    db = RPCDB()
    monkeypatch.setattr(server, "db", db)
    body = server.AnnouncementIn(title="Geral", body="Manutenção programada")
    asyncio.run(server.publish_platform_announcement(body, {"user_id": "superadmin-1"}))
    assert db.calls[0][0] == "publish_platform_announcement"
    assert db.calls[0][1]["p_actor_id"] == "superadmin-1"


def test_postgrest_or_filter_supports_null_scope_for_global_announcements():
    assert _filter_params({"$or": [{"family_id": {"$exists": False}}, {"family_id": "family-a"}]}) == [
        ("or", "(family_id.is.null,family_id.eq.family-a)")
    ]
