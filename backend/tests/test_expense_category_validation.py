import asyncio
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


@pytest.mark.parametrize("category_id,kind,allowed", [
    (None, None, True), ("fixed", "fixed", True), ("variable", "variable", True),
    ("income", "income_extra", False), ("other-family", None, False),
])
def test_expense_category_is_optional_and_scoped(monkeypatch, category_id, kind, allowed):
    class Categories:
        async def find_one(self, filters, projection):
            assert filters["family_id"] == "family-a"
            return {"kind": kind} if kind else None

    monkeypatch.setattr(server.db, "categories", Categories())
    if allowed:
        asyncio.run(server.validate_expense_category("family-a", category_id))
    else:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(server.validate_expense_category("family-a", category_id))
        assert exc.value.status_code == 400
