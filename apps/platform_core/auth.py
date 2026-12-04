"""
ATLAS Authentication & Role-Based Access Control (RBAC)
========================================================
Supports BOTH Django Session Cookies (web frontend) and Bearer Tokens (API clients / mobile / Swagger).
Implements the 5 SRS human actor roles: citizen, analyst, teacher, student, admin.
"""
from typing import Optional, Sequence, Tuple
from django.contrib.auth import get_user_model
from ninja.errors import HttpError
from apps.platform_core.models import AuthToken, UserProfile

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
        },
    )
    if user.is_superuser and profile.role != "admin":
        profile.role = "admin"
        profile.save(update_fields=["role"])
    return profile


def require_auth(request) -> Tuple[User, UserProfile]:
    user = get_authenticated_user(request)
    if not user:
        raise HttpError(401, "Authentication required. Please log in, register, or start Guest Mode.")
    return user, get_or_create_profile(user)


def require_roles(request, allowed_roles: Sequence[str]) -> Tuple[User, UserProfile]:
    """Enforces RBAC. Admin always has superset authorization."""
    user, profile = require_auth(request)
    allowed = set(allowed_roles) | {"admin"}
    if profile.role not in allowed and not user.is_superuser:
        raise HttpError(
            403,
            f"Access denied. Your role '{profile.role}' cannot access this resource (requires: {', '.join(allowed_roles)}).",
        )
    return user, profile
