"""Event-driven idempotent notification service (SQS/SNS/SES ready + local delivery)."""

from __future__ import annotations

import uuid

from app.common.db import TableStore
from app.common.enums import MatchStatus, NotificationChannel, NotificationStatus
from app.common.events import get_event_dispatcher
from app.common.models import utc_now_iso


def dispatch_notification_batch(
    store: TableStore,
    request_item: dict,
    match_items: list[dict],
) -> list[dict]:
    """Create idempotent donor notifications and enqueue jobs on SQS (or local queue)."""
    dispatcher = get_event_dispatcher()
    created: list[dict] = []
    now = utc_now_iso()
    request_id = request_item["requestId"]

    for match in match_items:
        donor_id = match["donorId"]
        # Deterministic notification ID guarantees idempotency across retries
        notif_id = f"ntf_{request_id}_{donor_id}"
        existing = store.get_item(f"USER#{donor_id}", f"NOTIFICATION#{notif_id}")
        if existing is not None:
            continue

        user_profile = store.get_item(f"USER#{donor_id}", "PROFILE")
        notif = {
            "PK": f"USER#{donor_id}",
            "SK": f"NOTIFICATION#{notif_id}",
            "entityType": "Notification",
            "notificationId": notif_id,
            "userId": donor_id,
            "requestId": request_id,
            "matchId": match["matchId"],
            "bloodGroup": request_item["bloodGroup"],
            "component": request_item["component"],
            "quantityUnits": request_item["quantityUnits"],
            "institutionName": request_item.get("institutionName", request_item["institutionId"]),
            "approxDistanceKm": match["distanceKm"],
            "urgency": request_item["urgency"],
            "channel": NotificationChannel.IN_APP.value,
            "deliveryStatus": NotificationStatus.DELIVERED.value,
            "response": None,
            "requiredBy": request_item.get("requiredBy"),
            "createdAt": now,
            "updatedAt": now,
        }
        store.put_item(notif, condition_not_exists=True)

        match["matchStatus"] = MatchStatus.NOTIFIED.value
        match["GSI5SK"] = f"{MatchStatus.NOTIFIED.value}#{donor_id}"
        match["updatedAt"] = now
        store.put_item(match)

        # Enqueue durable SQS delivery job (for email/push fan-out in AWS)
        dispatcher.enqueue_notification_job(
            job={
                "notificationId": notif_id,
                "requestId": request_id,
                "donorId": donor_id,
                "channel": "email",
                "recipient": user_profile["email"] if user_profile else None,
            },
            dedup_id=f"job_{uuid.uuid4().hex[:10]}",
        )
        if user_profile and user_profile.get("email"):
            dispatcher.send_email(
                recipient=user_profile["email"],
                subject=f"[BloodBridge] Verified {request_item['bloodGroup']} {request_item['component']} coordination request",
                body_text=(
                    f"An authorised institution ({request_item.get('institutionName')}) has verified a "
                    f"{request_item['urgency']} requirement for {request_item['quantityUnits']} unit(s) of "
                    f"{request_item['bloodGroup']} ({request_item['component']}).\n"
                    f"Approximate distance: {match['distanceKm']} km.\n\n"
                    "Please open your BloodBridge dashboard to accept or decline. "
                    "Note: This is preliminary outreach only — final medical screening is performed "
                    "by the licensed blood bank."
                ),
            )
        created.append(notif)

    return created


def withdraw_outstanding_notifications(store: TableStore, request_id: str, reason: str) -> int:
    """Withdraw unanswered notifications & release coordination locks when a request closes."""
    now = utc_now_iso()
    matches = store.query_pk(f"REQUEST#{request_id}", sk_prefix="MATCH#DONOR#")
    withdrawn_count = 0

    for match in matches:
        donor_id = match["donorId"]
        current_status = match.get("matchStatus")
        if current_status in (MatchStatus.PENDING.value, MatchStatus.NOTIFIED.value):
            match["matchStatus"] = MatchStatus.WITHDRAWN.value
            match["GSI5SK"] = f"{MatchStatus.WITHDRAWN.value}#{donor_id}"
            match["withdrawReason"] = reason
            match["updatedAt"] = now
            store.put_item(match)

            notif_id = f"ntf_{request_id}_{donor_id}"
            notif = store.get_item(f"USER#{donor_id}", f"NOTIFICATION#{notif_id}")
            if notif and notif.get("response") is None:
                notif["deliveryStatus"] = NotificationStatus.WITHDRAWN.value
                notif["updatedAt"] = now
                store.put_item(notif)
                withdrawn_count += 1

        # Always release donor reservation lock tied to this closed request
        store.release_donor(donor_id, request_id=request_id)

    return withdrawn_count
