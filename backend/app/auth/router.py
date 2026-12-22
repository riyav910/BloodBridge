"""Authentication router: register, login, and demo role directory."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field

from app.common.db import TableStore, get_store
from app.common.enums import ConsentPurpose, UserRole, UserStatus
from app.common.exceptions import ConflictError, UnauthorizedError
from app.common.models import utc_now_iso
from app.common.security import create_access_token, hash_password, verify_password
from app.common.seed import DEMO_PASSWORD

router = APIRouter(prefix="/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    fullName: str = Field(min_length=2, max_length=120)
    role: UserRole = UserRole.REQUESTER
    city: str = Field(default="Gorakhpur", max_length=80)
    district: str = Field(default="Gorakhpur", max_length=80)
    institutionId: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    userId: str
    email: str
    fullName: str
    role: UserRole
    status: UserStatus
    city: str
    district: str
    institutionId: str | None = None
    createdAt: str


class AuthResponse(BaseModel):
    accessToken: str
    tokenType: str = "bearer"
    user: UserSummary


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, store: TableStore = Depends(get_store)) -> AuthResponse:
    # Restrict self-registration of privileged admin/verifier accounts in open signup
    if payload.role == UserRole.ADMIN:
        raise ConflictError(
            message="Platform administrator accounts cannot be self-registered.",
            code="PRIVILEGED_ROLE_BLOCKED",
        )

    email_norm = payload.email.lower()
    if store.get_item(f"EMAIL#{email_norm}", "LOOKUP") is not None:
        raise ConflictError(
            message="An account with this email address already exists.",
            code="EMAIL_ALREADY_EXISTS",
        )

    user_id = f"u_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    user_item = {
        "PK": f"USER#{user_id}",
        "SK": "PROFILE",
        "entityType": "User",
        "userId": user_id,
        "email": email_norm,
        "passwordHash": hash_password(payload.password),
        "fullName": payload.fullName.strip(),
        "role": payload.role.value,
        "status": UserStatus.ACTIVE.value,
        "city": payload.city.strip(),
        "district": payload.district.strip(),
        "institutionId": payload.institutionId,
        "createdAt": now,
        "updatedAt": now,
    }
    store.put_item(user_item, condition_not_exists=True)
    store.put_item(
        {
            "PK": f"EMAIL#{email_norm}",
            "SK": "LOOKUP",
            "entityType": "EmailIndex",
            "userId": user_id,
        },
        condition_not_exists=True,
    )

    # Seed explicit opt-out consent entries until user actively grants them
    for purpose in ConsentPurpose:
        store.put_item(
            {
                "PK": f"USER#{user_id}",
                "SK": f"CONSENT#{purpose.value.upper()}",
                "entityType": "Consent",
                "consentId": f"con_{user_id}_{purpose.value[:4]}",
                "userId": user_id,
                "purpose": purpose.value,
                "granted": False,
                "grantedAt": None,
                "revokedAt": None,
            }
        )

    store.record_audit_event(
        actor_id=user_id,
        actor_role=payload.role.value,
        action="USER_REGISTERED",
        resource_type="User",
        resource_id=user_id,
        metadata={"role": payload.role.value, "city": payload.city},
    )

    token = create_access_token(
        user_id=user_id,
        email=email_norm,
        role=payload.role,
        full_name=user_item["fullName"],
        institution_id=payload.institutionId,
    )
    return AuthResponse(
        accessToken=token,
        user=UserSummary(**{k: user_item[k] for k in UserSummary.model_fields}),
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, store: TableStore = Depends(get_store)) -> AuthResponse:
    email_norm = payload.email.lower()
    lookup = store.get_item(f"EMAIL#{email_norm}", "LOOKUP")
    if lookup is None:
        raise UnauthorizedError("Invalid email or password.")

    user_item = store.get_item(f"USER#{lookup['userId']}", "PROFILE")
    if user_item is None or not verify_password(payload.password, user_item.get("passwordHash", "")):
        raise UnauthorizedError("Invalid email or password.")

    if user_item.get("status") == UserStatus.SUSPENDED.value:
        raise UnauthorizedError("This account has been suspended. Contact support.", code="ACCOUNT_SUSPENDED")

    role = UserRole(user_item["role"])
    token = create_access_token(
        user_id=user_item["userId"],
        email=user_item["email"],
        role=role,
        full_name=user_item["fullName"],
        institution_id=user_item.get("institutionId"),
    )
    store.record_audit_event(
        actor_id=user_item["userId"],
        actor_role=role.value,
        action="USER_LOGIN",
        resource_type="User",
        resource_id=user_item["userId"],
    )
    return AuthResponse(
        accessToken=token,
        user=UserSummary(**{k: user_item[k] for k in UserSummary.model_fields}),
    )


@router.get("/demo-accounts")
def list_demo_accounts() -> dict:
    """List illustrative synthetic accounts for quick local exploration."""
    return {
        "note": "Illustrative synthetic accounts for local MVP evaluation only.",
        "password": DEMO_PASSWORD,
        "accounts": [
            {"role": UserRole.REQUESTER.value, "email": "requester@bloodbridge.org", "label": "Patient Attendant"},
            {"role": UserRole.DONOR.value, "email": "donor@bloodbridge.org", "label": "Voluntary Donor (O-)"},
            {"role": UserRole.INSTITUTION.value, "email": "bank@bloodbridge.org", "label": "Blood Bank Operations"},
            {"role": UserRole.VERIFIER.value, "email": "verifier@bloodbridge.org", "label": "Medical Verifier"},
            {"role": UserRole.ADMIN.value, "email": "admin@bloodbridge.org", "label": "Platform Admin"},
        ],
    }
