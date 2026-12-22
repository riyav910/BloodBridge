"""Standardised Pydantic schemas for pagination, API errors, and common metadata."""

from datetime import UTC, datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")

MEDICAL_DISCLAIMER = (
    "Preliminary coordination aid only. BloodBridge does NOT determine medical eligibility, "
    "certify transfusion compatibility, or guarantee blood availability. Final screening, "
    "cross-matching, and transfusion decisions remain strictly with licensed blood banks and "
    "authorised medical professionals."
)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class ErrorDetail(BaseModel):
    code: str
    message: str
    correlation_id: str | None = None
    details: dict | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)


class MessageResponse(BaseModel):
    message: str
    disclaimer: str = MEDICAL_DISCLAIMER
