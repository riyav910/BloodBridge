"""Institutions (blood banks / hospitals) onboarding, inventory, and request responses."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.common.config import get_settings
from app.common.db import TableStore, get_store
from app.common.enums import (
    BloodGroup,
    ComponentType,
    InstitutionType,
    RequestStatus,
    UserRole,
    VerificationStatus,
)
from app.common.exceptions import ForbiddenError, NotFoundError
from app.common.geohash import encode, estimated_travel_minutes, haversine_km
from app.common.models import utc_now_iso
from app.common.security import AuthenticatedUser, get_current_user, require_roles

router = APIRouter(prefix="/institutions", tags=["Institutions & Inventory"])


class RegisterInstitutionRequest(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    type: InstitutionType = InstitutionType.HOSPITAL_BLOOD_BANK
    licenceReference: str = Field(min_length=4, max_length=80)
    city: str = Field(default="Gorakhpur", max_length=80)
    district: str = Field(default="Gorakhpur", max_length=80)
    address: str = Field(min_length=5, max_length=240)
    phone: str = Field(min_length=6, max_length=40)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    hours: str = Field(default="24×7 Emergency Desk", max_length=80)
    documentFilename: str | None = None


class InventoryUpsertRequest(BaseModel):
    institutionId: str | None = None
    bloodGroup: BloodGroup
    component: ComponentType
    availableUnits: int = Field(ge=0, le=5000)


class InventoryPatchRequest(BaseModel):
    availableUnits: int = Field(ge=0, le=5000)


class InstitutionResponsePayload(BaseModel):
    availableUnits: int = Field(ge=0, le=20)
    canFulfill: bool
    note: str = Field(default="", max_length=400)


def compute_freshness(updated_at_iso: str) -> dict:
    settings = get_settings()
    try:
        updated = datetime.fromisoformat(updated_at_iso)
    except ValueError:
        return {"ageHours": None, "status": "unknown"}
    age_hours = max(0.0, (datetime.now(UTC) - updated).total_seconds() / 3600.0)
    if age_hours <= settings.inventory_fresh_hours:
        state = "fresh"
    elif age_hours <= settings.inventory_stale_hours:
        state = "aging"
    else:
        state = "stale"
    return {"ageHours": round(age_hours, 1), "status": state}


def _enrich_institution(item: dict, store: TableStore, origin: tuple[float, float] | None = None) -> dict:
    inventory = store.query_pk(f"INSTITUTION#{item['institutionId']}", sk_prefix="STOCK#")
    enriched_inv = [
        {
            "inventoryId": f"{it['institutionId']}:{BloodGroup(it['bloodGroup']).key_token}:{it['component']}",
            "institutionId": it["institutionId"],
            "bloodGroup": it["bloodGroup"],
            "component": it["component"],
            "availableUnits": int(it["availableUnits"]),
            "updatedAt": it["updatedAt"],
            "freshness": compute_freshness(it["updatedAt"]),
        }
        for it in inventory
    ]
    data = {
        "institutionId": item["institutionId"],
        "name": item["name"],
        "type": item["type"],
        "licenceReference": item["licenceReference"],
        "verificationStatus": item["verificationStatus"],
        "city": item["city"],
        "district": item["district"],
        "address": item["address"],
        "phone": item["phone"],
        "lat": item["lat"],
        "lon": item["lon"],
        "locationCell": item.get("locationCell"),
        "hours": item.get("hours", "24×7"),
        "inventory": enriched_inv,
        "updatedAt": item.get("updatedAt"),
    }
    if origin is not None:
        dist = haversine_km(origin[0], origin[1], item["lat"], item["lon"])
        data["distanceKm"] = dist
        data["estimatedTravelMinutes"] = estimated_travel_minutes(dist)
    return data


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_institution(
    payload: RegisterInstitutionRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: TableStore = Depends(get_store),
) -> dict:
    settings = get_settings()
    inst_id = f"inst_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    cell = encode(payload.lat, payload.lon, settings.geohash_precision)
    doc_key = (
        f"institutions/{inst_id}/{payload.documentFilename}"
        if payload.documentFilename
        else f"institutions/{inst_id}/licence-pending.pdf"
    )
    item = {
        "PK": f"INSTITUTION#{inst_id}",
        "SK": "PROFILE",
        "entityType": "Institution",
        "GSI3PK": f"INSTITUTION#{VerificationStatus.PENDING.value}",
        "GSI3SK": f"{payload.city.upper()}#{inst_id}",
        "institutionId": inst_id,
        "name": payload.name.strip(),
        "type": payload.type.value,
        "licenceReference": payload.licenceReference.strip(),
        "verificationStatus": VerificationStatus.PENDING.value,
        "city": payload.city.strip(),
        "district": payload.district.strip(),
        "address": payload.address.strip(),
        "phone": payload.phone.strip(),
        "lat": payload.lat,
        "lon": payload.lon,
        "locationCell": cell,
        "hours": payload.hours,
        "documentKey": doc_key,
        "submittedBy": current_user.user_id,
        "createdAt": now,
        "updatedAt": now,
    }
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="INSTITUTION_REGISTERED",
        resource_type="Institution",
        resource_id=inst_id,
        metadata={"licenceReference": payload.licenceReference},
    )
    return _enrich_institution(item, store)


@router.get("/nearby")
def search_nearby_institutions(
    lat: float = Query(default=26.7588, ge=-90, le=90),
    lon: float = Query(default=83.3697, ge=-180, le=180),
    radiusKm: float = Query(default=25.0, ge=1, le=200),
    bloodGroup: BloodGroup | None = None,
    component: ComponentType | None = None,
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.query_gsi(
        index_name="GSI3",
        pk_attr="GSI3PK",
        pk_value=f"INSTITUTION#{VerificationStatus.APPROVED.value}",
    )
    results: list[dict] = []
    for item in items:
        dist = haversine_km(lat, lon, item["lat"], item["lon"])
        if dist > radiusKm:
            continue
        enriched = _enrich_institution(item, store, origin=(lat, lon))
        if bloodGroup and component:
            matching_stock = [
                s
                for s in enriched["inventory"]
                if s["bloodGroup"] == bloodGroup.value and s["component"] == component.value
            ]
            enriched["matchingStock"] = matching_stock[0] if matching_stock else None
        results.append(enriched)
    results.sort(key=lambda x: x.get("distanceKm", 9999))
    return results


@router.get("/{institution_id}")
def get_institution(institution_id: str, store: TableStore = Depends(get_store)) -> dict:
    item = store.get_item(f"INSTITUTION#{institution_id}", "PROFILE")
    if item is None:
        raise NotFoundError("Institution not found.")
    return _enrich_institution(item, store)


@router.post("/inventory", status_code=status.HTTP_201_CREATED)
def upsert_inventory(
    payload: InventoryUpsertRequest,
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.INSTITUTION, UserRole.VERIFIER, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    inst_id = payload.institutionId or current_user.institution_id
    if not inst_id:
        raise ForbiddenError("No institution associated with this user account.")
    if current_user.role != UserRole.ADMIN and current_user.institution_id != inst_id:
        raise ForbiddenError("Cannot modify inventory belonging to another institution.")

    inst = store.get_item(f"INSTITUTION#{inst_id}", "PROFILE")
    if inst is None:
        raise NotFoundError("Institution not found.")

    now = utc_now_iso()
    item = {
        "PK": f"INSTITUTION#{inst_id}",
        "SK": f"STOCK#{payload.bloodGroup.key_token}#{payload.component.value}",
        "entityType": "BloodBankInventory",
        "institutionId": inst_id,
        "bloodGroup": payload.bloodGroup.value,
        "component": payload.component.value,
        "availableUnits": payload.availableUnits,
        "updatedAt": now,
        "updatedBy": current_user.user_id,
    }
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="INVENTORY_UPDATED",
        resource_type="BloodBankInventory",
        resource_id=f"{inst_id}:{payload.bloodGroup.key_token}:{payload.component.value}",
        metadata={"availableUnits": payload.availableUnits},
    )
    return {
        "inventoryId": f"{inst_id}:{payload.bloodGroup.key_token}:{payload.component.value}",
        "institutionId": inst_id,
        "bloodGroup": payload.bloodGroup.value,
        "component": payload.component.value,
        "availableUnits": payload.availableUnits,
        "updatedAt": now,
        "freshness": compute_freshness(now),
    }


@router.patch("/inventory/{inventory_id}")
def patch_inventory(
    inventory_id: str,
    payload: InventoryPatchRequest,
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.INSTITUTION, UserRole.VERIFIER, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    parts = inventory_id.split(":")
    if len(parts) != 3:
        raise NotFoundError("Invalid inventory identifier format.")
    inst_id, bg_token, comp_val = parts
    if current_user.role != UserRole.ADMIN and current_user.institution_id != inst_id:
        raise ForbiddenError("Cannot modify inventory belonging to another institution.")

    item = store.get_item(f"INSTITUTION#{inst_id}", f"STOCK#{bg_token}#{comp_val}")
    if item is None:
        raise NotFoundError("Inventory item not found.")
    now = utc_now_iso()
    item["availableUnits"] = payload.availableUnits
    item["updatedAt"] = now
    item["updatedBy"] = current_user.user_id
    store.put_item(item)
    return {
        "inventoryId": inventory_id,
        "institutionId": inst_id,
        "bloodGroup": item["bloodGroup"],
        "component": item["component"],
        "availableUnits": item["availableUnits"],
        "updatedAt": now,
        "freshness": compute_freshness(now),
    }


@router.post("/requests/{request_id}/respond")
def respond_to_request(
    request_id: str,
    payload: InstitutionResponsePayload,
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.INSTITUTION, UserRole.VERIFIER, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    req = store.get_item(f"REQUEST#{request_id}", "META")
    if req is None:
        raise NotFoundError("Blood request not found.")
    inst_id = current_user.institution_id or req["institutionId"]
    inst = store.get_item(f"INSTITUTION#{inst_id}", "PROFILE")
    inst_name = inst["name"] if inst else inst_id
    now = utc_now_iso()

    response_id = f"iresp_{uuid.uuid4().hex[:8]}"
    resp_item = {
        "PK": f"REQUEST#{request_id}",
        "SK": f"INST_RESPONSE#{inst_id}",
        "entityType": "InstitutionResponse",
        "responseId": response_id,
        "requestId": request_id,
        "institutionId": inst_id,
        "institutionName": inst_name,
        "availableUnits": payload.availableUnits,
        "canFulfill": payload.canFulfill,
        "note": payload.note,
        "respondedBy": current_user.user_id,
        "updatedAt": now,
    }
    store.put_item(resp_item)

    if req["status"] in (RequestStatus.VERIFIED.value, RequestStatus.MATCHING.value):
        req["status"] = RequestStatus.RESPONSES_RECEIVED.value
        req["GSI2PK"] = f"REQUEST#STATUS#{req['status']}"
        req["updatedAt"] = now
        store.put_item(req)

    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="INSTITUTION_RESPONDED",
        resource_type="BloodRequest",
        resource_id=request_id,
        metadata={"institutionId": inst_id, "availableUnits": payload.availableUnits, "canFulfill": payload.canFulfill},
    )
    return resp_item
