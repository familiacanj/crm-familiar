from fastapi import FastAPI, APIRouter, HTTPException, Request, Depends, Query
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
import os
import logging
import random
import hashlib
import hmac
import base64
import json
import secrets
import string
import uuid
import httpx
from pathlib import Path
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List, Literal
from datetime import date, datetime, timezone, timedelta
from urllib.parse import quote, urlencode, urlsplit, urlunsplit, parse_qsl

from supabase_db import SupabaseDB, SupabaseDBError

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", SUPABASE_SERVICE_ROLE_KEY)
CRM_PUBLIC_URL = os.environ.get("CRM_PUBLIC_URL", "https://crm-familiar-web.vercel.app").rstrip("/")
db = SupabaseDB(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

app = FastAPI()


@app.get("/health", include_in_schema=False)
@app.head("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}


api_router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


def local_today() -> date:
    # São Paulo has used UTC-03:00 year-round since 2019; this avoids a Windows tzdata dependency.
    return datetime.now(timezone(timedelta(hours=-3))).date()


def require_open_period(year: int, month: int) -> None:
    if not 1 <= month <= 12 or not 2000 <= year <= 2200:
        raise HTTPException(400, "Período inválido.")
    today = local_today()
    if (year, month) < (today.year, today.month):
        raise HTTPException(403, "O mês está encerrado e não pode ser alterado.")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def invite_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


NOID = {"_id": 0}

# ---------------------------------------------------------------- seed data
SEED_CATEGORIES = [
    ("income_extra", "Outras rendas (extra, 13º...)", "gift"),
    ("fixed", "Aluguel / Financiamento", "home-city"),
    ("fixed", "Condomínio", "office-building"),
    ("fixed", "Água", "water"),
    ("fixed", "Luz", "flash"),
    ("fixed", "Gás", "fire"),
    ("fixed", "Internet / Celular", "wifi"),
    ("fixed", "IPTU", "file-document"),
    ("fixed", "IPVA", "car"),
    ("fixed", "Seguro (casa/carro)", "shield-check"),
    ("fixed", "Plano de saúde", "hospital-box"),
    ("fixed", "Escola / Creche", "school"),
    ("fixed", "Assinaturas (streaming etc.)", "television-play"),
    ("variable", "Cartão de crédito", "credit-card"),
    ("variable", "Mercado", "cart"),
    ("variable", "Combustível / Transporte", "gas-station"),
    ("variable", "Farmácia", "pill"),
    ("variable", "Lazer / Restaurantes", "party-popper"),
    ("variable", "Manutenção casa/carro", "wrench"),
    ("variable", "Outros gastos", "dots-horizontal-circle"),
]


# ---------------------------------------------------------------- models
class FamilyCreate(BaseModel):
    name: str


class FamilyJoin(BaseModel):
    code: str


class InviteAccept(BaseModel):
    display_name: Optional[str] = Field(default=None, max_length=80)


class ProfileUpdate(BaseModel):
    model_config = {"extra": "forbid"}
    display_name: str = Field(min_length=1, max_length=80)
    date_of_birth: Optional[date] = None
    relationship: Optional[str] = Field(default=None, max_length=80)
    report_sharing_authorized: Optional[bool] = None

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Digite um nome de exibição.")
        return normalized

    @field_validator("date_of_birth")
    @classmethod
    def validate_birth_date(cls, value: Optional[date]) -> Optional[date]:
        if value and (value < date(1900, 1, 1) or value > local_today()):
            raise ValueError("Confira sua data de nascimento.")
        return value

    @field_validator("relationship")
    @classmethod
    def normalize_relationship(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class MemberIn(BaseModel):
    name: str
    color: str = "#3B825C"
    default_income: float = 0
    relationship: Optional[str] = Field(default=None, max_length=80)

    @field_validator("relationship")
    @classmethod
    def normalize_relationship(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class CategoryIn(BaseModel):
    name: str
    kind: Literal["income_extra", "fixed", "variable"]
    icon: str = "tag"
    default_value: float = 0
    member_id: Optional[str] = None  # who this expense belongs to (e.g. credit card owner)
    due_day: Optional[int] = None  # day of month the bill is due (1-31)


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    icon: Optional[str] = None
    default_value: Optional[float] = None
    member_id: Optional[str] = None  # "" clears the owner
    due_day: Optional[int] = None  # 0 clears the due day


class PaidIn(BaseModel):
    category_id: str
    year: int
    month: int
    paid: bool


class GoalIn(BaseModel):
    name: str
    icon: str = "airplane"
    target: float


class DepositIn(BaseModel):
    year: int
    month: int
    amount: Optional[float] = None  # None removes the deposit of that month


class EntryIn(BaseModel):
    year: int
    month: int
    ref_type: Literal["member", "category"]
    ref_id: str
    value: Optional[float] = None  # None removes override/entry
    apply_all: bool = False  # set as default monthly value (members / fixed)


class PersonalItemIn(BaseModel):
    kind: Literal["income", "fixed", "variable"]
    name: str = Field(min_length=1, max_length=100)
    icon: str = Field(default="tag", max_length=80)
    default_value: float = Field(default=0, ge=0, le=1_000_000_000)

    @field_validator("name")
    @classmethod
    def normalize_personal_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe o nome do item.")
        return value


class PersonalEntryIn(BaseModel):
    year: int = Field(ge=2000, le=2200)
    month: int = Field(ge=1, le=12)
    value: float = Field(ge=0, le=1_000_000_000)


class PersonalExpenseIn(BaseModel):
    scope: Literal["personal", "family", "mixed"]
    description: str = Field(min_length=1, max_length=240)
    occurred_on: date
    total_amount: float = Field(gt=0, le=1_000_000_000)
    personal_amount: float = Field(ge=0, le=1_000_000_000)
    family_amount: float = Field(ge=0, le=1_000_000_000)
    category_id: Optional[str] = None
    idempotency_key: str = Field(min_length=1, max_length=160)

    @field_validator("description", "idempotency_key")
    @classmethod
    def normalize_expense_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a descrição e a chave do lançamento.")
        return value

    @model_validator(mode="after")
    def validate_expense_split(self):
        if round(self.personal_amount + self.family_amount, 2) != round(self.total_amount, 2):
            raise ValueError("As partes pessoal e familiar precisam somar o valor total.")
        if self.scope == "personal" and (self.personal_amount != self.total_amount or self.family_amount != 0):
            raise ValueError("A despesa pessoal deve ficar integralmente no orçamento pessoal.")
        if self.scope == "family" and (self.family_amount != self.total_amount or self.personal_amount != 0):
            raise ValueError("A despesa familiar deve ficar integralmente no orçamento da família.")
        if self.scope == "mixed" and (self.personal_amount <= 0 or self.family_amount <= 0):
            raise ValueError("Informe uma parte positiva para cada orçamento.")
        return self


class PersonalIncomeIn(BaseModel):
    amount: float = Field(gt=0, le=1_000_000_000)
    occurred_on: date
    description: str = Field(min_length=1, max_length=240)
    category_id: Optional[str] = None
    idempotency_key: str = Field(min_length=1, max_length=160)

    @field_validator("description", "idempotency_key")
    @classmethod
    def normalize_income_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe a descrição e a chave do lançamento.")
        return normalized


class PersonalTransactionUpdateIn(BaseModel):
    description: str = Field(min_length=1, max_length=240)
    occurred_on: date
    amount: float = Field(gt=0, le=1_000_000_000)
    category_id: Optional[str] = None
    scope: Literal["personal", "family", "mixed"] = "personal"
    personal_amount: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)
    family_amount: Optional[float] = Field(default=None, ge=0, le=1_000_000_000)

    @field_validator("description")
    @classmethod
    def normalize_transaction_description(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe a descrição do lançamento.")
        return normalized


class FamilyExpenseCorrectionRequestIn(BaseModel):
    requested_family_amount: float = Field(ge=0, le=1_000_000_000)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_correction_reason(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe o motivo da correção.")
        return normalized


class FamilyExpenseCorrectionDecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_decision_reason(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value else None


class CloseFamilyFinancialPeriodIn(BaseModel):
    year: int = Field(ge=2000, le=2200)
    month: int = Field(ge=1, le=12)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=10000)

    @field_validator("title", "body")
    @classmethod
    def normalize_announcement_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Preencha o título e o comunicado.")
        return normalized


class ReportPasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class ReportRecoveryPasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)
    recovery_nonce: str = Field(min_length=32, max_length=160)


class FamilyCashExpenseIn(BaseModel):
    amount: float = Field(gt=0, le=1_000_000_000)
    occurred_on: date
    description: str = Field(min_length=1, max_length=240)
    category_id: Optional[str] = None
    idempotency_key: str = Field(min_length=1, max_length=160)

    @field_validator("description", "idempotency_key")
    @classmethod
    def normalize_cash_expense_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe a descrição e a chave da despesa.")
        return normalized


class MinorGuardianIn(BaseModel):
    guardian_user_id: str = Field(min_length=1, max_length=160)


class FamilyMovementIn(BaseModel):
    kind: Literal["cash_contribution", "direct_family_expense"]
    amount: float = Field(gt=0, le=1_000_000_000)
    occurred_on: date
    description: str = Field(min_length=1, max_length=240)
    idempotency_key: str = Field(min_length=1, max_length=160)
    category_id: Optional[str] = None

    @field_validator("description", "idempotency_key")
    @classmethod
    def normalize_movement_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe os dados da movimentação.")
        return normalized


class FamilyTransferIn(BaseModel):
    direction: Literal["personal_to_family", "family_to_personal"]
    amount: float = Field(gt=0, le=1_000_000_000)
    occurred_on: date
    description: str = Field(min_length=1, max_length=240)
    idempotency_key: str = Field(min_length=1, max_length=160)

    @field_validator("description", "idempotency_key")
    @classmethod
    def normalize_transfer_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe os dados da transferência.")
        return normalized


class ContributionDecisionIn(BaseModel):
    decision: Literal["confirmed", "rejected"]
    reason: Optional[str] = Field(default=None, max_length=240)


class DirectContributionIn(BaseModel):
    contributor_id: str = Field(min_length=1, max_length=160)
    amount: float = Field(gt=0, le=1_000_000_000)
    description: str = Field(min_length=1, max_length=240)
    idempotency_key: str = Field(min_length=1, max_length=150)
    pending_id: Optional[uuid.UUID] = None


class ContributionRuleIn(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    amount: float = Field(gt=0, le=1_000_000_000)
    day_of_month: int = Field(ge=1, le=31)
    idempotency_key: str = Field(min_length=1, max_length=160)
    active: bool = True

    @field_validator("label", "idempotency_key")
    @classmethod
    def normalize_contribution_label(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe o nome da contribuição.")
        return normalized


class ReimbursementPaymentIn(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=160)


class FamilyReimbursementPaidIn(BaseModel):
    expense_movement_id: str = Field(min_length=1, max_length=160)
    idempotency_key: str = Field(min_length=1, max_length=160)

    @field_validator("expense_movement_id", "idempotency_key")
    @classmethod
    def normalize_paid_reimbursement_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Informe a despesa e a chave do reembolso.")
        return value

    @field_validator("idempotency_key")
    @classmethod
    def normalize_payment_key(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Informe a chave da operação.")
        return normalized


# ---------------------------------------------------------------- auth
async def get_user(request: Request) -> dict:
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        raise HTTPException(401, "Não autenticado")

    try:
        async with httpx.AsyncClient(timeout=20) as hc:
            response = await hc.get(
                f"{SUPABASE_URL}/auth/v1/user",
                headers={
                    "apikey": SUPABASE_PUBLISHABLE_KEY,
                    "Authorization": f"Bearer {token}",
                },
            )
    except httpx.RequestError:
        raise HTTPException(503, "A autenticação está temporariamente indisponível. Tente novamente.") from None
    if response.status_code == 429 or response.status_code >= 500:
        # An upstream outage (including Cloudflare 526) is not an invalid session.
        # Returning 401 would make the frontend sign out a valid user.
        raise HTTPException(503, "A autenticação está temporariamente indisponível. Tente novamente.")
    if response.status_code != 200:
        raise HTTPException(401, "Sessão inválida")

    auth_user = response.json()
    user_id = auth_user.get("id")
    email = auth_user.get("email")
    if not user_id or not email:
        raise HTTPException(401, "Usuário inválido")

    metadata = auth_user.get("user_metadata") or {}
    profile = await db.profiles.find_one({"user_id": user_id}, NOID)
    google_name = metadata.get("full_name") or metadata.get("name") or email.split("@", 1)[0]
    values = {
        "user_id": user_id,
        "email": email,
        "google_name": google_name,
        "picture": metadata.get("avatar_url") or metadata.get("picture"),
    }
    if profile:
        # `profiles.name` is legacy account data; family-visible names are
        # stored on each family_memberships row and must never be reset from
        # Google metadata during a later login.
        if not str(profile.get("name") or "").strip():
            values["name"] = google_name
        await db.profiles.update_one({"user_id": user_id}, {"$set": values})
        profile.update(values)
    else:
        values["name"] = google_name
        try:
            await db.profiles.insert_one(values)
            profile = values
        except SupabaseDBError:
            # INITIAL_SESSION and SIGNED_IN can load /auth/me concurrently.
            # Recover only the same authenticated identity, never by email:
            # an old profile may retain this address after Auth account removal.
            profile = await db.profiles.find_one({"user_id": user_id}, NOID)
            if not profile:
                raise
    memberships = await db.family_memberships.find({"user_id": user_id}, NOID).to_list(100)
    profile["memberships"] = memberships
    active_membership = next((m for m in memberships if m["family_id"] == profile.get("family_id")), None)
    if active_membership:
        profile["family_role"] = active_membership["role"]
        profile["name"] = active_membership.get("display_name") or profile.get("name") or google_name
        profile["date_of_birth"] = active_membership.get("date_of_birth")
        profile["relationship"] = active_membership.get("relationship")
        profile["report_sharing_authorized"] = bool(active_membership.get("report_sharing_authorized"))
        profile["profile_completion_required"] = bool(active_membership.get("profile_completion_required"))
    else:
        profile["name"] = profile.get("name") or google_name
        profile["date_of_birth"] = None
        profile["relationship"] = None
        profile["report_sharing_authorized"] = False
        profile["profile_completion_required"] = False
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        profile["auth_time"] = int(json.loads(base64.urlsafe_b64decode(payload)).get("auth_time", 0))
    except (ValueError, TypeError, IndexError, json.JSONDecodeError):
        profile["auth_time"] = 0

    if profile["profile_completion_required"] and not profile_completion_route_allowed(request.url.path):
        raise HTTPException(403, "Complete seu perfil para acessar o CRM Familiar.")
    return profile


PROFILE_COMPLETION_ALLOWED_PATHS = {
    "/api/auth/me",
    "/api/auth/access",
    "/api/auth/profile",
    "/api/auth/profile/photo",
}


def profile_completion_route_allowed(path: str) -> bool:
    """Keep incomplete invitees on the profile flow at the API boundary."""
    return path in PROFILE_COMPLETION_ALLOWED_PATHS


async def get_family_id(user: dict = Depends(get_user)) -> str:
    if not user.get("family_id"):
        raise HTTPException(400, "Você ainda não faz parte de uma família")
    return user["family_id"]


@api_router.get("/auth/me")
async def auth_me(user: dict = Depends(get_user)):
    user = dict(user)
    if user.get("profile_photo_path"):
        user["picture"] = await db.create_signed_url("family-member-photos", user["profile_photo_path"], 3600)
    user.pop("profile_photo_path", None)
    user["family_name"] = None
    if user.get("family_id"):
        family = await db.families.find_one({"family_id": user["family_id"]}, {"name": 1})
        user["family_name"] = family.get("name") if family else None
    user["is_superadmin"] = await platform_superadmin_flag(user["user_id"])
    user["age"] = calculate_age(user["date_of_birth"]) if user.get("date_of_birth") else None
    user.pop("created_at", None)
    return user


@api_router.patch("/auth/profile")
async def update_own_profile(body: ProfileUpdate, user: dict = Depends(get_user)):
    family_id = user.get("family_id")
    if not family_id:
        raise HTTPException(400, "Você ainda não faz parte de uma família.")
    membership = await db.family_memberships.find_one({"family_id": family_id, "user_id": user["user_id"]})
    if not membership:
        raise HTTPException(403, "Sua conta não está vinculada a esta família.")
    existing = await db.family_memberships.find_one({"family_id": family_id, "user_id": user["user_id"]}, NOID)
    if not existing:
        raise HTTPException(403, "Sua conta não está vinculada a esta família.")
    updates = {"display_name": body.display_name}
    if "date_of_birth" in body.model_fields_set:
        existing_birth_date = existing.get("date_of_birth")
        if existing_birth_date and body.date_of_birth is None:
            raise HTTPException(400, "A data de nascimento não pode ser removida.")
        if existing_birth_date and body.date_of_birth:
            if calculate_age(existing_birth_date) < 18 and calculate_age(body.date_of_birth) >= 18:
                raise HTTPException(403, "A data de nascimento não pode alterar um perfil de menor para adulto.")
        updates["date_of_birth"] = body.date_of_birth.isoformat() if body.date_of_birth else None
        if body.date_of_birth and calculate_age(body.date_of_birth) < 18:
            updates["report_sharing_authorized"] = False
    if "relationship" in body.model_fields_set:
        updates["relationship"] = body.relationship

    effective_birth_date = updates.get("date_of_birth", existing.get("date_of_birth"))
    effective_relationship = updates.get("relationship", existing.get("relationship"))
    completion_required = bool(existing.get("profile_completion_required"))
    if completion_required:
        if not effective_birth_date or not effective_relationship:
            raise HTTPException(400, "Informe sua data de nascimento e seu parentesco para concluir o cadastro.")
        updates["profile_completion_required"] = False

    if body.report_sharing_authorized is not None:
        birth_date = effective_birth_date
        if not birth_date or calculate_age(birth_date) < 18:
            if body.report_sharing_authorized:
                raise HTTPException(400, "A autorização de relatórios está disponível somente para adultos.")
            updates["report_sharing_authorized"] = False
        else:
            updates["report_sharing_authorized"] = body.report_sharing_authorized
    result = await db.family_memberships.update_one(
        {"family_id": family_id, "user_id": user["user_id"]}, {"$set": updates}
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Perfil da família não encontrado.")
    old_authorized = bool(existing.get("report_sharing_authorized"))
    next_authorized = bool(updates.get("report_sharing_authorized", old_authorized))
    if old_authorized != next_authorized:
        await db.family_report_access_audit.insert_one({
            "family_id": family_id,
            "actor_user_id": user["user_id"],
            "subject_user_id": user["user_id"],
            "action": "adult_reports_granted" if next_authorized else "adult_reports_revoked",
            "created_at": now(),
        })
    if effective_birth_date:
        await db.family_minor_guardians.update_many(
            {"family_id": family_id, "minor_user_id": user["user_id"]},
            {"$set": {"minor_birth_date": effective_birth_date}},
        )
    return {"display_name": body.display_name}


def calculate_age(birth_date: date | str, as_of: date | None = None) -> int:
    if isinstance(birth_date, str):
        birth_date = date.fromisoformat(birth_date)
    today = as_of or local_today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


REPORT_PASSWORD_PBKDF2_ROUNDS = 310_000
REPORT_SESSION_TTL_SECONDS = 10 * 60


def _report_session_key() -> bytes:
    return hmac.new(SUPABASE_SERVICE_ROLE_KEY.encode(), b"crm-report-session-v1", hashlib.sha256).digest()


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def issue_report_session(user: dict) -> str:
    payload = _base64url(json.dumps({
        "uid": user["user_id"], "family": user["family_id"],
        "exp": int(now().timestamp()) + REPORT_SESSION_TTL_SECONDS,
    }, separators=(",", ":")).encode())
    signature = _base64url(hmac.new(_report_session_key(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def verify_report_session(token: str, user: dict) -> bool:
    try:
        payload, signature = token.split(".", 1)
        expected = _base64url(hmac.new(_report_session_key(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return False
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
        return claims.get("uid") == user.get("user_id") and claims.get("family") == user.get("family_id") and int(claims.get("exp", 0)) > int(now().timestamp())
    except (ValueError, TypeError, json.JSONDecodeError):
        return False


async def require_report_session(request: Request, user: dict = Depends(get_user)) -> dict:
    token = request.headers.get("X-Report-Session", "")
    if not token or not verify_report_session(token, user):
        raise HTTPException(423, "Desbloqueie os relatórios para continuar.")
    return user


def hash_report_password(password: str) -> tuple[str, str]:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, REPORT_PASSWORD_PBKDF2_ROUNDS)
    return _base64url(salt), _base64url(derived)


def verify_report_password(password: str, salt_text: str, expected_hash: str) -> bool:
    try:
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(expected_hash + "=" * (-len(expected_hash) % 4))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, REPORT_PASSWORD_PBKDF2_ROUNDS)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


@api_router.get("/reports/password/status")
async def report_password_status(user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    saved = await db.user_report_passwords.find_one({"user_id": user_id}, {"user_id": 1})
    return {"configured": bool(saved)}


@api_router.post("/reports/password")
async def create_report_password(body: ReportPasswordIn, user: dict = Depends(get_user)):
    _, user_id = await require_personal_scope(user)
    if body.password.strip() != body.password or len(body.password) < 8:
        raise HTTPException(400, "Use uma senha de relatórios com pelo menos 8 caracteres.")
    if await db.user_report_passwords.find_one({"user_id": user_id}, {"user_id": 1}):
        raise HTTPException(409, "A senha de relatórios já foi criada. Use a senha atual ou recupere pelo e-mail.")
    salt, password_hash = hash_report_password(body.password)
    await db.user_report_passwords.insert_one({
        "user_id": user_id, "password_salt": salt, "password_hash": password_hash,
        "updated_at": now(),
    })
    return {"report_session": issue_report_session(user)}


@api_router.post("/reports/password/verify")
async def verify_report_password_route(body: ReportPasswordIn, user: dict = Depends(get_user)):
    _, user_id = await require_personal_scope(user)
    recent_since = (now() - timedelta(minutes=15)).isoformat()
    attempts = await db.user_report_password_attempts.find({
        "user_id": user_id, "occurred_at": {"$gte": recent_since}, "succeeded": False,
    }, {"attempt_id": 1}).to_list(10)
    if len(attempts) >= 5:
        raise HTTPException(429, "Muitas tentativas. Aguarde 15 minutos ou recupere pelo e-mail.")
    credential = await db.user_report_passwords.find_one({"user_id": user_id}, NOID)
    valid = bool(credential and verify_report_password(body.password, credential["password_salt"], credential["password_hash"]))
    await db.user_report_password_attempts.insert_one({
        "user_id": user_id, "succeeded": valid, "occurred_at": now(),
    })
    if not valid:
        raise HTTPException(401, "Senha de relatórios incorreta.")
    return {"report_session": issue_report_session(user)}


@api_router.post("/reports/password/recovery-email")
async def send_report_password_recovery(user: dict = Depends(get_user)):
    _, user_id = await require_personal_scope(user)
    if not await db.user_report_passwords.find_one({"user_id": user_id}, {"user_id": 1}):
        return {"message": "Se a senha estiver configurada, enviaremos instruções para o e-mail cadastrado."}
    redirect_url = os.environ.get("REPORT_RECOVERY_REDIRECT_URL", "")
    if not redirect_url or not user.get("email"):
        raise HTTPException(503, "A recuperação por e-mail ainda não está configurada neste ambiente.")
    recovery_nonce = secrets.token_urlsafe(32)
    parsed_redirect = urlsplit(redirect_url)
    recovery_redirect = urlunsplit((
        parsed_redirect.scheme, parsed_redirect.netloc, parsed_redirect.path,
        urlencode(parse_qsl(parsed_redirect.query, keep_blank_values=True) + [("report_recovery", recovery_nonce)]),
        parsed_redirect.fragment,
    ))
    await db.user_report_password_recovery.update_one(
        {"user_id": user_id},
        {"$set": {"user_id": user_id, "token_hash": invite_token_hash(recovery_nonce),
                  "expires_at": now() + timedelta(minutes=30), "used_at": None, "created_at": now()}},
        upsert=True,
    )
    async with httpx.AsyncClient(timeout=20) as hc:
        response = await hc.post(
            f"{SUPABASE_URL}/auth/v1/recover",
            params={"redirect_to": recovery_redirect},
            headers={"apikey": SUPABASE_PUBLISHABLE_KEY, "Content-Type": "application/json"},
            json={"email": user["email"]},
        )
    if response.status_code >= 400:
        logger.warning("Report recovery email request failed with status %s", response.status_code)
    return {"message": "Se o e-mail estiver configurado para receber mensagens, enviaremos instruções para recuperar a senha."}


@api_router.post("/reports/password/recovery-reset")
async def reset_report_password(body: ReportRecoveryPasswordIn, user: dict = Depends(get_user)):
    _, user_id = await require_personal_scope(user)
    auth_time = int(user.get("auth_time") or 0)
    if not auth_time or int(now().timestamp()) - auth_time > 10 * 60:
        raise HTTPException(403, "Confirme sua identidade pelo link enviado ao e-mail e tente novamente.")
    recovery = await db.user_report_password_recovery.find_one({
        "user_id": user_id, "token_hash": invite_token_hash(body.recovery_nonce),
        "used_at": None, "expires_at": {"$gt": now().isoformat()},
    }, NOID)
    if not recovery:
        raise HTTPException(403, "O link de recuperação expirou ou já foi usado. Solicite outro pelo e-mail.")
    salt, password_hash = hash_report_password(body.password)
    await db.user_report_passwords.update_one(
        {"user_id": user_id},
        {"$set": {"user_id": user_id, "password_salt": salt, "password_hash": password_hash, "updated_at": now()}},
        upsert=True,
    )
    await db.user_report_password_recovery.update_one(
        {"user_id": user_id, "token_hash": recovery["token_hash"], "used_at": None},
        {"$set": {"used_at": now()}},
    )
    return {"report_session": issue_report_session(user)}


@api_router.get("/family/minor-guardians/options")
async def minor_guardian_options(user: dict = Depends(get_user)):
    family_id, _, membership = await require_family_membership_scope(user)
    if membership.get("role") != "owner":
        raise HTTPException(403, "Somente o proprietário pode designar responsáveis por menores.")
    members = await db.family_memberships.find({"family_id": family_id}, NOID).to_list(200)
    minors, adults = [], []
    for member in members:
        birth = member.get("date_of_birth")
        if not birth:
            continue
        age = calculate_age(birth)
        profile = await db.profiles.find_one({"user_id": member["user_id"]}, {"name": 1})
        person = {"user_id": member["user_id"], "name": member.get("display_name") or (profile or {}).get("name") or "Integrante"}
        if age < 18:
            minors.append(person)
        else:
            adults.append(person)
    return {"minors": minors, "adults": adults}


@api_router.get("/family/minors/guardians")
async def list_minor_guardians(user: dict = Depends(get_user)):
    family_id, _, membership = await require_family_membership_scope(user)
    if membership.get("role") != "owner":
        raise HTTPException(403, "Somente o proprietário pode administrar responsáveis por menores.")
    rows = await db.family_minor_guardians.find({"family_id": family_id}, NOID).to_list(500)
    members = await db.family_memberships.find({"family_id": family_id}, NOID).to_list(200)
    by_id = {row["user_id"]: row for row in members}
    result = []
    for row in rows:
        minor = by_id.get(row["minor_user_id"], {})
        guardian = by_id.get(row["guardian_user_id"], {})
        minor_profile = await db.profiles.find_one({"user_id": row["minor_user_id"]}, {"name": 1})
        guardian_profile = await db.profiles.find_one({"user_id": row["guardian_user_id"]}, {"name": 1})
        result.append({"minor_user_id": row["minor_user_id"],
                       "minor_name": minor.get("display_name") or (minor_profile or {}).get("name") or "Integrante",
                       "guardian_user_id": row["guardian_user_id"],
                       "guardian_name": guardian.get("display_name") or (guardian_profile or {}).get("name") or "Integrante"})
    return result


@api_router.post("/family/minors/{minor_user_id}/guardians")
async def grant_minor_guardian(minor_user_id: str, body: MinorGuardianIn, user: dict = Depends(get_user)):
    family_id, actor_id, membership = await require_family_membership_scope(user)
    if membership.get("role") != "owner":
        raise HTTPException(403, "Somente o proprietário pode designar responsáveis por menores.")
    minor = await db.family_memberships.find_one({"family_id": family_id, "user_id": minor_user_id}, NOID)
    guardian = await db.family_memberships.find_one({"family_id": family_id, "user_id": body.guardian_user_id}, NOID)
    if not minor or not guardian:
        raise HTTPException(404, "Integrante não encontrado nesta família.")
    if minor_user_id == body.guardian_user_id:
        raise HTTPException(400, "O integrante não pode ser o próprio responsável.")
    minor_birth = minor.get("date_of_birth")
    guardian_birth = guardian.get("date_of_birth")
    if not minor_birth or calculate_age(minor_birth) >= 18:
        raise HTTPException(400, "A autorização é somente para integrantes menores de 18 anos.")
    if not guardian_birth or calculate_age(guardian_birth) < 18:
        raise HTTPException(400, "O responsável designado precisa ter 18 anos ou mais.")
    key = {"family_id": family_id, "minor_user_id": minor_user_id, "guardian_user_id": body.guardian_user_id}
    await db.family_minor_guardians.update_one(key, {"$set": {**key, "granted_by_user_id": actor_id, "minor_birth_date": minor_birth}}, upsert=True)
    await db.family_report_access_audit.insert_one({
        "family_id": family_id, "actor_user_id": actor_id, "subject_user_id": minor_user_id,
        "related_user_id": body.guardian_user_id, "action": "minor_guardian_granted", "created_at": now(),
    })
    return {"ok": True}


@api_router.delete("/family/minors/{minor_user_id}/guardians/{guardian_user_id}")
async def revoke_minor_guardian(minor_user_id: str, guardian_user_id: str, user: dict = Depends(get_user)):
    family_id, actor_id, membership = await require_family_membership_scope(user)
    if membership.get("role") != "owner":
        raise HTTPException(403, "Somente o proprietário pode revogar responsáveis por menores.")
    key = {"family_id": family_id, "minor_user_id": minor_user_id, "guardian_user_id": guardian_user_id}
    if not await db.family_minor_guardians.find_one(key, NOID):
        raise HTTPException(404, "Responsável não encontrado.")
    await db.family_report_access_audit.insert_one({
        "family_id": family_id, "actor_user_id": actor_id, "subject_user_id": minor_user_id,
        "related_user_id": guardian_user_id, "action": "minor_guardian_revoked", "created_at": now(),
    })
    await db.family_minor_guardians.delete_one(key)
    return {"ok": True}


async def platform_superadmin_flag(user_id: str) -> bool:
    """Best-effort UI hint. Admin endpoints perform their own fail-closed check."""
    try:
        grant = await db.platform_superadmins.find_one({"user_id": user_id}, {"role": 1})
        return bool(grant and grant.get("role") == "superadmin")
    except Exception as exc:
        # The additive migration may not yet be installed in this environment.
        logger.warning("Platform-admin grant lookup unavailable (%s)", type(exc).__name__)
        return False


async def require_platform_superadmin(user: dict = Depends(get_user)) -> dict:
    """Authorize solely from the verified JWT subject and server-side grant."""
    try:
        grant = await db.platform_superadmins.find_one({"user_id": user["user_id"]}, {"role": 1})
    except Exception as exc:
        logger.error("Platform-admin authorization store unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "A área administrativa ainda não está configurada.")
    if not grant or grant.get("role") != "superadmin":
        raise HTTPException(403, "Acesso restrito ao Superadministrador da plataforma.")
    return user


async def record_platform_admin_audit(
    actor_user_id: str,
    action: str,
    *,
    target_family_id: str | None = None,
    details: dict | None = None,
) -> None:
    try:
        await db.platform_admin_audit.insert_one({
            "actor_user_id": actor_user_id,
            "action": action,
            "target_family_id": target_family_id,
            "details": details or {},
            "created_at": now(),
        })
    except Exception as exc:
        logger.error("Platform-admin audit write failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Não foi possível registrar a auditoria administrativa.")


@api_router.get("/platform-admin/overview")
async def platform_admin_overview(user: dict = Depends(require_platform_superadmin)):
    try:
        rows = await db.rpc("platform_admin_overview")
    except Exception as exc:
        logger.error("Platform-admin overview query failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Não foi possível consultar os indicadores administrativos.")
    if not rows:
        raise HTTPException(503, "Os indicadores administrativos ainda não estão disponíveis.")
    data = rows[0]
    await record_platform_admin_audit(
        user["user_id"], "platform.dashboard.viewed",
        details={"family_count": data.get("families_count", 0), "user_count": data.get("users_count", 0)},
    )
    return {"status": "available", **data}


@api_router.get("/platform-admin/families")
async def platform_admin_families(
    q: str | None = Query(default=None, max_length=80),
    page: int = Query(default=1, ge=1, le=100000),
    per_page: int = Query(default=25, ge=1, le=100),
    user: dict = Depends(require_platform_superadmin),
):
    query = (q or "").strip() or None
    try:
        items = await db.rpc("platform_admin_list_families", {
            "p_limit": per_page,
            "p_offset": (page - 1) * per_page,
            "p_query": query,
        })
    except Exception as exc:
        logger.error("Platform-admin family list query failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Não foi possível consultar as famílias.")
    # The RPC returns only administrative metadata; it never reads finance tables.
    await record_platform_admin_audit(
        user["user_id"], "platform.families.listed",
        details={"page": page, "per_page": per_page, "query_used": bool(query), "returned": len(items)},
    )
    return {"items": items, "page": page, "per_page": per_page, "has_more": len(items) == per_page}


@api_router.get("/platform-admin/audit")
async def platform_admin_audit(user: dict = Depends(require_platform_superadmin)):
    try:
        rows = await db.platform_admin_audit.find({}, {
            "audit_id": 1, "actor_user_id": 1, "action": 1,
            "target_family_id": 1, "details": 1, "created_at": 1,
        }).sort("created_at", -1).to_list(50)
    except Exception as exc:
        logger.error("Platform-admin audit read failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Não foi possível consultar a auditoria.")
    await record_platform_admin_audit(user["user_id"], "platform.audit.viewed", details={"returned": len(rows)})
    return {"items": rows}


@api_router.post("/platform-admin/announcements")
async def publish_platform_announcement(body: AnnouncementIn, user: dict = Depends(require_platform_superadmin)):
    rows = await db.rpc("publish_platform_announcement", {
        "p_actor_id": user["user_id"], "p_title": body.title, "p_body": body.body,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível publicar o comunicado geral.")
    return rows[0]


@api_router.post("/auth/access")
async def record_foreground_access(user: dict = Depends(get_user)):
    """Record a deliberate app foreground event, never background refresh traffic."""
    family_id = user.get("family_id")
    if not family_id:
        return {"ok": True}
    await db.family_memberships.update_one(
        {"family_id": family_id, "user_id": user["user_id"]},
        {"$set": {"last_access_at": now()}},
    )
    return {"ok": True}


@api_router.post("/auth/logout")
async def auth_logout(request: Request):
    # Supabase Auth owns token revocation and the client signs out there.
    return {"ok": True}


# ---------------------------------------------------------------- family
def make_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no O/0/I/1
    return "".join(random.choice(alphabet) for _ in range(6))


CARD_PREFIX = "Cartão de crédito – "


async def seed_family(family_id: str, owner_name: str, owner_user_id: str | None = None):
    # A newly created family starts with one real person: its authenticated owner.
    # Other people are added only when the owner chooses to add them.
    owner_member = {
        "member_id": new_id("mem"),
        "family_id": family_id,
        "name": owner_name.strip() or "Responsável",
        "color": "#3B825C",
        "default_income": 0.0,
        "linked_user_id": owner_user_id,
        "order": 0,
        "created_at": now(),
    }
    members = [owner_member]
    await db.members.insert_many(members)
    await db.categories.insert_many([
        {"category_id": new_id("cat"), "family_id": family_id, "kind": k, "name": n, "icon": ic,
         "default_value": 0.0, "order": i, "created_at": now(),
         "member_id": owner_member["member_id"] if n == "Cartão de crédito" else None}
        for i, (k, n, ic) in enumerate(SEED_CATEGORIES)
    ])


async def link_card_owners():
    """Existing families: link 'Cartão de crédito – X' categories to member X."""
    async for c in db.categories.find({"member_id": {"$exists": False}, "name": {"$regex": f"^{CARD_PREFIX}"}}):
        m = await db.members.find_one({"family_id": c["family_id"], "name": c["name"][len(CARD_PREFIX):]})
        await db.categories.update_one({"category_id": c["category_id"]}, {"$set": {"member_id": m["member_id"] if m else None}})


@api_router.post("/family")
async def create_family(body: FamilyCreate, user: dict = Depends(get_user)):
    if user.get("family_id") or user.get("memberships"):
        raise HTTPException(400, "Você já faz parte de uma família")
    code = make_code()
    while await db.families.find_one({"invite_code": code}):
        code = make_code()
    family_id = new_id("fam")
    await db.families.insert_one({"family_id": family_id, "name": body.name.strip() or "Minha Família",
                                  "invite_code": code, "owner_user_id": user["user_id"], "created_at": now()})
    await seed_family(family_id, user["name"], user["user_id"])
    await db.users.update_one(
        {"user_id": user["user_id"]},
        {"$set": {"family_id": family_id, "family_role": "owner"}},
    )
    await db.family_memberships.insert_one({"family_id": family_id, "user_id": user["user_id"], "role": "owner", "joined_at": now(), "last_access_at": None})
    return await family_info(family_id, user["user_id"])


@api_router.post("/family/join")
async def join_family(body: FamilyJoin, user: dict = Depends(get_user)):
    fam = await db.families.find_one({"invite_code": body.code.strip().upper()}, NOID)
    if not fam:
        raise HTTPException(404, "Código não encontrado")
    if user.get("family_role") in {"owner", "admin"}:
        raise HTTPException(409, "Proprietários e administradores não podem entrar em outra família.")
    if any(m.get("role") in {"owner", "admin"} for m in user.get("memberships", [])):
        raise HTTPException(409, "Sua conta tem um perfil de proprietário ou administrador.")
    existing = await db.family_memberships.find_one({"family_id": fam["family_id"], "user_id": user["user_id"]})
    if not existing:
        await db.family_memberships.insert_one({"family_id": fam["family_id"], "user_id": user["user_id"], "role": "member", "joined_at": now(), "last_access_at": None})
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"family_id": fam["family_id"], "family_role": "member"}})
    return await family_info(fam["family_id"], user["user_id"])


def _invite_error(invitation: dict | None) -> None:
    if not invitation:
        raise HTTPException(404, "Convite inválido.")
    if invitation.get("cancelled_at"):
        raise HTTPException(410, "Este convite foi cancelado.")
    if invitation.get("used_at"):
        raise HTTPException(410, "Este convite já foi utilizado.")
    expires_at = invitation.get("expires_at")
    if expires_at and datetime.fromisoformat(str(expires_at).replace("Z", "+00:00")) <= now():
        raise HTTPException(410, "Este convite expirou.")


async def require_family_manager(user: dict = Depends(get_user)) -> dict:
    if not user.get("family_id"):
        raise HTTPException(400, "Você ainda não faz parte de uma família.")
    membership = await db.family_memberships.find_one({"family_id": user["family_id"], "user_id": user["user_id"]})
    if not membership or membership.get("role") not in {"owner", "admin"}:
        raise HTTPException(403, "Somente o proprietário ou administradores podem convidar integrantes.")
    user["family_role"] = membership["role"]
    return user


@api_router.get("/family/invites/{token}")
async def preview_family_invite(token: str):
    if not token or len(token) > 256:
        raise HTTPException(404, "Convite inválido.")
    invitation = await db.family_invites.find_one({"token_hash": invite_token_hash(token)}, NOID)
    _invite_error(invitation)
    family = await db.families.find_one({"family_id": invitation["family_id"]}, {"_id": 0, "name": 1})
    if not family:
        raise HTTPException(404, "Convite inválido.")
    return {"family_name": family["name"], "expires_at": invitation["expires_at"], "valid": True}


@api_router.post("/family/invites")
async def create_family_invite(user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    for _ in range(3):
        raw_token = secrets.token_urlsafe(32)
        token_hash = invite_token_hash(raw_token)
        try:
            await db.family_invites.insert_one({
                "invite_id": new_id("inv"),
                "family_id": user["family_id"],
                "token_hash": token_hash,
                "created_by": user["user_id"],
                "created_at": now(),
                "expires_at": now() + timedelta(hours=24),
            })
            break
        except SupabaseDBError:
            if _ == 2:
                raise HTTPException(500, "Não foi possível gerar o convite agora.")
    else:
        raise HTTPException(500, "Não foi possível gerar o convite agora.")

    return {
        "invite_url": f"{CRM_PUBLIC_URL}/invite?token={quote(raw_token, safe='')}"
    }


@api_router.post("/family/invites/{token}/accept")
async def accept_family_invite(token: str, body: InviteAccept, user: dict = Depends(get_user)):
    if not token or len(token) > 256:
        raise HTTPException(404, "Convite inválido.")
    try:
        result = await db.rpc("accept_family_invite", {
            "p_token_hash": invite_token_hash(token),
            "p_user_id": user["user_id"],
            "p_display_name": body.display_name,
        })
    except SupabaseDBError as exc:
        detail = str(exc)
        codes = {
            "invite_invalid": (404, "Convite inválido."),
            "invite_cancelled": (410, "Este convite foi cancelado."),
            "invite_used": (410, "Este convite já foi utilizado."),
            "invite_expired": (410, "Este convite expirou."),
            "user_invalid": (401, "Não foi possível identificar sua conta."),
            "user_already_member": (409, "Você já participa desta família."),
            "user_already_family": (409, "Você já participa de outra família."),
            "user_elevated_cannot_join": (409, "Proprietários e administradores não podem aceitar convites para outra família."),
        }
        for code, (status, message) in codes.items():
            if code in detail:
                raise HTTPException(status, message)
        logger.exception("Family invite acceptance failed")
        raise HTTPException(500, "Não foi possível aceitar o convite agora.")

    family_id = result[0].get("family_id") if result else None
    if not family_id:
        raise HTTPException(500, "Não foi possível concluir o convite agora.")
    return await family_info(family_id, user["user_id"])


@api_router.post("/family/invites/{invite_id}/cancel")
async def cancel_family_invite(invite_id: str, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    result = await db.family_invites.update_one(
        {"invite_id": invite_id, "family_id": user["family_id"], "used_at": None, "cancelled_at": None},
        {"$set": {"cancelled_at": now()}},
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Convite não encontrado ou já encerrado.")
    return {"ok": True}


async def family_info(family_id: str, viewer_user_id: str | None = None) -> dict:
    fam = await db.families.find_one(
        {"family_id": family_id},
        {"_id": 0, "created_at": 0, "invite_code": 0, "owner_user_id": 0},
    )
    memberships = await db.family_memberships.find({"family_id": family_id}, NOID).to_list(100)
    membership_by_user = {m["user_id"]: m for m in memberships}
    viewer_role = membership_by_user.get(viewer_user_id, {}).get("role")
    members = await db.members.find({"family_id": family_id}, {"_id": 0, "created_at": 0}).sort("order", 1).to_list(100)
    member_by_user = {m.get("linked_user_id"): m for m in members if m.get("linked_user_id")}
    profiles = await db.users.find({"user_id": {"$in": list(membership_by_user)}}, NOID).to_list(100) if membership_by_user else []
    users = [{
        "user_id": p["user_id"], "name": membership_by_user[p["user_id"]].get("display_name") or p.get("name"), "email": p.get("email"),
        "picture": p.get("picture"), "family_role": membership_by_user[p["user_id"]]["role"],
        "relationship": membership_by_user[p["user_id"]].get("relationship"),
        "financial_member_id": member_by_user.get(p["user_id"], {}).get("member_id"),
        "financial_member_name": member_by_user.get(p["user_id"], {}).get("name"),
        **({"last_access_at": membership_by_user[p["user_id"]].get("last_access_at")} if viewer_role in {"owner", "admin"} else {}),
    } for p in profiles]
    for app_user, profile in zip(users, profiles):
        if profile.get("profile_photo_path"):
            app_user["picture"] = await db.create_signed_url("family-member-photos", profile["profile_photo_path"], 3600)
    await attach_member_photos(members)
    return {**fam, "users": users, "members": members}


async def attach_member_photos(members: list[dict]) -> None:
    for member in members:
        if member.get("photo_path"):
            member["photo_url"] = await db.create_signed_url("family-member-photos", member["photo_path"], 3600)
        member.pop("photo_path", None)


@api_router.get("/families/mine")
async def my_families(user: dict = Depends(get_user)):
    memberships = await db.family_memberships.find({"user_id": user["user_id"]}, NOID).to_list(100)
    family_ids = [m["family_id"] for m in memberships]
    families = await db.families.find({"family_id": {"$in": family_ids}}, NOID).to_list(100) if family_ids else []
    by_id = {f["family_id"]: f for f in families}
    return [{"family_id": m["family_id"], "name": by_id[m["family_id"]]["name"], "role": m["role"],
             "active": m["family_id"] == user.get("family_id")} for m in memberships if m["family_id"] in by_id]


@api_router.post("/family/switch/{family_id}")
async def switch_family(family_id: str, user: dict = Depends(get_user)):
    membership = await db.family_memberships.find_one({"family_id": family_id, "user_id": user["user_id"]})
    if not membership:
        raise HTTPException(403, "Sua conta não está vinculada a essa família.")
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"family_id": family_id, "family_role": membership["role"]}})
    return await family_info(family_id, user["user_id"])


class FamilyRoleIn(BaseModel):
    role: Literal["admin", "member"]


@api_router.put("/family/users/{target_user_id}/role")
async def update_family_role(target_user_id: str, body: FamilyRoleIn, user: dict = Depends(get_user)):
    if not user.get("family_id"):
        raise HTTPException(400, "Você ainda não faz parte de uma família.")
    try:
        await db.rpc("set_family_member_role", {
            "p_family_id": user["family_id"], "p_actor_user_id": user["user_id"],
            "p_target_user_id": target_user_id, "p_role": body.role,
        })
    except SupabaseDBError as exc:
        detail = str(exc)
        if "role_owner_required" in detail:
            raise HTTPException(403, "Somente o proprietário pode alterar perfis.")
        if "target_not_member" in detail:
            raise HTTPException(404, "Integrante não encontrado.")
        if "owner_role_immutable" in detail:
            raise HTTPException(409, "O perfil do proprietário não pode ser alterado.")
        if "multi_family_admin_forbidden" in detail:
            raise HTTPException(409, "Este integrante participa de mais de uma família. Encerre os outros vínculos antes de promover a administrador.")
        if "role_invalid" in detail:
            raise HTTPException(400, "Perfil inválido.")
        raise HTTPException(500, "Não foi possível atualizar o perfil agora.")
    return await family_info(user["family_id"], user["user_id"])


@api_router.get("/family")
async def get_family(family_id: str = Depends(get_family_id), user: dict = Depends(get_user)):
    return await family_info(family_id, user["user_id"])


@api_router.post("/family/leave")
async def leave_family(user: dict = Depends(get_user)):
    if not user.get("family_id"):
        return {"ok": True}
    membership = await db.family_memberships.find_one({"family_id": user["family_id"], "user_id": user["user_id"]})
    if membership and membership.get("role") == "owner":
        raise HTTPException(409, "O proprietário não pode sair da família. Transfira a propriedade antes.")
    await db.family_memberships.delete_one({"family_id": user["family_id"], "user_id": user["user_id"]})
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": {"family_id": None, "family_role": "member"}})
    return {"ok": True}


# ---------------------------------------------------------------- members
@api_router.post("/members")
async def add_member(body: MemberIn, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    family_id = user["family_id"]
    count = await db.members.count_documents({"family_id": family_id})
    doc = {"member_id": new_id("mem"), "family_id": family_id, "name": body.name.strip(), "color": body.color,
           "default_income": max(body.default_income, 0), "relationship": body.relationship,
           "order": count, "created_at": now()}
    await db.members.insert_one(doc)
    doc.pop("_id", None)
    doc.pop("created_at", None)
    return doc


@api_router.put("/members/{member_id}")
async def update_member(member_id: str, body: MemberIn, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    family_id = user["family_id"]
    res = await db.members.update_one({"member_id": member_id, "family_id": family_id},
                                      {"$set": {"name": body.name.strip(), "color": body.color,
                                                "default_income": max(body.default_income, 0),
                                                "relationship": body.relationship}})
    if res.matched_count == 0:
        raise HTTPException(404, "Membro não encontrado")
    updated = await db.members.find_one({"member_id": member_id, "family_id": family_id}, {"_id": 0, "created_at": 0})
    if updated.get("photo_path"):
        updated["photo_url"] = await db.create_signed_url("family-member-photos", updated["photo_path"], 3600)
    updated.pop("photo_path", None)
    return updated


@api_router.delete("/members/{member_id}")
async def delete_member(member_id: str, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    family_id = user["family_id"]
    if await db.entries.find_one({"family_id": family_id, "ref_type": "member", "ref_id": member_id}):
        raise HTTPException(409, "Esta pessoa possui histórico financeiro e não pode ser excluída.")
    await db.members.delete_one({"member_id": member_id, "family_id": family_id})
    await db.entries.delete_many({"family_id": family_id, "ref_id": member_id})
    await db.categories.update_many({"family_id": family_id, "member_id": member_id}, {"$set": {"member_id": None}})
    return {"ok": True}


@api_router.post("/members/{member_id}/link-self")
async def link_member_to_self(member_id: str, user: dict = Depends(get_user)):
    # Linking a financial person to an app account is a family-management
    # action. Members cannot claim another person's budget identity.
    user = await require_family_manager(user)
    family_id = user.get("family_id")
    if not family_id or not await db.family_memberships.find_one({"family_id": family_id, "user_id": user["user_id"]}):
        raise HTTPException(403, "Sua conta não tem acesso a esta família.")
    member = await db.members.find_one({"member_id": member_id, "family_id": family_id})
    if not member:
        raise HTTPException(404, "Pessoa do orçamento não encontrada.")
    if member.get("linked_user_id") and member["linked_user_id"] != user["user_id"]:
        raise HTTPException(409, "Esta pessoa já está vinculada a outra conta.")
    existing = await db.members.find_one({"family_id": family_id, "linked_user_id": user["user_id"]})
    if existing and existing["member_id"] != member_id:
        raise HTTPException(409, "Sua conta já está vinculada a outra pessoa do orçamento.")
    await db.members.update_one({"member_id": member_id, "family_id": family_id}, {"$set": {"linked_user_id": user["user_id"]}})
    return {"ok": True}


PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
PHOTO_MAX_BYTES = 5 * 1024 * 1024


def _validate_image_signature(content_type: str, content: bytes) -> bool:
    if content_type == "image/jpeg":
        return content.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False


async def require_member_photo_manager(member_id: str, user: dict) -> tuple[str, dict]:
    family_id = user.get("family_id")
    membership = await db.family_memberships.find_one({"family_id": family_id, "user_id": user["user_id"]}) if family_id else None
    if not membership or membership.get("role") not in {"owner", "admin"}:
        raise HTTPException(403, "Somente o proprietário ou administrador pode alterar fotografias.")
    member = await db.members.find_one({"member_id": member_id, "family_id": family_id})
    if not member:
        raise HTTPException(404, "Pessoa do orçamento não encontrada.")
    return family_id, member


@api_router.post("/members/{member_id}/photo")
async def upload_member_photo(member_id: str, request: Request, user: dict = Depends(get_user)):
    family_id, member = await require_member_photo_manager(member_id, user)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].lower().strip()
    if content_type not in PHOTO_TYPES:
        raise HTTPException(415, "Use uma imagem JPG, PNG ou WebP.")
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > PHOTO_MAX_BYTES:
                raise HTTPException(413, "A imagem deve ter no máximo 5 MB.")
        except ValueError:
            raise HTTPException(400, "Tamanho de imagem inválido.")
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > PHOTO_MAX_BYTES:
            raise HTTPException(413, "A imagem deve ter até 5 MB.")
    content = bytes(content)
    if not content:
        raise HTTPException(400, "Selecione uma fotografia.")
    if not _validate_image_signature(content_type, content):
        raise HTTPException(415, "O arquivo não corresponde a uma imagem válida.")
    path = f"{family_id}/{member_id}/{uuid.uuid4().hex}.{PHOTO_TYPES[content_type]}"
    try:
        await db.upload_private_object("family-member-photos", path, content, content_type)
        await db.members.update_one({"member_id": member_id, "family_id": family_id}, {"$set": {"photo_path": path}})
        old_path = member.get("photo_path")
        if old_path:
            await db.delete_private_object("family-member-photos", old_path)
        photo_url = await db.create_signed_url("family-member-photos", path, 3600)
    except SupabaseDBError:
        logger.exception("Member photo storage operation failed")
        raise HTTPException(502, "Não foi possível salvar a fotografia agora.")
    return {"photo_url": photo_url}


@api_router.delete("/members/{member_id}/photo")
async def remove_member_photo(member_id: str, user: dict = Depends(get_user)):
    family_id, member = await require_member_photo_manager(member_id, user)
    path = member.get("photo_path")
    if path:
        try:
            await db.delete_private_object("family-member-photos", path)
        except SupabaseDBError:
            logger.exception("Member photo removal failed")
            raise HTTPException(502, "Não foi possível remover a fotografia agora.")
    await db.members.update_one({"member_id": member_id, "family_id": family_id}, {"$set": {"photo_path": None}})
    return {"ok": True}


@api_router.post("/auth/profile/photo")
async def upload_own_profile_photo(request: Request, user: dict = Depends(get_user)):
    family_id = user.get("family_id")
    if not family_id or not await db.family_memberships.find_one({"family_id": family_id, "user_id": user["user_id"]}):
        raise HTTPException(403, "Sua conta não está vinculada a uma família ativa.")
    content_type = request.headers.get("content-type", "").split(";", 1)[0].lower().strip()
    if content_type not in PHOTO_TYPES:
        raise HTTPException(415, "Use uma imagem JPG, PNG ou WebP.")
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > PHOTO_MAX_BYTES:
            raise HTTPException(413, "A imagem deve ter no máximo 5 MB.")
    content = bytes(content)
    if not content or not _validate_image_signature(content_type, content):
        raise HTTPException(415, "O arquivo não corresponde a uma imagem JPG, PNG ou WebP válida.")
    path = f"profiles/{user['user_id']}/{uuid.uuid4().hex}.{PHOTO_TYPES[content_type]}"
    old_path = user.get("profile_photo_path")
    try:
        await db.upload_private_object("family-member-photos", path, content, content_type)
        updated = await db.profiles.update_one({"user_id": user["user_id"]}, {"$set": {"profile_photo_path": path}})
        if updated.matched_count == 0:
            await db.delete_private_object("family-member-photos", path)
            raise HTTPException(404, "Perfil não encontrado.")
        if old_path:
            await db.delete_private_object("family-member-photos", old_path)
        photo_url = await db.create_signed_url("family-member-photos", path, 3600)
    except HTTPException:
        raise
    except SupabaseDBError:
        logger.exception("Own profile photo storage operation failed")
        raise HTTPException(502, "Não foi possível salvar sua fotografia agora.")
    return {"photo_url": photo_url}


@api_router.delete("/auth/profile/photo")
async def remove_own_profile_photo(user: dict = Depends(get_user)):
    path = user.get("profile_photo_path")
    if path:
        try:
            await db.delete_private_object("family-member-photos", path)
        except SupabaseDBError:
            logger.exception("Own profile photo removal failed")
            raise HTTPException(502, "Não foi possível remover sua fotografia agora.")
    result = await db.profiles.update_one({"user_id": user["user_id"]}, {"$set": {"profile_photo_path": None}})
    if result.matched_count == 0:
        raise HTTPException(404, "Perfil não encontrado.")
    return {"ok": True}


# ---------------------------------------------------------------- categories
@api_router.get("/categories")
async def list_categories(family_id: str = Depends(get_family_id)):
    return await db.categories.find({"family_id": family_id}, {"_id": 0, "created_at": 0}).sort("order", 1).to_list(500)


@api_router.post("/categories")
async def add_category(body: CategoryIn, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    family_id = user["family_id"]
    last = await db.categories.find({"family_id": family_id}).sort("order", -1).to_list(1)
    doc = {"category_id": new_id("cat"), "family_id": family_id, "kind": body.kind, "name": body.name.strip(),
           "icon": body.icon, "default_value": max(body.default_value, 0) if body.kind == "fixed" else 0.0,
           "member_id": body.member_id or None,
           "due_day": body.due_day if body.due_day and 1 <= body.due_day <= 31 else None,
           "order": (last[0]["order"] + 1) if last else 0, "created_at": now()}
    await db.categories.insert_one(doc)
    doc.pop("_id", None)
    doc.pop("created_at", None)
    return doc


@api_router.put("/categories/{category_id}")
async def update_category(category_id: str, body: CategoryUpdate, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    family_id = user["family_id"]
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "member_id" in upd:
        upd["member_id"] = upd["member_id"] or None
    if "due_day" in upd:
        upd["due_day"] = upd["due_day"] if 1 <= upd["due_day"] <= 31 else None
    if upd:
        res = await db.categories.update_one({"category_id": category_id, "family_id": family_id}, {"$set": upd})
        if res.matched_count == 0:
            raise HTTPException(404, "Conta não encontrada")
    return await db.categories.find_one({"category_id": category_id}, {"_id": 0, "created_at": 0})


@api_router.delete("/categories/{category_id}")
async def delete_category(category_id: str, user: dict = Depends(get_user)):
    user = await require_family_manager(user)
    family_id = user["family_id"]
    references = (
        (db.entries, {"family_id": family_id, "ref_type": "category", "ref_id": category_id}),
        (db.bill_payments, {"family_id": family_id, "category_id": category_id}),
        (db.family_financial_movements, {"family_id": family_id, "category_id": category_id}),
        (db.personal_expense_transactions, {"family_id": family_id, "category_id": category_id}),
        (db.personal_income_transactions, {"family_id": family_id, "category_id": category_id}),
    )
    for collection, key in references:
        if await collection.find_one(key):
            raise HTTPException(409, "Esta categoria possui histórico financeiro e não pode ser excluída.")
    await db.categories.delete_one({"category_id": category_id, "family_id": family_id})
    await db.entries.delete_many({"family_id": family_id, "ref_id": category_id})
    await db.bill_payments.delete_many({"family_id": family_id, "category_id": category_id})
    return {"ok": True}


# ---------------------------------------------------------------- bills due
@api_router.get("/bills/upcoming")
async def upcoming_bills(date: str, days: int = 7, family_id: str = Depends(get_family_id)):
    """Bills due between `date` (client's today, YYYY-MM-DD) and date+days, plus unpaid overdue bills of this month."""
    import calendar
    try:
        today = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "Data inválida")
    cats = await db.categories.find({"family_id": family_id, "due_day": {"$gte": 1}}, NOID).to_list(500)
    end = today + timedelta(days=max(0, min(days, 31)))
    months = sorted({(today.year, today.month), (end.year, end.month)})
    paid = {(p["category_id"], p["year"], p["month"]) for p in await db.bill_payments.find(
        {"family_id": family_id, "$or": [{"year": y, "month": m} for y, m in months]}, NOID).to_list(1000)}
    bills = []
    for y, m in months:
        members, all_cats, emap = await load(family_id, y)
        r = compute_month(m, members, all_cats, emap)
        values = {row["id"]: row["value"] for row in r["sections"]["fixed"] + r["sections"]["variable"] + r["sections"]["income"]}
        last = calendar.monthrange(y, m)[1]
        for c in cats:
            due = today.replace(year=y, month=m, day=min(c["due_day"], last))
            is_paid = (c["category_id"], y, m) in paid
            if due > end or (due < today and (is_paid or (y, m) != (today.year, today.month))):
                continue
            bills.append({"category_id": c["category_id"], "name": c["name"], "icon": c["icon"], "kind": c["kind"],
                          "year": y, "month": m, "due_date": due.isoformat(), "days_left": (due - today).days,
                          "value": values.get(c["category_id"], 0.0), "paid": is_paid})
    bills.sort(key=lambda b: (b["paid"], b["due_date"]))
    return {"has_due_days": bool(cats), "bills": bills}


@api_router.put("/bills/paid")
async def set_bill_paid(body: PaidIn, user: dict = Depends(get_user)):
    family_id, _, _ = await require_family_manager_scope(user)
    require_open_period(body.year, body.month)
    if not await db.categories.find_one({"category_id": body.category_id, "family_id": family_id}):
        raise HTTPException(404, "Conta não encontrada")
    key = {"family_id": family_id, "category_id": body.category_id, "year": body.year, "month": body.month}
    if body.paid:
        day_start = date(body.year, body.month, 1)
        day_end = date(body.year + (body.month == 12), 1 if body.month == 12 else body.month + 1, 1)
        already_registered = await db.family_financial_movements.find_one({
            "family_id": family_id, "category_id": body.category_id,
            "kind": "family_cash_expense", "occurred_on": {"$gte": day_start, "$lt": day_end},
        }, {"movement_id": 1})
        if already_registered:
            raise HTTPException(409, "Esta despesa já foi registrada como saída do caixa familiar.")
        await db.bill_payments.update_one(key, {"$set": {"paid_at": now()}}, upsert=True)
    else:
        await db.bill_payments.delete_one(key)
    return {"ok": True}


# ---------------------------------------------------------------- entries / calc
async def require_personal_scope(user: dict) -> tuple[str, str]:
    family_id = user.get("family_id")
    user_id = user.get("user_id")
    if not family_id or not user_id:
        raise HTTPException(400, "Você precisa estar em uma família para usar este orçamento pessoal.")
    membership = await db.family_memberships.find_one({"family_id": family_id, "user_id": user_id}, NOID)
    if not membership:
        raise HTTPException(403, "Acesso familiar não autorizado.")
    return family_id, user_id


@api_router.get("/personal/items")
async def list_personal_items(user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    return await db.personal_financial_items.find(
        {"family_id": family_id, "owner_user_id": user_id}, NOID
    ).sort("created_at", 1).to_list(500)


@api_router.post("/personal/items")
async def add_personal_item(body: PersonalItemIn, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    item = {"item_id": new_id("pitem"), "family_id": family_id, "owner_user_id": user_id,
            "kind": body.kind, "name": body.name, "icon": body.icon, "default_value": body.default_value,
            "created_at": now()}
    await db.personal_financial_items.insert_one(item)
    item.pop("created_at", None)
    return item


@api_router.put("/personal/items/{item_id}")
async def update_personal_item(item_id: str, body: PersonalItemIn, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    key = {"item_id": item_id, "family_id": family_id, "owner_user_id": user_id}
    if not await db.personal_financial_items.find_one(key, NOID):
        raise HTTPException(404, "Item pessoal não encontrado.")
    await db.personal_financial_items.update_one(key, {"$set": {
        "kind": body.kind, "name": body.name, "icon": body.icon, "default_value": body.default_value,
    }})
    return {"item_id": item_id, **key, "kind": body.kind, "name": body.name,
            "icon": body.icon, "default_value": body.default_value}


@api_router.delete("/personal/items/{item_id}")
async def delete_personal_item(item_id: str, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    key = {"item_id": item_id, "family_id": family_id, "owner_user_id": user_id}
    if not await db.personal_financial_items.find_one(key, NOID):
        raise HTTPException(404, "Item pessoal não encontrado.")
    await db.personal_financial_items.delete_one(key)
    return {"ok": True}


@api_router.put("/personal/items/{item_id}/entry")
async def set_personal_entry(item_id: str, body: PersonalEntryIn, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    require_open_period(body.year, body.month)
    key = {"item_id": item_id, "family_id": family_id, "owner_user_id": user_id}
    if not await db.personal_financial_items.find_one(key, NOID):
        raise HTTPException(404, "Item pessoal não encontrado.")
    await db.personal_financial_entries.update_one(
        {**key, "year": body.year, "month": body.month},
        {"$set": {**key, "year": body.year, "month": body.month,
                  "value": body.value, "updated_at": now()}}, upsert=True,
    )
    return {"ok": True}


async def personal_summary_data(family_id: str, user_id: str, year: int, month: int) -> dict:
    items = await db.personal_financial_items.find(
        {"family_id": family_id, "owner_user_id": user_id}, NOID
    ).to_list(500)
    entries = await db.personal_financial_entries.find(
        {"family_id": family_id, "owner_user_id": user_id, "year": year, "month": month}, NOID
    ).to_list(500)
    values = {entry["item_id"]: entry["value"] for entry in entries}
    historical = await db.recurring_default_history.find({
        "family_id": family_id, "ref_type": "personal", "owner_user_id": user_id,
        "year": year, "month": month,
    }, NOID).to_list(500)
    historical_values = {row["ref_id"]: row["value"] for row in historical}
    rows = [{"item_id": item["item_id"], "kind": item["kind"], "name": item["name"],
             "icon": item.get("icon", "tag"),
             "value": values.get(item["item_id"], historical_values.get(item["item_id"], item["default_value"]))}
            for item in items]
    # Budget items are forecasts. Only posted income/expense transactions affect cash.
    planned_income = sum(float(row["value"] or 0) for row in rows if row["kind"] == "income")
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    transactions = await db.personal_expense_transactions.find({
        "family_id": family_id, "owner_user_id": user_id,
        "occurred_on": {"$gte": start, "$lt": end},
    }, NOID).to_list(5000)
    transfers = await db.personal_family_transfers.find({
        "family_id": family_id, "owner_user_id": user_id,
        "occurred_on": {"$gte": start, "$lt": end},
    }, NOID).to_list(5000)
    incomes = await db.personal_income_transactions.find({
        "family_id": family_id, "owner_user_id": user_id,
        "occurred_on": {"$gte": start, "$lt": end},
    }, NOID).sort("occurred_on", -1).to_list(5000)
    movements = await db.family_financial_movements.find({
        "family_id": family_id, "created_by_user_id": user_id,
        "occurred_on": {"$gte": start, "$lt": end},
        "kind": "direct_family_expense",
    }, NOID).to_list(5000)
    movement_ids = [row["movement_id"] for row in movements]
    reimbursements = await db.family_reimbursements.find({
        "family_id": family_id, "requested_by_user_id": user_id,
        "expense_movement_id": {"$in": movement_ids}, "status": "paid",
    }, NOID).to_list(5000) if movement_ids else []
    income = sum(float(row.get("amount") or 0) for row in incomes)
    expense_total = sum(float(row.get("total_amount") or 0) for row in transactions)
    family_paid = sum(float(row.get("family_amount") or 0) for row in transactions)
    personal_expenses = sum(float(row.get("personal_amount") or 0) for row in transactions)
    total_expenses = expense_total
    transfers_out = sum(float(row.get("amount") or 0) for row in transfers if row.get("direction") == "personal_to_family")
    transfers_in = sum(float(row.get("amount") or 0) for row in transfers if row.get("direction") == "family_to_personal")
    reimbursed = sum(float(row.get("amount") or 0) for row in reimbursements)
    total_outflows = total_expenses + transfers_out
    balance = income + transfers_in + reimbursed - total_outflows
    return {"year": year, "month": month, "items": rows, "income": income,
            "planned_income": planned_income,
            "expenses": total_expenses, "personal_expenses": personal_expenses,
            "family_paid_expenses": family_paid, "total_outflows": total_outflows,
            "purchase_total_paid": expense_total, "cash_transfers_out": transfers_out,
            "transfers_received": transfers_in, "reimbursements_received": reimbursed,
            "transactions": [
                {"transaction_id": row["transaction_id"], "kind": "income", "occurred_on": row["occurred_on"],
                 "amount": float(row.get("amount") or 0), "description": row["description"],
                 "category_id": row.get("category_id")}
                for row in incomes
            ] + [
                {"transaction_id": row["transaction_id"], "kind": "expense", "occurred_on": row["occurred_on"],
                 "amount": float(row.get("total_amount") or 0),
                 "personal_amount": float(row.get("personal_amount") or 0),
                 "family_amount": float(row.get("family_amount") or 0),
                 "description": row["description"], "category_id": row.get("category_id")}
                for row in sorted(transactions, key=lambda item: item.get("occurred_on", ""), reverse=True)
            ],
            "balance": balance}


@api_router.get("/personal/summary/{year}/{month}")
async def personal_summary(year: int, month: int, user: dict = Depends(get_user)):
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(400, "Período inválido.")
    family_id, user_id = await require_personal_scope(user)
    return await personal_summary_data(family_id, user_id, year, month)


async def validate_expense_category(family_id: str, category_id: Optional[str]) -> None:
    if category_id is None:
        return
    category = await db.categories.find_one({"family_id": family_id, "category_id": category_id}, {"kind": 1})
    if not category or category.get("kind") not in {"fixed", "variable"}:
        raise HTTPException(400, "Selecione uma categoria de despesa desta família.")


@api_router.post("/personal/expenses")
async def add_personal_expense(body: PersonalExpenseIn, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    require_open_period(body.occurred_on.year, body.occurred_on.month)
    await validate_expense_category(family_id, body.category_id)
    rows = await db.rpc("record_personal_expense_transaction_v2", {
        "p_family_id": family_id,
        "p_owner_user_id": user_id,
        "p_scope": body.scope,
        "p_description": body.description,
        "p_occurred_on": body.occurred_on.isoformat(),
        "p_total_amount": body.total_amount,
        "p_personal_amount": body.personal_amount,
        "p_family_amount": body.family_amount,
        "p_category_id": body.category_id,
        "p_idempotency_key": body.idempotency_key,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível salvar a despesa.")
    return rows[0]


@api_router.post("/personal/incomes")
async def add_personal_income(body: PersonalIncomeIn, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    require_open_period(body.occurred_on.year, body.occurred_on.month)
    rows = await db.rpc("record_personal_income_transaction", {
        "p_family_id": family_id,
        "p_owner_user_id": user_id,
        "p_category_id": body.category_id,
        "p_occurred_on": body.occurred_on.isoformat(),
        "p_amount": body.amount,
        "p_description": body.description,
        "p_idempotency_key": body.idempotency_key,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível salvar a entrada.")
    return rows[0]


async def validate_income_category(family_id: str, category_id: Optional[str]) -> None:
    if category_id is None:
        return
    category = await db.categories.find_one({"family_id": family_id, "category_id": category_id}, {"kind": 1})
    if not category or category.get("kind") != "income_extra":
        raise HTTPException(400, "Selecione uma categoria de receita desta família.")


@api_router.get("/personal/transactions/{kind}/{transaction_id}")
async def get_personal_transaction(kind: Literal["income", "expense"], transaction_id: str,
                                   user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    table = db.personal_income_transactions if kind == "income" else db.personal_expense_transactions
    row = await table.find_one({"transaction_id": transaction_id, "family_id": family_id,
                                "owner_user_id": user_id}, NOID)
    if not row:
        raise HTTPException(404, "Lançamento não encontrado.")
    fields = ["transaction_id", "occurred_on", "description", "category_id"]
    fields += ["amount"] if kind == "income" else ["scope", "total_amount", "personal_amount", "family_amount"]
    return {"kind": kind, **{field: row.get(field) for field in fields}}


@api_router.put("/personal/transactions/{kind}/{transaction_id}")
async def update_personal_transaction(kind: Literal["income", "expense"], transaction_id: str,
                                     body: PersonalTransactionUpdateIn, user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    if kind == "expense":
        original = await db.personal_expense_transactions.find_one({
            "transaction_id": transaction_id, "family_id": family_id, "owner_user_id": user_id,
        }, {"family_amount": 1})
        if original and (float(original.get("family_amount") or 0) > 0 or float(body.family_amount or 0) > 0):
            raise HTTPException(409, "A parcela familiar exige solicitação ao administrador; a edição direta fica restrita a despesas pessoais.")
    require_open_period(body.occurred_on.year, body.occurred_on.month)
    if kind == "expense":
        personal_amount = body.personal_amount
        family_amount = body.family_amount
        if personal_amount is None or family_amount is None:
            if body.scope == "personal": personal_amount, family_amount = body.amount, 0
            elif body.scope == "family": personal_amount, family_amount = 0, body.amount
            else: raise HTTPException(400, "Informe separadamente as partes pessoal e familiar.")
        if round(personal_amount + family_amount, 2) != round(body.amount, 2):
            raise HTTPException(400, "As partes pessoal e familiar precisam somar o valor total.")
        if body.scope == "personal" and (personal_amount != body.amount or family_amount != 0):
            raise HTTPException(400, "A despesa pessoal deve ficar integralmente no orçamento pessoal.")
        if body.scope == "family" and (family_amount != body.amount or personal_amount != 0):
            raise HTTPException(400, "A despesa familiar deve ficar integralmente no orçamento da família.")
        if body.scope == "mixed" and (personal_amount <= 0 or family_amount <= 0):
            raise HTTPException(400, "Informe uma parte positiva para cada orçamento.")
        await validate_expense_category(family_id, body.category_id)
    else:
        personal_amount, family_amount = None, None
        await validate_income_category(family_id, body.category_id)
    rows = await db.rpc("operate_personal_financial_transaction", {
        "p_action": "update", "p_family_id": family_id, "p_owner_user_id": user_id,
        "p_actor_user_id": user_id, "p_transaction_id": transaction_id, "p_kind": kind,
        "p_description": body.description, "p_occurred_on": body.occurred_on.isoformat(),
        "p_amount": body.amount, "p_scope": body.scope if kind == "expense" else None,
        "p_personal_amount": personal_amount, "p_family_amount": family_amount,
        "p_category_id": body.category_id,
    })
    if not rows: raise HTTPException(503, "Não foi possível atualizar o lançamento.")
    return rows[0]


@api_router.delete("/personal/transactions/{kind}/{transaction_id}")
async def delete_personal_transaction(kind: Literal["income", "expense"], transaction_id: str,
                                     user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    if kind == "expense":
        original = await db.personal_expense_transactions.find_one({
            "transaction_id": transaction_id, "family_id": family_id, "owner_user_id": user_id,
        }, {"family_amount": 1})
        if original and float(original.get("family_amount") or 0) > 0:
            raise HTTPException(409, "A parcela familiar não pode ser removida diretamente; solicite a correção ao administrador.")
    rows = await db.rpc("operate_personal_financial_transaction", {
        "p_action": "delete", "p_family_id": family_id, "p_owner_user_id": user_id,
        "p_actor_user_id": user_id, "p_transaction_id": transaction_id, "p_kind": kind,
    })
    if not rows: raise HTTPException(503, "Não foi possível excluir o lançamento.")
    return rows[0]


@api_router.get("/personal/audit")
async def personal_transaction_audit(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                                    user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    query = db.personal_transaction_audit.find({"family_id": family_id, "owner_user_id": user_id})
    rows = await query.sort("created_at", -1).skip(offset).to_list(limit + 1)

    def public_snapshot(snapshot):
        if not isinstance(snapshot, dict):
            return None
        allowed = ("description", "occurred_on", "amount") if snapshot.get("scope") is None else (
            "description", "occurred_on", "total_amount", "personal_amount", "family_amount", "scope")
        return {key: snapshot[key] for key in allowed if key in snapshot}

    has_more = len(rows) > limit
    items = [{
        "audit_id": row["audit_id"], "transaction_kind": row["transaction_kind"],
        "action": row["action"], "created_at": row["created_at"],
        "before_data": public_snapshot(row.get("before_data")),
        "after_data": public_snapshot(row.get("after_data")),
    } for row in rows[:limit]]
    return {"items": items, "next_offset": offset + limit if has_more else None}


@api_router.post("/personal/transactions/expense/{transaction_id}/change-requests")
async def request_family_expense_correction(transaction_id: str, body: FamilyExpenseCorrectionRequestIn,
                                           user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    rows = await db.rpc("request_family_expense_change", {
        "p_family_id": family_id, "p_owner_user_id": user_id, "p_transaction_id": transaction_id,
        "p_new_family_amount": body.requested_family_amount, "p_reason": body.reason,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível enviar a solicitação de correção.")
    return rows[0]


@api_router.get("/personal/financial-change-requests")
async def list_my_family_expense_corrections(user: dict = Depends(get_user)):
    family_id, user_id = await require_personal_scope(user)
    rows = await db.family_financial_change_requests.find({
        "family_id": family_id, "owner_user_id": user_id,
    }, NOID).sort("requested_at", -1).to_list(100)
    return [{key: row.get(key) for key in (
        "request_id", "transaction_id", "source_family_amount", "requested_family_amount", "reason",
        "status", "requested_at", "decided_at", "decision_reason",
    )} for row in rows]


@api_router.get("/family/financial-change-requests")
async def list_family_expense_corrections(user: dict = Depends(get_user)):
    family_id, _, _ = await require_family_manager_scope(user)
    rows = await db.family_financial_change_requests.find({"family_id": family_id, "status": "pending"}, NOID).sort("requested_at", -1).to_list(100)
    owner_ids = list({row["owner_user_id"] for row in rows})
    profiles = await db.profiles.find({"user_id": {"$in": owner_ids}}, {"user_id": 1, "name": 1}).to_list(100) if owner_ids else []
    profile_names = {row["user_id"]: row.get("name") or "Integrante" for row in profiles}
    expenses = await db.personal_expense_transactions.find({
        "family_id": family_id, "transaction_id": {"$in": [row["transaction_id"] for row in rows]},
    }, {"transaction_id": 1, "occurred_on": 1, "category_id": 1}).to_list(100) if rows else []
    expense_info = {row["transaction_id"]: row for row in expenses}
    category_ids = list({row.get("category_id") for row in expenses if row.get("category_id")})
    categories = await db.categories.find({"family_id": family_id, "category_id": {"$in": category_ids}}, {"category_id": 1, "name": 1}).to_list(100) if category_ids else []
    category_names = {row["category_id"]: row["name"] for row in categories}
    return [{key: row.get(key) for key in (
        "request_id", "owner_user_id", "transaction_id", "source_family_amount", "requested_family_amount",
        "reason", "status", "requested_at",
    )} | {
        "owner_name": profile_names.get(row["owner_user_id"], "Integrante"),
        "occurred_on": expense_info.get(row["transaction_id"], {}).get("occurred_on"),
        "category_name": category_names.get(expense_info.get(row["transaction_id"], {}).get("category_id"), "Categoria da família"),
    } for row in rows]


@api_router.post("/family/financial-change-requests/{request_id}/decision")
async def decide_family_expense_correction(request_id: str, body: FamilyExpenseCorrectionDecisionIn,
                                           user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_manager_scope(user)
    try:
        uuid.UUID(request_id)
    except ValueError:
        raise HTTPException(400, "Solicitação inválida.")
    if body.decision == "rejected" and not body.reason:
        raise HTTPException(400, "Informe o motivo da recusa.")
    rows = await db.rpc("decide_family_expense_change", {
        "p_family_id": family_id, "p_manager_id": user_id, "p_request_id": request_id,
        "p_decision": body.decision, "p_reason": body.reason,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível registrar a decisão.")
    return rows[0]


@api_router.get("/family/financial-change-requests/{request_id}/audit")
async def get_family_expense_correction_audit(request_id: str, user: dict = Depends(get_user)):
    family_id, _, _ = await require_family_manager_scope(user)
    try:
        uuid.UUID(request_id)
    except ValueError:
        raise HTTPException(400, "Solicitação inválida.")
    return await db.family_financial_change_audit.find({"family_id": family_id, "request_id": request_id}, NOID).sort("created_at", -1).to_list(50)


@api_router.get("/personal/year/{year}")
async def personal_year(year: int, user: dict = Depends(require_report_session)):
    if not 2000 <= year <= 2200:
        raise HTTPException(400, "Ano inválido.")
    family_id, user_id = await require_personal_scope(user)
    months = [await personal_summary_data(family_id, user_id, year, month) for month in range(1, 13)]
    rows = {}
    for summary in months:
        for item in summary["items"]:
            rows.setdefault(item["item_id"], {"id": item["item_id"], "name": item["name"],
                                               "kind": item["kind"], "icon": item.get("icon", "tag"),
                                               "values": [0.0] * 12})
            rows[item["item_id"]]["values"][summary["month"] - 1] = item["value"]
    income = sum(m["income"] for m in months)
    expenses = sum(m["expenses"] for m in months)
    annual_balance = sum(m["balance"] for m in months)
    return {"year": year,
            "months": [{"month": m["month"], "income": m["income"], "expenses": m["expenses"],
                        "fixed": sum(i["value"] for i in m["items"] if i["kind"] == "fixed"),
                        "variable": sum(i["value"] for i in m["items"] if i["kind"] == "variable"),
                        "balance": m["balance"],
                        "status": "" if m["balance"] == 0 else ("POSITIVO" if m["balance"] > 0 else "NEGATIVO")}
                       for m in months],
            "totals": {"income": income, "expenses": expenses, "balance": annual_balance,
                       "pct": expenses / income if income else None},
            "breakdown": [{"id": row["id"], "name": row["name"], "kind": row["kind"], "icon": row["icon"],
                           "value": sum(row["values"]),
                           "pct": sum(row["values"]) / expenses if expenses and row["kind"] != "income" else 0}
                          for row in rows.values() if row["kind"] != "income"]}


@api_router.get("/reports/eligible-members")
async def eligible_private_reports(user: dict = Depends(require_report_session)):
    family_id, user_id, viewer = await require_family_membership_scope(user)
    memberships = await db.family_memberships.find({"family_id": family_id}, NOID).to_list(200)
    results = []
    for membership in memberships:
        target_id = membership["user_id"]
        if target_id == user_id or not membership.get("date_of_birth"):
            continue
        age = calculate_age(membership["date_of_birth"])
        allowed = age < 18 and await db.family_minor_guardians.find_one({
            "family_id": family_id, "minor_user_id": target_id, "guardian_user_id": user_id,
        }, {"minor_user_id": 1}) is not None
        if age >= 18:
            allowed = viewer.get("role") == "owner" and bool(membership.get("report_sharing_authorized"))
        if not allowed:
            continue
        profile = await db.profiles.find_one({"user_id": target_id}, {"name": 1})
        results.append({"user_id": target_id,
                        "name": membership.get("display_name") or (profile or {}).get("name") or "Integrante",
                        "age_group": "minor" if age < 18 else "adult"})
    return results


@api_router.get("/reports/member/{target_user_id}/{year}")
async def authorized_member_report(target_user_id: str, year: int, user: dict = Depends(require_report_session)):
    if not 2000 <= year <= 2200:
        raise HTTPException(400, "Ano inválido.")
    family_id, user_id, viewer = await require_family_membership_scope(user)
    target = await db.family_memberships.find_one({"family_id": family_id, "user_id": target_user_id}, NOID)
    if not target or target_user_id == user_id or not target.get("date_of_birth"):
        raise HTTPException(404, "Relatório não encontrado.")
    age = calculate_age(target["date_of_birth"])
    if age >= 18:
        allowed = viewer.get("role") == "owner" and bool(target.get("report_sharing_authorized"))
    else:
        allowed = await db.family_minor_guardians.find_one({
            "family_id": family_id, "minor_user_id": target_user_id, "guardian_user_id": user_id,
        }, {"minor_user_id": 1}) is not None
    if not allowed:
        raise HTTPException(403, "Este integrante não autorizou o acesso ao relatório pessoal.")
    months = [await personal_summary_data(family_id, target_user_id, year, month) for month in range(1, 13)]
    profile = await db.profiles.find_one({"user_id": target_user_id}, {"name": 1})
    name = target.get("display_name") or (profile or {}).get("name") or "Integrante"
    return {"year": year, "member_name": name,
            "months": [{"month": row["month"], "income": row["income"], "expenses": row["expenses"],
                        "fixed": sum(i["value"] for i in row["items"] if i["kind"] == "fixed"),
                        "variable": sum(i["value"] for i in row["items"] if i["kind"] == "variable"),
                        "balance": row["balance"],
                        "status": "" if row["income"] == 0 and row["expenses"] == 0 else ("POSITIVO" if row["balance"] >= 0 else "NEGATIVO")}
                       for row in months],
            "totals": {"income": sum(row["income"] for row in months),
                       "expenses": sum(row["expenses"] for row in months),
                       "balance": sum(row["balance"] for row in months), "pct": None},
            "breakdown": []}


@api_router.get("/personal/export/{year}.xlsx")
async def export_personal_xlsx(year: int, user: dict = Depends(require_report_session)):
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from fastapi.responses import StreamingResponse

    data = await personal_year(year, user)
    family_id, user_id = await require_personal_scope(user)
    items = await db.personal_financial_items.find(
        {"family_id": family_id, "owner_user_id": user_id}, NOID
    ).to_list(500)
    entries = await db.personal_financial_entries.find(
        {"family_id": family_id, "owner_user_id": user_id, "year": year}, NOID
    ).to_list(6000)
    monthly_values = {(entry["item_id"], entry["month"]): entry["value"] for entry in entries}
    wb = Workbook()
    ws = wb.active
    ws.title = "Minhas finanças"
    header = ["Item", "Tipo", *MONTHS_SHORT, "Total"]
    ws.append([f"MINHAS FINANÇAS – {year}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append(header)
    for cell in ws[2]:
        cell.fill = PatternFill("solid", fgColor="3B825C")
        cell.font = Font(bold=True, color="FFFFFF")
    for item in items:
        monthly = [monthly_values.get((item["item_id"], month), item["default_value"]) for month in range(1, 13)]
        ws.append([item["name"], item["kind"], *monthly, sum(monthly)])
    ws.append([])
    ws.append(["TOTAL ENTRADAS", "", *[m["income"] for m in data["months"]], data["totals"]["income"]])
    ws.append(["TOTAL DESPESAS", "", *[m["expenses"] for m in data["months"]], data["totals"]["expenses"]])
    ws.append(["SALDO", "", *[m["balance"] for m in data["months"]], data["totals"]["balance"]])
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 16
    for column in "CDEFGHIJKLMN":
        ws.column_dimensions[column].width = 13
    for row in ws.iter_rows(min_row=3, min_col=3):
        for cell in row:
            if isinstance(cell.value, (int, float)):
                cell.number_format = '"R$" #,##0.00'
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="minhas_financas_{year}.xlsx"'})


@api_router.get("/personal/export/{year}/html")
async def export_personal_html(year: int, user: dict = Depends(require_report_session)):
    from html import escape
    data = await personal_year(year, user)
    family_id, user_id = await require_personal_scope(user)
    items = await db.personal_financial_items.find(
        {"family_id": family_id, "owner_user_id": user_id}, NOID
    ).to_list(500)
    entries = await db.personal_financial_entries.find(
        {"family_id": family_id, "owner_user_id": user_id, "year": year}, NOID
    ).to_list(6000)
    monthly_values = {(entry["item_id"], entry["month"]): entry["value"] for entry in entries}
    parts = []
    for item in items:
        values = [monthly_values.get((item["item_id"], month), item["default_value"]) for month in range(1, 13)]
        cells = [f"<td>{money(value) if value else '–'}</td>" for value in values]
        parts.append(f"<tr><td>{escape(item['name'])}</td><td>{escape(item['kind'])}</td>{''.join(cells)}</tr>")
    html = f"""<html><head><meta charset='utf-8'><style>
    @page {{ size: A4 landscape; margin: 12mm; }} body {{ font-family: Arial,sans-serif; }}
    h1 {{ color:#3B825C; }} table {{ border-collapse:collapse; width:100%; font-size:9px; }}
    th {{ background:#3B825C; color:white; }} th,td {{ border-bottom:1px solid #ddd; padding:5px; text-align:right; }}
    th:first-child,td:first-child {{ text-align:left; }}
    </style></head><body><h1>Minhas Finanças – {year}</h1>
    <p>Documento pessoal, visível somente ao titular da conta.</p>
    <table><tr><th>Item</th><th>Tipo</th>{''.join(f'<th>{m}</th>' for m in MONTHS_SHORT)}</tr>
    {''.join(parts)}</table><p>Entradas: {money(data['totals']['income'])} · Despesas: {money(data['totals']['expenses'])} · Saldo: {money(data['totals']['balance'])}</p>
    </body></html>"""
    return {"html": html}


async def require_family_membership_scope(user: dict) -> tuple[str, str, dict]:
    family_id = user.get("family_id")
    user_id = user.get("user_id")
    if not family_id or not user_id:
        raise HTTPException(400, "Você ainda não faz parte de uma família.")
    membership = await db.family_memberships.find_one(
        {"family_id": family_id, "user_id": user_id}, NOID
    )
    if not membership:
        raise HTTPException(403, "Sua conta não está vinculada a esta família.")
    return family_id, user_id, membership


async def require_family_manager_scope(user: dict) -> tuple[str, str, dict]:
    family_id, user_id, membership = await require_family_membership_scope(user)
    if membership.get("role") not in {"owner", "admin"}:
        raise HTTPException(403, "Somente proprietário ou administrador pode pagar reembolsos.")
    return family_id, user_id, membership


@api_router.get("/family/financial-periods/{year}/{month}")
async def get_family_financial_period(year: int, month: int, user: dict = Depends(get_user)):
    family_id, _, _ = await require_family_manager_scope(user)
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(400, "Período inválido.")
    rows = await db.rpc("get_family_financial_period_closure", {
        "p_family_id": family_id, "p_year": year, "p_month": month,
    })
    result = rows[0] if rows else {"closed": False}
    if (year, month) < (local_today().year, local_today().month):
        return {**result, "closed": True, "automatic": not bool(result.get("closure_id"))}
    return result


@api_router.post("/family/financial-periods/close")
async def close_family_financial_period(body: CloseFamilyFinancialPeriodIn, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_manager_scope(user)
    if (body.year, body.month) != (local_today().year, local_today().month):
        raise HTTPException(400, "O fechamento manual está disponível somente para o mês atual.")
    rows = await db.rpc("close_family_financial_period", {
        "p_family_id": family_id, "p_year": body.year, "p_month": body.month, "p_actor_id": user_id,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível fechar o mês familiar.")
    return rows[0]


def summarize_family_financial_movements(
    movements: list[dict], reimbursements: list[dict], payments: list[dict],
    family_budget_paid: float = 0,
) -> dict:
    cash_contributions = sum(float(row.get("amount") or 0) for row in movements if row.get("kind") == "cash_contribution")
    transfer_in = sum(float(row.get("amount") or 0) for row in movements if row.get("kind") == "personal_to_family_transfer")
    transfer_out = sum(float(row.get("amount") or 0) for row in movements if row.get("kind") == "family_to_personal_transfer")
    direct_expenses = sum(float(row.get("amount") or 0) for row in movements if row.get("kind") == "direct_family_expense")
    family_cash_expenses = sum(float(row.get("amount") or 0) for row in movements if row.get("kind") == "family_cash_expense")
    paid_reimbursements = sum(float(row.get("amount") or 0) for row in payments)
    pending_reimbursements = sum(
        float(row.get("amount") or 0) for row in reimbursements if row.get("status") == "pending"
    )
    cash_in = cash_contributions + transfer_in
    cash_out = transfer_out + paid_reimbursements + family_budget_paid + family_cash_expenses
    return {
        "contributions": cash_in + direct_expenses,
        "cash_in": cash_in,
        "personal_to_family_transfers": transfer_in,
        "family_to_personal_transfers": transfer_out,
        "direct_family_expenses": direct_expenses,
        "paid_reimbursements": paid_reimbursements,
        "pending_reimbursements": pending_reimbursements,
        "cash_out": cash_out,
        "cash_delta": cash_in - cash_out,
        "operational_expenses": direct_expenses + family_budget_paid + family_cash_expenses,
        "family_budget_expenses_paid": family_budget_paid,
        "family_cash_expenses": family_cash_expenses,
    }


def family_safe_movement_description(movement: dict) -> str:
    if movement.get("kind") == "direct_family_expense":
        return "Despesa da casa paga por integrante"
    return str(movement.get("description") or "Movimentação familiar")


async def family_cash_opening_balance(family_id: str, before: date) -> float:
    """Return prior real cash balance without treating carry-forward as new income."""
    rows = await db.rpc("calculate_family_cash_opening_balance", {
        "p_family_id": family_id,
        "p_before": before.isoformat(),
    })
    if not rows:
        return 0.0
    return float(rows[0].get("opening_balance") or 0)


@api_router.get("/family/contribution-rules")
async def list_family_contribution_rules(user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_membership_scope(user)
    return await db.family_contribution_rules.find(
        {"family_id": family_id, "owner_user_id": user_id}, NOID
    ).sort("created_at", 1).to_list(100)


@api_router.post("/family/contribution-rules")
async def add_family_contribution_rule(body: ContributionRuleIn, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_membership_scope(user)
    idempotency_filter = {
        "family_id": family_id,
        "owner_user_id": user_id,
        "idempotency_key": body.idempotency_key,
    }
    existing = await db.family_contribution_rules.find_one(idempotency_filter, NOID)
    if existing:
        return {key: value for key, value in existing.items() if key != "created_at"}
    rule = {
        "rule_id": new_id("frule"),
        "family_id": family_id,
        "owner_user_id": user_id,
        "label": body.label,
        "amount": body.amount,
        "day_of_month": body.day_of_month,
        "idempotency_key": body.idempotency_key,
        "active": body.active,
        "created_at": now(),
    }
    try:
        await db.family_contribution_rules.insert_one(rule)
    except SupabaseDBError:
        # A simultaneous retry may win the unique idempotency constraint.
        saved = await db.family_contribution_rules.find_one(idempotency_filter, NOID)
        if not saved:
            raise
        rule = saved
    return {key: value for key, value in rule.items() if key != "created_at"}


@api_router.put("/family/contribution-rules/{rule_id}")
async def update_family_contribution_rule(
    rule_id: str, body: ContributionRuleIn, user: dict = Depends(get_user)
):
    family_id, user_id, _ = await require_family_membership_scope(user)
    key = {"rule_id": rule_id, "family_id": family_id, "owner_user_id": user_id}
    if not await db.family_contribution_rules.find_one(key, NOID):
        raise HTTPException(404, "Regra de contribuição não encontrada.")
    await db.family_contribution_rules.update_one(key, {"$set": {
        "label": body.label,
        "amount": body.amount,
        "day_of_month": body.day_of_month,
        "idempotency_key": body.idempotency_key,
        "active": body.active,
    }})
    return {"rule_id": rule_id, **key, "label": body.label, "amount": body.amount,
            "day_of_month": body.day_of_month, "idempotency_key": body.idempotency_key,
            "active": body.active}


@api_router.post("/family/contribution-rules/materialize/{year}/{month}")
async def materialize_family_contribution_rules(
    year: int, month: int, user: dict = Depends(get_user)
):
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(400, "Período inválido.")
    await require_family_membership_scope(user)
    raise HTTPException(403, "Contribuições precisam de confirmação de recebimento pelo administrador.")


@api_router.post("/family/financial-movements")
async def add_family_financial_movement(
    body: FamilyMovementIn, user: dict = Depends(get_user)
):
    await require_family_manager_scope(user)
    raise HTTPException(403, "Use o registro de recebimento para identificar o contribuinte.")


@api_router.post("/family/cash-expenses")
async def add_family_cash_expense(body: FamilyCashExpenseIn, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_manager_scope(user)
    require_open_period(body.occurred_on.year, body.occurred_on.month)
    await validate_expense_category(family_id, body.category_id)
    bill_date = body.occurred_on
    if body.category_id and await db.bill_payments.find_one({
        "family_id": family_id, "category_id": body.category_id,
        "year": bill_date.year, "month": bill_date.month,
    }, {"category_id": 1}):
        raise HTTPException(409, "Esta conta já foi marcada como paga no orçamento. Não registre a mesma saída novamente.")
    rows = await db.rpc("record_family_cash_expense", {
        "p_family_id": family_id,
        "p_created_by_user_id": user_id,
        "p_amount": body.amount,
        "p_occurred_on": body.occurred_on.isoformat(),
        "p_description": body.description,
        "p_category_id": body.category_id,
        "p_idempotency_key": body.idempotency_key,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível registrar a saída do caixa.")
    return rows[0]


@api_router.post("/family/transfers")
async def add_personal_family_transfer(
    body: FamilyTransferIn, user: dict = Depends(get_user)
):
    family_id, user_id, _ = await require_family_membership_scope(user)
    require_open_period(body.occurred_on.year, body.occurred_on.month)
    if body.direction != "personal_to_family":
        raise HTTPException(403, "Transferências do caixa familiar para finanças pessoais não são permitidas.")
    rows = await db.rpc("request_family_contribution", {
        "p_family_id": family_id,
        "p_user_id": user_id,
        "p_amount": body.amount,
        "p_date": body.occurred_on.isoformat(),
        "p_description": body.description,
        "p_key": body.idempotency_key,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível registrar a transferência.")
    return rows[0]


@api_router.get("/family/contributions/pending")
async def list_pending_contributions(user: dict = Depends(get_user)):
    family_id, user_id, membership = await require_family_membership_scope(user)
    filters = {"family_id": family_id, "status": "pending"}
    if membership.get("role") not in ("owner", "admin"):
        filters["contributor_id"] = user_id
    return await db.pending_family_contributions.find(filters, NOID).sort("created_at", 1).to_list(5000)


@api_router.get("/family/contributions/notifications")
async def list_contribution_notifications(user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_membership_scope(user)
    return await db.contribution_events.find({"family_id": family_id, "recipient_id": user_id}, NOID).sort("created_at", -1).to_list(500)


@api_router.post("/family/contributions/notifications/{event_id}/read")
async def read_contribution_notification(event_id: str, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_membership_scope(user)
    try:
        uuid.UUID(event_id)
    except ValueError:
        raise HTTPException(400, "Notificação inválida.")
    result = await db.contribution_events.update_one(
        {"event_id": event_id, "family_id": family_id, "recipient_id": user_id}, {"$set": {"read_at": now()}}
    )
    if not result.matched_count:
        raise HTTPException(404, "Notificação não encontrada.")
    return {"ok": True}


@api_router.get("/notifications")
async def list_notifications(user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_membership_scope(user)
    contribution_rows = await db.contribution_events.find(
        {"family_id": family_id, "recipient_id": user_id}, NOID
    ).sort("created_at", -1).to_list(500)
    announcement_rows = await db.platform_announcements.find({
        "status": "published", "$or": [
            {"family_id": {"$exists": False}}, {"family_id": family_id},
        ],
    }, NOID).sort("published_at", -1).to_list(500)
    announcement_ids = [str(row["announcement_id"]) for row in announcement_rows]
    read_rows = await db.notification_reads.find({"reader_user_id": user_id}, NOID).to_list(2000)
    read_map = {row["notification_id"]: row["read_at"] for row in read_rows}
    change_rows = await db.family_financial_change_events.find({
        "family_id": family_id, "recipient_user_id": user_id,
    }, NOID).sort("created_at", -1).to_list(500)
    event_messages = {
        "requested": ("Contribuição", "Uma contribuição aguarda confirmação do recebimento."),
        "confirmed": ("Contribuição confirmada", "O recebimento da contribuição foi confirmado."),
        "rejected": ("Contribuição recusada", "Uma contribuição foi recusada pelo administrador."),
    }
    items = []
    for event in contribution_rows:
        notification_id = f"contribution:{event['event_id']}"
        title, message = event_messages.get(event.get("event_type"), ("Contribuição", "Há uma atualização sobre uma contribuição."))
        items.append({
            "notification_id": notification_id, "kind": "contribution", "title": title,
            "body": message, "created_at": event["created_at"], "read_at": event.get("read_at"),
        })
    for announcement in announcement_rows:
        announcement_id = str(announcement["announcement_id"])
        notification_id = f"announcement:{announcement_id}"
        items.append({
            "notification_id": notification_id,
            "kind": "platform_announcement" if announcement.get("family_id") is None else "family_announcement",
            "title": announcement["title"], "body": announcement["body"],
            "created_at": announcement.get("published_at") or announcement["created_at"],
            "read_at": read_map.get(notification_id),
        })
    due_data = await upcoming_bills(local_today().isoformat(), 7, family_id)
    for bill in due_data["bills"]:
        if bill["paid"]:
            continue
        notification_id = f"bill_due:{bill['category_id']}:{bill['year']}-{bill['month']:02d}"
        days_left = bill["days_left"]
        timing = "está atrasada" if days_left < 0 else "vence hoje" if days_left == 0 else "vence amanhã" if days_left == 1 else f"vence em {days_left} dias"
        amount = f"R$ {bill['value']:.2f}".replace(".", ",")
        items.append({
            "notification_id": notification_id, "kind": "bill_due",
            "title": bill["name"],
            "body": f"Esta conta {timing} ({bill['due_date']}). Valor previsto: {amount}.",
            "created_at": f"{bill['due_date']}T00:00:00-03:00",
            "read_at": read_map.get(notification_id),
        })
    change_messages = {
        "requested": ("Correção aguardando análise", "Um integrante pediu revisão da parcela de uma despesa familiar."),
        "approved": ("Correção aprovada", "O administrador aprovou a correção solicitada para a despesa familiar."),
        "rejected": ("Correção recusada", "O administrador recusou a correção solicitada para a despesa familiar."),
        "expired": ("Solicitação encerrada", "A solicitação de correção expirou no fechamento do mês ou após mudança do lançamento."),
    }
    for event in change_rows:
        notification_id = f"financial_change:{event['event_id']}"
        title, message = change_messages.get(event.get("event_type"), ("Atualização financeira", "Há uma atualização sobre uma solicitação financeira."))
        items.append({
            "notification_id": notification_id, "kind": "financial_change", "title": title,
            "body": message, "created_at": event["created_at"], "read_at": read_map.get(notification_id),
        })
    items.sort(key=lambda row: row["created_at"], reverse=True)
    return items[:1000]


@api_router.post("/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_membership_scope(user)
    kind, separator, source_id = notification_id.partition(":")
    if not separator:
        raise HTTPException(400, "Notificação inválida.")
    if kind == "contribution":
        try:
            uuid.UUID(source_id)
        except ValueError:
            raise HTTPException(400, "Notificação inválida.")
        result = await db.contribution_events.update_one(
            {"event_id": source_id, "family_id": family_id, "recipient_id": user_id},
            {"$set": {"read_at": now()}},
        )
        if not result.matched_count:
            raise HTTPException(404, "Notificação não encontrada.")
        return {"ok": True}
    if kind == "bill_due":
        category_id, category_separator, period = source_id.rpartition(":")
        if not category_separator or not category_id:
            raise HTTPException(400, "Notificação inválida.")
        try:
            year_text, month_text = period.split("-", 1)
            year, month = int(year_text), int(month_text)
            if not 2000 <= year <= 2200 or not 1 <= month <= 12:
                raise ValueError
        except ValueError:
            raise HTTPException(400, "Notificação inválida.")
        upcoming = await upcoming_bills(local_today().isoformat(), 7, family_id)
        visible = any(bill["category_id"] == category_id and bill["year"] == year and bill["month"] == month and not bill["paid"] for bill in upcoming["bills"])
        if not visible:
            raise HTTPException(404, "Aviso de vencimento não encontrado.")
        await db.notification_reads.update_one(
            {"reader_user_id": user_id, "notification_id": notification_id},
            {"$set": {"read_at": now()}}, upsert=True,
        )
        return {"ok": True}
    if kind == "financial_change":
        try:
            uuid.UUID(source_id)
        except ValueError:
            raise HTTPException(400, "Notificação inválida.")
        event = await db.family_financial_change_events.find_one({
            "event_id": source_id, "family_id": family_id, "recipient_user_id": user_id,
        }, {"event_id": 1})
        if not event:
            raise HTTPException(404, "Notificação não encontrada.")
        await db.notification_reads.update_one(
            {"reader_user_id": user_id, "notification_id": notification_id},
            {"$set": {"read_at": now()}}, upsert=True,
        )
        return {"ok": True}
    if kind != "announcement":
        raise HTTPException(400, "Tipo de notificação inválido.")
    try:
        uuid.UUID(source_id)
    except ValueError:
        raise HTTPException(400, "Notificação inválida.")
    announcement = await db.platform_announcements.find_one({
        "announcement_id": source_id, "status": "published", "family_id": family_id,
    }, {"announcement_id": 1})
    if not announcement:
        announcement = await db.platform_announcements.find_one({
            "announcement_id": source_id, "status": "published", "family_id": {"$exists": False},
        }, {"announcement_id": 1})
    if not announcement:
        raise HTTPException(404, "Comunicado não encontrado.")
    await db.notification_reads.update_one(
        {"reader_user_id": user_id, "notification_id": notification_id},
        {"$set": {"read_at": now()}}, upsert=True,
    )
    return {"ok": True}


@api_router.post("/family/announcements")
async def publish_family_announcement(body: AnnouncementIn, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_manager_scope(user)
    rows = await db.rpc("publish_family_announcement", {
        "p_family_id": family_id, "p_actor_id": user_id, "p_title": body.title, "p_body": body.body,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível publicar o comunicado da família.")
    return rows[0]


@api_router.get("/family/contributions/audit")
async def list_contribution_audit(user: dict = Depends(get_user)):
    family_id, _, _ = await require_family_manager_scope(user)
    return await db.contribution_audit.find({"family_id": family_id}, NOID).sort("created_at", -1).to_list(500)


@api_router.post("/family/contributions/{contribution_id}/decision")
async def decide_contribution(contribution_id: str, body: ContributionDecisionIn, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_manager_scope(user)
    if body.decision == "rejected" and not (body.reason or "").strip():
        raise HTTPException(400, "Informe o motivo da recusa.")
    try:
        uuid.UUID(contribution_id)
    except ValueError:
        raise HTTPException(400, "Contribuição inválida.")
    rows = await db.rpc("decide_family_contribution", {
        "p_family_id": family_id, "p_manager_id": user_id,
        "p_contribution_id": contribution_id, "p_decision": body.decision,
        "p_reason": (body.reason or "").strip() or None,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível registrar a decisão.")
    return rows[0]


@api_router.post("/family/contributions/direct")
async def record_direct_contribution(body: DirectContributionIn, user: dict = Depends(get_user)):
    family_id, user_id, _ = await require_family_manager_scope(user)
    if not body.description.strip() or not body.idempotency_key.strip():
        raise HTTPException(400, "Informe os dados do recebimento.")
    rows = await db.rpc("record_direct_family_contribution", {
        "p_family_id": family_id, "p_manager_id": user_id, "p_contributor_id": body.contributor_id,
        "p_amount": body.amount, "p_description": body.description.strip(), "p_key": body.idempotency_key.strip(),
        "p_pending_id": str(body.pending_id) if body.pending_id else None,
    })
    if not rows:
        raise HTTPException(503, "Não foi possível registrar o recebimento.")
    return rows[0]


@api_router.get("/family/financial-summary/{year}/{month}")
async def family_financial_summary(year: int, month: int, user: dict = Depends(get_user)):
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(400, "Período inválido.")
    family_id, _, _ = await require_family_membership_scope(user)
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    movements = await db.family_financial_movements.find({
        "family_id": family_id,
        "occurred_on": {"$gte": start, "$lt": end},
    }, NOID).to_list(5000)
    movement_ids = [row["movement_id"] for row in movements]
    reimbursements = []
    if movement_ids:
        reimbursements = await db.family_reimbursements.find({
            "family_id": family_id,
            "expense_movement_id": {"$in": movement_ids},
        }, NOID).to_list(5000)
    payments = await db.family_reimbursement_payments.find({
        "family_id": family_id,
        "paid_at": {"$gte": start, "$lt": end},
    }, NOID).to_list(5000)
    paid_bills = await db.bill_payments.find({
        "family_id": family_id, "year": year, "month": month,
    }, NOID).to_list(5000)
    paid_category_ids = {row["category_id"] for row in paid_bills}
    paid_categories = await db.categories.find({
        "family_id": family_id, "category_id": {"$in": list(paid_category_ids)},
    }, NOID).to_list(5000) if paid_category_ids else []
    family_budget_paid = 0.0
    if paid_categories:
        values = await db.entries.find({
            "family_id": family_id, "year": year, "month": month,
            "ref_id": {"$in": list(paid_category_ids)},
        }, NOID).to_list(5000)
        overrides = {row["ref_id"]: float(row.get("value") or 0) for row in values}
        family_budget_paid = sum(
            overrides.get(row["category_id"], float(row.get("default_value") or 0))
            for row in paid_categories
        )
    memberships = await db.family_memberships.find({"family_id": family_id}, NOID).to_list(100)
    contribution_by_user: dict[str, dict[str, float]] = {
        row["user_id"]: {"cash": 0.0, "family_expenses": 0.0}
        for row in memberships
    }
    for row in movements:
        contributor = row.get("created_by_user_id")
        if contributor not in contribution_by_user:
            continue
        if row.get("kind") in {"cash_contribution", "personal_to_family_transfer"}:
            contribution_by_user[contributor]["cash"] += float(row.get("amount") or 0)
        elif row.get("kind") == "direct_family_expense":
            contribution_by_user[contributor]["family_expenses"] += float(row.get("amount") or 0)
    opening_balance = await family_cash_opening_balance(family_id, start)
    summary = summarize_family_financial_movements(movements, reimbursements, payments, family_budget_paid)
    contribution_breakdown = []
    for member in memberships:
        person = await db.profiles.find_one({"user_id": member["user_id"]}, {"name": 1})
        amounts = contribution_by_user[member["user_id"]]
        contribution_breakdown.append({
            "user_id": member["user_id"],
            "name": member.get("display_name") or (person or {}).get("name") or "Integrante",
            "cash": amounts["cash"],
            "family_expenses": amounts["family_expenses"],
            "total": amounts["cash"] + amounts["family_expenses"],
        })
    reimbursement_status = {
        row["expense_movement_id"]: row.get("status") for row in reimbursements
    }
    return {"year": year, "month": month, **summary,
            "opening_balance": opening_balance,
            "available_balance": opening_balance + summary["cash_delta"],
            "contribution_breakdown": contribution_breakdown,
            "history": [{"movement_id": row["movement_id"], "kind": row["kind"],
                         "amount": float(row.get("amount") or 0),
                         "occurred_on": row["occurred_on"],
                         "description": family_safe_movement_description(row),
                         "reimbursement_status": reimbursement_status.get(row["movement_id"])}
                        for row in sorted(movements, key=lambda item: item.get("occurred_on", ""), reverse=True)]}


async def _statement_rows(table: str, filters: dict, date_field: str, id_field: str, needed: int) -> list[dict]:
    """Read at most the rows needed for one page, respecting API row limits."""
    rows: list[dict] = []
    while len(rows) < needed:
        size = min(500, needed - len(rows))
        batch = await db._select(table, filters, NOID, [(date_field, -1), (id_field, -1)], size, len(rows))
        rows.extend(batch)
        if len(batch) < size:
            break
    return rows


def _statement_page(items: list[dict], offset: int, limit: int) -> dict:
    # Identifiers are stable tie breakers when several events share a date.
    items.sort(key=lambda row: (row["date"], row["id"], row["kind"]), reverse=True)
    page = items[offset:offset + limit]
    return {"items": page, "next_offset": offset + limit if len(items) > offset + limit else None}


@api_router.get("/personal/statement/{year}/{month}")
async def personal_statement(year: int, month: int, offset: int = Query(0, ge=0, le=10000),
                             limit: int = Query(50, ge=1, le=100), user: dict = Depends(get_user)):
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(400, "Período inválido.")
    family_id, user_id = await require_personal_scope(user)
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    scope = {"family_id": family_id, "owner_user_id": user_id, "occurred_on": {"$gte": start, "$lt": end}}
    needed = offset + limit + 1
    items = []
    for row in await _statement_rows("personal_income_transactions", scope, "occurred_on", "transaction_id", needed):
        items.append({"id": row["transaction_id"], "kind": "income", "date": str(row["occurred_on"]),
                      "amount": float(row["amount"]), "description": row["description"], "status": "confirmed"})
    for row in await _statement_rows("personal_expense_transactions", scope, "occurred_on", "transaction_id", needed):
        items.append({"id": row["transaction_id"], "kind": "expense", "date": str(row["occurred_on"]),
                      "amount": float(row["total_amount"]), "personal_amount": float(row["personal_amount"]),
                      "family_amount": float(row["family_amount"]), "scope": row["scope"],
                      "description": row["description"], "status": "confirmed"})
    for row in await _statement_rows("personal_family_transfers", scope, "occurred_on", "transfer_id", needed):
        items.append({"id": row["transfer_id"], "kind": row["direction"], "date": str(row["occurred_on"]),
                      "amount": float(row["amount"]), "description": row["description"], "status": "confirmed"})
    if (year, month) == (local_today().year, local_today().month):
        pending_scope = {"family_id": family_id, "contributor_id": user_id, "status": "pending"}
        for row in await _statement_rows("pending_family_contributions", pending_scope, "requested_on", "contribution_id", needed):
            items.append({"id": str(row["contribution_id"]), "kind": "personal_to_family_transfer",
                          "date": str(row["requested_on"]), "amount": float(row["amount"]),
                          "description": row["description"], "status": "pending"})
    return {"year": year, "month": month, **_statement_page(items, offset, limit)}


@api_router.get("/family/statement/{year}/{month}")
async def family_statement(year: int, month: int, offset: int = Query(0, ge=0, le=10000),
                           limit: int = Query(50, ge=1, le=100), user: dict = Depends(get_user)):
    if not 2000 <= year <= 2200 or not 1 <= month <= 12:
        raise HTTPException(400, "Período inválido.")
    family_id, _, membership = await require_family_membership_scope(user)
    start = date(year, month, 1)
    end = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
    needed = offset + limit + 1
    items = []
    scope = {"family_id": family_id, "occurred_on": {"$gte": start, "$lt": end}}
    for row in await _statement_rows("family_financial_movements", scope, "occurred_on", "movement_id", needed):
        kind = row["kind"]
        description = "Contribuição para a família" if kind in {"cash_contribution", "personal_to_family_transfer"} else family_safe_movement_description(row)
        items.append({"id": row["movement_id"], "kind": kind, "date": str(row["occurred_on"]),
                      "amount": float(row["amount"]), "description": description,
                      "contributor_id": row.get("created_by_user_id"), "category_id": row.get("category_id"),
                      "status": "corrected" if row.get("voided_at") else "confirmed"})
    categories = await db.categories.find({"family_id": family_id}, NOID).to_list(500)
    category_by_id = {row["category_id"]: row for row in categories}
    paid_bills = await db.bill_payments.find({"family_id": family_id, "year": year, "month": month}, NOID).to_list(1000)
    paid_cash_categories = {row.get("category_id") for row in items
                            if row["kind"] == "family_cash_expense" and row.get("date", "").startswith(f"{year:04d}-{month:02d}-")}
    _, _, budget_values = await load(family_id, year)
    for payment in paid_bills:
        category_id = payment.get("category_id")
        category = category_by_id.get(category_id)
        if not category or category_id in paid_cash_categories:
            continue
        value = budget_values.get((month, category_id), category.get("default_value", 0))
        items.append({"id": f"bill:{category_id}:{year}:{month}", "kind": "bill_payment",
                      "date": str(payment.get("paid_at") or f"{year:04d}-{month:02d}-01")[:10],
                      "amount": float(value or 0), "description": f"Conta paga: {category['name']}",
                      "status": "confirmed"})
    if membership.get("role") in {"owner", "admin"} and (year, month) == (local_today().year, local_today().month):
        for row in await _statement_rows("pending_family_contributions", {"family_id": family_id, "status": "pending"}, "requested_on", "contribution_id", needed):
            items.append({"id": str(row["contribution_id"]), "kind": "personal_to_family_transfer",
                          "date": str(row["requested_on"]), "amount": float(row["amount"]),
                          "description": "Contribuição aguardando confirmação", "contributor_id": row["contributor_id"], "status": "pending"})
    return {"year": year, "month": month, **_statement_page(items, offset, limit)}


@api_router.get("/family/reimbursements")
async def list_family_reimbursements(user: dict = Depends(get_user)):
    family_id, user_id, membership = await require_family_membership_scope(user)
    filters = {"family_id": family_id, "status": {"$in": ["pending", "paid"]}}
    if membership.get("role") not in {"owner", "admin"}:
        filters["requested_by_user_id"] = user_id
    return await db.family_reimbursements.find(filters, NOID).sort("created_at", -1).to_list(100)


@api_router.post("/family/reimbursements/{reimbursement_id}/pay")
async def pay_family_reimbursement(
    reimbursement_id: str, body: ReimbursementPaymentIn, user: dict = Depends(get_user)
):
    await require_family_manager_scope(user)
    raise HTTPException(403, "Reembolsos pelo caixa familiar não são permitidos.")


@api_router.post("/family/reimbursements/paid")
async def record_family_reimbursement_paid(
    body: FamilyReimbursementPaidIn, user: dict = Depends(get_user)
):
    await require_family_manager_scope(user)
    raise HTTPException(403, "Reembolsos pelo caixa familiar não são permitidos.")


@api_router.put("/entries")
async def set_entry(body: EntryIn, user: dict = Depends(get_user)):
    family_id, _, _ = await require_family_manager_scope(user)
    require_open_period(body.year, body.month)
    if not 1 <= body.month <= 12:
        raise HTTPException(400, "Mês inválido")
    if body.apply_all:
        value = max(body.value or 0, 0)
        if body.ref_type == "member":
            res = await db.members.update_one({"member_id": body.ref_id, "family_id": family_id}, {"$set": {"default_income": value}})
        else:
            res = await db.categories.update_one({"category_id": body.ref_id, "family_id": family_id, "kind": "fixed"},
                                                 {"$set": {"default_value": value}})
        if res.matched_count == 0:
            raise HTTPException(400, "Não é possível aplicar a todos os meses")
        # remove overrides from this month onward so the new monthly value applies
        await db.entries.delete_many({"family_id": family_id, "ref_id": body.ref_id,
                                      "$or": [{"year": {"$gt": body.year}},
                                              {"year": body.year, "month": {"$gte": body.month}}]})
        return {"ok": True}
    key = {"family_id": family_id, "year": body.year, "month": body.month, "ref_id": body.ref_id}
    if body.value is None:
        await db.entries.delete_one(key)
    else:
        await db.entries.update_one(key, {"$set": {"value": max(body.value, 0), "ref_type": body.ref_type}}, upsert=True)
    return {"ok": True}


async def load(family_id: str, year: int):
    members = await db.members.find({"family_id": family_id}, {"_id": 0, "created_at": 0}).sort("order", 1).to_list(100)
    cats = await db.categories.find({"family_id": family_id}, {"_id": 0, "created_at": 0}).sort("order", 1).to_list(500)
    entries = await db.entries.find({"family_id": family_id, "year": year}, NOID).to_list(10000)
    emap = {(e["month"], e["ref_id"]): e["value"] for e in entries}
    history = await db.recurring_default_history.find({"family_id": family_id, "year": year,
                                                       "ref_type": {"$in": ["member", "category"]}}, NOID).to_list(6000)
    # An explicit monthly entry always wins over the archived recurring default.
    for row in history:
        emap.setdefault((row["month"], row["ref_id"]), row["value"])
    return members, cats, emap


def _movement_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value:
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return None
    return None


def family_budget_actuals(movements: list[dict], paid_bills: list[dict], cats: list[dict], emap: dict, year: int) -> dict:
    """Build one actual-by-category view without changing planned budget rows.

    Direct member expenses and family-cash expenses are already shared family
    movements. A bill marked paid is also an actual, unless a corresponding
    family-cash movement exists; that guard keeps the two existing payment
    mechanisms from counting the same bill twice.
    """
    actuals: dict[tuple[int, str], float] = {}
    cash_payment_keys: set[tuple[int, str]] = set()
    for movement in movements:
        movement_date = _movement_date(movement.get("occurred_on"))
        category_id = movement.get("category_id")
        if movement_date is None or movement_date.year != year or not category_id:
            continue
        if movement.get("kind") not in {"direct_family_expense", "family_cash_expense"}:
            continue
        key = (movement_date.month, category_id)
        actuals[key] = actuals.get(key, 0.0) + float(movement.get("amount") or 0)
        if movement.get("kind") == "family_cash_expense":
            cash_payment_keys.add(key)

    category_by_id = {category["category_id"]: category for category in cats}
    for paid_bill in paid_bills:
        category_id = paid_bill.get("category_id")
        month = paid_bill.get("month")
        category = category_by_id.get(category_id)
        if not category or not isinstance(month, int) or not 1 <= month <= 12:
            continue
        key = (month, category_id)
        if key in cash_payment_keys:
            continue
        override = emap.get(key)
        value = override if override is not None else category.get("default_value", 0)
        actuals[key] = actuals.get(key, 0.0) + float(value or 0)
    return actuals


async def load_family_budget_actuals(family_id: str, year: int, cats: list[dict], emap: dict) -> dict:
    start = date(year, 1, 1)
    end = date(year + 1, 1, 1)
    movements = await db.family_financial_movements.find({
        "family_id": family_id,
        "kind": {"$in": ["direct_family_expense", "family_cash_expense"]},
        "occurred_on": {"$gte": start, "$lt": end},
    }, NOID).to_list(10000)
    paid_bills = await db.bill_payments.find({"family_id": family_id, "year": year}, NOID).to_list(5000)
    return family_budget_actuals(movements, paid_bills, cats, emap, year)


def compute_month(month: int, members, cats, emap, actuals: dict | None = None) -> dict:
    actuals = actuals or {}
    income, fixed, variable = [], [], []
    for m in members:
        ov = emap.get((month, m["member_id"]))
        income.append({"ref_type": "member", "id": m["member_id"], "name": m["name"], "icon": "account",
                       "color": m.get("color"), "photo_url": m.get("photo_url"), "kind": "member", "default_value": m["default_income"],
                       "value": ov if ov is not None else m["default_income"], "actual_value": 0.0,
                       "overridden": ov is not None})
    for c in cats:
        ov = emap.get((month, c["category_id"]))
        if c["kind"] == "fixed":
            val, default = (ov if ov is not None else c["default_value"]), c["default_value"]
        else:
            val, default = (ov or 0.0), 0.0
        row = {"ref_type": "category", "id": c["category_id"], "name": c["name"], "icon": c["icon"],
               "color": None, "kind": c["kind"], "default_value": default, "value": val, "overridden": ov is not None,
               "actual_value": actuals.get((month, c["category_id"]), 0.0),
               "member_id": c.get("member_id"), "due_day": c.get("due_day")}
        {"income_extra": income, "fixed": fixed, "variable": variable}[c["kind"]].append(row)
    ti = sum(r["value"] for r in income)
    tf = sum(r["value"] for r in fixed)
    tv = sum(r["value"] for r in variable)
    te = tf + tv
    taf = sum(r["actual_value"] for r in fixed)
    tav = sum(r["actual_value"] for r in variable)
    tae = taf + tav
    status = "" if ti == 0 and te == 0 else ("POSITIVO" if ti - te >= 0 else "NEGATIVO")
    return {"month": month, "sections": {"income": income, "fixed": fixed, "variable": variable},
            "totals": {"income": ti, "fixed": tf, "variable": tv, "expenses": te, "balance": ti - te,
                       "planned_expenses": te, "actual_fixed": taf, "actual_variable": tav,
                       "actual_expenses": tae, "actual_balance": ti - tae,
                       "pct": (te / ti) if ti else None, "actual_pct": (tae / ti) if ti else None,
                       "status": status}}


@api_router.get("/month/{year}/{month}")
async def get_month(year: int, month: int, family_id: str = Depends(get_family_id)):
    if not 1 <= month <= 12:
        raise HTTPException(400, "Mês inválido")
    members, cats, emap = await load(family_id, year)
    actuals = await load_family_budget_actuals(family_id, year, cats, emap)
    await attach_member_photos(members)
    return {"year": year, **compute_month(month, members, cats, emap, actuals)}


@api_router.get("/year/{year}")
async def get_year(year: int, family_id: str = Depends(get_family_id), _report_user: dict = Depends(require_report_session)):
    members, cats, emap = await load(family_id, year)
    actuals = await load_family_budget_actuals(family_id, year, cats, emap)
    months, agg = [], {}
    ti = te = tae = 0.0
    for m in range(1, 13):
        r = compute_month(m, members, cats, emap, actuals)
        t = r["totals"]
        ti += t["income"]
        te += t["expenses"]
        tae += t["actual_expenses"]
        months.append({"month": m, "income": t["income"], "expenses": t["expenses"], "fixed": t["fixed"],
                       "variable": t["variable"], "balance": t["balance"], "status": t["status"],
                       "planned_expenses": t["planned_expenses"], "actual_expenses": t["actual_expenses"],
                       "actual_balance": t["actual_balance"]})
        for row in r["sections"]["fixed"] + r["sections"]["variable"]:
            a = agg.setdefault(row["id"], {"id": row["id"], "name": row["name"], "icon": row["icon"],
                                           "kind": row["kind"], "value": 0.0, "actual_value": 0.0})
            a["value"] += row["value"]
            a["actual_value"] += row["actual_value"]
    breakdown = sorted([a for a in agg.values() if a["value"] > 0 or a["actual_value"] > 0],
                       key=lambda a: -max(a["value"], a["actual_value"]))
    for a in breakdown:
        a["pct"] = a["value"] / te if te else 0
        a["actual_pct"] = a["actual_value"] / tae if tae else 0
    return {"year": year, "months": months,
            "totals": {"income": ti, "expenses": te, "planned_expenses": te,
                       "actual_expenses": tae, "balance": ti - te, "actual_balance": ti - tae,
                       "pct": (te / ti) if ti else None, "actual_pct": (tae / ti) if ti else None},
            "breakdown": breakdown}


@api_router.post("/month/{year}/{month}/copy-previous")
async def copy_previous(year: int, month: int, user: dict = Depends(get_user)):
    """Copy last month's expenses (variable values + fixed month-only values) into empty items of this month."""
    family_id, _, _ = await require_family_manager_scope(user)
    require_open_period(year, month)
    if not 1 <= month <= 12:
        raise HTTPException(400, "Mês inválido")
    py, pm = (year - 1, 12) if month == 1 else (year, month - 1)
    cats = await db.categories.find({"family_id": family_id, "kind": {"$in": ["variable", "fixed"]}}, NOID).to_list(500)
    cat_ids = [c["category_id"] for c in cats]
    prev = await db.entries.find({"family_id": family_id, "year": py, "month": pm, "ref_id": {"$in": cat_ids}}, NOID).to_list(1000)
    current = {e["ref_id"] for e in await db.entries.find(
        {"family_id": family_id, "year": year, "month": month}, NOID).to_list(1000)}
    copied = 0
    for e in prev:
        if e["ref_id"] in current or not e.get("value"):
            continue
        await db.entries.insert_one({"family_id": family_id, "year": year, "month": month, "ref_id": e["ref_id"],
                                     "ref_type": "category", "value": e["value"], "updated_at": now()})
        copied += 1
    return {"copied": copied}


# ---------------------------------------------------------------- spending per person
@api_router.get("/people/{year}")
async def people_year(year: int, family_id: str = Depends(get_family_id)):
    members, cats, emap = await load(family_id, year)
    await attach_member_photos(members)
    out = []
    for m in members:
        own = [c for c in cats if c.get("member_id") == m["member_id"] and c["kind"] in ("variable", "fixed")]
        months = []
        for mo in range(1, 13):
            total = 0.0
            for c in own:
                ov = emap.get((mo, c["category_id"]))
                total += (ov if ov is not None else c["default_value"]) if c["kind"] == "fixed" else (ov or 0.0)
            months.append(total)
        out.append({"member_id": m["member_id"], "name": m["name"], "color": m.get("color"), "photo_url": m.get("photo_url"),
                    "categories": [{"id": c["category_id"], "name": c["name"], "icon": c["icon"]} for c in own],
                    "months": months, "total": sum(months)})
    return {"year": year, "members": out}


# ---------------------------------------------------------------- savings goals
async def goal_out(g: dict) -> dict:
    deps = await db.goal_deposits.find({"goal_id": g["goal_id"]}, NOID).sort([("year", 1), ("month", 1)]).to_list(1000)
    saved = sum(d["amount"] for d in deps)
    return {"goal_id": g["goal_id"], "name": g["name"], "icon": g["icon"], "target": g["target"], "saved": saved,
            "pct": (saved / g["target"]) if g["target"] else 0,
            "deposits": [{"year": d["year"], "month": d["month"], "amount": d["amount"]} for d in deps]}


@api_router.get("/goals")
async def list_goals(family_id: str = Depends(get_family_id)):
    goals = await db.goals.find({"family_id": family_id}, NOID).sort("created_at", 1).to_list(100)
    return [await goal_out(g) for g in goals]


@api_router.post("/goals")
async def add_goal(body: GoalIn, family_id: str = Depends(get_family_id)):
    if not body.name.strip() or body.target <= 0:
        raise HTTPException(400, "Digite o nome e o valor da meta")
    g = {"goal_id": new_id("goal"), "family_id": family_id, "name": body.name.strip(), "icon": body.icon,
         "target": body.target, "created_at": now()}
    await db.goals.insert_one(g)
    return await goal_out(g)


@api_router.put("/goals/{goal_id}")
async def update_goal(goal_id: str, body: GoalIn, family_id: str = Depends(get_family_id)):
    if not body.name.strip() or body.target <= 0:
        raise HTTPException(400, "Digite o nome e o valor da meta")
    res = await db.goals.update_one({"goal_id": goal_id, "family_id": family_id},
                                    {"$set": {"name": body.name.strip(), "icon": body.icon, "target": body.target}})
    if res.matched_count == 0:
        raise HTTPException(404, "Meta não encontrada")
    return await goal_out(await db.goals.find_one({"goal_id": goal_id}, NOID))


@api_router.delete("/goals/{goal_id}")
async def delete_goal(goal_id: str, family_id: str = Depends(get_family_id)):
    await db.goals.delete_one({"goal_id": goal_id, "family_id": family_id})
    await db.goal_deposits.delete_many({"goal_id": goal_id})
    return {"ok": True}


@api_router.put("/goals/{goal_id}/deposit")
async def set_deposit(goal_id: str, body: DepositIn, family_id: str = Depends(get_family_id)):
    require_open_period(body.year, body.month)
    g = await db.goals.find_one({"goal_id": goal_id, "family_id": family_id}, NOID)
    if not g:
        raise HTTPException(404, "Meta não encontrada")
    if not 1 <= body.month <= 12:
        raise HTTPException(400, "Mês inválido")
    key = {"goal_id": goal_id, "year": body.year, "month": body.month}
    if not body.amount:
        await db.goal_deposits.delete_one(key)
    else:
        await db.goal_deposits.update_one(key, {"$set": {"amount": max(body.amount, 0)}}, upsert=True)
    return await goal_out(g)


# ---------------------------------------------------------------- export
MONTHS_SHORT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


async def year_table(family_id: str, year: int):
    members, cats, emap = await load(family_id, year)
    actuals = await load_family_budget_actuals(family_id, year, cats, emap)
    data = [compute_month(m, members, cats, emap, actuals) for m in range(1, 13)]
    blocks = []
    actual_blocks = []
    for key, title, total_title in [("income", "RENDA", "TOTAL RENDA"), ("fixed", "DESPESAS FIXAS", "TOTAL FIXAS"),
                                    ("variable", "DESPESAS VARIÁVEIS", "TOTAL VARIÁVEIS")]:
        rows = [(r["name"], [d["sections"][key][i]["value"] for d in data]) for i, r in enumerate(data[0]["sections"][key])]
        totals = [sum(d["sections"][key][i]["value"] for i in range(len(d["sections"][key]))) for d in data]
        blocks.append((title, rows, total_title, totals))
        if key != "income":
            actual_rows = [(r["name"], [d["sections"][key][i]["actual_value"] for d in data]) for i, r in enumerate(data[0]["sections"][key])]
            actual_totals = [sum(d["sections"][key][i]["actual_value"] for i in range(len(d["sections"][key]))) for d in data]
            actual_blocks.append((f"{title} REALIZADAS", actual_rows, f"{total_title} REALIZADAS", actual_totals))
    summary = [
        ("TOTAL DESPESAS", [d["totals"]["expenses"] for d in data]),
        ("SALDO DO MÊS", [d["totals"]["balance"] for d in data]),
    ]
    actual_summary = [
        ("TOTAL DESPESAS REALIZADAS", [d["totals"]["actual_expenses"] for d in data]),
        ("SALDO APÓS REALIZADO", [d["totals"]["actual_balance"] for d in data]),
    ]
    status = [d["totals"]["status"] for d in data]
    pct = [d["totals"]["pct"] for d in data]
    actual_pct = [d["totals"]["actual_pct"] for d in data]
    return blocks, summary, status, pct, actual_blocks, actual_summary, actual_pct


def money(v: float) -> str:
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if v < 0 else ''}R$ {s}"


@api_router.get("/export/{year}.xlsx")
async def export_xlsx(year: int, family_id: str = Depends(get_family_id), _report_user: dict = Depends(require_report_session)):
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from fastapi.responses import StreamingResponse

    fam = await db.families.find_one({"family_id": family_id}, NOID)
    blocks, summary, status, pct, actual_blocks, actual_summary, actual_pct = await year_table(family_id, year)
    wb = Workbook()
    ws = wb.active
    ws.title = "Lançamentos"
    head_fill = PatternFill("solid", fgColor="3B825C")
    total_fill = PatternFill("solid", fgColor="D1E5D7")
    bold, white = Font(bold=True), Font(bold=True, color="FFFFFF")
    fmt = '"R$" #,##0.00'
    ws.append([f"ORÇAMENTO DA FAMÍLIA – {fam['name']} – {year}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    for title, rows, total_title, totals in blocks:
        ws.append([title, *MONTHS_SHORT, "Total ano"])
        for c in ws[ws.max_row]:
            c.fill, c.font = head_fill, white
        for name, vals in rows:
            ws.append([name, *vals, sum(vals)])
        ws.append([total_title, *totals, sum(totals)])
        for c in ws[ws.max_row]:
            c.fill, c.font = total_fill, bold
        ws.append([])
    for name, vals in summary:
        ws.append([name, *vals, sum(vals)])
        for c in ws[ws.max_row]:
            c.font = bold
    ws.append([])
    for title, rows, total_title, totals in actual_blocks:
        ws.append([title, *MONTHS_SHORT, "Total ano"])
        for c in ws[ws.max_row]:
            c.fill, c.font = head_fill, white
        for name, vals in rows:
            ws.append([name, *vals, sum(vals)])
        ws.append([total_title, *totals, sum(totals)])
        for c in ws[ws.max_row]:
            c.fill, c.font = total_fill, bold
        ws.append([])
    for name, vals in actual_summary:
        ws.append([name, *vals, sum(vals)])
        for c in ws[ws.max_row]:
            c.font = bold
    ws.append(["SITUAÇÃO", *status])
    ws.append(["% da renda gasta", *[p if p is not None else "" for p in pct]])
    ws.append(["% da renda realizada", *[p if p is not None else "" for p in actual_pct]])
    for row in ws.iter_rows(min_row=3):
        for c in row[1:]:
            if isinstance(c.value, (int, float)):
                c.number_format = "0%" if row[0].value in {"% da renda gasta", "% da renda realizada"} else fmt
            c.alignment = Alignment(horizontal="right")
    ws.column_dimensions["A"].width = 34
    for col in "BCDEFGHIJKLMN":
        ws.column_dimensions[col].width = 13

    goals = await db.goals.find({"family_id": family_id}, NOID).to_list(100)
    if goals:
        wg = wb.create_sheet("Metas")
        wg.append(["Meta", "Valor da meta", "Guardado", "% atingido"])
        for c in wg[1]:
            c.fill, c.font = head_fill, white
        for g in goals:
            o = await goal_out(g)
            wg.append([o["name"], o["target"], o["saved"], o["pct"]])
            wg.cell(wg.max_row, 2).number_format = fmt
            wg.cell(wg.max_row, 3).number_format = fmt
            wg.cell(wg.max_row, 4).number_format = "0%"
        wg.column_dimensions["A"].width = 30

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="orcamento_familia_{year}.xlsx"'})


@api_router.get("/export/{year}/html")
async def export_html(year: int, family_id: str = Depends(get_family_id), _report_user: dict = Depends(require_report_session)):
    from html import escape
    fam = await db.families.find_one({"family_id": family_id}, NOID)
    blocks, summary, status, pct, actual_blocks, actual_summary, actual_pct = await year_table(family_id, year)

    def cells(vals, total=True):
        tds = "".join(f"<td>{money(v) if v else '–'}</td>" for v in vals)
        return tds + (f"<td><b>{money(sum(vals))}</b></td>" if total else "")

    head = "<tr><th></th>" + "".join(f"<th>{m}</th>" for m in MONTHS_SHORT) + "<th>Total</th></tr>"
    body = ""
    for title, rows, total_title, totals in blocks:
        body += f"<tr class='sec'><td colspan='14'>{title}</td></tr>"
        body += "".join(f"<tr><td>{escape(n)}</td>{cells(v)}</tr>" for n, v in rows)
        body += f"<tr class='tot'><td>{total_title}</td>{cells(totals)}</tr>"
    for n, v in summary:
        body += f"<tr class='tot'><td>{n}</td>{cells(v)}</tr>"
    body += "<tr class='sec'><td colspan='14'>DESPESAS REALIZADAS</td></tr>"
    for title, rows, total_title, totals in actual_blocks:
        body += f"<tr class='sec'><td colspan='14'>{title}</td></tr>"
        body += "".join(f"<tr><td>{escape(n)}</td>{cells(v)}</tr>" for n, v in rows)
        body += f"<tr class='tot'><td>{total_title}</td>{cells(totals)}</tr>"
    for n, v in actual_summary:
        body += f"<tr class='tot'><td>{n}</td>{cells(v)}</tr>"
    body += "<tr><td>SITUAÇÃO</td>" + "".join(
        f"<td class='{'pos' if s == 'POSITIVO' else 'neg' if s else ''}'>{s or '–'}</td>" for s in status) + "<td></td></tr>"
    body += "<tr><td>% da renda gasta</td>" + "".join(
        f"<td>{round(p * 100)}%</td>" if p is not None else "<td>–</td>" for p in pct) + "<td></td></tr>"
    body += "<tr><td>% da renda realizada</td>" + "".join(
        f"<td>{round(p * 100)}%</td>" if p is not None else "<td>–</td>" for p in actual_pct) + "<td></td></tr>"
    html = f"""<html><head><meta charset='utf-8'><style>
    @page {{ size: A4 landscape; margin: 12mm; }}
    body {{ font-family: Helvetica, Arial, sans-serif; color: #1A1A19; }}
    h1 {{ color: #3B825C; font-size: 20px; margin: 0 0 8px; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 8.5px; }}
    th {{ background: #3B825C; color: #fff; padding: 4px; }}
    td {{ border-bottom: 1px solid #E3E2DD; padding: 3px 4px; text-align: right; white-space: nowrap; }}
    td:first-child {{ text-align: left; }}
    tr.sec td {{ background: #E8F3EB; font-weight: bold; text-align: left; }}
    tr.tot td {{ font-weight: bold; background: #F0EFEB; }}
    .pos {{ color: #2E7D32; font-weight: bold; }} .neg {{ color: #D32F2F; font-weight: bold; }}
    </style></head><body><h1>Orçamento da Família – {escape(fam['name'])} – {year}</h1>
    <table>{head}{body}</table></body></html>"""
    return {"html": html}


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')


@app.on_event("startup")
async def startup():
    await link_card_owners()


@app.on_event("shutdown")
async def shutdown_db_client():
    await db.close()
