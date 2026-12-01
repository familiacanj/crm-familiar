"""Regression coverage for saving a family budget value in one month."""
import asyncio
import os
import sys
from pathlib import Path

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import server
from supabase_db import SupabaseDB


class Memberships:
    async def find_one(self, filters, *_args):
        if filters == {"family_id": "family-a", "user_id": "owner-a"}:
            return {"family_id": "family-a", "user_id": "owner-a", "role": "owner"}
        return None


class Entries:
    def __init__(self):
        self.calls = []

    async def update_one(self, filters, update, upsert=False):
        self.calls.append((filters, update, upsert))


def test_month_only_budget_save_uses_only_existing_entry_columns(monkeypatch):
    entries = Entries()
    monkeypatch.setattr(server, "db", type("DB", (), {"family_memberships": Memberships(), "entries": entries})())

    result = asyncio.run(server.set_entry(
        server.EntryIn(year=2026, month=12, ref_type="category", ref_id="water-a", value=200),
        {"user_id": "owner-a", "family_id": "family-a"},
    ))

    assert result == {"ok": True}
    filters, update, upsert = entries.calls[0]
    assert filters == {"family_id": "family-a", "year": 2026, "month": 12, "ref_id": "water-a"}
    assert update == {"$set": {"value": 200.0, "ref_type": "category"}}
    assert upsert is True

    schema = (Path(server.__file__).resolve().parents[1] / "supabase/migrations/202610270001_crm_schema.sql").read_text(encoding="utf-8")
    entries_schema = schema.split("create table if not exists public.entries (", 1)[1].split(");", 1)[0]
    assert "updated_at" not in entries_schema


def test_entries_upsert_targets_family_month_and_reference_primary_key(monkeypatch):
    db = SupabaseDB("https://unit-test.supabase.co", "unit-test-only")
    calls = []

    async def capture_request(method, table, params=None, body=None, prefer=None):
        calls.append({"method": method, "table": table, "params": params, "body": body, "prefer": prefer})
        return []

    monkeypatch.setattr(db, "_request", capture_request)
    try:
        asyncio.run(db.entries.update_one(
            {"family_id": "family-a", "year": 2026, "month": 12, "ref_id": "water-a"},
            {"$set": {"value": 200, "ref_type": "category"}},
            upsert=True,
        ))
    finally:
        asyncio.run(db.close())

    assert calls == [{
        "method": "POST",
        "table": "entries",
        "params": [("on_conflict", "family_id,year,month,ref_id")],
        "body": {"family_id": "family-a", "year": 2026, "month": 12, "ref_id": "water-a",
                 "value": 200, "ref_type": "category"},
        "prefer": "resolution=merge-duplicates,return=representation",
    }]
