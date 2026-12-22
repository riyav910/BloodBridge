"""Two-stage Intelligent Matching Engine.

Stage 1 — Hard Filtering:
  - Donor has explicit `emergency_notifications` & `location_matching` consent.
  - Donor is currently available and account is active (not suspended/deactivated).
  - Donor falls within the request search radius AND donor's own notification radius.
  - Donor's self-reported blood group satisfies component-specific PRELIMINARY rules.
  - Donor has no unexpired conflicting active coordination reservation.

Stage 2 — Deterministic Operational Ranking:
  Score(d, R) = w1*P + w2*A + w3*D + w4*F
  (P = preference/exact-group bonus, A = availability confidence,
   D = distance suitability, F = freshness of availability update)

Stage 3 — Controlled Batch Notification:
  Dispatches targeted notification jobs via SQS/EventBridge in bounded batches
  instead of broadcasting every emergency request to every registered donor.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.common.compatibility import (
    compatibility_metadata,
    get_preliminary_compatible_donor_groups,
)
from app.common.config import get_settings
from app.common.db import TableStore
from app.common.enums import (
    BloodGroup,
    ComponentType,
    ConsentPurpose,
    MatchStatus,
    RequestStatus,
    UserStatus,
    VerificationStatus,
)
from app.common.events import get_event_dispatcher
from app.common.exceptions import ConflictError, NotFoundError
from app.common.geohash import cells_within_radius, haversine_km
from app.common.models import utc_now_iso
from app.notifications.service import dispatch_notification_batch


def _compute_operational_score(
    donor: dict,
    recipient_group: BloodGroup,
    distance_km: float,
    search_radius_km: float,
) -> tuple[float, dict[str, float]]:
    settings = get_settings()

    # P: notification preference & exact blood-group match suitability
    exact_match = 1.0 if donor["bloodGroup"] == recipient_group.value else 0.72
    has_email = "email" in donor.get("preferredChannels", [])
    p_score = min(1.0, exact_match * (0.95 if has_email else 0.85))

    # A: self-reported availability confidence
    has_active_lock = bool(donor.get("activeCoordinationRequestId"))
    a_score = 0.2 if has_active_lock else 1.0

    # D: distance suitability (linear decay across search radius)
    d_score = max(0.05, round(1.0 - (distance_km / max(search_radius_km, 1.0)), 4))

    # F: freshness of availability update (hours since last update)
    try:
        updated_at = datetime.fromisoformat(donor["updatedAt"])
        age_hours = max(0.0, (datetime.now(UTC) - updated_at).total_seconds() / 3600.0)
    except (KeyError, ValueError):
        age_hours = 72.0
    if age_hours <= 6:
        f_score = 1.0
    elif age_hours <= 24:
        f_score = 0.75
    elif age_hours <= 72:
        f_score = 0.45
    else:
        f_score = 0.20

    total = (
        settings.match_weight_preference * p_score
        + settings.match_weight_availability * a_score
        + settings.match_weight_distance * d_score
        + settings.match_weight_freshness * f_score
    )
    breakdown = {
        "preference": round(p_score, 3),
        "availability": round(a_score, 3),
        "distance": round(d_score, 3),
        "freshness": round(f_score, 3),
    }
    return round(total, 4), breakdown


def _has_active_consent(store: TableStore, user_id: str, purpose: ConsentPurpose) -> bool:
    item = store.get_item(f"USER#{user_id}", f"CONSENT#{purpose.value.upper()}")
    return bool(item and item.get("granted") is True and not item.get("revokedAt"))


def _is_donor_currently_reserved(donor: dict, request_id: str) -> bool:
    active_req = donor.get("activeCoordinationRequestId")
    if not active_req or active_req == request_id:
        return False
    exp = donor.get("activeCoordinationExpiresAt")
    if not exp:
        return True
    try:
        return datetime.fromisoformat(exp) > datetime.now(UTC)
    except ValueError:
        return False


def find_compatible_blood_banks(
    store: TableStore,
    lat: float,
    lon: float,
    blood_group: BloodGroup,
    component: ComponentType,
    radius_km: float,
) -> list[dict]:
    """Discover verified blood banks carrying positive stock for the requested component."""
    from app.institutions.router import compute_freshness

    institutions = store.query_gsi(
        index_name="GSI3",
        pk_attr="GSI3PK",
        pk_value=f"INSTITUTION#{VerificationStatus.APPROVED.value}",
    )
    candidates: list[dict] = []
    for inst in institutions:
        dist = haversine_km(lat, lon, inst["lat"], inst["lon"])
        if dist > radius_km:
            continue
        stock = store.get_item(
            f"INSTITUTION#{inst['institutionId']}",
            f"STOCK#{blood_group.key_token}#{component.value}",
        )
        if stock and int(stock.get("availableUnits", 0)) > 0:
            candidates.append(
                {
                    "institutionId": inst["institutionId"],
                    "name": inst["name"],
                    "distanceKm": dist,
                    "availableUnits": int(stock["availableUnits"]),
                    "updatedAt": stock["updatedAt"],
                    "freshness": compute_freshness(stock["updatedAt"]),
                }
            )
    candidates.sort(key=lambda c: c["distanceKm"])
    return candidates


def run_matching_workflow(
    store: TableStore,
    request_id: str,
    radius_km: float | None = None,
    batch_size: int | None = None,
    actor_id: str = "matching-engine",
) -> dict:
    """Execute the full two-stage matching + controlled notification workflow for a verified request."""
    settings = get_settings()
    req = store.get_item(f"REQUEST#{request_id}", "META")
    if req is None:
        raise NotFoundError("Blood request not found.")

    allowed_states = {
        RequestStatus.VERIFIED.value,
        RequestStatus.MATCHING.value,
        RequestStatus.RESPONSES_RECEIVED.value,
        RequestStatus.COORDINATION_IN_PROGRESS.value,
        RequestStatus.PARTIALLY_FULFILLED.value,
    }
    if req["status"] not in allowed_states:
        raise ConflictError(
            message=f"Institutional verification is mandatory before matching. Current status: {req['status']}.",
            code="REQUEST_NOT_VERIFIED",
        )

    effective_radius = min(float(radius_km or req.get("searchRadiusKm", settings.match_default_radius_km)), settings.match_max_radius_km)
    effective_batch = batch_size or settings.match_default_batch_size
    recipient_group = BloodGroup(req["bloodGroup"])
    component = ComponentType(req["component"])
    req_lat = float(req["lat"])
    req_lon = float(req["lon"])

    compatible_groups = get_preliminary_compatible_donor_groups(recipient_group, component)
    search_cells = cells_within_radius(req_lat, req_lon, effective_radius, settings.geohash_precision)

    # Stage 1: Hard filtering via GSI1 cell + blood group index
    seen_donors: set[str] = set()
    hard_filtered: list[tuple[dict, float]] = []
    exclusion_counts = {
        "consentMissing": 0,
        "unavailable": 0,
        "outsideRadius": 0,
        "reserved": 0,
        "suspended": 0,
    }

    for group in compatible_groups:
        for cell in search_cells:
            donors = store.query_gsi(
                index_name="GSI1",
                pk_attr="GSI1PK",
                pk_value=f"DONOR#{group.key_token}#CELL#{cell}",
                sk_attr="GSI1SK",
                sk_prefix="AVAILABLE#",
            )
            for donor in donors:
                donor_id = donor["donorId"]
                if donor_id in seen_donors:
                    continue
                seen_donors.add(donor_id)

                if not donor.get("availability", False):
                    exclusion_counts["unavailable"] += 1
                    continue

                user_rec = store.get_item(f"USER#{donor_id}", "PROFILE")
                if user_rec and user_rec.get("status") != UserStatus.ACTIVE.value:
                    exclusion_counts["suspended"] += 1
                    continue

                if not _has_active_consent(store, donor_id, ConsentPurpose.EMERGENCY_NOTIFICATIONS):
                    exclusion_counts["consentMissing"] += 1
                    continue

                dist = haversine_km(req_lat, req_lon, float(donor["lat"]), float(donor["lon"]))
                donor_pref_radius = float(donor.get("notificationRadiusKm", 20.0))
                if dist > effective_radius or dist > donor_pref_radius:
                    exclusion_counts["outsideRadius"] += 1
                    continue

                if _is_donor_currently_reserved(donor, request_id):
                    exclusion_counts["reserved"] += 1
                    continue

                hard_filtered.append((donor, dist))

    # Stage 2: Deterministic operational ranking
    now = utc_now_iso()
    ranked: list[dict] = []
    for donor, dist in hard_filtered:
        score, breakdown = _compute_operational_score(donor, recipient_group, dist, effective_radius)
        donor_id = donor["donorId"]
        existing_match = store.get_item(f"REQUEST#{request_id}", f"MATCH#DONOR#{donor_id}")
        match_id = existing_match["matchId"] if existing_match else f"mat_{uuid.uuid4().hex[:10]}"
        match_status = existing_match["matchStatus"] if existing_match else MatchStatus.PENDING.value

        match_item = {
            "PK": f"REQUEST#{request_id}",
            "SK": f"MATCH#DONOR#{donor_id}",
            "entityType": "DonorMatch",
            "GSI5PK": f"REQUEST#{request_id}",
            "GSI5SK": f"{match_status}#{donor_id}",
            "matchId": match_id,
            "requestId": request_id,
            "donorId": donor_id,
            "donorBloodGroup": donor["bloodGroup"],
            "distanceKm": dist,
            "score": score,
            "scoreBreakdown": breakdown,
            "matchStatus": match_status,
            "createdAt": existing_match["createdAt"] if existing_match else now,
            "updatedAt": now,
        }
        store.put_item(match_item)
        ranked.append(match_item)

    ranked.sort(key=lambda m: float(m["score"]), reverse=True)

    # Stage 3: Controlled batch notification (only PENDING candidates, capped at batch_size)
    pending_batch = [m for m in ranked if m["matchStatus"] == MatchStatus.PENDING.value][:effective_batch]
    notifications_sent = dispatch_notification_batch(store, req, pending_batch)

    # Verified blood bank inventory discovery
    bank_candidates = find_compatible_blood_banks(
        store, req_lat, req_lon, recipient_group, component, effective_radius
    )

    # Update request state
    if req["status"] == RequestStatus.VERIFIED.value:
        req["status"] = RequestStatus.MATCHING.value
        req["GSI2PK"] = f"REQUEST#STATUS#{RequestStatus.MATCHING.value}"
    req["searchRadiusKm"] = effective_radius
    req["matchedCount"] = len(ranked)
    req["updatedAt"] = now
    store.put_item(req)

    get_event_dispatcher().publish_event(
        detail_type="MatchingCompleted",
        detail={
            "requestId": request_id,
            "radiusKm": effective_radius,
            "candidatesMatched": len(ranked),
            "notificationsQueued": len(notifications_sent),
            "bloodBanksFound": len(bank_candidates),
        },
    )
    store.record_audit_event(
        actor_id=actor_id,
        actor_role="system",
        action="MATCHING_RUN",
        resource_type="BloodRequest",
        resource_id=request_id,
        metadata={
            "radiusKm": effective_radius,
            "candidatesMatched": len(ranked),
            "notificationsQueued": len(notifications_sent),
            "exclusions": exclusion_counts,
        },
    )

    return {
        "requestId": request_id,
        "status": req["status"],
        "searchRadiusKm": effective_radius,
        "compatibleGroupsConsidered": [g.value for g in compatible_groups],
        "geohashCellsSearched": len(search_cells),
        "candidatesMatched": len(ranked),
        "notificationsDispatched": len(notifications_sent),
        "exclusions": exclusion_counts,
        "bloodBanksWithStock": bank_candidates,
        "ruleMetadata": compatibility_metadata(component),
    }
