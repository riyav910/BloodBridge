"""Synthetic Gorakhpur/UP regional dataset for BloodBridge local demo & testing.

ALL RECORDS ARE ILLUSTRATIVE SYNTHETIC DATA — NOT REAL PATIENTS, DONORS, OR LIVE REQUESTS.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.common.config import get_settings
from app.common.db import TableStore
from app.common.enums import (
    BloodGroup,
    ComponentType,
    ConsentPurpose,
    InstitutionType,
    MatchStatus,
    NotificationChannel,
    NotificationStatus,
    RequestStatus,
    RequestUrgency,
    UserRole,
    UserStatus,
    VerificationStatus,
)
from app.common.geohash import encode
from app.common.security import hash_password

DEMO_PASSWORD = "Password@123"


def seed_demo_data(store: TableStore) -> None:
    """Idempotently populate the store with realistic synthetic demo data."""
    if store.get_item("USER#u_admin_01", "PROFILE") is not None:
        return

    settings = get_settings()
    now = datetime.now(UTC)
    iso = lambda delta_hours=0: (now + timedelta(hours=delta_hours)).isoformat()  # noqa: E731
    pw_hash = hash_password(DEMO_PASSWORD)

    # 1. Core Users (1 per role for instant role-based demo sign-in)
    users = [
        {
            "userId": "u_admin_01",
            "email": "admin@bloodbridge.org",
            "fullName": "Dr. Arvind Kulkarni",
            "role": UserRole.ADMIN.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "institutionId": None,
        },
        {
            "userId": "u_req_01",
            "email": "requester@bloodbridge.org",
            "fullName": "Ananya Verma",
            "role": UserRole.REQUESTER.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "institutionId": None,
        },
        {
            "userId": "u_donor_01",
            "email": "donor@bloodbridge.org",
            "fullName": "Rohan Mishra",
            "role": UserRole.DONOR.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "institutionId": None,
        },
        {
            "userId": "u_inst_01",
            "email": "bank@bloodbridge.org",
            "fullName": "Meera Nair (Blood Bank Ops)",
            "role": UserRole.INSTITUTION.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "institutionId": "inst_gkp_01",
        },
        {
            "userId": "u_ver_01",
            "email": "verifier@bloodbridge.org",
            "fullName": "Dr. Sanjay Tiwari (MD Pathology)",
            "role": UserRole.VERIFIER.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "institutionId": "inst_gkp_01",
        },
    ]

    for u in users:
        store.put_item(
            {
                "PK": f"USER#{u['userId']}",
                "SK": "PROFILE",
                "entityType": "User",
                "userId": u["userId"],
                "email": u["email"],
                "passwordHash": pw_hash,
                "fullName": u["fullName"],
                "role": u["role"],
                "status": UserStatus.ACTIVE.value,
                "city": u["city"],
                "district": u["district"],
                "institutionId": u["institutionId"],
                "createdAt": iso(-240),
                "updatedAt": iso(-1),
            }
        )
        store.put_item(
            {
                "PK": f"EMAIL#{u['email'].lower()}",
                "SK": "LOOKUP",
                "entityType": "EmailIndex",
                "userId": u["userId"],
            }
        )

    # 2. Participating Institutions (Gorakhpur region)
    institutions = [
        {
            "institutionId": "inst_gkp_01",
            "name": "District Hospital Blood Bank, Gorakhpur",
            "type": InstitutionType.HOSPITAL_BLOOD_BANK.value,
            "licenceReference": "UP/BB/GKP/2021-0142",
            "verificationStatus": VerificationStatus.APPROVED.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "address": "Civil Lines, Hospital Road, Gorakhpur, UP 273001",
            "phone": "+91-551-233-4100",
            "lat": 26.7588,
            "lon": 83.3697,
            "documentKey": "institutions/inst_gkp_01/licence-2026.pdf",
            "hours": "24×7 Emergency Desk",
        },
        {
            "institutionId": "inst_gkp_02",
            "name": "BRD Medical College Transfusion Centre",
            "type": InstitutionType.HOSPITAL_BLOOD_BANK.value,
            "licenceReference": "UP/BB/GKP/2019-0087",
            "verificationStatus": VerificationStatus.APPROVED.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "address": "Medical College Road, Gorakhpur, UP 273013",
            "phone": "+91-551-250-1922",
            "lat": 26.8126,
            "lon": 83.3948,
            "documentKey": "institutions/inst_gkp_02/licence-2026.pdf",
            "hours": "24×7 Transfusion Wing",
        },
        {
            "institutionId": "inst_gkp_03",
            "name": "City Red Cross Voluntary Blood Centre",
            "type": InstitutionType.BLOOD_BANK.value,
            "licenceReference": "UP/BB/GKP/2022-0318",
            "verificationStatus": VerificationStatus.APPROVED.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "address": "Golghar Crossing, Gorakhpur, UP 273001",
            "phone": "+91-551-234-8812",
            "lat": 26.7485,
            "lon": 83.3792,
            "documentKey": "institutions/inst_gkp_03/licence-2026.pdf",
            "hours": "07:00 – 22:00 (Emergency On-Call)",
        },
        {
            "institutionId": "inst_gkp_04",
            "name": "Purvanchal Diagnostics & Blood Centre",
            "type": InstitutionType.BLOOD_BANK.value,
            "licenceReference": "UP/BB/GKP/2026-PEND-09",
            "verificationStatus": VerificationStatus.PENDING.value,
            "city": "Gorakhpur",
            "district": "Gorakhpur",
            "address": "Taramandal Extension, Gorakhpur, UP 273017",
            "phone": "+91-551-290-4455",
            "lat": 26.7224,
            "lon": 83.3911,
            "documentKey": "institutions/inst_gkp_04/pending-licence.pdf",
            "hours": "Awaiting verification",
        },
    ]

    for inst in institutions:
        cell = encode(inst["lat"], inst["lon"], settings.geohash_precision)
        store.put_item(
            {
                "PK": f"INSTITUTION#{inst['institutionId']}",
                "SK": "PROFILE",
                "entityType": "Institution",
                "GSI3PK": f"INSTITUTION#{inst['verificationStatus']}",
                "GSI3SK": f"{inst['city'].upper()}#{inst['institutionId']}",
                **inst,
                "locationCell": cell,
                "createdAt": iso(-400),
                "updatedAt": iso(-2),
            }
        )

    # 3. Verified Blood Bank Inventory (with varied freshness timestamps)
    inventory_rows = [
        ("inst_gkp_01", BloodGroup.O_NEG, ComponentType.RBC, 2, -1),
        ("inst_gkp_01", BloodGroup.O_POS, ComponentType.RBC, 14, -2),
        ("inst_gkp_01", BloodGroup.A_POS, ComponentType.RBC, 9, -2),
        ("inst_gkp_01", BloodGroup.B_POS, ComponentType.PLATELETS, 6, -3),
        ("inst_gkp_01", BloodGroup.AB_POS, ComponentType.PLASMA, 11, -10),
        ("inst_gkp_01", BloodGroup.A_NEG, ComponentType.RBC, 3, -4),
        ("inst_gkp_02", BloodGroup.O_NEG, ComponentType.RBC, 1, -1),
        ("inst_gkp_02", BloodGroup.O_POS, ComponentType.PLATELETS, 5, -2),
        ("inst_gkp_02", BloodGroup.B_NEG, ComponentType.RBC, 4, -5),
        ("inst_gkp_02", BloodGroup.AB_NEG, ComponentType.PLASMA, 7, -30),
        ("inst_gkp_02", BloodGroup.B_POS, ComponentType.RBC, 18, -1),
        ("inst_gkp_03", BloodGroup.O_NEG, ComponentType.RBC, 3, -3),
        ("inst_gkp_03", BloodGroup.A_POS, ComponentType.PLATELETS, 4, -8),
        ("inst_gkp_03", BloodGroup.O_POS, ComponentType.PLASMA, 12, -4),
        ("inst_gkp_03", BloodGroup.B_POS, ComponentType.WHOLE_BLOOD, 7, -2),
    ]
    for inst_id, bg, comp, units, age_hours in inventory_rows:
        store.put_item(
            {
                "PK": f"INSTITUTION#{inst_id}",
                "SK": f"STOCK#{bg.key_token}#{comp.value}",
                "entityType": "BloodBankInventory",
                "institutionId": inst_id,
                "bloodGroup": bg.value,
                "component": comp.value,
                "availableUnits": units,
                "updatedAt": iso(age_hours),
                "updatedBy": "u_inst_01",
            }
        )

    # 4. Voluntary Donor Profiles across Gorakhpur cells (exact coordinates kept private!)
    donor_specs = [
        ("u_donor_01", "Rohan Mishra", BloodGroup.O_NEG, 26.7621, 83.3742, 18, True, -1),
        ("u_donor_02", "Priya Singh", BloodGroup.O_NEG, 26.7498, 83.3635, 15, True, -2),
        ("u_donor_03", "Siddharth Yadav", BloodGroup.O_NEG, 26.7840, 83.3812, 20, True, -6),
        ("u_donor_04", "Neha Gupta", BloodGroup.O_POS, 26.7555, 83.3901, 12, True, -3),
        ("u_donor_05", "Arjun Pandey", BloodGroup.A_POS, 26.7712, 83.3560, 25, True, -4),
        ("u_donor_06", "Kavita Sharma", BloodGroup.B_NEG, 26.7392, 83.3885, 20, True, -5),
        ("u_donor_07", "Vikram Srivastava", BloodGroup.AB_NEG, 26.8012, 83.3879, 25, True, -1),
        ("u_donor_08", "Pooja Dubey", BloodGroup.A_NEG, 26.7689, 83.4012, 15, True, -12),
        ("u_donor_09", "Manish Tiwari", BloodGroup.O_NEG, 26.8194, 83.4105, 30, True, -8),
        ("u_donor_10", "Shruti Rai", BloodGroup.O_POS, 26.7430, 83.3520, 10, False, -48),
        ("u_donor_11", "Deepak Chaurasia", BloodGroup.B_POS, 26.7288, 83.3790, 20, True, -2),
        ("u_donor_12", "Aditi Tripathi", BloodGroup.AB_POS, 26.7610, 83.4220, 25, True, -5),
        ("u_donor_13", "Karan Jaiswal", BloodGroup.O_NEG, 26.7155, 83.3480, 25, True, -20),
        ("u_donor_14", "Ritu Verma", BloodGroup.A_POS, 26.7911, 83.3499, 15, True, -3),
    ]

    for uid, name, bg, lat, lon, radius, avail, freshness_hrs in donor_specs:
        if uid != "u_donor_01":
            email = f"{uid}@synthetic.bloodbridge.org"
            store.put_item(
                {
                    "PK": f"USER#{uid}",
                    "SK": "PROFILE",
                    "entityType": "User",
                    "userId": uid,
                    "email": email,
                    "passwordHash": pw_hash,
                    "fullName": name,
                    "role": UserRole.DONOR.value,
                    "status": UserStatus.ACTIVE.value,
                    "city": "Gorakhpur",
                    "district": "Gorakhpur",
                    "institutionId": None,
                    "createdAt": iso(-300),
                    "updatedAt": iso(freshness_hrs),
                }
            )
            store.put_item(
                {
                    "PK": f"EMAIL#{email}",
                    "SK": "LOOKUP",
                    "entityType": "EmailIndex",
                    "userId": uid,
                }
            )

        cell = encode(lat, lon, settings.geohash_precision)
        store.put_item(
            {
                "PK": f"USER#{uid}",
                "SK": "DONOR",
                "entityType": "DonorProfile",
                "GSI1PK": f"DONOR#{bg.key_token}#CELL#{cell}",
                "GSI1SK": f"{'AVAILABLE' if avail else 'UNAVAILABLE'}#USER#{uid}",
                "donorId": uid,
                "bloodGroup": bg.value,
                "city": "Gorakhpur",
                "district": "Gorakhpur",
                "lat": lat,
                "lon": lon,
                "locationCell": cell,
                "notificationRadiusKm": radius,
                "availability": avail,
                "preferredChannels": [NotificationChannel.IN_APP.value, NotificationChannel.EMAIL.value],
                "selfReportedLastDonation": iso(-2400)[:10],
                "totalParticipations": 2 if uid == "u_donor_01" else 1,
                "updatedAt": iso(freshness_hrs),
                "createdAt": iso(-280),
            }
        )
        # Explicit opt-in consent record
        for purpose in (ConsentPurpose.EMERGENCY_NOTIFICATIONS, ConsentPurpose.LOCATION_MATCHING):
            store.put_item(
                {
                    "PK": f"USER#{uid}",
                    "SK": f"CONSENT#{purpose.value.upper()}",
                    "entityType": "Consent",
                    "consentId": f"con_{uid}_{purpose.value[:4]}",
                    "userId": uid,
                    "purpose": purpose.value,
                    "granted": True,
                    "grantedAt": iso(-280),
                    "revokedAt": None,
                }
            )

    # 5. Illustrative Emergency Requests across lifecycle states
    requests_data = [
        {
            "requestId": "req_gkp_1001",
            "requesterId": "u_req_01",
            "institutionId": "inst_gkp_01",
            "institutionName": "District Hospital Blood Bank, Gorakhpur",
            "bloodGroup": BloodGroup.O_NEG.value,
            "component": ComponentType.RBC.value,
            "quantityUnits": 2,
            "urgency": RequestUrgency.CRITICAL.value,
            "requiredBy": iso(6),
            "status": RequestStatus.RESPONSES_RECEIVED.value,
            "clinicalNotes": "Illustrative synthetic surgical preparation requirement.",
            "lat": 26.7588,
            "lon": 83.3697,
            "city": "Gorakhpur",
            "verifiedBy": "u_ver_01",
            "verifiedAt": iso(-2),
            "createdAt": iso(-3),
            "searchRadiusKm": 15.0,
            "matchedCount": 4,
            "acceptedCount": 1,
        },
        {
            "requestId": "req_gkp_1002",
            "requesterId": "u_req_01",
            "institutionId": "inst_gkp_02",
            "institutionName": "BRD Medical College Transfusion Centre",
            "bloodGroup": BloodGroup.B_POS.value,
            "component": ComponentType.PLATELETS.value,
            "quantityUnits": 1,
            "urgency": RequestUrgency.URGENT.value,
            "requiredBy": iso(12),
            "status": RequestStatus.PENDING_VERIFICATION.value,
            "clinicalNotes": "Awaiting institutional medical verifier review (synthetic demo).",
            "lat": 26.8126,
            "lon": 83.3948,
            "city": "Gorakhpur",
            "verifiedBy": None,
            "verifiedAt": None,
            "createdAt": iso(-1),
            "searchRadiusKm": 15.0,
            "matchedCount": 0,
            "acceptedCount": 0,
        },
        {
            "requestId": "req_gkp_1003",
            "requesterId": "u_req_01",
            "institutionId": "inst_gkp_03",
            "institutionName": "City Red Cross Voluntary Blood Centre",
            "bloodGroup": BloodGroup.A_POS.value,
            "component": ComponentType.RBC.value,
            "quantityUnits": 1,
            "urgency": RequestUrgency.STANDARD.value,
            "requiredBy": iso(-4),
            "status": RequestStatus.FULFILLED.value,
            "clinicalNotes": "Completed synthetic coordination demonstration.",
            "lat": 26.7485,
            "lon": 83.3792,
            "city": "Gorakhpur",
            "verifiedBy": "u_ver_01",
            "verifiedAt": iso(-28),
            "fulfilledAt": iso(-22),
            "createdAt": iso(-30),
            "searchRadiusKm": 15.0,
            "matchedCount": 5,
            "acceptedCount": 2,
        },
        {
            "requestId": "req_gkp_1004",
            "requesterId": "u_req_01",
            "institutionId": "inst_gkp_01",
            "institutionName": "District Hospital Blood Bank, Gorakhpur",
            "bloodGroup": BloodGroup.AB_NEG.value,
            "component": ComponentType.PLASMA.value,
            "quantityUnits": 2,
            "urgency": RequestUrgency.URGENT.value,
            "requiredBy": iso(10),
            "status": RequestStatus.UNDER_VERIFICATION.value,
            "clinicalNotes": "Flagged synthetic case demonstrating verifier queue workflow.",
            "lat": 26.7588,
            "lon": 83.3697,
            "city": "Gorakhpur",
            "verifiedBy": None,
            "verifiedAt": None,
            "createdAt": iso(-0.5),
            "searchRadiusKm": 15.0,
            "matchedCount": 0,
            "acceptedCount": 0,
            "flagged": True,
            "flagReason": "Duplicate blood component request submitted within 60 minutes (demo flag).",
        },
    ]

    for r in requests_data:
        store.put_item(
            {
                "PK": f"REQUEST#{r['requestId']}",
                "SK": "META",
                "entityType": "BloodRequest",
                "GSI2PK": f"REQUEST#STATUS#{r['status']}",
                "GSI2SK": f"{r['createdAt']}#{r['requestId']}",
                "GSI4PK": f"USER#{r['requesterId']}",
                "GSI4SK": f"{r['createdAt']}#{r['requestId']}",
                "isDemoData": True,
                **r,
                "updatedAt": iso(-0.5),
            }
        )

    # 6. Pre-seeded matches & notifications for req_gkp_1001 so dashboards feel alive immediately
    matches_seed = [
        ("u_donor_01", 0.62, 0.91, MatchStatus.NOTIFIED.value, BloodGroup.O_NEG.value),
        ("u_donor_02", 1.18, 0.87, MatchStatus.ACCEPTED.value, BloodGroup.O_NEG.value),
        ("u_donor_03", 3.02, 0.79, MatchStatus.NOTIFIED.value, BloodGroup.O_NEG.value),
        ("u_donor_09", 7.86, 0.68, MatchStatus.PENDING.value, BloodGroup.O_NEG.value),
    ]
    for donor_id, dist_km, score, m_status, bg_val in matches_seed:
        match_id = f"mat_{donor_id}_1001"
        store.put_item(
            {
                "PK": "REQUEST#req_gkp_1001",
                "SK": f"MATCH#DONOR#{donor_id}",
                "entityType": "DonorMatch",
                "GSI5PK": "REQUEST#req_gkp_1001",
                "GSI5SK": f"{m_status}#{donor_id}",
                "matchId": match_id,
                "requestId": "req_gkp_1001",
                "donorId": donor_id,
                "donorBloodGroup": bg_val,
                "distanceKm": dist_km,
                "score": score,
                "matchStatus": m_status,
                "scoreBreakdown": {
                    "preference": 0.90,
                    "availability": 0.95,
                    "distance": round(max(0.1, 1.0 - dist_km / 15.0), 2),
                    "freshness": 0.88,
                },
                "createdAt": iso(-2),
                "updatedAt": iso(-1),
            }
        )
        if m_status in (MatchStatus.NOTIFIED.value, MatchStatus.ACCEPTED.value):
            notif_id = f"ntf_{donor_id}_1001"
            store.put_item(
                {
                    "PK": f"USER#{donor_id}",
                    "SK": f"NOTIFICATION#{notif_id}",
                    "entityType": "Notification",
                    "notificationId": notif_id,
                    "userId": donor_id,
                    "requestId": "req_gkp_1001",
                    "matchId": match_id,
                    "bloodGroup": BloodGroup.O_NEG.value,
                    "component": ComponentType.RBC.value,
                    "quantityUnits": 2,
                    "institutionName": "District Hospital Blood Bank, Gorakhpur",
                    "approxDistanceKm": dist_km,
                    "urgency": RequestUrgency.CRITICAL.value,
                    "channel": NotificationChannel.IN_APP.value,
                    "deliveryStatus": (
                        NotificationStatus.RESPONDED.value
                        if m_status == MatchStatus.ACCEPTED.value
                        else NotificationStatus.DELIVERED.value
                    ),
                    "response": "accepted" if m_status == MatchStatus.ACCEPTED.value else None,
                    "requiredBy": iso(6),
                    "createdAt": iso(-2),
                    "updatedAt": iso(-1),
                }
            )

    # Audit trail entries
    store.record_audit_event(
        actor_id="u_req_01",
        actor_role=UserRole.REQUESTER.value,
        action="REQUEST_CREATED",
        resource_type="BloodRequest",
        resource_id="req_gkp_1001",
        metadata={"bloodGroup": "O-", "component": "RBC", "quantityUnits": 2, "demo": True},
    )
    store.record_audit_event(
        actor_id="u_ver_01",
        actor_role=UserRole.VERIFIER.value,
        action="REQUEST_VERIFIED",
        resource_type="BloodRequest",
        resource_id="req_gkp_1001",
        metadata={"institutionId": "inst_gkp_01", "note": "Verified clinical requisition"},
    )
    store.record_audit_event(
        actor_id="system",
        actor_role="system",
        action="MATCHING_COMPLETED",
        resource_type="BloodRequest",
        resource_id="req_gkp_1001",
        metadata={"candidatesMatched": 4, "notifiedBatchSize": 3},
    )
    store.record_audit_event(
        actor_id="u_admin_01",
        actor_role=UserRole.ADMIN.value,
        action="INSTITUTION_APPROVED",
        resource_type="Institution",
        resource_id="inst_gkp_01",
        metadata={"licenceReference": "UP/BB/GKP/2021-0142"},
    )
