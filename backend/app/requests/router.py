"""Emergency blood request lifecycle management, verification, and duplicate detection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, Query, status
from pydantic import BaseModel, Field

from app.common.compatibility import compatibility_metadata
from app.common.db import TableStore, get_store
from app.common.enums import (
    BloodGroup,
    ComponentType,
    RequestStatus,
    RequestUrgency,
    UserRole,
)
from app.common.events import get_event_dispatcher
from app.common.exceptions import (
    ConflictError,
    ForbiddenError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.common.models import MEDICAL_DISCLAIMER, utc_now_iso
from app.common.security import AuthenticatedUser, anonymise_donor_alias, get_current_user, require_roles

router = APIRouter(prefix="/requests", tags=["Emergency Requests"])

# Explicit finite-state machine governing the BloodBridge request lifecycle
ALLOWED_TRANSITIONS: dict[RequestStatus, set[RequestStatus]] = {
    RequestStatus.PENDING_VERIFICATION: {
        RequestStatus.UNDER_VERIFICATION,
        RequestStatus.VERIFIED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.UNDER_VERIFICATION: {
        RequestStatus.VERIFIED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.VERIFIED: {
        RequestStatus.MATCHING,
        RequestStatus.RESPONSES_RECEIVED,
        RequestStatus.COORDINATION_IN_PROGRESS,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.MATCHING: {
        RequestStatus.RESPONSES_RECEIVED,
        RequestStatus.COORDINATION_IN_PROGRESS,
        RequestStatus.PARTIALLY_FULFILLED,
        RequestStatus.FULFILLED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.RESPONSES_RECEIVED: {
        RequestStatus.COORDINATION_IN_PROGRESS,
        RequestStatus.PARTIALLY_FULFILLED,
        RequestStatus.FULFILLED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.COORDINATION_IN_PROGRESS: {
        RequestStatus.PARTIALLY_FULFILLED,
        RequestStatus.FULFILLED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.PARTIALLY_FULFILLED: {
        RequestStatus.COORDINATION_IN_PROGRESS,
        RequestStatus.FULFILLED,
        RequestStatus.CANCELLED,
        RequestStatus.EXPIRED,
    },
    RequestStatus.FULFILLED: set(),
    RequestStatus.CANCELLED: set(),
    RequestStatus.EXPIRED: set(),
}


class CreateBloodRequest(BaseModel):
    institutionId: str
    bloodGroup: BloodGroup
    component: ComponentType
    quantityUnits: int = Field(ge=1, le=20)
    urgency: RequestUrgency = RequestUrgency.URGENT
    requiredBy: str | None = None
    clinicalNotes: str = Field(default="", max_length=500)
    searchRadiusKm: float = Field(default=15.0, ge=2, le=50)


class UpdateBloodRequest(BaseModel):
    quantityUnits: int | None = Field(default=None, ge=1, le=20)
    urgency: RequestUrgency | None = None
    requiredBy: str | None = None
    clinicalNotes: str | None = Field(default=None, max_length=500)


class VerifyRequestPayload(BaseModel):
    action: str = Field(pattern="^(start_review|approve|reject|mark_coordination|fulfill|partially_fulfill)$")
    verifiedBloodGroup: BloodGroup | None = None
    verifiedComponent: ComponentType | None = None
    verifiedQuantityUnits: int | None = Field(default=None, ge=1, le=20)
    note: str = Field(default="", max_length=400)


def _format_request(item: dict, store: TableStore | None = None) -> dict:
    data = {
        "requestId": item["requestId"],
        "requesterId": item["requesterId"],
        "institutionId": item["institutionId"],
        "institutionName": item.get("institutionName", item["institutionId"]),
        "bloodGroup": item["bloodGroup"],
        "component": item["component"],
        "quantityUnits": int(item["quantityUnits"]),
        "urgency": item["urgency"],
        "requiredBy": item.get("requiredBy"),
        "status": item["status"],
        "clinicalNotes": item.get("clinicalNotes", ""),
        "city": item.get("city", "Gorakhpur"),
        "lat": item.get("lat"),
        "lon": item.get("lon"),
        "searchRadiusKm": float(item.get("searchRadiusKm", 15.0)),
        "matchedCount": int(item.get("matchedCount", 0)),
        "acceptedCount": int(item.get("acceptedCount", 0)),
        "verifiedBy": item.get("verifiedBy"),
        "verifiedAt": item.get("verifiedAt"),
        "fulfilledAt": item.get("fulfilledAt"),
        "flagged": bool(item.get("flagged", False)),
        "flagReason": item.get("flagReason"),
        "isDemoData": bool(item.get("isDemoData", False)),
        "createdAt": item["createdAt"],
        "updatedAt": item["updatedAt"],
        "disclaimer": MEDICAL_DISCLAIMER,
    }
    if store is not None:
        inst_resps = store.query_pk(f"REQUEST#{item['requestId']}", sk_prefix="INST_RESPONSE#")
        data["institutionResponses"] = inst_resps
    return data


def _detect_duplicate_request(
    store: TableStore,
    requester_id: str,
    institution_id: str,
    blood_group: BloodGroup,
    component: ComponentType,
) -> str | None:
    """Flag potential duplicate requests created within the last 60 minutes."""
    cutoff = datetime.now(UTC) - timedelta(minutes=60)
    existing = store.query_gsi("GSI4", "GSI4PK", f"USER#{requester_id}")
    for req in existing:
        if req.get("status") in (RequestStatus.CANCELLED.value, RequestStatus.FULFILLED.value):
            continue
        if (
            req.get("institutionId") == institution_id
            and req.get("bloodGroup") == blood_group.value
            and req.get("component") == component.value
        ):
            try:
                created = datetime.fromisoformat(req["createdAt"])
            except ValueError:
                continue
            if created >= cutoff:
                return f"Similar active request ({req['requestId']}) submitted within 60 minutes."
    return None


@router.post("", status_code=status.HTTP_201_CREATED)
def create_request(
    payload: CreateBloodRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    # Check idempotency key to safely absorb retries without creating duplicate requests
    if idempotency_key:
        cached = store.check_idempotency("CREATE_REQUEST", f"{current_user.user_id}:{idempotency_key}", {})
        if cached is not None:
            return cached

    inst = store.get_item(f"INSTITUTION#{payload.institutionId}", "PROFILE")
    if inst is None:
        raise NotFoundError("Selected hospital or blood bank was not found.")

    dup_reason = _detect_duplicate_request(
        store, current_user.user_id, payload.institutionId, payload.bloodGroup, payload.component
    )

    request_id = f"req_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    required_by = payload.requiredBy or (datetime.now(UTC) + timedelta(hours=8)).isoformat()
    initial_status = RequestStatus.PENDING_VERIFICATION.value

    item = {
        "PK": f"REQUEST#{request_id}",
        "SK": "META",
        "entityType": "BloodRequest",
        "GSI2PK": f"REQUEST#STATUS#{initial_status}",
        "GSI2SK": f"{now}#{request_id}",
        "GSI4PK": f"USER#{current_user.user_id}",
        "GSI4SK": f"{now}#{request_id}",
        "requestId": request_id,
        "requesterId": current_user.user_id,
        "institutionId": inst["institutionId"],
        "institutionName": inst["name"],
        "bloodGroup": payload.bloodGroup.value,
        "component": payload.component.value,
        "quantityUnits": payload.quantityUnits,
        "urgency": payload.urgency.value,
        "requiredBy": required_by,
        "status": initial_status,
        "clinicalNotes": payload.clinicalNotes.strip(),
        "city": inst["city"],
        "lat": inst["lat"],
        "lon": inst["lon"],
        "searchRadiusKm": payload.searchRadiusKm,
        "matchedCount": 0,
        "acceptedCount": 0,
        "flagged": bool(dup_reason),
        "flagReason": dup_reason,
        "isDemoData": False,
        "createdAt": now,
        "updatedAt": now,
    }
    store.put_item(item, condition_not_exists=True)

    get_event_dispatcher().publish_event(
        detail_type="BloodRequestCreated",
        detail={"requestId": request_id, "institutionId": inst["institutionId"], "flagged": bool(dup_reason)},
    )
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="REQUEST_CREATED",
        resource_type="BloodRequest",
        resource_id=request_id,
        metadata={
            "bloodGroup": payload.bloodGroup.value,
            "component": payload.component.value,
            "quantityUnits": payload.quantityUnits,
            "flagged": bool(dup_reason),
        },
    )

    response = _format_request(item, store)
    if idempotency_key:
        store.save_idempotency("CREATE_REQUEST", f"{current_user.user_id}:{idempotency_key}", response)
    return response


@router.get("")
def list_requests(
    status_filter: RequestStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    if current_user.role == UserRole.REQUESTER:
        items = store.query_gsi("GSI4", "GSI4PK", f"USER#{current_user.user_id}", limit=limit)
    elif status_filter is not None:
        items = store.query_gsi("GSI2", "GSI2PK", f"REQUEST#STATUS#{status_filter.value}", limit=limit)
    else:
        items = store.scan_entity("BloodRequest", limit=limit)

    if status_filter is not None and current_user.role == UserRole.REQUESTER:
        items = [it for it in items if it.get("status") == status_filter.value]

    items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return [_format_request(it, store) for it in items]


@router.get("/{request_id}")
def get_request(
    request_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"REQUEST#{request_id}", "META")
    if item is None:
        raise NotFoundError("Blood request not found.")
    if current_user.role == UserRole.REQUESTER and item["requesterId"] != current_user.user_id:
        raise ForbiddenError("You can only view your own blood requests.")
    return _format_request(item, store)


@router.patch("/{request_id}")
def update_request(
    request_id: str,
    payload: UpdateBloodRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"REQUEST#{request_id}", "META")
    if item is None:
        raise NotFoundError("Blood request not found.")
    if current_user.role == UserRole.REQUESTER and item["requesterId"] != current_user.user_id:
        raise ForbiddenError("Cannot edit another user's blood request.")
    if item["status"] not in (
        RequestStatus.PENDING_VERIFICATION.value,
        RequestStatus.UNDER_VERIFICATION.value,
    ):
        raise ConflictError(
            "Only requests awaiting verification can be edited.",
            code="REQUEST_LOCKED",
        )

    if payload.quantityUnits is not None:
        item["quantityUnits"] = payload.quantityUnits
    if payload.urgency is not None:
        item["urgency"] = payload.urgency.value
    if payload.requiredBy is not None:
        item["requiredBy"] = payload.requiredBy
    if payload.clinicalNotes is not None:
        item["clinicalNotes"] = payload.clinicalNotes.strip()
    item["updatedAt"] = utc_now_iso()
    store.put_item(item)
    return _format_request(item, store)


@router.post("/{request_id}/verify")
def verify_or_transition_request(
    request_id: str,
    payload: VerifyRequestPayload,
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.VERIFIER, UserRole.INSTITUTION, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    """Institutional clinical verification and fulfilment workflow.

    Note: In production, `approve` emits `BloodRequestVerified` onto EventBridge,
    which asynchronously triggers the matching engine Lambda workflow.
    """
    from app.matching.engine import run_matching_workflow
    from app.notifications.service import withdraw_outstanding_notifications

    item = store.get_item(f"REQUEST#{request_id}", "META")
    if item is None:
        raise NotFoundError("Blood request not found.")

    current_status = RequestStatus(item["status"])
    action_to_status = {
        "start_review": RequestStatus.UNDER_VERIFICATION,
        "approve": RequestStatus.VERIFIED,
        "reject": RequestStatus.CANCELLED,
        "mark_coordination": RequestStatus.COORDINATION_IN_PROGRESS,
        "partially_fulfill": RequestStatus.PARTIALLY_FULFILLED,
        "fulfill": RequestStatus.FULFILLED,
    }
    target_status = action_to_status[payload.action]
    if target_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidStateTransitionError(current_status.value, target_status.value)

    now = utc_now_iso()
    if payload.verifiedBloodGroup is not None:
        item["bloodGroup"] = payload.verifiedBloodGroup.value
    if payload.verifiedComponent is not None:
        item["component"] = payload.verifiedComponent.value
    if payload.verifiedQuantityUnits is not None:
        item["quantityUnits"] = payload.verifiedQuantityUnits

    item["status"] = target_status.value
    item["GSI2PK"] = f"REQUEST#STATUS#{target_status.value}"
    item["updatedAt"] = now

    if payload.action == "approve":
        item["verifiedBy"] = current_user.user_id
        item["verifiedAt"] = now
        item["flagged"] = False
        item["flagReason"] = None
    elif payload.action == "fulfill":
        item["fulfilledAt"] = now

    if payload.note:
        item["verifierNote"] = payload.note

    store.put_item(item)

    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action=f"REQUEST_{payload.action.upper()}",
        resource_type="BloodRequest",
        resource_id=request_id,
        metadata={"from": current_status.value, "to": target_status.value, "note": payload.note},
    )

    if payload.action == "approve":
        get_event_dispatcher().publish_event(
            detail_type="BloodRequestVerified",
            detail={
                "requestId": request_id,
                "bloodGroup": item["bloodGroup"],
                "component": item["component"],
                "verifiedBy": current_user.user_id,
            },
        )
        # Execute matching workflow immediately in local/dev mode so UX shows live results
        run_matching_workflow(store=store, request_id=request_id, actor_id="eventbridge-workflow")
        item = store.get_item(f"REQUEST#{request_id}", "META") or item

    elif payload.action in ("fulfill", "reject"):
        withdraw_outstanding_notifications(store, request_id, reason=target_status.value)

    return _format_request(item, store)


@router.post("/{request_id}/cancel")
def cancel_request(
    request_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    from app.notifications.service import withdraw_outstanding_notifications

    item = store.get_item(f"REQUEST#{request_id}", "META")
    if item is None:
        raise NotFoundError("Blood request not found.")
    if current_user.role == UserRole.REQUESTER and item["requesterId"] != current_user.user_id:
        raise ForbiddenError("Cannot cancel another user's blood request.")

    current_status = RequestStatus(item["status"])
    if RequestStatus.CANCELLED not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidStateTransitionError(current_status.value, RequestStatus.CANCELLED.value)

    now = utc_now_iso()
    item["status"] = RequestStatus.CANCELLED.value
    item["GSI2PK"] = f"REQUEST#STATUS#{RequestStatus.CANCELLED.value}"
    item["updatedAt"] = now
    store.put_item(item)

    withdrawn = withdraw_outstanding_notifications(store, request_id, reason="CANCELLED")
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="REQUEST_CANCELLED",
        resource_type="BloodRequest",
        resource_id=request_id,
        metadata={"notificationsWithdrawn": withdrawn},
    )
    return _format_request(item, store)


@router.get("/{request_id}/matches")
def get_request_matches(
    request_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    """Return anonymised donor coordination progress & blood-bank compatibility metadata."""
    item = store.get_item(f"REQUEST#{request_id}", "META")
    if item is None:
        raise NotFoundError("Blood request not found.")
    if current_user.role == UserRole.REQUESTER and item["requesterId"] != current_user.user_id:
        raise ForbiddenError("You can only view matches for your own requests.")

    matches = store.query_pk(f"REQUEST#{request_id}", sk_prefix="MATCH#DONOR#")
    matches.sort(key=lambda m: float(m.get("score", 0)), reverse=True)

    # Privacy rule: NEVER expose donor phone numbers, emails, names, or exact coordinates to requesters
    safe_matches = []
    for m in matches:
        entry = {
            "matchId": m["matchId"],
            "donorAlias": anonymise_donor_alias(m["donorId"]),
            "donorBloodGroup": m["donorBloodGroup"],
            "distanceKm": m["distanceKm"],
            "score": m["score"],
            "scoreBreakdown": m.get("scoreBreakdown", {}),
            "matchStatus": m["matchStatus"],
            "updatedAt": m["updatedAt"],
        }
        if current_user.role in (UserRole.ADMIN, UserRole.VERIFIER):
            entry["donorId"] = m["donorId"]
        safe_matches.append(entry)

    return {
        "requestId": request_id,
        "status": item["status"],
        "searchRadiusKm": item.get("searchRadiusKm", 15.0),
        "totalMatches": len(safe_matches),
        "acceptedCount": sum(1 for m in safe_matches if m["matchStatus"] == "ACCEPTED"),
        "notifiedCount": sum(1 for m in safe_matches if m["matchStatus"] in ("NOTIFIED", "ACCEPTED", "DECLINED")),
        "ruleMetadata": compatibility_metadata(ComponentType(item["component"])),
        "matches": safe_matches,
        "privacyNotice": "Donor names, phone numbers, and exact addresses are withheld until authorised consent-based institutional handoff.",
    }
