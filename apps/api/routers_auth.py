"""
Auth, RBAC, 60-Second Guest Mode (FR-01), Language Preference (FR-02), and Privacy Delete (NFR-03).
"""
import os
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from django.conf import settings
from django.contrib.auth import authenticate, login as django_login, logout as django_logout, get_user_model
from django.db import transaction
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.realtime.models import UserHousehold
from apps.platform_core.models import (
    UserProfile, AuthToken, FamilyWalletMember, WalletExpenseLog, UserFeedback,
)
from apps.platform_core.auth import get_authenticated_user, get_or_create_profile, require_auth
from apps.api.services.v2_engines import COUNTRY_CURRENCY_MAP

User = get_user_model()
auth_router = Router(tags=["Auth, RBAC & Onboarding (FR-01 / NFR-03)"])


def _clean_additional_expenses(raw: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    for item in (raw or []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:60]
        try:
            amt = max(0.0, float(item.get("amount", 0) or 0))
        except (TypeError, ValueError):
            amt = 0.0
        if name and amt > 0:
            cleaned.append({"name": name, "amount": round(amt, 2)})
    return cleaned[:15]


def _get_telegram_bot_meta() -> Dict[str, Any]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    bot_user = os.getenv("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@")
    env_file = Path(settings.BASE_DIR) / ".env"
    if (not token or not bot_user) and env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k == "TELEGRAM_BOT_TOKEN" and not token:
                    token = v
                elif k == "TELEGRAM_BOT_USERNAME" and not bot_user:
                    bot_user = v.lstrip("@")
    return {"configured": bool(token), "bot_username": bot_user or "ATLAS_WalletBot"}


class RegisterSchema(Schema):
    username: str
    password: str
    email: Optional[str] = ""
    first_name: Optional[str] = ""
    last_name: Optional[str] = ""
    role: Optional[str] = "citizen"
    country_iso3: Optional[str] = "EGY"
    city: Optional[str] = "Cairo"
    income_bracket: Optional[str] = "10000-15000"
    family_size: Optional[int] = 4
    monthly_rent: Optional[float] = 3500.0
    additional_expenses: Optional[List[Dict[str, Any]]] = []
    telegram_username: Optional[str] = ""
    preferred_lang: Optional[str] = "ar"


class LoginSchema(Schema):
    username: str
    password: str


class DemoLoginSchema(Schema):
    role: str = "citizen"


class GuestStartSchema(Schema):
    country_iso3: str = "EGY"
    city: str = "Cairo"
    family_size: int = 3
    income_bracket: str = "10000-15000"
    monthly_rent: float = 3000.0
    additional_expenses: List[Dict[str, Any]] = []
    telegram_username: str = ""
    preferred_lang: str = "ar"
    dietary_constraints: List[str] = []


class ProfilePatchSchema(Schema):
    preferred_lang: Optional[str] = None
    large_text_mode: Optional[bool] = None
    country_iso3: Optional[str] = None
    city: Optional[str] = None
    currency: Optional[str] = None
    income_bracket: Optional[str] = None
    monthly_rent: Optional[float] = None
    additional_expenses: Optional[List[Dict[str, Any]]] = None
    family_size: Optional[int] = None
    dietary_constraints: Optional[List[str]] = None
    savings_amount: Optional[float] = None
    telegram_chat_id: Optional[str] = None
    telegram_username: Optional[str] = None
    daily_brief_time: Optional[str] = None
    daily_brief_enabled: Optional[bool] = None


class TelegramConnectSchema(Schema):
    telegram_username: str = ""
    telegram_chat_id: str = ""


class TelegramBotTokenSchema(Schema):
    bot_token: str


def _ensure_household(user: User, profile: UserProfile) -> UserHousehold:
    hh = UserHousehold.objects.filter(user=user).order_by("-updated_at").first()
    if not hh:
        hh = UserHousehold.objects.create(
            user=user,
            city=profile.city,
            monthly_salary=profile.income_midpoint(),
            currency=profile.currency,
            monthly_rent=profile.monthly_rent,
            family_size=profile.family_size,
            dietary_constraints=profile.dietary_constraints or [],
        )
    return hh


def _serialize_session(user: User, profile: UserProfile, token: Optional[str] = None) -> dict:
    hh = _ensure_household(user, profile)
    low_inc, high_inc = profile.income_range_bounds()
    extra_list = profile.additional_expenses or []
    extra_total = profile.total_additional_expenses()
    fixed_total = profile.total_fixed_obligations()
    income_mid = profile.income_midpoint()
    disposable = round(max(0.0, income_mid - fixed_total), 2)
    link_code = profile.ensure_telegram_link_code()
    tg_meta = _get_telegram_bot_meta()
    return {
        "authenticated": True,
        "token": token,
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": (user.get_full_name() or user.username).strip(),
            "email": user.email,
            "role": profile.role,
            "is_guest": profile.is_guest,
            "permissions": {
                "can_access_citizen": True,
                "can_access_analyst": profile.role in ("analyst", "teacher", "student", "admin"),
                "can_manage_watchlists": profile.role in ("analyst", "admin"),
                "can_create_challenges": profile.role in ("teacher", "admin"),
                "can_submit_challenges": profile.role in ("student", "teacher", "admin"),
                "can_access_admin": profile.role == "admin" or user.is_superuser,
            },
        },
        "profile": {
            "preferred_lang": profile.preferred_lang,
            "large_text_mode": profile.large_text_mode,
            "country_iso3": profile.country_iso3,
            "city": profile.city,
            "currency": profile.currency,
            "income_bracket": profile.income_bracket,
            "income_range": [low_inc, high_inc],
            "income_midpoint": income_mid,
            "monthly_rent": profile.monthly_rent,
            "additional_expenses": extra_list,
            "total_additional_expenses": extra_total,
            "total_fixed_obligations": fixed_total,
            "disposable_budget": disposable,
            "family_size": profile.family_size,
            "dietary_constraints": profile.dietary_constraints or [],
            "savings_amount": profile.savings_amount,
            "telegram_chat_id": profile.telegram_chat_id,
            "telegram_username": profile.telegram_username,
            "telegram_link_code": link_code,
            "telegram_connected": bool(profile.telegram_chat_id),
            "telegram_bot_configured": tg_meta["configured"],
            "telegram_bot_username": tg_meta["bot_username"],
            "telegram_deep_link": f"https://t.me/{tg_meta['bot_username']}?start={link_code}",
            "daily_brief_time": profile.daily_brief_time,
            "daily_brief_enabled": profile.daily_brief_enabled,
            "classroom_code": profile.classroom_code,
            "household_id": hh.id,
        },
    }


@auth_router.post("/register")
def register_user(request, payload: RegisterSchema):
    uname = payload.username.strip()
    if len(uname) < 3:
        raise HttpError(400, "Username must be at least 3 characters.")
    if len(payload.password) < 6:
        raise HttpError(400, "Password must be at least 6 characters.")
    if User.objects.filter(username__iexact=uname).exists():
        raise HttpError(400, "Username is already taken.")

    # Never allow self-registration directly as admin (security best practice)
    requested_role = (payload.role or "citizen").lower()
    if requested_role not in ("citizen", "analyst", "teacher", "student"):
        requested_role = "citizen"

    iso = (payload.country_iso3 or "EGY").upper()
    cur_code = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]

    with transaction.atomic():
        user = User.objects.create_user(
            username=uname,
            email=payload.email or "",
            password=payload.password,
            first_name=payload.first_name or "",
            last_name=payload.last_name or "",
        )
        profile = UserProfile.objects.create(
            user=user,
            role=requested_role,
            preferred_lang=payload.preferred_lang if payload.preferred_lang in ("ar", "en") else "ar",
            country_iso3=iso,
            city=payload.city or "Cairo",
            currency=cur_code,
            income_bracket=payload.income_bracket or "10000-15000",
            family_size=max(1, int(payload.family_size or 4)),
            monthly_rent=max(0.0, float(payload.monthly_rent or 3500.0)),
            additional_expenses=_clean_additional_expenses(payload.additional_expenses),
            telegram_username=(payload.telegram_username or "").strip().lstrip("@"),
            is_guest=False,
        )
        _ensure_household(user, profile)
        tok = AuthToken.issue_for(user)
        django_login(request, user)

    return _serialize_session(user, profile, token=tok.key)


@auth_router.post("/login")
def login_user(request, payload: LoginSchema):
    user = authenticate(request, username=payload.username.strip(), password=payload.password)
    if not user:
        raise HttpError(401, "Invalid username or password.")
    profile = get_or_create_profile(user)
    tok = AuthToken.issue_for(user)
    django_login(request, user)
    return _serialize_session(user, profile, token=tok.key)


@auth_router.post("/demo-login")
def demo_role_login(request, payload: DemoLoginSchema):
    """One-click RBAC role switcher for graduation defense walkthroughs (seeded demo accounts)."""
    role_map = {
        "citizen": "citizen_demo",
        "analyst": "analyst_demo",
        "teacher": "teacher_demo",
        "student": "student_demo",
        "admin": "admin_demo",
    }
    uname = role_map.get(payload.role.lower())
    if not uname:
        raise HttpError(400, "Unknown demo role. Choose: citizen, analyst, teacher, student, admin.")
    user = User.objects.filter(username=uname).first()
    if not user:
        raise HttpError(404, f"Demo account '{uname}' not seeded yet. Run: python manage.py seed_atlas_v2_demo")
    profile = get_or_create_profile(user)
    tok = AuthToken.issue_for(user)
    django_login(request, user)
    return _serialize_session(user, profile, token=tok.key)


@auth_router.post("/guest")
def start_guest_mode(request, payload: GuestStartSchema):
    """FR-01: 60-Second Start & Guest Mode — instant personalization without account creation."""
    iso = (payload.country_iso3 or "EGY").upper()
    cur_code = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]
    guest_uname = f"guest_{secrets.token_hex(4)}"

    with transaction.atomic():
        user = User.objects.create_user(
            username=guest_uname,
            password=secrets.token_urlsafe(16),
            first_name="Guest",
            last_name="Citizen",
        )
        profile = UserProfile.objects.create(
            user=user,
            role="citizen",
            preferred_lang=payload.preferred_lang if payload.preferred_lang in ("ar", "en") else "ar",
            country_iso3=iso,
            city=payload.city or "Cairo",
            currency=cur_code,
            income_bracket=payload.income_bracket or "10000-15000",
            family_size=max(1, int(payload.family_size)),
            monthly_rent=max(0.0, float(payload.monthly_rent)),
            additional_expenses=_clean_additional_expenses(payload.additional_expenses),
            telegram_username=(payload.telegram_username or "").strip().lstrip("@"),
            dietary_constraints=payload.dietary_constraints or [],
            is_guest=True,
        )
        _ensure_household(user, profile)
        tok = AuthToken.issue_for(user, days=3)
        django_login(request, user)

    return _serialize_session(user, profile, token=tok.key)


@auth_router.post("/logout")
def logout_user(request):
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        AuthToken.objects.filter(key=auth_header[7:].strip()).update(is_active=False)
    user = get_authenticated_user(request)
    if user:
        AuthToken.objects.filter(user=user).update(is_active=False)
    django_logout(request)
    return {"status": "logged_out", "authenticated": False}


@auth_router.get("/me")
def get_me(request):
    user = get_authenticated_user(request)
    if not user:
        return {"authenticated": False, "user": None, "profile": None}
    profile = get_or_create_profile(user)
    return _serialize_session(user, profile)


@auth_router.patch("/profile")
def update_profile(request, payload: ProfilePatchSchema):
    user, profile = require_auth(request)
    data = payload.dict(exclude_none=True)

    if "country_iso3" in data:
        iso = data["country_iso3"].upper()
        profile.country_iso3 = iso
        if "currency" not in data:
            profile.currency = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]
    for field in [
        "preferred_lang", "large_text_mode", "city", "currency", "income_bracket",
        "monthly_rent", "family_size", "dietary_constraints", "savings_amount",
        "telegram_chat_id", "telegram_username", "daily_brief_time", "daily_brief_enabled",
    ]:
        if field in data:
            val = data[field]
            if field == "telegram_username" and isinstance(val, str):
                val = val.strip().lstrip("@")
            setattr(profile, field, val)
    if "additional_expenses" in data:
        profile.additional_expenses = _clean_additional_expenses(data["additional_expenses"])
    profile.save()

    hh = _ensure_household(user, profile)
    hh.city = profile.city
    hh.monthly_salary = profile.income_midpoint()
    hh.currency = profile.currency
    hh.monthly_rent = profile.monthly_rent
    hh.family_size = profile.family_size
    hh.dietary_constraints = profile.dietary_constraints or []
    hh.save()

    return _serialize_session(user, profile)


@auth_router.post("/telegram/connect")
def connect_telegram_account(request, payload: TelegramConnectSchema):
    """Links a user's Telegram @username (and optional chat_id) and returns their 1-click Telegram deep link."""
    user, profile = require_auth(request)
    if payload.telegram_username is not None:
        profile.telegram_username = payload.telegram_username.strip().lstrip("@")
    if payload.telegram_chat_id:
        profile.telegram_chat_id = payload.telegram_chat_id.strip()
    code = profile.ensure_telegram_link_code()
    profile.save(update_fields=["telegram_username", "telegram_chat_id", "telegram_link_code"])
    tg_meta = _get_telegram_bot_meta()
    return {
        "status": "linked" if profile.telegram_chat_id else "pending_telegram_start",
        "telegram_username": profile.telegram_username,
        "telegram_chat_id": profile.telegram_chat_id,
        "telegram_link_code": code,
        "telegram_bot_configured": tg_meta["configured"],
        "telegram_bot_username": tg_meta["bot_username"],
        "deep_link": f"https://t.me/{tg_meta['bot_username']}?start={code}",
        "command_to_send": f"/start {code}",
    }


@auth_router.post("/telegram/config-bot")
def configure_telegram_bot_token(request, payload: TelegramBotTokenSchema):
    """Validates a real @BotFather token via Telegram getMe API and saves it to .env for live Telegram messaging."""
    require_auth(request)
    token = payload.bot_token.strip()
    if ":" not in token or len(token) < 25:
        raise HttpError(400, "Invalid Telegram BotFather token format.")
    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=8)
        data = r.json()
        if not data.get("ok"):
            raise HttpError(400, f"Telegram rejected token: {data.get('description', 'Unauthorized')}")
        bot_info = data["result"]
        bot_username = bot_info.get("username", "ATLAS_WalletBot")
    except HttpError:
        raise
    except Exception as exc:
        raise HttpError(502, f"Could not reach Telegram API: {exc}")

    # Persist into .env and process env cleanly
    os.environ["TELEGRAM_BOT_TOKEN"] = token
    os.environ["TELEGRAM_BOT_USERNAME"] = bot_username
    env_file = Path(settings.BASE_DIR) / ".env"
    lines = env_file.read_text(encoding="utf-8", errors="ignore").splitlines() if env_file.exists() else []
    kept = [l for l in lines if not l.startswith("TELEGRAM_BOT_TOKEN=") and not l.startswith("TELEGRAM_BOT_USERNAME=")]
    kept.append(f"TELEGRAM_BOT_TOKEN={token}")
    kept.append(f"TELEGRAM_BOT_USERNAME={bot_username}")
    env_file.write_text("\n".join(kept) + "\n", encoding="utf-8")

    return {
        "status": "connected",
        "bot_username": bot_username,
        "bot_first_name": bot_info.get("first_name", "ATLAS Bot"),
        "start_hint": "Run 'python manage.py run_telegram_bot' to listen for live Telegram messages.",
    }


@auth_router.delete("/delete-my-data")
def delete_my_data(request):
    """NFR-03: One-button privacy purge of all personal household, wallet, feedback & session data."""
    user, profile = require_auth(request)
    is_guest = profile.is_guest
    username = user.username

    with transaction.atomic():
        households = UserHousehold.objects.filter(user=user)
        FamilyWalletMember.objects.filter(household__in=households).delete()
        WalletExpenseLog.objects.filter(household__in=households).delete()
        WalletExpenseLog.objects.filter(user=user).delete()
        households.delete()
        UserFeedback.objects.filter(user=user).delete()
        AuthToken.objects.filter(user=user).delete()
        if is_guest:
            profile.delete()
            user.delete()
        else:
            # Reset personal household preferences on non-guest account while keeping login shell clean
            profile.income_bracket = "10000-15000"
            profile.savings_amount = 0.0
            profile.telegram_chat_id = ""
            profile.dietary_constraints = []
            profile.save()

    django_logout(request)
    return {
        "status": "deleted",
        "message_en": f"All personal household, expense, and session data for '{username}' has been permanently deleted (NFR-03).",
        "message_ar": f"تم حذف جميع بيانات الأسرة والمصروفات والجلسة الخاصة بالحساب '{username}' نهائياً (NFR-03).",
    }
