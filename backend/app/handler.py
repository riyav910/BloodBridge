"""AWS Lambda entrypoints for API Gateway, EventBridge matching, SQS notification worker, and expiry."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.common.db import get_store
from app.common.enums import RequestStatus
from app.common.events import get_event_dispatcher
from app.common.models import utc_now_iso
from app.main import handler as api_handler  # noqa: F401
from app.matching.engine import run_matching_workflow
from app.notifications.service import withdraw_outstanding_notifications

logger = logging.getLogger("bloodbridge.lambda")
logger.setLevel(logging.INFO)


def matching_event_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Triggered by EventBridge rule on `BloodRequestVerified` events."""
    detail = event.get("detail") or {}
    request_id = detail.get("requestId")
    if not request_id:
        logger.error("Missing requestId in EventBridge event: %s", event)
        return {"status": "ignored", "reason": "missing_request_id"}

    store = get_store()
    result = run_matching_workflow(store=store, request_id=request_id, actor_id="eventbridge-lambda")
    logger.info("Matching workflow completed for %s: %s", request_id, result["candidatesMatched"])
    return {"status": "ok", "result": result}


def notification_worker_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """SQS consumer Lambda delivering email notifications with partial batch failure support."""
    dispatcher = get_event_dispatcher()
    batch_item_failures: list[dict[str, str]] = []
    processed = 0

    for record in event.get("Records", []):
        msg_id = record.get("messageId", "unknown")
        try:
            job = json.loads(record["body"])
            recipient = job.get("recipient")
            request_id = job.get("requestId")
            if recipient and request_id:
                dispatcher.send_email(
                    recipient=recipient,
                    subject=f"[BloodBridge] Emergency coordination update ({request_id})",
                    body_text=(
                        "A verified blood request near your opted-in notification area needs attention. "
                        "Open BloodBridge to respond safely. Final eligibility is determined by the blood bank."
                    ),
                )
            processed += 1
        except Exception:
            logger.exception("Failed processing notification job %s", msg_id)
            batch_item_failures.append({"itemIdentifier": msg_id})

    return {"processed": processed, "batchItemFailures": batch_item_failures}


def expiry_scheduler_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """EventBridge scheduled Lambda expiring overdue requests and releasing donor locks."""
    store = get_store()
    now = datetime.now(UTC)
    expired_count = 0

    for req in store.scan_entity("BloodRequest", limit=500):
        status = req.get("status")
        if status in (
            RequestStatus.FULFILLED.value,
            RequestStatus.CANCELLED.value,
            RequestStatus.EXPIRED.value,
        ):
            continue
        required_by = req.get("requiredBy")
        if not required_by:
            continue
        try:
            deadline = datetime.fromisoformat(required_by)
        except ValueError:
            continue
        if deadline <= now:
            req["status"] = RequestStatus.EXPIRED.value
            req["GSI2PK"] = f"REQUEST#STATUS#{RequestStatus.EXPIRED.value}"
            req["updatedAt"] = utc_now_iso()
            store.put_item(req)
            withdraw_outstanding_notifications(store, req["requestId"], reason="EXPIRED")
            store.record_audit_event(
                actor_id="expiry-scheduler",
                actor_role="system",
                action="REQUEST_EXPIRED",
                resource_type="BloodRequest",
                resource_id=req["requestId"],
            )
            expired_count += 1

    return {"expiredCount": expired_count}
