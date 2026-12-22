"""Tests for two-stage matching engine, consent filtering, controlled batching, and reservation guards."""

from __future__ import annotations

import threading

import pytest

from app.common.db import InMemoryTableStore
from app.common.enums import ConsentPurpose
from app.common.exceptions import ConflictError
from app.common.models import utc_now_iso
from app.matching.engine import run_matching_workflow


def test_matching_requires_verified_request(store: InMemoryTableStore) -> None:
    with pytest.raises(ConflictError) as exc_info:
        run_matching_workflow(store, "req_gkp_1002")
    assert exc_info.value.code == "REQUEST_NOT_VERIFIED"


def test_matching_respects_consent_and_batch_size(store: InMemoryTableStore) -> None:
    # Revoke consent for u_donor_03 before matching req_gkp_1001
    consent = store.get_item("USER#u_donor_03", f"CONSENT#{ConsentPurpose.EMERGENCY_NOTIFICATIONS.value.upper()}")
    assert consent is not None
    consent["granted"] = False
    consent["revokedAt"] = utc_now_iso()
    store.put_item(consent)

    # Clear existing matches for a clean re-run
    for m in store.query_pk("REQUEST#req_gkp_1001", sk_prefix="MATCH#"):
        store.delete_item(m["PK"], m["SK"])
    for uid in ("u_donor_01", "u_donor_02", "u_donor_03", "u_donor_09"):
        for n in store.query_pk(f"USER#{uid}", sk_prefix="NOTIFICATION#"):
            store.delete_item(n["PK"], n["SK"])

    result = run_matching_workflow(store, "req_gkp_1001", radius_km=15.0, batch_size=2)
    assert result["exclusions"]["consentMissing"] >= 1
    assert result["notificationsDispatched"] <= 2

    matches = store.query_pk("REQUEST#req_gkp_1001", sk_prefix="MATCH#DONOR#")
    matched_ids = {m["donorId"] for m in matches}
    assert "u_donor_03" not in matched_ids
    assert "u_donor_01" in matched_ids


def test_concurrent_donor_reservation_allows_only_one_winner(store: InMemoryTableStore) -> None:
    winners: list[str] = []
    conflicts: list[str] = []
    barrier = threading.Barrier(5)

    def attempt(req_id: str) -> None:
        barrier.wait()
        try:
            store.reserve_donor("u_donor_01", req_id, ttl_minutes=60)
            winners.append(req_id)
        except ConflictError:
            conflicts.append(req_id)

    threads = [threading.Thread(target=attempt, args=(f"req_race_{i}",)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(winners) == 1
    assert len(conflicts) == 4
