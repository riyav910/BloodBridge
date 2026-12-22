"""User profile, privacy consent preferences, and data-deletion request router."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.common.db import TableStore, get_store
from app.common.enums import ConsentPurpose, UserStatus
from app.common.exceptions import NotFoundError
from app.common.models import MessageResponse, utc_now_iso
from app.common.security import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/users", tags=["Users & Consents"])


class UpdateProfileRequest(BaseModel):
    fullName: str | None = Field(default=None, min_length=2, max_length=120)
    city: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)


class ConsentItem(BaseModel):
    consentId: str
    purpose: ConsentPurpose
    granted: bool
    grantedAt: str | None = None
    revokedAt: str | None = None


class UpdateConsentRequest(BaseModel):
    purpose: ConsentPurpose
    granted: bool


def _public_user(item: dict) -> dict:
    return {
        "userId": item["userId"],
        "email": item["email"],
        "fullName": item["fullName"],
        "role": item["role"],
        "status": item["status"],
        "city": item.get("city", ""),
        "district": item.get("district", ""),
        "institutionId": item.get("institutionId"),
        "createdAt": item.get("createdAt"),
        "updatedAt": item.get("updatedAt"),
    }


def _ensure_user_profile(
    store: TableStore,
    current_user: AuthenticatedUser,
    city: str = "Gorakhpur",
    district: str = "Gorakhpur",
) -> dict:
    """Lazily provision a DynamoDB profile + default opt-out consents for Cognito users."""
    existing = store.get_item(f"USER#{current_user.user_id}", "PROFILE")
    if existing is not None:
        # Keep role/institution synchronized with verified token claims (e.g. after admin group update)
        if existing.get("role") != current_user.role.value or existing.get("institutionId") != current_user.institution_id:
            existing["role"] = current_user.role.value
            existing["institutionId"] = current_user.institution_id
            existing["updatedAt"] = utc_now_iso()
            store.put_item(existing)
        return existing

    now = utc_now_iso()
    user_item = {
        "PK": f"USER#{current_user.user_id}",
        "SK": "PROFILE",
        "entityType": "User",
        "userId": current_user.user_id,
        "email": current_user.email.lower(),
        "fullName": current_user.full_name,
        "role": current_user.role.value,
        "status": UserStatus.ACTIVE.value,
        "city": city.strip() or "Gorakhpur",
        "district": district.strip() or "Gorakhpur",
        "institutionId": current_user.institution_id,
        "createdAt": now,
        "updatedAt": now,
    }
    try:
        store.put_item(user_item, condition_not_exists=True)
    except Exception:
        # Another concurrent request may have created the record first
        fetched = store.get_item(f"USER#{current_user.user_id}", "PROFILE")
        if fetched is not None:
            return fetched
        raise

    for purpose in ConsentPurpose:
        if store.get_item(f"USER#{current_user.user_id}", f"CONSENT#{purpose.value.upper()}") is None:
            store.put_item(
                {
                    "PK": f"USER#{current_user.user_id}",
                    "SK": f"CONSENT#{purpose.value.upper()}",
                    "entityType": "Consent",
                    "consentId": f"con_{current_user.user_id}_{purpose.value[:4]}",
                    "userId": current_user.user_id,
                    "purpose": purpose.value,
                    "granted": False,
                    "grantedAt": None,
                    "revokedAt": None,
                }
            )

    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="USER_PROFILE_PROVISIONED",
        resource_type="User",
        resource_id=current_user.user_id,
        metadata={"role": current_user.role.value, "source": "token_sync"},
    )
    return user_item


class SyncProfileRequest(BaseModel):
    city: str = Field(default="Gorakhpur", max_length=80)
    district: str = Field(default="Gorakhpur", max_length=80)


@router.post("/sync")
def sync_profile(
    payload: SyncProfileRequest = SyncProfileRequest(),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    """Create or synchronize the signed-in Cognito user's DynamoDB profile record."""
    item = _ensure_user_profile(store, current_user, city=payload.city, district=payload.district)
    return _public_user(item)


@router.get("/me")
def get_me(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    item = _ensure_user_profile(store, current_user)
    return _public_user(item)


@router.patch("/me")
def update_me(
    payload: UpdateProfileRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"USER#{current_user.user_id}", "PROFILE")
    if item is None:
        raise NotFoundError("User profile not found.")

    if payload.fullName is not None:
        item["fullName"] = payload.fullName.strip()
    if payload.city is not None:
        item["city"] = payload.city.strip()
    if payload.district is not None:
        item["district"] = payload.district.strip()
    item["updatedAt"] = utc_now_iso()
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="USER_PROFILE_UPDATED",
        resource_type="User",
        resource_id=current_user.user_id,
    )
    return _public_user(item)


@router.get("/me/consents", response_model=list[ConsentItem])
def get_my_consents(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> list[ConsentItem]:
    items = store.query_pk(f"USER#{current_user.user_id}", sk_prefix="CONSENT#")
    by_purpose = {it["purpose"]: it for it in items}
    result: list[ConsentItem] = []
    for purpose in ConsentPurpose:
        existing = by_purpose.get(purpose.value)
        if existing:
            result.append(
                ConsentItem(
                    consentId=existing["consentId"],
                    purpose=purpose,
                    granted=bool(existing.get("granted")),
                    grantedAt=existing.get("grantedAt"),
                    revokedAt=existing.get("revokedAt"),
                )
            )
        else:
            result.append(
                ConsentItem(
                    consentId=f"con_{current_user.user_id}_{purpose.value[:4]}",
                    purpose=purpose,
                    granted=False,
                )
            )
    return result


@router.patch("/me/consents", response_model=ConsentItem)
def update_my_consent(
    payload: UpdateConsentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> ConsentItem:
    now = utc_now_iso()
    sk = f"CONSENT#{payload.purpose.value.upper()}"
    existing = store.get_item(f"USER#{current_user.user_id}", sk)
    consent_item = {
        "PK": f"USER#{current_user.user_id}",
        "SK": sk,
        "entityType": "Consent",
        "consentId": existing["consentId"] if existing else f"con_{current_user.user_id}_{payload.purpose.value[:4]}",
        "userId": current_user.user_id,
        "purpose": payload.purpose.value,
        "granted": payload.granted,
        "grantedAt": now if payload.granted else (existing.get("grantedAt") if existing else None),
        "revokedAt": None if payload.granted else now,
    }
    store.put_item(consent_item)

    # If emergency notification consent is revoked, immediately pause donor availability
    if payload.purpose == ConsentPurpose.EMERGENCY_NOTIFICATIONS and not payload.granted:
        donor = store.get_item(f"USER#{current_user.user_id}", "DONOR")
        if donor:
            donor["availability"] = False
            donor["GSI1SK"] = f"UNAVAILABLE#USER#{current_user.user_id}"
            donor["updatedAt"] = now
            store.put_item(donor)

    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="CONSENT_GRANTED" if payload.granted else "CONSENT_REVOKED",
        resource_type="Consent",
        resource_id=consent_item["consentId"],
        metadata={"purpose": payload.purpose.value},
    )
    return ConsentItem(
        consentId=consent_item["consentId"],
        purpose=payload.purpose,
        granted=payload.granted,
        grantedAt=consent_item["grantedAt"],
        revokedAt=consent_item["revokedAt"],
    )


@router.post("/me/deactivation-request", response_model=MessageResponse)
def request_deactivation(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> MessageResponse:
    now = utc_now_iso()
    user_item = store.get_item(f"USER#{current_user.user_id}", "PROFILE")
    if user_item is None:
        raise NotFoundError("User profile not found.")
    user_item["status"] = UserStatus.DEACTIVATION_REQUESTED.value
    user_item["updatedAt"] = now
    store.put_item(user_item)

    donor = store.get_item(f"USER#{current_user.user_id}", "DONOR")
    if donor:
        donor["availability"] = False
        donor["GSI1SK"] = f"UNAVAILABLE#USER#{current_user.user_id}"
        donor["updatedAt"] = now
        store.put_item(donor)

    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="DATA_DEACTIVATION_REQUESTED",
        resource_type="User",
        resource_id=current_user.user_id,
    )
    return MessageResponse(
        message="Account deactivation and data-rights request recorded. Emergency notifications have been paused."
    )
