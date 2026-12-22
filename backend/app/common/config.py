"""Runtime configuration for local development, testing, and AWS Lambda deployment."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BLOODBRIDGE_", env_file=".env", extra="ignore")

    env: Literal["local", "test", "staging", "production"] = "local"
    app_name: str = "BloodBridge API"
    api_version: str = "v1"
    debug: bool = True

    # Storage backend: "memory" for zero-dependency local dev, "dynamodb" for AWS/Moto/DynamoDB Local
    storage_backend: Literal["memory", "dynamodb"] = "memory"
    dynamodb_table_name: str = "bloodbridge-main"
    dynamodb_endpoint_url: str | None = None
    aws_region: str = "ap-south-1"

    # Event-driven AWS resources (used when env != local or explicit ARNs are provided)
    event_bus_name: str = "bloodbridge-events"
    notification_queue_url: str | None = None
    sns_topic_arn: str | None = None
    ses_sender_email: str = "noreply@bloodbridge.example.org"
    documents_bucket: str = "bloodbridge-institution-docs"

    # Auth: Cognito for staging/prod, local HS256 dev secret for local/test
    auth_mode: Literal["local", "cognito"] = "local"
    jwt_secret: str = "local-dev-secret-change-in-production-min-32-bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    cognito_region: str = "ap-south-1"
    cognito_user_pool_id: str | None = None
    cognito_app_client_id: str | None = None

    # CORS (accepts either comma-separated string or JSON array via env var)
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                return [str(v).strip() for v in parsed if str(v).strip()]
            return [part.strip() for part in raw.split(",") if part.strip()]
        return []

    # Matching engine configurable weights (operational ranking only — NOT medical suitability)
    match_weight_preference: float = 0.20
    match_weight_availability: float = 0.30
    match_weight_distance: float = 0.35
    match_weight_freshness: float = 0.15
    match_default_batch_size: int = 10
    match_default_radius_km: float = 15.0
    match_max_radius_km: float = 50.0
    match_reservation_ttl_minutes: int = 120

    # Inventory freshness threshold (hours)
    inventory_fresh_hours: int = 6
    inventory_stale_hours: int = 24

    # Seed realistic synthetic demo data on startup in local mode
    seed_demo_data: bool = True

    # Geohash precision used for DynamoDB GSI1 donor cell indexing (~4.9km x 4.9km at precision 5)
    geohash_precision: int = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
