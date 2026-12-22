"""Unit tests for Cognito JWT claim resolution, RBAC precedence, and privilege escalation guards."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.common.enums import UserRole
from app.common.exceptions import UnauthorizedError
from app.common.security import AuthenticatedUser, decode_cognito_claims, get_current_user
from app.main import create_app


def test_cognito_id_token_maps_self_assignable_role() -> None:
    claims = {
        "sub": "cog-user-01",
        "token_use": "id",
        "aud": "client-123",
        "email": "donor.new@example.org",
        "name": "Priya Verma",
        "custom:role": "donor",
    }
    user = decode_cognito_claims(claims, expected_client_id="client-123")
    assert user.user_id == "cog-user-01"
    assert user.role == UserRole.DONOR
    assert user.full_name == "Priya Verma"


def test_cognito_blocks_admin_self_escalation_without_group() -> None:
    # A malicious user submitting custom:role="admin" at signup MUST NOT receive ADMIN role
    claims = {
        "sub": "cog-attacker-01",
        "token_use": "id",
        "aud": "client-123",
        "email": "attacker@example.org",
        "custom:role": "admin",
    }
    user = decode_cognito_claims(claims, expected_client_id="client-123")
    assert user.role == UserRole.REQUESTER

    # Same for verifier role
    claims["custom:role"] = "verifier"
    user_v = decode_cognito_claims(claims, expected_client_id="client-123")
    assert user_v.role == UserRole.REQUESTER


def test_cognito_group_precedence_grants_privileged_role() -> None:
    claims = {
        "sub": "cog-admin-01",
        "token_use": "access",
        "client_id": "client-123",
        "username": "admin@example.org",
        "cognito:groups": ["donor", "verifier", "admin"],
    }
    user = decode_cognito_claims(claims, expected_client_id="client-123")
    assert user.role == UserRole.ADMIN


def test_cognito_rejects_audience_and_client_mismatch() -> None:
    with pytest.raises(UnauthorizedError):
        decode_cognito_claims(
            {"sub": "u1", "token_use": "id", "aud": "wrong-client"},
            expected_client_id="client-123",
        )
    with pytest.raises(UnauthorizedError):
        decode_cognito_claims(
            {"sub": "u1", "token_use": "access", "client_id": "wrong-client"},
            expected_client_id="client-123",
        )


def test_users_sync_lazily_provisions_profile_and_consents() -> None:
    app = create_app()
    fake_user = AuthenticatedUser(
        user_id="cog-brand-new-99",
        email="new.donor@example.org",
        role=UserRole.DONOR,
        full_name="New Cognito Donor",
    )
    app.dependency_overrides[get_current_user] = lambda: fake_user
    client = TestClient(app)

    sync_resp = client.post("/v1/users/sync", json={"city": "Gorakhpur", "district": "Gorakhpur"})
    assert sync_resp.status_code == 200, sync_resp.text
    assert sync_resp.json()["userId"] == "cog-brand-new-99"
    assert sync_resp.json()["role"] == "donor"

    consents = client.get("/v1/users/me/consents")
    assert consents.status_code == 200
    assert len(consents.json()) == 3
    assert all(c["granted"] is False for c in consents.json())


def test_cors_origins_parses_comma_separated_and_json() -> None:
    from app.common.config import Settings

    s_csv = Settings(cors_origins="https://d123.cloudfront.net, http://localhost:5173")
    assert s_csv.cors_origins == ["https://d123.cloudfront.net", "http://localhost:5173"]

    s_json = Settings(cors_origins='["https://d999.cloudfront.net"]')
    assert s_json.cors_origins == ["https://d999.cloudfront.net"]
