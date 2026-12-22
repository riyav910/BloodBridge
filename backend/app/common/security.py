"""Authentication, JWT verification (Cognito + local dev HS256), RBAC, and PII helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.common.config import get_settings
from app.common.enums import UserRole
from app.common.exceptions import ForbiddenError, UnauthorizedError

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedUser:
    user_id: str
    email: str
    role: UserRole
    full_name: str
    institution_id: str | None = None


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 (stdlib, constant-time safe)."""
    salt_val = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_val}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, salt_val, expected_hex = encoded.split("$", 2)
    except ValueError:
        return False
    if scheme != "pbkdf2_sha256":
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return hmac.compare_digest(candidate.hex(), expected_hex)


def create_access_token(
    user_id: str,
    email: str,
    role: UserRole,
    full_name: str,
    institution_id: str | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "role": role.value,
        "name": full_name,
        "institution_id": institution_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


_ROLE_PRECEDENCE: tuple[UserRole, ...] = (
    UserRole.ADMIN,
    UserRole.VERIFIER,
    UserRole.INSTITUTION,
    UserRole.DONOR,
    UserRole.REQUESTER,
)

# Roles allowed from user-supplied custom:role attribute when not yet in a Cognito group.
# Privileged roles (ADMIN, VERIFIER) MUST come strictly from verified cognito:groups membership.
_SELF_ASSIGNABLE_ROLES: set[str] = {
    UserRole.REQUESTER.value,
    UserRole.DONOR.value,
    UserRole.INSTITUTION.value,
}

_JWKS_CLIENTS: dict[str, jwt.PyJWKClient] = {}


def _get_jwk_client(jwks_url: str) -> jwt.PyJWKClient:
    client = _JWKS_CLIENTS.get(jwks_url)
    if client is None:
        client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)
        _JWKS_CLIENTS[jwks_url] = client
    return client


def _resolve_cognito_role(claims: dict[str, Any]) -> UserRole:
    groups = claims.get("cognito:groups") or []
    group_set = {str(g).lower() for g in groups}
    for role in _ROLE_PRECEDENCE:
        if role.value in group_set:
            return role

    raw_custom = str(claims.get("custom:role") or "").lower()
    if raw_custom in _SELF_ASSIGNABLE_ROLES:
        return UserRole(raw_custom)
    return UserRole.REQUESTER


def decode_cognito_claims(claims: dict[str, Any], expected_client_id: str | None = None) -> AuthenticatedUser:
    """Validate Cognito token_use / client_id claims and map safely to AuthenticatedUser."""
    token_use = claims.get("token_use")
    if token_use not in ("id", "access"):
        raise UnauthorizedError("Unsupported Cognito token type.")
    if expected_client_id:
        if token_use == "id" and claims.get("aud") != expected_client_id:
            raise UnauthorizedError("Cognito ID token audience mismatch.")
        if token_use == "access" and claims.get("client_id") != expected_client_id:
            raise UnauthorizedError("Cognito access token client mismatch.")

    return AuthenticatedUser(
        user_id=claims["sub"],
        email=claims.get("email", claims.get("username", "")),
        role=_resolve_cognito_role(claims),
        full_name=claims.get("name") or claims.get("email") or "BloodBridge User",
        institution_id=claims.get("custom:institution_id") or None,
    )


def decode_access_token(token: str) -> AuthenticatedUser:
    settings = get_settings()
    if settings.auth_mode == "cognito" and settings.cognito_user_pool_id:
        issuer = (
            f"https://cognito-idp.{settings.cognito_region}.amazonaws.com/"
            f"{settings.cognito_user_pool_id}"
        )
        jwks_url = f"{issuer}/.well-known/jwks.json"
        jwk_client = _get_jwk_client(jwks_url)
        try:
            signing_key = jwk_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=issuer,
                options={"verify_aud": False},
            )
        except Exception as exc:
            raise UnauthorizedError("Invalid or expired Cognito token.") from exc
        return decode_cognito_claims(claims, expected_client_id=settings.cognito_app_client_id)

    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired access token.") from exc

    return AuthenticatedUser(
        user_id=claims["sub"],
        email=claims.get("email", ""),
        role=UserRole(claims["role"]),
        full_name=claims.get("name", "User"),
        institution_id=claims.get("institution_id"),
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    authorization: str | None = Header(default=None),
) -> AuthenticatedUser:
    token: str | None = None
    if credentials is not None:
        token = credentials.credentials
    elif authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise UnauthorizedError("Bearer authentication token is required.")
    return decode_access_token(token)


def require_roles(*allowed_roles: UserRole) -> Callable[..., AuthenticatedUser]:
    def dependency(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            raise ForbiddenError(
                message=f"Role '{user.role.value}' is not authorised for this action.",
                code="ROLE_NOT_ALLOWED",
            )
        return user

    return dependency


def anonymise_donor_alias(donor_id: str) -> str:
    """Return a non-identifying donor coordination alias safe for requester visibility."""
    digest = hashlib.sha256(donor_id.encode("utf-8")).hexdigest()[:6].upper()
    return f"Donor-{digest}"


def mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local[0]}***@{domain}"
    return f"{local[:2]}***@{domain}"
