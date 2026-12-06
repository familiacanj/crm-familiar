import os
import sys
from datetime import date
from pathlib import Path

import pytest
from fastapi import HTTPException

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


def test_period_boundary_uses_application_local_date(monkeypatch):
    monkeypatch.setattr(server, "local_today", lambda: date(2027, 1, 1))
    with pytest.raises(HTTPException) as exc:
        server.require_open_period(2026, 12)
    assert exc.value.status_code == 403
    server.require_open_period(2027, 1)
    server.require_open_period(2027, 2)
    with pytest.raises(HTTPException) as exc:
        server.require_open_period(2027, 13)
    assert exc.value.status_code == 400
