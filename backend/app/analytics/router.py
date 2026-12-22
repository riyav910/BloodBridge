"""Platform administration, institutional verification queue, analytics, and audit logs."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.common.db import TableStore, get_store
from app.common.enums import RequestStatus, UserRole, VerificationStatus
from app.common.exceptions import NotFoundError
from app.common.models import utc_now_iso
from app.common.security import AuthenticatedUser, require_roles

router = APIRouter(prefix="/admin", tags=["Administration & Analytics"])


class AdminActionNote(BaseModel):
    note: str = ""


@router.get("/institutions/pending")
def list_pending_institutions(
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.query_gsi(
        "GSI3", "GSI3PK", f"INSTITUTION#{VerificationStatus.PENDING.value}"
    )
    return items


@router.get("/institutions")
def list_all_institutions(
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.scan_entity("Institution", limit=200)
    items.sort(key=lambda x: (x.get("verificationStatus", ""), x.get("name", "")))
    return items


@router.post("/institutions/{institution_id}/approve")
def approve_institution(
    institution_id: str,
    payload: AdminActionNote = AdminActionNote(),
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"INSTITUTION#{institution_id}", "PROFILE")
    if item is None:
        raise NotFoundError("Institution not found.")
    now = utc_now_iso()
    item["verificationStatus"] = VerificationStatus.APPROVED.value
    item["GSI3PK"] = f"INSTITUTION#{VerificationStatus.APPROVED.value}"
    item["verifiedBy"] = current_user.user_id
    item["verifiedAt"] = now
    item["updatedAt"] = now
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="INSTITUTION_APPROVED",
        resource_type="Institution",
        resource_id=institution_id,
        metadata={"note": payload.note},
    )
    return item


@router.post("/institutions/{institution_id}/suspend")
def suspend_institution(
    institution_id: str,
    payload: AdminActionNote = AdminActionNote(),
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    store: TableStore = Depends(get_store),
) -> dict:
    item = store.get_item(f"INSTITUTION#{institution_id}", "PROFILE")
    if item is None:
        raise NotFoundError("Institution not found.")
    now = utc_now_iso()
    item["verificationStatus"] = VerificationStatus.SUSPENDED.value
    item["GSI3PK"] = f"INSTITUTION#{VerificationStatus.SUSPENDED.value}"
    item["updatedAt"] = now
    store.put_item(item)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="INSTITUTION_SUSPENDED",
        resource_type="Institution",
        resource_id=institution_id,
        metadata={"note": payload.note},
    )
    return item


@router.get("/requests/flagged")
def list_flagged_requests(
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN, UserRole.VERIFIER)),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.scan_entity("BloodRequest", limit=300)
    flagged = [it for it in items if it.get("flagged")]
    flagged.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
    return flagged


@router.get("/analytics")
def get_platform_analytics(
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN, UserRole.VERIFIER, UserRole.INSTITUTION)),
    store: TableStore = Depends(get_store),
) -> dict:
    requests = store.scan_entity("BloodRequest", limit=500)
    donors = store.scan_entity("DonorProfile", limit=500)
    institutions = store.scan_entity("Institution", limit=200)
    matches = store.scan_entity("DonorMatch", limit=1000)
    notifications = store.scan_entity("Notification", limit=1000)
    inventory = store.scan_entity("BloodBankInventory", limit=500)

    status_counts = Counter(r.get("status") for r in requests)
    component_counts = Counter(r.get("component") for r in requests)
    blood_group_counts = Counter(r.get("bloodGroup") for r in requests)
    donor_group_counts = Counter(d.get("bloodGroup") for d in donors if d.get("availability"))

    active_statuses = {
        RequestStatus.VERIFIED.value,
        RequestStatus.MATCHING.value,
        RequestStatus.RESPONSES_RECEIVED.value,
        RequestStatus.COORDINATION_IN_PROGRESS.value,
        RequestStatus.PARTIALLY_FULFILLED.value,
    }
    awaiting_verification = status_counts[RequestStatus.PENDING_VERIFICATION.value] + status_counts[
        RequestStatus.UNDER_VERIFICATION.value
    ]
    active_verified = sum(status_counts[s] for s in active_statuses)
    fulfilled = status_counts[RequestStatus.FULFILLED.value]
    total_requests = len(requests)

    delivered = sum(1 for n in notifications if n.get("deliveryStatus") in ("DELIVERED", "RESPONDED", "WITHDRAWN"))
    responded = sum(1 for n in notifications if n.get("response") is not None)

    return {
        "kpis": {
            "totalRequests": total_requests,
            "activeVerifiedRequests": active_verified,
            "awaitingVerification": awaiting_verification,
            "fulfilledRequests": fulfilled,
            "fulfilmentRatePct": round((fulfilled / total_requests) * 100, 1) if total_requests else 0.0,
            "flaggedRequests": sum(1 for r in requests if r.get("flagged")),
            "totalDonors": len(donors),
            "availableDonors": sum(1 for d in donors if d.get("availability")),
            "verifiedInstitutions": sum(
                1 for i in institutions if i.get("verificationStatus") == VerificationStatus.APPROVED.value
            ),
            "pendingInstitutions": sum(
                1 for i in institutions if i.get("verificationStatus") == VerificationStatus.PENDING.value
            ),
            "totalMatchesGenerated": len(matches),
            "donorResponseRatePct": round((responded / delivered) * 100, 1) if delivered else 0.0,
            "totalStockUnits": sum(int(i.get("availableUnits", 0)) for i in inventory),
        },
        "requestsByStatus": [{"status": k, "count": v} for k, v in status_counts.items()],
        "requestsByComponent": [{"component": k, "count": v} for k, v in component_counts.items()],
        "requestsByBloodGroup": [{"bloodGroup": k, "count": v} for k, v in blood_group_counts.items()],
        "availableDonorsByBloodGroup": [{"bloodGroup": k, "count": v} for k, v in donor_group_counts.items()],
        "note": "Metrics computed dynamically from operational store (illustrative synthetic dataset in local mode).",
    }


@router.get("/audit-events")
def list_audit_events(
    limit: int = Query(default=40, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN)),
    store: TableStore = Depends(get_store),
) -> list[dict]:
    items = store.scan_entity("AuditEvent", limit=500)
    items.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return items[:limit]
