"""Notification observability endpoint for admins and local event-bus inspection."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.common.enums import UserRole
from app.common.events import get_event_dispatcher
from app.common.security import AuthenticatedUser, require_roles

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/event-log")
def get_local_event_log(
    current_user: AuthenticatedUser = Depends(require_roles(UserRole.ADMIN, UserRole.VERIFIER)),
) -> dict:
    """Inspect recent EventBridge domain events, SQS jobs, and SES emails (local/dev mode)."""
    dispatcher = get_event_dispatcher()
    return {
        "events": [
            {
                "eventId": e.event_id,
                "detailType": e.detail_type,
                "source": e.source,
                "detail": e.detail,
                "publishedAt": e.published_at,
            }
            for e in dispatcher.local_events[-30:]
        ],
        "queuedJobsCount": len(dispatcher.local_queue),
        "recentJobs": dispatcher.local_queue[-20:],
        "sentEmailsCount": len(dispatcher.local_emails),
    }
