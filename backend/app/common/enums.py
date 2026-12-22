"""Domain enumerations shared across models, DynamoDB keys, and API contracts."""

from enum import StrEnum


class UserRole(StrEnum):
    REQUESTER = "requester"
    DONOR = "donor"
    INSTITUTION = "institution"
    VERIFIER = "verifier"
    ADMIN = "admin"


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DEACTIVATION_REQUESTED = "deactivation_requested"


class BloodGroup(StrEnum):
    O_NEG = "O-"
    O_POS = "O+"
    A_NEG = "A-"
    A_POS = "A+"
    B_NEG = "B-"
    B_POS = "B+"
    AB_NEG = "AB-"
    AB_POS = "AB+"

    @property
    def key_token(self) -> str:
        return self.name  # e.g. O_NEG


class ComponentType(StrEnum):
    RBC = "RBC"
    PLATELETS = "PLATELETS"
    PLASMA = "PLASMA"
    WHOLE_BLOOD = "WHOLE_BLOOD"


class RequestUrgency(StrEnum):
    CRITICAL = "critical"
    URGENT = "urgent"
    STANDARD = "standard"


class RequestStatus(StrEnum):
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    UNDER_VERIFICATION = "UNDER_VERIFICATION"
    VERIFIED = "VERIFIED"
    MATCHING = "MATCHING"
    RESPONSES_RECEIVED = "RESPONSES_RECEIVED"
    COORDINATION_IN_PROGRESS = "COORDINATION_IN_PROGRESS"
    PARTIALLY_FULFILLED = "PARTIALLY_FULFILLED"
    FULFILLED = "FULFILLED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class VerificationStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class MatchStatus(StrEnum):
    PENDING = "PENDING"
    NOTIFIED = "NOTIFIED"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    TIMED_OUT = "TIMED_OUT"
    WITHDRAWN = "WITHDRAWN"
    CONFIRMED_BY_INSTITUTION = "CONFIRMED_BY_INSTITUTION"


class NotificationStatus(StrEnum):
    QUEUED = "QUEUED"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    WITHDRAWN = "WITHDRAWN"
    RESPONDED = "RESPONDED"


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"
    SNS_PUSH = "sns_push"


class ConsentPurpose(StrEnum):
    EMERGENCY_NOTIFICATIONS = "emergency_notifications"
    LOCATION_MATCHING = "location_matching"
    ANALYTICS_ANONYMISED = "analytics_anonymised"


class InstitutionType(StrEnum):
    BLOOD_BANK = "blood_bank"
    HOSPITAL = "hospital"
    HOSPITAL_BLOOD_BANK = "hospital_blood_bank"
