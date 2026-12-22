"""End-to-end API workflow, RBAC security, PII masking, and idempotency tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import login_token


def test_full_lifecycle_create_verify_match_respond_fulfill(client: TestClient) -> None:
    req_token = login_token(client, "requester@bloodbridge.org")
    ver_token = login_token(client, "verifier@bloodbridge.org")
    donor_token = login_token(client, "donor@bloodbridge.org")

    # 1. Create request with idempotency key (duplicate retry returns identical request)
    payload = {
        "institutionId": "inst_gkp_01",
        "bloodGroup": "O-",
        "component": "RBC",
        "quantityUnits": 2,
        "urgency": "critical",
        "clinicalNotes": "Unit test surgery requirement",
        "searchRadiusKm": 20,
    }
    headers = {"Authorization": f"Bearer {req_token}", "Idempotency-Key": "idem-abc-123"}
    r1 = client.post("/v1/requests", json=payload, headers=headers)
    assert r1.status_code == 201, r1.text
    r2 = client.post("/v1/requests", json=payload, headers=headers)
    assert r2.status_code == 201
    assert r1.json()["requestId"] == r2.json()["requestId"]
    request_id = r1.json()["requestId"]
    assert r1.json()["status"] == "PENDING_VERIFICATION"

    # 2. Requester CANNOT verify their own request (RBAC enforcement)
    unauth_verify = client.post(
        f"/v1/requests/{request_id}/verify",
        json={"action": "approve"},
        headers={"Authorization": f"Bearer {req_token}"},
    )
    assert unauth_verify.status_code == 403

    # 3. Medical verifier approves -> triggers matching workflow + notifications
    ver_resp = client.post(
        f"/v1/requests/{request_id}/verify",
        json={"action": "approve", "note": "Clinical requisition verified"},
        headers={"Authorization": f"Bearer {ver_token}"},
    )
    assert ver_resp.status_code == 200, ver_resp.text
    assert ver_resp.json()["status"] == "MATCHING"
    assert ver_resp.json()["matchedCount"] >= 1

    # 4. Matches endpoint hides exact donor PII from requester
    matches_resp = client.get(
        f"/v1/requests/{request_id}/matches",
        headers={"Authorization": f"Bearer {req_token}"},
    )
    assert matches_resp.status_code == 200
    for match in matches_resp.json()["matches"]:
        assert "donorAlias" in match
        assert "donorId" not in match
        assert "email" not in match

    # 5. Donor sees incoming notification and accepts
    notifs = client.get(
        "/v1/donors/notifications",
        headers={"Authorization": f"Bearer {donor_token}"},
    )
    assert notifs.status_code == 200
    matching_notif = next(n for n in notifs.json() if n["requestId"] == request_id)
    accept_resp = client.post(
        "/v1/donors/responses",
        json={
            "requestId": request_id,
            "notificationId": matching_notif["notificationId"],
            "decision": "accept",
        },
        headers={"Authorization": f"Bearer {donor_token}"},
    )
    assert accept_resp.status_code == 200, accept_resp.text
    assert accept_resp.json()["matchStatus"] == "ACCEPTED"

    # 6. Verifier confirms fulfilment -> outstanding notifications withdrawn
    fulfill = client.post(
        f"/v1/requests/{request_id}/verify",
        json={"action": "fulfill", "note": "Confirmed by blood bank"},
        headers={"Authorization": f"Bearer {ver_token}"},
    )
    assert fulfill.status_code == 200
    assert fulfill.json()["status"] == "FULFILLED"


def test_admin_can_approve_pending_institution(client: TestClient) -> None:
    admin_token = login_token(client, "admin@bloodbridge.org")
    pending = client.get(
        "/v1/admin/institutions/pending",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert pending.status_code == 200
    assert any(i["institutionId"] == "inst_gkp_04" for i in pending.json())

    approved = client.post(
        "/v1/admin/institutions/inst_gkp_04/approve",
        json={"note": "Licence verified against state registry"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approved.status_code == 200
    assert approved.json()["verificationStatus"] == "APPROVED"


def test_geospatial_overview_hides_exact_donor_coordinates(client: TestClient) -> None:
    resp = client.get("/v1/geospatial/overview?lat=26.7588&lon=83.3697&radiusKm=20")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["institutions"]) >= 3
    assert len(body["donorClusters"]) >= 1
    assert "donors" not in body  # Only aggregated geohash clusters exposed
