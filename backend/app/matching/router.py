"""Matching workflow orchestration router (restricted to verifiers, institutions, admins)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.common.config import get_settings
from app.common.db import TableStore, get_store
from app.common.enums import RequestStatus, UserRole
from app.common.exceptions import NotFoundError
from app.common.models import utc_now_iso
from app.common.security import AuthenticatedUser, require_roles
from app.matching.engine import run_matching_workflow
from app.notifications.service import withdraw_outstanding_notifications

router = APIRouter(prefix="/matching", tags=["Matching Engine"])


class RunMatchingRequest(BaseModel):
    radiusKm: float | None = Field(default=None, ge=2, le=50)
    batchSize: int | None = Field(default=None, ge=1, le=50)


class ExpandMatchingRequest(BaseModel):
    addRadiusKm: float = Field(default=10.0, ge=2, le=35)
    batchSize: int = Field(default=10, ge=1, le=50)


@router.post("/{request_id}/run")
def trigger_matching(
    request_id: str,
    payload: RunMatchingRequest = RunMatchingRequest(),
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.VERIFIER, UserRole.INSTITUTION, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    return run_matching_workflow(
        store=store,
        request_id=request_id,
        radius_km=payload.radiusKm,
        batch_size=payload.batchSize,
        actor_id=current_user.user_id,
    )


@router.get("/{request_id}/status")
def get_matching_status(
    request_id: str,
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.VERIFIER, UserRole.INSTITUTION, UserRole.ADMIN, UserRole.REQUESTER)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    req = store.get_item(f"REQUEST#{request_id}", "META")
    if req is None:
        raise NotFoundError("Blood request not found.")
    matches = store.query_pk(f"REQUEST#{request_id}", sk_prefix="MATCH#DONOR#")
    counts: dict[str, int] = {}
    for m in matches:
        st = m.get("matchStatus", "PENDING")
        counts[st] = counts.get(st, 0) + 1
    return {
        "requestId": request_id,
        "requestStatus": req["status"],
        "searchRadiusKm": req.get("searchRadiusKm", 15.0),
        "totalMatches": len(matches),
        "statusBreakdown": counts,
    }


@router.post("/{request_id}/expand")
def expand_matching_search(
    request_id: str,
    payload: ExpandMatchingRequest = ExpandMatchingRequest(),
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.VERIFIER, UserRole.INSTITUTION, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    settings = get_settings()
    req = store.get_item(f"REQUEST#{request_id}", "META")
    if req is None:
        raise NotFoundError("Blood request not found.")
    new_radius = min(float(req.get("searchRadiusKm", 15.0)) + payload.addRadiusKm, settings.match_max_radius_km)
    return run_matching_workflow(
        store=store,
        request_id=request_id,
        radius_km=new_radius,
        batch_size=payload.batchSize,
        actor_id=current_user.user_id,
    )


@router.post("/{request_id}/close")
def close_matching(
    request_id: str,
    current_user: AuthenticatedUser = Depends(
        require_roles(UserRole.VERIFIER, UserRole.INSTITUTION, UserRole.ADMIN)
    ),
    store: TableStore = Depends(get_store),
) -> dict:
    req = store.get_item(f"REQUEST#{request_id}", "META")
    if req is None:
        raise NotFoundError("Blood request not found.")
    withdrawn = withdraw_outstanding_notifications(store, request_id, reason="MATCHING_CLOSED")
    if req["status"] == RequestStatus.MATCHING.value:
        req["status"] = RequestStatus.COORDINATION_IN_PROGRESS.value
        req["GSI2PK"] = f"REQUEST#STATUS#{req['status']}"
        req["updatedAt"] = utc_now_iso()
        store.put_item(req)
    store.record_audit_event(
        actor_id=current_user.user_id,
        actor_role=current_user.role.value,
        action="MATCHING_CLOSED",
        resource_type="BloodRequest",
        resource_id=request_id,
        metadata={"notificationsWithdrawn": withdrawn},
    )
    return {
        "requestId": request_id,
        "status": req["status"],
        "notificationsWithdrawn": withdrawn,
    }
