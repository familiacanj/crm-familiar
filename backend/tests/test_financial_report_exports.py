import asyncio
import os
from io import BytesIO
from types import SimpleNamespace

from openpyxl import load_workbook

os.environ.setdefault("SUPABASE_URL", "https://unit-test.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "unit-test-only")
import server


class Query:
    def __init__(self, rows):
        self.rows = rows

    async def to_list(self, _limit):
        return self.rows


class Collection:
    def __init__(self, rows=None, one=None):
        self.rows = rows or []
        self.one = one
        self.filters = []

    def find(self, filters, *_args):
        self.filters.append(filters)
        return Query(self.rows)

    async def find_one(self, filters, *_args):
        self.filters.append(filters)
        return self.one


async def response_bytes(response):
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode())
    return b"".join(chunks)


def test_personal_xlsx_is_owner_scoped_and_contains_monthly_actuals(monkeypatch):
    item_rows = [{"item_id": "item-a", "owner_user_id": "user-a", "name": "Salário", "kind": "income", "default_value": 1000}]
    entry_rows = [{"item_id": "item-a", "month": 1, "value": 1250}]
    items, entries = Collection(item_rows), Collection(entry_rows)
    monkeypatch.setattr(server, "require_personal_scope", lambda _user: _resolved("family-a", "user-a"))

    async def personal_year(_year, _user):
        months = [{"income": 1250 if m == 1 else 1000, "expenses": 400, "balance": 850 if m == 1 else 600} for m in range(1, 13)]
        return {"months": months, "totals": {"income": 12250, "expenses": 4800, "balance": 7450}}

    monkeypatch.setattr(server, "personal_year", personal_year)
    monkeypatch.setattr(server, "db", SimpleNamespace(personal_financial_items=items, personal_financial_entries=entries))
    user = {"family_id": "family-a", "user_id": "user-a"}
    response = asyncio.run(server.export_personal_xlsx(2026, user))
    workbook = load_workbook(BytesIO(asyncio.run(response_bytes(response))), data_only=True)
    sheet = workbook["Minhas finanças"]
    assert items.filters == [{"family_id": "family-a", "owner_user_id": "user-a"}]
    assert entries.filters == [{"family_id": "family-a", "owner_user_id": "user-a", "year": 2026}]
    assert sheet[3][0].value == "Salário"
    assert sheet[3][2].value == 1250
    assert "user-a" not in repr(list(sheet.values))
    assert response.headers["content-disposition"].endswith('minhas_financas_2026.xlsx"')


async def _resolved(family_id, user_id):
    return family_id, user_id


def test_family_xlsx_has_financial_summary_without_transaction_descriptions(monkeypatch):
    families = Collection(one={"family_id": "family-a", "name": "Casa"})
    goals = Collection()
    values = list(range(1, 13))

    async def year_table(_family_id, _year):
        return (
            [("DESPESAS VARIÁVEIS", [("Luz", values)], "TOTAL VARIÁVEIS", values)],
            [("TOTAL DESPESAS", values)], ["POSITIVO"] * 12, [0.2] * 12,
            [("DESPESAS VARIÁVEIS REALIZADAS", [("Luz", values)], "TOTAL REALIZADAS", values)],
            [("TOTAL REALIZADO", values)], [0.1] * 12,
        )

    monkeypatch.setattr(server, "year_table", year_table)
    monkeypatch.setattr(server, "db", SimpleNamespace(families=families, goals=goals))
    response = asyncio.run(server.export_xlsx(2026, "family-a", {}))
    workbook = load_workbook(BytesIO(asyncio.run(response_bytes(response))), data_only=True)
    sheet = workbook["Lançamentos"]
    cells = [value for row in sheet.iter_rows(values_only=True) for value in row if value is not None]
    assert "ORÇAMENTO DA FAMÍLIA – Casa – 2026" in cells
    assert "Luz" in cells and "Descrição privada da compra" not in cells
    assert sheet[4][13].value == sum(values)
    assert response.headers["content-disposition"].endswith('orcamento_familia_2026.xlsx"')


def test_family_pdf_html_escapes_family_and_category_names(monkeypatch):
    async def year_table(_family_id, _year):
        return ([("FIXAS", [("<script>alert(1)</script>", [0] * 12)], "TOTAL", [0] * 12)],
                [], [""] * 12, [None] * 12, [], [], [None] * 12)

    monkeypatch.setattr(server, "year_table", year_table)
    monkeypatch.setattr(server, "db", SimpleNamespace(families=Collection(one={"name": "<img src=x>"})))
    result = asyncio.run(server.export_html(2026, "family-a", {}))
    assert "&lt;img src=x&gt;" in result["html"]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in result["html"]
    assert "<script>" not in result["html"]
