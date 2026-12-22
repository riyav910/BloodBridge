"""EventBridge domain event bus, SQS queue producer, and SNS/SES dispatch adapters.

In AWS environments (staging/production), events are published to Amazon EventBridge
and notification jobs are placed on Amazon SQS with dead-letter queues.
In local/test mode, events are recorded cleanly in an inspectable in-memory queue so
the full asynchronous workflow can be demonstrated and tested without cloud credentials.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

import boto3

from app.common.config import get_settings
from app.common.models import utc_now_iso

logger = logging.getLogger("bloodbridge.events")


@dataclass
class DomainEvent:
    event_id: str
    detail_type: str
    source: str
    detail: dict[str, Any]
    published_at: str = field(default_factory=utc_now_iso)


class EventDispatcher:
    """Publishes loosely coupled domain events and enqueues notification jobs."""

    def __init__(self) -> None:
        self.local_events: list[DomainEvent] = []
        self.local_queue: list[dict[str, Any]] = []
        self.local_emails: list[dict[str, Any]] = []

    def publish_event(self, detail_type: str, detail: dict[str, Any], source: str = "bloodbridge.api") -> DomainEvent:
        settings = get_settings()
        event = DomainEvent(
            event_id=f"de_{uuid.uuid4().hex[:12]}",
            detail_type=detail_type,
            source=source,
            detail=detail,
        )
        if settings.env in ("staging", "production") and settings.event_bus_name:
            try:
                client = boto3.client("events", region_name=settings.aws_region)
                client.put_events(
                    Entries=[
                        {
                            "Source": source,
                            "DetailType": detail_type,
                            "Detail": json.dumps(detail),
                            "EventBusName": settings.event_bus_name,
                        }
                    ]
                )
            except Exception:
                logger.exception("Failed to publish EventBridge event %s", detail_type)
                raise
        else:
            self.local_events.append(event)
            logger.info("LocalEventBus published %s: %s", detail_type, event.event_id)
        return event

    def enqueue_notification_job(self, job: dict[str, Any], dedup_id: str | None = None) -> str:
        settings = get_settings()
        job_id = dedup_id or f"job_{uuid.uuid4().hex[:12]}"
        envelope = {**job, "jobId": job_id, "enqueuedAt": utc_now_iso()}

        if settings.env in ("staging", "production") and settings.notification_queue_url:
            sqs = boto3.client("sqs", region_name=settings.aws_region)
            sqs.send_message(
                QueueUrl=settings.notification_queue_url,
                MessageBody=json.dumps(envelope),
                MessageAttributes={
                    "NotificationId": {
                        "DataType": "String",
                        "StringValue": str(job.get("notificationId", job_id)),
                    }
                },
            )
        else:
            self.local_queue.append(envelope)
        return job_id

    def send_email(self, recipient: str, subject: str, body_text: str) -> str:
        settings = get_settings()
        if settings.env in ("staging", "production"):
            ses = boto3.client("ses", region_name=settings.aws_region)
            resp = ses.send_email(
                Source=settings.ses_sender_email,
                Destination={"ToAddresses": [recipient]},
                Message={
                    "Subject": {"Data": subject, "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": body_text, "Charset": "UTF-8"}},
                },
            )
            return resp["MessageId"]
        msg_id = f"local-ses-{uuid.uuid4().hex[:10]}"
        self.local_emails.append(
            {
                "messageId": msg_id,
                "to": recipient,
                "subject": subject,
                "body": body_text,
                "sentAt": utc_now_iso(),
            }
        )
        return msg_id

    def reset_local(self) -> None:
        self.local_events.clear()
        self.local_queue.clear()
        self.local_emails.clear()


_DISPATCHER = EventDispatcher()


def get_event_dispatcher() -> EventDispatcher:
    return _DISPATCHER
