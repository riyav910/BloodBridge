"""Donor network management router: profile, availability, preferences, notifications, responses."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.common.config import get_settings
from app.common.db import TableStore, get_store
from app.common.enums import (
    BloodGroup,
    MatchStatus,
    NotificationChannel,
    NotificationStatus,
    RequestStatus,
)
from app.common.events import get_event_dispatcher
from app.common.exceptions import ConflictError, NotFoundError
from app.common.geohash import encode
from app.common.models import utc_now_iso
from app.common.security import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/donors", tags=["Donors"])


class CreateDonorProfileRequest(BaseModel):
    bloodGroup: BloodGroup
    city: str = Field(default="Gorakhpur", max_length=80)
    district: str = Field(default="Gorakhpur", max_length=80)
    lat: float = Field(default=26.7588, ge=-90, le=90)
    lon: float = Field(default=83.3697, ge=-180, le=180)
    notificationRadiusKm: float = Field(default=15.0, ge=1, le=50)
    availability: bool = True
    preferredChannels: list[NotificationChannel] = Field(
        default_factory=lambda: [NotificationChannel.IN_APP, NotificationChannel.EMAIL]
    )
    selfReportedLastDonation: str | None = None


class UpdateAvailabilityRequest(BaseModel):
    availability: bool


class UpdatePreferencesRequest(BaseModel):
    notificationRadiusKm: float | None = Field(default=None, ge=1, le=50)
    preferredChannels: list[NotificationChannel] | None = None
    city: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class DonorResponseRequest(BaseModel):
    requestId: str
    notificationId: str
    decision: str = Field(pattern="^(accept|decline)$")
    note: str | None = Field(default=None, max_length=280)


def _format_donor(item: dict) -> dict:
    return {
        "donorId": item["donorId"],
        "bloodGroup": item["bloodGroup"],
        "city": item["city"],
        "district": item["district"],
        "locationCell": item["locationCell"],
        "notificationRadiusKm": item["notificationRadiusKm"],
        "availability": bool(item["availability"]),
        "preferredChannels": item.get("preferredChannels", [NotificationChannel.IN_APP.value]),
        "selfReportedLastDonation": item.get("selfReportedLastDonation"),
        "activeCoordinationRequestId": item.get("activeCoordinationRequestId"),
        "activeCoordinationExpiresAt": item.get("activeCoordinationExpiresAt"),
        "totalParticipations": item.get("totalParticipations", 0),
        "updatedAt": item["updatedAt"],
        "selfReportedNotice": (
            "Blood group and availability are self-reported. Final eligibility and compatibility "
            "are determined solely by licensed blood banks."
        ),
    }


@router.post("/profile", status_code=status.HTTP_201_CREATED)
def upsert_donor_profile(
    payload: CreateDonorProfileRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    settings = get_settings()
    now = utc_now_iso()
    cell = encode(payload.lat, payload.lon, settings.geohash_precision)
    existing = store.get_item(f"USER#{current_user.user_id}", "DONOR")
    item = {
        "PK": f"USER#{current_user.user_id}",
        "SK": "DONOR",
        "entityType": "DonorProfile",
        "GSI1PK": f"DONOR#{payload.bloodGroup.key_token}#CELL#{cell}",
        "GSI1SK": f"{'AVAILABLE' if payload.availability else 'UNAVAILABLE'}#USER#{current_user.user_id}",
        "donorId": current_user.user_id,
        "bloodGroup": payload.bloodGroup.value,
        "city": payload.city.strip(),
        "district": payload.district.strip(),
        "lat": payload.lat,
        "lon": payload.lon,
        "locationCell": cell,
        "notificationRadiusKm": payload.notificationRadiusKm,
        "availability": payload.availability,
        "preferredChannels": [ch.value for ch in payload.preferredChannels],
        "selfReportedLastDonation": payload.selfReportedLastDonation,
        "totalParticipations": existing.get("totalParticipations", 0) if existing else 0,
        "createdAt": existing["createdAt"] if existing else now,
        "updatedAt": now,
    }
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="DONOR_PROFILE_SAVED",
        resource_type="DonorProfile",
        resource_id=current_user.user_id,
        metadata={"bloodGroup": payload.bloodGroup.value, "locationCell": cell},
    )
    return _format_donor(item)


@router.get("/profile")
def get_donor_profile(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"USER#{current_user.user_id}", "DONOR")
    if item is None:
        raise NotFoundError("Donor profile has not been created yet.", code="DONOR_PROFILE_NOT_FOUND")
    return _format_donor(item)


@router.patch("/availability")
def update_availability(
    payload: UpdateAvailabilityRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"USER#{current_user.user_id}", "DONOR")
    if item is None:
        raise NotFoundError("Donor profile not found.")
    item["availability"] = payload.availability
    item["GSI1SK"] = f"{'AVAILABLE' if payload.availability else 'UNAVAILABLE'}#USER#{current_user.user_id}"
    item["updatedAt"] = utc_now_iso()
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="DONOR_AVAILABILITY_CHANGED",
        resource_type="DonorProfile",
        resource_id=current_user.user_id,
        metadata={"availability": payload.availability},
    )
    return _format_donor(item)


@router.patch("/preferences")
def update_preferences(
    payload: UpdatePreferencesRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    settings = get_settings()
    item = store.get_item(f"USER#{current_user.user_id}", "DONOR")
    if item is None:
        raise NotFoundError("Donor profile not found.")

    if payload.notificationRadiusKm is not None:
        item["notificationRadiusKm"] = payload.notificationRadiusKm
    if payload.preferredChannels is not None:
        item["preferredChannels"] = [ch.value for ch in payload.preferredChannels]
    if payload.city is not None:
        item["city"] = payload.city.strip()
    if payload.district is not None:
        item["district"] = payload.district.strip()
    if payload.lat is not None and payload.lon is not None:
        cell = encode(payload.lat, payload.lon, settings.geohash_precision)
        bg = BloodGroup(item["bloodGroup"])
        item["lat"] = payload.lat
        item["lon"] = payload.lon
        item["locationCell"] = cell
        item["GSI1PK"] = f"DONOR#{bg.key_token}#CELL#{cell}"

    item["updatedAt"] = utc_now_iso()
    store.put_item(item)
    return _format_donor(item)


@router.get("/notifications")
def list_donor_notifications(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.query_pk(f"USER#{current_user.user_id}", sk_prefix="NOTIFICATION#")
    items.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return [
        {
            "notificationId": it["notificationId"],
            "requestId": it["requestId"],
            "matchId": it.get("matchId"),
            "bloodGroup": it.get("bloodGroup"),
            "component": it.get("component"),
            "quantityUnits": it.get("quantityUnits"),
            "institutionName": it.get("institutionName"),
            "approxDistanceKm": it.get("approxDistanceKm"),
            "urgency": it.get("urgency"),
            "channel": it.get("channel"),
            "deliveryStatus": it.get("deliveryStatus"),
            "response": it.get("response"),
            "requiredBy": it.get("requiredBy"),
            "createdAt": it.get("createdAt"),
        }
        for it in items
    ]


@router.post("/responses")
def respond_to_notification(
    payload: DonorResponseRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    """Accept or decline a targeted coordination notification.

    Accepting atomically acquires a temporary coordination lock on the donor record
    (DynamoDB ConditionExpression) to prevent double-booking across concurrent requests.
    """
    settings = get_settings()
    now = utc_now_iso()
    notif = store.get_item(f"USER#{current_user.user_id}", f"NOTIFICATION#{payload.notificationId}")
    if notif is None or notif.get("requestId") != payload.requestId:
        raise NotFoundError("Notification not found for this donor and request.")

    if notif.get("deliveryStatus") == NotificationStatus.WITHDRAWN.value:
        raise ConflictError("This request has been closed or withdrawn.", code="NOTIFICATION_WITHDRAWN")

    req = store.get_item(f"REQUEST#{payload.requestId}", "META")
    if req is None:
        raise NotFoundError("Referenced blood request not found.")
    if req["status"] in (RequestStatus.FULFILLED.value, RequestStatus.CANCELLED.value, RequestStatus.EXPIRED.value):
        raise ConflictError(
            f"Request is already {req['status']} and no longer accepting responses.",
            code="REQUEST_CLOSED",
        )

    match = store.get_item(f"REQUEST#{payload.requestId}", f"MATCH#DONOR#{current_user.user_id}")
    if payload.decision == "accept":
        # Race-condition guard: atomic conditional write prevents simultaneous commitments
        store.reserve_donor(
            donor_id=current_user.user_id,
            request_id=payload.requestId,
            ttl_minutes=settings.match_reservation_ttl_minutes,
        )
        new_match_status = MatchStatus.ACCEPTED.value
        notif["response"] = "accepted"
        req["acceptedCount"] = int(req.get("acceptedCount", 0)) + (
            0 if match and match.get("matchStatus") == MatchStatus.ACCEPTED.value else 1
        )
        if req["status"] in (RequestStatus.VERIFIED.value, RequestStatus.MATCHING.value):
            req["status"] = RequestStatus.RESPONSES_RECEIVED.value
            req["GSI2PK"] = f"REQUEST#STATUS#{req['status']}"
    else:
        store.release_donor(current_user.user_id, request_id=payload.requestId)
        new_match_status = MatchStatus.DECLINED.value
        notif["response"] = "declined"

    notif["deliveryStatus"] = NotificationStatus.RESPONDED.value
    notif["responseNote"] = payload.note
    notif["updatedAt"] = now
    store.put_item(notif)

    if match:
        match["matchStatus"] = new_match_status
        match["GSI5SK"] = f"{new_match_status}#{current_user.user_id}"
        match["updatedAt"] = now
        store.put_item(match)

    req["updatedAt"] = now
    store.put_item(req)

    get_event_dispatcher().publish_event(
        detail_type="DonorResponseRecorded",
        detail={
            "requestId": payload.requestId,
            "donorId": current_user.user_id,
            "decision": payload.decision,
            "matchStatus": new_match_status,
        },
    )
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action=f"DONOR_RESPONSE_{payload.decision.upper()}",
        resource_type="BloodRequest",
        resource_id=payload.requestId,
        metadata={"matchStatus": new_match_status},
    )

    return {
        "requestId": payload.requestId,
        "notificationId": payload.notificationId,
        "decision": payload.decision,
        "matchStatus": new_match_status,
        "notice": (
            "Coordination response recorded. Please wait for the authorised blood bank to "
            "confirm timing and complete mandatory clinical screening."
        ),
    }


@router.get("/history")
def get_donor_history(
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.query_pk(f"USER#{current_user.user_id}", sk_prefix="NOTIFICATION#")
    history = [it for it in items if it.get("response") is not None]
    history.sort(key=lambda x: x.get("updatedAt", ""), reverse=True)
    return [
        {
            "notificationId": it["notificationId"],
            "requestId": it["requestId"],
            "institutionName": it.get("institutionName"),
            "bloodGroup": it.get("bloodGroup"),
            "component": it.get("component"),
            "approxDistanceKm": it.get("approxDistanceKm"),
            "response": it.get("response"),
            "updatedAt": it.get("updatedAt"),
        }
        for it in history
    ]
