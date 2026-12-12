"""
ATLAS Authentication & Multi-Tenant Role-Based Access Control (RBAC)
====================================================================
Supports BOTH Django Session Cookies (web frontend) and Bearer Tokens (API clients).
Enforces the 6 normalized actor roles:
  - citizen   : Public self-signup ONLY (Google or Email OTP). Household, Wallet, Globe, News, Market, Analytics, Track Record.
  - student   : Provisioned by Admin or Org Admin. Adds Teaching Lab scoped to enrolled Classrooms.
  - teacher   : Provisioned under an Organization. Adds Teaching Lab challenge authoring & classroom roster.
  - org_admin : Provisioned by Platform Admin. Manages Teachers, Students, and Classrooms inside their Organization.
  - analyst   : Provisioned by Admin/Org Admin. Adds API Docs & Watchlists/Alerts.
  - admin     : Platform Superuser. Manages Organizations, all users, 24/7 AI Site Coordinator, & System Controls.
"""
from typing import Any, Dict, List, Optional, Sequence, Tuple
from django.conf import settings
from django.contrib.auth import get_user_model, logout as django_logout
from django.utils import timezone
from ninja.errors import HttpError
from apps.platform_core.models import (
    AuthToken,
    Classroom,
    ClassroomEnrollment,
    OrganizationMembership,
    UserProfile,
)

User = get_user_model()


def _idle_timeout_seconds() -> int:
    return max(60, int(getattr(settings, "ATLAS_IDLE_TIMEOUT_MINUTES", 60)) * 60)


def _guest_session_seconds() -> int:
    return max(10, int(getattr(settings, "ATLAS_GUEST_SESSION_SECONDS", 60)))


def get_authenticated_user(request) -> Optional[User]:
    """
    Resolves the active user from either Authorization: Bearer <token> or Django session,
    strictly enforcing:
      1. 60-second Guest Preview hard expiration
      2. 60-minute Inactivity (Idle) automatic logout
    """
    now = timezone.now()
    now_ts = now.timestamp()
    idle_limit = _idle_timeout_seconds()
    guest_limit = _guest_session_seconds()

    auth_header = request.headers.get("Authorization", "") or request.META.get("HTTP_AUTHORIZATION", "")
    if auth_header.startswith("Bearer "):
        token_key = auth_header[7:].strip()
        if token_key:
            tok = AuthToken.objects.select_related("user").filter(key=token_key).first()
            if tok:
                # Honor dynamic settings-based idle limit too
                reason = ""
                if not tok.is_active:
                    reason = "revoked"
                elif tok.expires_at <= now:
                    reason = "guest_expired" if tok.is_guest_token else "expired"
                elif tok.last_activity_at and (now - tok.last_activity_at).total_seconds() >= idle_limit:
                    reason = "idle_timeout"

                if reason:
                    if tok.is_active:
                        tok.is_active = False
                        tok.save(update_fields=["is_active"])
                    setattr(request, "_atlas_expired_reason", reason)
                    if hasattr(request, "user") and getattr(request.user, "is_authenticated", False) and request.user.id == tok.user_id:
                        try:
                            django_logout(request)
                        except Exception:
                            pass
                    return None

                if tok.user and tok.user.is_active:
                    tok.touch(now=now)
                    setattr(request, "_atlas_auth_token", tok)
                    return tok.user
            return None

    if hasattr(request, "user") and request.user and request.user.is_authenticated:
        user = request.user
        is_guest = bool(
            UserProfile.objects.filter(user=user).values_list("is_guest", flat=True).first()
        )
        sess = getattr(request, "session", None)
        if is_guest:
            guest_exp_ts = sess.get("atlas_guest_expires_at") if sess is not None else None
            if guest_exp_ts is None:
                guest_exp_ts = user.date_joined.timestamp() + guest_limit
            if now_ts >= float(guest_exp_ts):
                AuthToken.objects.filter(user=user, is_active=True).update(is_active=False)
                setattr(request, "_atlas_expired_reason", "guest_expired")
                try:
                    django_logout(request)
                except Exception:
                    pass
                return None

        if sess is not None:
            last_act = sess.get("atlas_last_activity_ts")
            if last_act is not None and (now_ts - float(last_act)) >= idle_limit:
                AuthToken.objects.filter(user=user, is_active=True).update(is_active=False)
                setattr(request, "_atlas_expired_reason", "idle_timeout")
                try:
                    django_logout(request)
                except Exception:
                    pass
                return None
            if last_act is None or (now_ts - float(last_act)) >= 30:
                sess["atlas_last_activity_ts"] = now_ts
        return user

    return None


def get_or_create_profile(user: User) -> UserProfile:
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={
            "role": "admin" if (user.is_superuser or user.is_staff) else "citizen",
            "preferred_lang": "ar",
            "country_iso3": "EGY",
            "city": "Cairo",
            "currency": "EGP",
            "email_verified": bool(user.is_superuser or user.is_staff),
        },
    )
    if user.is_superuser and profile.role != "admin":
        profile.role = "admin"
        profile.email_verified = True
        profile.save(update_fields=["role", "email_verified"])
    return profile


def get_user_organizations(user: User) -> List[Dict[str, Any]]:
    memberships = (
        OrganizationMembership.objects.filter(user=user, is_active=True, organization__is_active=True)
        .select_related("organization")
    )
    return [
        {
            "organization_id": m.organization_id,
            "organization_name": m.organization.name,
            "organization_slug": m.organization.slug,
            "org_type": m.organization.org_type,
            "org_role": m.org_role,
        }
        for m in memberships
    ]


def get_user_classrooms(user: User, profile: UserProfile) -> List[Dict[str, Any]]:
    seen = {}
    for enr in ClassroomEnrollment.objects.filter(student=user, classroom__is_active=True).select_related("classroom", "classroom__organization"):
        cl = enr.classroom
        seen[cl.id] = {
            "id": cl.id,
            "code": cl.code,
            "title": cl.title,
            "organization_id": cl.organization_id,
            "organization_name": cl.organization.name,
            "relation": "student",
        }
    for cl in Classroom.objects.filter(teacher=user, is_active=True).select_related("organization"):
        seen[cl.id] = {
            "id": cl.id,
            "code": cl.code,
            "title": cl.title,
            "organization_id": cl.organization_id,
            "organization_name": cl.organization.name,
            "relation": "teacher",
        }
    return list(seen.values())


def get_role_permissions(user: Optional[User], profile: Optional[UserProfile]) -> Dict[str, bool]:
    """Single source of truth for both backend guards and frontend navigation visibility."""
    if not user or not profile:
        return {
            "can_access_citizen": True,
            "can_access_analytics": True,
            "can_access_track_record": True,
            "can_access_teaching_lab": False,
            "can_create_challenges": False,
            "can_submit_challenges": False,
            "can_access_api_docs": False,
            "can_manage_watchlists": False,
            "can_access_org_portal": False,
            "can_access_admin": False,
            "can_access_analyst": False,
        }
    role = "admin" if user.is_superuser else profile.role
    is_org_admin = role == "org_admin" or OrganizationMembership.objects.filter(
        user=user, org_role="org_admin", is_active=True, organization__is_active=True
    ).exists()
    return {
        "can_access_citizen": True,
        "can_access_analytics": True,
        "can_access_track_record": True,
        "can_access_teaching_lab": role in ("student", "teacher", "org_admin", "admin"),
        "can_create_challenges": role in ("teacher", "org_admin", "admin"),
        "can_submit_challenges": role in ("student", "teacher", "org_admin", "admin"),
        "can_access_api_docs": role in ("analyst", "admin"),
        "can_manage_watchlists": role in ("analyst", "org_admin", "admin"),
        "can_access_org_portal": is_org_admin or role == "admin",
        "can_access_admin": role == "admin" or user.is_superuser,
        "can_access_analyst": role in ("analyst", "teacher", "org_admin", "admin"),
    }


def require_auth(request) -> Tuple[User, UserProfile]:
    user = get_authenticated_user(request)
    if not user:
        raise HttpError(401, "Authentication required. Please sign in with Google, Email, or start Guest Mode.")
    return user, get_or_create_profile(user)


def require_roles(request, allowed_roles: Sequence[str]) -> Tuple[User, UserProfile]:
    """Enforces strict RBAC. Platform Admin always has superset authorization."""
    user, profile = require_auth(request)
    allowed = set(allowed_roles) | {"admin"}
    if profile.role not in allowed and not user.is_superuser:
        raise HttpError(
            403,
            f"Access denied. Your role '{profile.role}' does not have permission for this resource (requires: {', '.join(allowed_roles)}).",
        )
    return user, profile
