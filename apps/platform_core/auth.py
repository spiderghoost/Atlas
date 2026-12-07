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
from django.contrib.auth import get_user_model
from ninja.errors import HttpError
from apps.platform_core.models import (
    AuthToken,
    Classroom,
    ClassroomEnrollment,
    OrganizationMembership,
    UserProfile,
)

User = get_user_model()


def get_authenticated_user(request) -> Optional[User]:
    """Resolves the active user from either Authorization: Bearer <token> or Django session."""
    auth_header = request.headers.get("Authorization", "") or request.META.get("HTTP_AUTHORIZATION", "")
    if auth_header.startswith("Bearer "):
        token_key = auth_header[7:].strip()
        if token_key:
            tok = AuthToken.objects.select_related("user").filter(key=token_key, is_active=True).first()
            if tok and tok.is_valid():
                return tok.user
    if hasattr(request, "user") and request.user and request.user.is_authenticated:
        return request.user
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
