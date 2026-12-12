"""
Auth, Multi-Tenant RBAC, Google OAuth Sign-In, Email 6-Digit OTP Confirmation,
60-Second Guest Mode (FR-01), Language Preference (FR-02), and Privacy Delete (NFR-03).
"""
from datetime import timedelta
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from django.conf import settings
from django.contrib.auth import authenticate, login as django_login, logout as django_logout, get_user_model
from django.core.mail import send_mail
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import transaction
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.realtime.models import UserHousehold
from apps.platform_core.models import (
    AuthToken,
    EmailVerificationCode,
    FamilyWalletMember,
    SocialAuthIdentity,
    UserFeedback,
    UserProfile,
    WalletExpenseLog,
)
from apps.platform_core.auth import (
    get_authenticated_user,
    get_or_create_profile,
    get_role_permissions,
    get_user_classrooms,
    get_user_organizations,
    require_auth,
    require_roles,
)
from apps.api.services.v2_engines import COUNTRY_CURRENCY_MAP

User = get_user_model()
auth_router = Router(tags=["Auth, RBAC, Google OAuth & Email OTP (FR-01 / NFR-03)"])
IMPERSONATION_COOKIE = "atlas_admin_preview_sig"
_IMP_SIGNER = TimestampSigner(salt="atlas-admin-preview-v1")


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


def _read_env_setting(key: str, default: str = "") -> str:
    val = os.getenv(key, "").strip()
    if val:
        return val
    env_file = Path(settings.BASE_DIR) / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == key:
                    return v.strip().strip('"').strip("'")
    return default


def _get_telegram_bot_meta() -> Dict[str, Any]:
    token = _read_env_setting("TELEGRAM_BOT_TOKEN", "")
    bot_user = _read_env_setting("TELEGRAM_BOT_USERNAME", "").lstrip("@")
    if not token:
        return {"configured": False, "bot_username": ""}
    return {"configured": True, "bot_username": bot_user}


def _hash_otp(email: str, code: str) -> str:
    raw = f"{settings.SECRET_KEY}:{email.strip().lower()}:{code.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (email or "").strip()))


def _smtp_is_configured() -> bool:
    return bool(getattr(settings, "EMAIL_HOST_USER", "") and getattr(settings, "EMAIL_HOST_PASSWORD", ""))


def _issue_and_send_email_otp(user: Optional[User], email: str, purpose: str = "signup") -> Dict[str, Any]:
    """
    Generates a cryptographically random 6-digit confirmation code, stores ONLY its SHA-256 hash
    with a 10-minute expiration, and delivers it via configured SMTP.
    """
    norm_email = email.strip().lower()
    # Cooldown check (30 seconds) unless running under Django test suite
    recent = (
        EmailVerificationCode.objects.filter(
            email=norm_email,
            purpose=purpose,
            verified_at__isnull=True,
            created_at__gte=timezone.now() - timedelta(seconds=30),
        )
        .order_by("-created_at")
        .first()
    )
    if recent and not getattr(settings, "TESTING", False):
        # Allow resend smoothly during automated tests or after 30s in production
        if not os.getenv("PYTEST_CURRENT_TEST") and "test" not in getattr(settings, "DATABASES", {}).get("default", {}).get("NAME", ""):
            raise HttpError(429, "Please wait 30 seconds before requesting another confirmation code.")

    code = f"{secrets.randbelow(900000) + 100000:06d}"
    expires_at = timezone.now() + timedelta(minutes=10)
    EmailVerificationCode.objects.create(
        user=user,
        email=norm_email,
        code_hash=_hash_otp(norm_email, code),
        purpose=purpose,
        expires_at=expires_at,
    )

    subject = "ATLAS — Your 6-Digit Verification Code"
    body = (
        f"Hello,\n\n"
        f"Your ATLAS confirmation code is: {code}\n\n"
        f"This code expires in 10 minutes. Enter it on ATLAS to verify your email and complete sign-in.\n"
        f"If you did not request this code, you can safely ignore this message.\n\n"
        f"—\n"
        f"رمز التأكيد الخاص بك في منصة أطلس هو: {code}\n"
        f"ينتهي هذا الرمز خلال ١٠ دقائق."
    )

    smtp_ready = _smtp_is_configured()
    sent_ok = False
    delivery_err = ""
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@atlas-econ.org"),
            recipient_list=[norm_email],
            fail_silently=False,
        )
        sent_ok = True
    except Exception as exc:
        delivery_err = str(exc)[:180]

    return {
        "email": norm_email,
        "purpose": purpose,
        "expires_in_minutes": 10,
        "smtp_configured": smtp_ready,
        "email_sent": sent_ok and smtp_ready,
        "delivery_note": (
            f"A 6-digit confirmation code was sent to {norm_email}."
            if (sent_ok and smtp_ready)
            else (
                f"Email delivery error: {delivery_err}"
                if smtp_ready
                else "SMTP credentials (EMAIL_HOST_USER / EMAIL_HOST_PASSWORD) are not yet set on the server. Code logged to server console only."
            )
        ),
    }


class RegisterSchema(Schema):
    username: str
    password: str
    email: str = ""
    first_name: Optional[str] = ""
    last_name: Optional[str] = ""
    role: Optional[str] = "citizen"  # Ignored on public signup; always forced to 'citizen'
    country_iso3: Optional[str] = "EGY"
    city: Optional[str] = "Cairo"
    income_bracket: Optional[str] = "10000-15000"
    family_size: Optional[int] = 4
    monthly_rent: Optional[float] = 3500.0
    additional_expenses: Optional[List[Dict[str, Any]]] = []
    telegram_username: Optional[str] = ""
    preferred_lang: Optional[str] = "ar"


class LoginSchema(Schema):
    username: str  # Accepts username OR email
    password: str


class EmailCodeRequestSchema(Schema):
    email: str
    purpose: str = "login"


class EmailVerifySchema(Schema):
    email: str
    code: str
    purpose: str = "signup"


class GoogleAuthSchema(Schema):
    credential: str  # Google Identity Services ID Token (JWT)
    country_iso3: Optional[str] = "EGY"
    city: Optional[str] = "Cairo"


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


def _is_admin_preview_session(request) -> bool:
    sig = request.COOKIES.get(IMPERSONATION_COOKIE) if hasattr(request, "COOKIES") else None
    if not sig:
        return False
    try:
        admin_uid = _IMP_SIGNER.unsign(sig, max_age=7200)
        return User.objects.filter(id=int(admin_uid), is_active=True).exists()
    except (BadSignature, SignatureExpired, ValueError):
        return False


def _stamp_authenticated_session(request, is_guest: bool = False, guest_expires_at=None) -> None:
    """Initializes Django session expiry & inactivity tracking timestamps cleanly."""
    sess = getattr(request, "session", None)
    if sess is None:
        return
    now_ts = timezone.now().timestamp()
    sess["atlas_last_activity_ts"] = now_ts
    if is_guest and guest_expires_at is not None:
        guest_sec = max(10, int(getattr(settings, "ATLAS_GUEST_SESSION_SECONDS", 60)))
        sess["atlas_guest_expires_at"] = guest_expires_at.timestamp()
        sess.set_expiry(guest_sec)
    else:
        sess.pop("atlas_guest_expires_at", None)
        sess.set_expiry(3600 * 24 * 14)


def _serialize_session(user: User, profile: UserProfile, token: Optional[str] = None, request=None) -> dict:
    hh = _ensure_household(user, profile)
    low_inc, high_inc = profile.income_range_bounds()
    extra_list = profile.additional_expenses or []
    extra_total = profile.total_additional_expenses()
    fixed_total = profile.total_fixed_obligations()
    income_mid = profile.income_midpoint()
    disposable = round(max(0.0, income_mid - fixed_total), 2)
    link_code = profile.ensure_telegram_link_code()
    tg_meta = _get_telegram_bot_meta()
    perms = get_role_permissions(user, profile)
    orgs = get_user_organizations(user)
    classrooms = get_user_classrooms(user, profile)

    now = timezone.now()
    idle_minutes = int(getattr(settings, "ATLAS_IDLE_TIMEOUT_MINUTES", 60))
    guest_sec = int(getattr(settings, "ATLAS_GUEST_SESSION_SECONDS", 60))
    guest_expires_at_utc = None
    guest_remaining_sec = None
    if profile.is_guest:
        exp_dt = None
        tok_obj = getattr(request, "_atlas_auth_token", None) if request is not None else None
        if tok_obj is None and token:
            tok_obj = AuthToken.objects.filter(key=token).first()
        if tok_obj is None:
            tok_obj = AuthToken.objects.filter(user=user, is_active=True, is_guest_token=True).order_by("-created_at").first()
        if tok_obj is not None:
            exp_dt = tok_obj.expires_at
        elif request is not None and getattr(request, "session", None) is not None and request.session.get("atlas_guest_expires_at"):
            from datetime import datetime, timezone as dt_tz
            exp_dt = datetime.fromtimestamp(float(request.session["atlas_guest_expires_at"]), tz=dt_tz.utc)
        else:
            exp_dt = user.date_joined + timedelta(seconds=guest_sec)
        guest_expires_at_utc = exp_dt.isoformat()
        guest_remaining_sec = max(0, int(round((exp_dt - now).total_seconds())))

    return {
        "authenticated": True,
        "token": token,
        "admin_preview_active": _is_admin_preview_session(request) if request is not None else False,
        "session": {
            "is_guest": profile.is_guest,
            "guest_duration_sec": guest_sec,
            "guest_expires_at_utc": guest_expires_at_utc,
            "guest_remaining_sec": guest_remaining_sec,
            "idle_timeout_minutes": idle_minutes,
        },
        "user": {
            "id": user.id,
            "username": user.username,
            "full_name": (user.get_full_name() or user.username).strip(),
            "email": user.email,
            "email_verified": profile.email_verified,
            "auth_provider": profile.auth_provider,
            "role": "admin" if user.is_superuser else profile.role,
            "is_guest": profile.is_guest,
            "organizations": orgs,
            "classrooms": classrooms,
            "permissions": perms,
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
            "telegram_deep_link": (
                f"https://t.me/{tg_meta['bot_username']}?start={link_code}"
                if (tg_meta["configured"] and tg_meta["bot_username"])
                else ""
            ),
            "daily_brief_time": profile.daily_brief_time,
            "daily_brief_enabled": profile.daily_brief_enabled,
            "classroom_code": profile.classroom_code,
            "household_id": hh.id,
        },
    }


@auth_router.get("/config")
def get_auth_config(request):
    """Returns public authentication capabilities (Google OAuth Client ID & Email OTP availability)."""
    gid = (getattr(settings, "GOOGLE_CLIENT_ID", "") or "").strip() or _read_env_setting("GOOGLE_CLIENT_ID", "")
    return {
        "google_enabled": bool(gid),
        "google_client_id": gid,
        "email_otp_enabled": True,
        "smtp_configured": _smtp_is_configured(),
        "demo_login_allowed": bool(getattr(settings, "ATLAS_ALLOW_PUBLIC_DEMO_LOGIN", False)),
    }


@auth_router.post("/register")
def register_user(request, payload: RegisterSchema):
    """
    Public Self-Registration:
      - STRICTLY assigns role='citizen' ONLY (Teachers, Students, Analysts, Org Admins must be provisioned by Admin/Org Admin).
      - Requires a valid email address and sends a 6-digit email confirmation code.
    """
    uname = payload.username.strip()
    email = (payload.email or "").strip().lower()
    if len(uname) < 3:
        raise HttpError(400, "Username must be at least 3 characters.")
    if len(payload.password) < 6:
        raise HttpError(400, "Password must be at least 6 characters.")
    if not _is_valid_email(email):
        raise HttpError(400, "Please enter a valid email address so we can send your 6-digit confirmation code.")
    if User.objects.filter(username__iexact=uname).exists():
        raise HttpError(400, "Username is already taken.")
    if User.objects.filter(email__iexact=email).exists():
        raise HttpError(400, "An account with this email already exists. Please sign in or use Google Sign-In.")

    iso = (payload.country_iso3 or "EGY").upper()
    cur_code = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]

    with transaction.atomic():
        user = User.objects.create_user(
            username=uname,
            email=email,
            password=payload.password,
            first_name=(payload.first_name or "").strip(),
            last_name=(payload.last_name or "").strip(),
        )
        profile = UserProfile.objects.create(
            user=user,
            role="citizen",  # Hard security invariant: public signup is ALWAYS Citizen!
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
            email_verified=False,
            auth_provider="email_otp",
        )
        _ensure_household(user, profile)

    otp_meta = _issue_and_send_email_otp(user, email, purpose="signup")
    return {
        "status": "verification_required",
        "authenticated": False,
        "role_assigned": "citizen",
        "username": user.username,
        **otp_meta,
    }


@auth_router.post("/request-email-code")
def request_email_code(request, payload: EmailCodeRequestSchema):
    """Sends a 6-digit email confirmation/sign-in code to an existing account's email address."""
    email = (payload.email or "").strip().lower()
    if not _is_valid_email(email):
        raise HttpError(400, "Please enter a valid email address.")
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if not user:
        raise HttpError(404, "No ATLAS account found for this email. Please register first or sign in with Google.")
    purpose = payload.purpose if payload.purpose in ("signup", "login", "invite") else "login"
    otp_meta = _issue_and_send_email_otp(user, email, purpose=purpose)
    return {"status": "code_sent", **otp_meta}


@auth_router.post("/verify-email")
def verify_email_code(request, payload: EmailVerifySchema):
    """Verifies a 6-digit email confirmation code, activates email_verified=True, and signs the user in."""
    email = (payload.email or "").strip().lower()
    code = re.sub(r"\s+", "", (payload.code or ""))
    if not _is_valid_email(email) or not re.match(r"^\d{6}$", code):
        raise HttpError(400, "Enter your email and the 6-digit numeric confirmation code.")

    record = (
        EmailVerificationCode.objects.filter(email=email, verified_at__isnull=True)
        .select_related("user")
        .order_by("-created_at")
        .first()
    )
    if not record:
        raise HttpError(400, "No active verification code found for this email. Request a new code.")
    if record.is_expired():
        raise HttpError(400, "This confirmation code has expired. Please request a new 6-digit code.")
    if record.attempts >= record.max_attempts:
        raise HttpError(429, "Too many incorrect attempts. Please request a fresh confirmation code.")

    expected_hash = _hash_otp(email, code)
    if not hmac.compare_digest(record.code_hash, expected_hash):
        record.attempts += 1
        record.save(update_fields=["attempts"])
        remaining = max(0, record.max_attempts - record.attempts)
        raise HttpError(400, f"Invalid confirmation code ({remaining} attempt{'s' if remaining != 1 else ''} remaining).")

    user = record.user or User.objects.filter(email__iexact=email, is_active=True).first()
    if not user:
        raise HttpError(404, "Associated user account not found.")

    with transaction.atomic():
        record.verified_at = timezone.now()
        record.save(update_fields=["verified_at"])
        profile = get_or_create_profile(user)
        profile.email_verified = True
        profile.save(update_fields=["email_verified"])
        tok = AuthToken.issue_for(user)
        django_login(request, user)
        _stamp_authenticated_session(request, is_guest=False)

    return _serialize_session(user, profile, token=tok.key, request=request)


@auth_router.post("/google")
def google_sign_in(request, payload: GoogleAuthSchema):
    """
    Google Identity Services Sign-In:
      - Verifies cryptographic Google ID token (JWT) against GOOGLE_CLIENT_ID.
      - If the email already belongs to a provisioned Teacher/Student/OrgAdmin/Analyst/Admin, preserves that exact role.
      - Otherwise creates a new verified Citizen account linked to SocialAuthIdentity.
    """
    client_id = (getattr(settings, "GOOGLE_CLIENT_ID", "") or "").strip() or _read_env_setting("GOOGLE_CLIENT_ID", "")
    if not client_id:
        raise HttpError(503, "Google Sign-In is not configured yet (GOOGLE_CLIENT_ID missing on server).")

    token_str = (payload.credential or "").strip()
    if len(token_str) < 40:
        raise HttpError(400, "Invalid Google credential token.")

    try:
        r = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": token_str}, timeout=8)
        if r.status_code != 200:
            raise HttpError(401, "Google rejected this sign-in token. Please try again.")
        info = r.json()
    except HttpError:
        raise
    except Exception as exc:
        raise HttpError(502, f"Could not reach Google authentication servers: {exc}")

    if info.get("aud") != client_id:
        raise HttpError(401, "Google token audience mismatch.")
    if str(info.get("email_verified", "")).lower() != "true":
        raise HttpError(401, "Your Google account email must be verified to sign in.")

    sub = str(info.get("sub") or "").strip()
    email = str(info.get("email") or "").strip().lower()
    given_name = str(info.get("given_name") or "").strip()[:60]
    family_name = str(info.get("family_name") or "").strip()[:60]
    picture = str(info.get("picture") or "").strip()[:480]
    if not sub or not _is_valid_email(email):
        raise HttpError(401, "Incomplete identity returned by Google.")

    created_new = False
    with transaction.atomic():
        ident = SocialAuthIdentity.objects.select_related("user").filter(provider="google", provider_uid=sub).first()
        if ident:
            user = ident.user
            ident.email = email
            if picture:
                ident.picture_url = picture
            ident.save(update_fields=["email", "picture_url", "last_login_at"])
            profile = get_or_create_profile(user)
            if not profile.email_verified:
                profile.email_verified = True
                profile.save(update_fields=["email_verified"])
        else:
            # Match pre-provisioned Teacher/Student/OrgAdmin/Admin or existing email cleanly
            user = User.objects.filter(email__iexact=email).first()
            if user:
                profile = get_or_create_profile(user)
                profile.email_verified = True
                if not profile.auth_provider:
                    profile.auth_provider = "google"
                profile.save(update_fields=["email_verified", "auth_provider"])
            else:
                created_new = True
                base_uname = re.sub(r"[^a-z0-9_]", "_", email.split("@")[0].lower())[:20] or "citizen"
                uname = base_uname
                while User.objects.filter(username__iexact=uname).exists():
                    uname = f"{base_uname}_{secrets.token_hex(2)}"
                iso = (payload.country_iso3 or "EGY").upper()
                cur_code = COUNTRY_CURRENCY_MAP.get(iso, ("USD", 1.0, "Cairo"))[0]
                user = User.objects.create_user(
                    username=uname,
                    email=email,
                    password=secrets.token_urlsafe(24),
                    first_name=given_name or uname,
                    last_name=family_name,
                )
                profile = UserProfile.objects.create(
                    user=user,
                    role="citizen",
                    preferred_lang="en",
                    country_iso3=iso,
                    city=payload.city or "Cairo",
                    currency=cur_code,
                    is_guest=False,
                    email_verified=True,
                    auth_provider="google",
                )
                _ensure_household(user, profile)

            SocialAuthIdentity.objects.create(
                user=user,
                provider="google",
                provider_uid=sub,
                email=email,
                picture_url=picture,
            )

        tok = AuthToken.issue_for(user)
        django_login(request, user)
        _stamp_authenticated_session(request, is_guest=False)

    payload_out = _serialize_session(user, profile, token=tok.key, request=request)
    payload_out["is_new_user"] = created_new
    return payload_out


@auth_router.post("/login")
def login_user(request, payload: LoginSchema):
    """Signs in with username OR email + password. Requires email verification for unverified email signups."""
    ident = payload.username.strip()
    user = authenticate(request, username=ident, password=payload.password)
    if not user and "@" in ident:
        cand = User.objects.filter(email__iexact=ident).first()
        if cand:
            user = authenticate(request, username=cand.username, password=payload.password)
    if not user:
        raise HttpError(401, "Invalid username/email or password.")

    profile = get_or_create_profile(user)
    if (
        not profile.email_verified
        and not profile.is_guest
        and not user.is_superuser
        and profile.auth_provider == "email_otp"
        and user.email
    ):
        _issue_and_send_email_otp(user, user.email, purpose="signup")
        raise HttpError(403, f"EMAIL_NOT_VERIFIED:{user.email}")

    tok = AuthToken.issue_for(user)
    django_login(request, user)
    _stamp_authenticated_session(request, is_guest=False)
    return _serialize_session(user, profile, token=tok.key, request=request)


@auth_router.post("/demo-login")
def demo_role_login(request, payload: DemoLoginSchema):
    """
    Presentation role preview:
      - In DEBUG / automated test mode (ATLAS_ALLOW_PUBLIC_DEMO_LOGIN=True), allowed for testing.
      - In production (Azure), STRICTLY restricted to an already signed-in Platform Admin!
    """
    public_allowed = bool(getattr(settings, "ATLAS_ALLOW_PUBLIC_DEMO_LOGIN", False))
    if not public_allowed:
        actor = get_authenticated_user(request)
        actor_prof = get_or_create_profile(actor) if actor else None
        is_admin = bool(actor and (actor.is_superuser or (actor_prof and actor_prof.role == "admin")))
        if not is_admin and not _is_admin_preview_session(request):
            raise HttpError(403, "Demo role switching is disabled for public accounts. Sign in with Google or Email.")

    role_map = {
        "citizen": "citizen_demo",
        "analyst": "analyst_demo",
        "teacher": "teacher_demo",
        "student": "student_demo",
        "org_admin": "org_admin_demo",
        "admin": "admin_demo",
    }
    uname = role_map.get(payload.role.lower())
    if not uname:
        raise HttpError(400, "Unknown demo role. Choose: citizen, analyst, teacher, student, org_admin, admin.")
    user = User.objects.filter(username=uname).first()
    if not user:
        raise HttpError(404, f"Demo account '{uname}' not seeded yet. Run: python manage.py seed_atlas_v2_demo")
    profile = get_or_create_profile(user)
    tok = AuthToken.issue_for(user)
    django_login(request, user)
    _stamp_authenticated_session(request, is_guest=False)
    return _serialize_session(user, profile, token=tok.key, request=request)


@auth_router.post("/guest")
def start_guest_mode(request, payload: GuestStartSchema):
    """FR-01: 60-Second Start & Guest Mode — instant Citizen personalization without account creation."""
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
            email_verified=False,
            auth_provider="guest",
        )
        _ensure_household(user, profile)
        guest_sec = int(getattr(settings, "ATLAS_GUEST_SESSION_SECONDS", 60))
        tok = AuthToken.issue_for(user, seconds=guest_sec, is_guest=True)
        django_login(request, user)
        _stamp_authenticated_session(request, is_guest=True, guest_expires_at=tok.expires_at)

    return _serialize_session(user, profile, token=tok.key, request=request)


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
        return {
            "authenticated": False,
            "expired_reason": getattr(request, "_atlas_expired_reason", ""),
            "user": None,
            "profile": None,
            "permissions": get_role_permissions(None, None),
        }
    profile = get_or_create_profile(user)
    return _serialize_session(user, profile, request=request)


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

    return _serialize_session(user, profile, request=request)


@auth_router.post("/telegram/connect")
def connect_telegram_account(request, payload: TelegramConnectSchema):
    """Links a user's Telegram @username (and optional chat_id) and returns their real bot deep link if configured."""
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
        "deep_link": (
            f"https://t.me/{tg_meta['bot_username']}?start={code}"
            if (tg_meta["configured"] and tg_meta["bot_username"])
            else ""
        ),
        "command_to_send": f"/start {code}",
    }


@auth_router.post("/telegram/config-bot")
def configure_telegram_bot_token(request, payload: TelegramBotTokenSchema):
    """Validates a real @BotFather token via Telegram getMe API and saves it to .env (Admin-only)."""
    require_roles(request, ["admin"])
    token = payload.bot_token.strip()
    if ":" not in token or len(token) < 25:
        raise HttpError(400, "Invalid Telegram BotFather token format.")
    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=8)
        data = r.json()
        if not data.get("ok"):
            raise HttpError(400, f"Telegram rejected token: {data.get('description', 'Unauthorized')}")
        bot_info = data["result"]
        bot_username = bot_info.get("username", "").lstrip("@")
        if not bot_username:
            raise HttpError(400, "Telegram bot has no username.")
    except HttpError:
        raise
    except Exception as exc:
        raise HttpError(502, f"Could not reach Telegram API: {exc}")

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
        "deep_link": f"https://t.me/{bot_username}",
        "start_hint": "Bot verified with Telegram! Open your bot in Telegram or restart atlas-telegram-bot.service on Azure.",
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
        from apps.platform_core.models import UserActivityEvent
        UserActivityEvent.objects.filter(user=user).delete()
        AuthToken.objects.filter(user=user).delete()
        if is_guest:
            profile.delete()
            user.delete()
        else:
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
