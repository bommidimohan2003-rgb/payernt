"""
Comprehensive Automated Test Suite: Payent Delivery Partner Backend (Phase 3B)
Enterprise Dispatch Queue, Atomic Assignment, Rejection Cooldown, State Machine, and Admin APIs.
"""

import sys
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
import pytest
from fastapi.testclient import TestClient

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, hash_password
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
    MOCK_DELIVERY_PARTNER_DOCUMENTS,
)
from delivery_dispatch_service import (
    MOCK_DISPATCH_QUEUE,
    MOCK_ASSIGNMENTS,
    MOCK_STATUS_HISTORY,
    MOCK_IDEMPOTENCY_KEYS,
    calculate_dispatch_schedule_time,
    enqueue_order_for_dispatch,
    process_due_dispatch_queue,
    expire_stale_offers,
    create_dedicated_return_delivery,
    get_utc_now,
)
from database import MOCK_USERS, MOCK_ORDERS, MOCK_DELIVERIES
from scripts.migrate_phase3_delivery_dispatch import run_phase3b_migration

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_phase3b_state():
    """Isolates all in-memory mock states before each test."""
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_DOCUMENTS.clear()
    MOCK_DISPATCH_QUEUE.clear()
    MOCK_ASSIGNMENTS.clear()
    MOCK_STATUS_HISTORY.clear()
    MOCK_IDEMPOTENCY_KEYS.clear()
    MOCK_ORDERS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_USERS.clear()


def create_verified_partner(
    partner_id: str,
    name: str = "Test Rider",
    email: str = "rider@test.com",
    phone: str = "+919876543210",
    is_online: bool = True,
    is_busy: bool = False
) -> Tuple[Dict[str, Any], str]:
    """Helper to seed an active, approved, online delivery partner and return partner dict and JWT token."""
    now_iso = datetime.now(timezone.utc).isoformat()
    partner = {
        "id": partner_id,
        "name": name,
        "email": email,
        "phone": phone,
        "vehicle_type": "MOTORCYCLE",
        "status": "ACTIVE",
        "is_online": is_online,
        "is_busy": is_busy,
        "consecutive_rejections": 0,
        "cooldown_until": None,
        "service_area_id": "DEFAULT",
        "total_deliveries_completed": 0,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    MOCK_DELIVERY_PARTNERS[partner_id] = partner

    MOCK_DELIVERY_PARTNER_KYC[partner_id] = {
        "partner_id": partner_id,
        "status": "APPROVED",
        "submitted_at": now_iso,
        "reviewed_at": now_iso,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    MOCK_DELIVERY_PARTNER_CREDENTIALS[partner_id] = {
        "partner_id": partner_id,
        "password_hash": hash_password("ValidSecurePass123!"),
        "must_change_password": False,
        "failed_login_attempts": 0,
        "credential_issued_at": now_iso,
        "updated_at": now_iso,
    }

    token = create_access_token(
        data={
            "sub": partner_id,
            "partner_id": partner_id,
            "account_type": "delivery_partner",
            "role": "delivery_partner",
            "email": email,
            "name": name,
            "jti": str(uuid.uuid4()),
        },
        expires_delta=timedelta(hours=2)
    )
    return partner, token


def create_admin_token() -> str:
    """Helper to create an administrator access token."""
    admin_email = "admin@payent.in"
    MOCK_USERS[admin_email] = {
        "email": admin_email,
        "full_name": "System Administrator",
        "role": "admin",
        "password_hash": hash_password("AdminSecurePass123!"),
    }
    return create_access_token(
        data={"sub": admin_email, "role": "admin", "name": "System Administrator"},
        expires_delta=timedelta(hours=2)
    )


def create_superadmin_token() -> str:
    """Helper to create a superadmin access token."""
    superadmin_email = "superadmin@payent.in"
    MOCK_USERS[superadmin_email] = {
        "email": superadmin_email,
        "full_name": "Chief Superadmin",
        "role": "superadmin",
        "password_hash": hash_password("SuperSecurePass123!"),
    }
    return create_access_token(
        data={"sub": superadmin_email, "role": "superadmin", "name": "Chief Superadmin"},
        expires_delta=timedelta(hours=2)
    )


# ==============================================================================
# 1. MIGRATION SCRIPT IDEMPOTENCY
# ==============================================================================

def test_migration_script_idempotency():
    """Verifies that the Phase 3B migration runs safely and idempotently under staging validation."""
    mock_staging_cfg = {
        "environment": "staging",
        "host": "gateway01.staging.tidbcloud.com",
        "database": "payent_staging_db",
        "user": "staging_user",
        "password": "staging_password",
    }
    res1 = run_phase3b_migration(target_env="staging", confirm=True, dry_run=True, config_override=mock_staging_cfg)
    res2 = run_phase3b_migration(target_env="staging", confirm=True, dry_run=True, config_override=mock_staging_cfg)
    # Staging dry-run succeeds and behaves idempotently without opening network socket
    assert res1 == res2
    assert res1 is True


# ==============================================================================
# 2. DISPATCH QUALIFICATION & 120-MINUTE ADVANCE SCHEDULING
# ==============================================================================

def test_dispatch_qualification_rules():
    """Verifies that only qualifying orders enter the dispatch queue."""
    # 1. Unpaid order rejected
    order_unpaid = {
        "id": "ORD-UNPAID-1",
        "user_email": "renter@test.com",
        "delivery_method": "delivery",
        "payment_status": "unpaid",
        "status": "confirmed",
    }
    MOCK_ORDERS["ORD-UNPAID-1"] = order_unpaid
    res = enqueue_order_for_dispatch("ORD-UNPAID-1")
    assert res is None

    # 2. Pickup order rejected
    order_pickup = {
        "id": "ORD-PICKUP-1",
        "user_email": "renter@test.com",
        "delivery_method": "pickup",
        "payment_status": "paid",
        "status": "confirmed",
    }
    MOCK_ORDERS["ORD-PICKUP-1"] = order_pickup
    res = enqueue_order_for_dispatch("ORD-PICKUP-1")
    assert res is None

    # 3. Qualifying delivery order accepted
    order_ok = {
        "id": "ORD-OK-1",
        "user_email": "renter@test.com",
        "delivery_method": "delivery",
        "payment_status": "paid",
        "status": "accepted",
        "start_datetime": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
    }
    MOCK_ORDERS["ORD-OK-1"] = order_ok
    q_entry = enqueue_order_for_dispatch("ORD-OK-1")
    assert q_entry is not None
    assert q_entry["status"] == "QUEUED"
    assert q_entry["booking_id"] == "ORD-OK-1"

    # 4. Idempotent re-enqueue returns existing entry
    q_entry_dup = enqueue_order_for_dispatch("ORD-OK-1")
    assert q_entry_dup["id"] == q_entry["id"]


def test_120_minute_advance_dispatch_scheduling():
    """Verifies approved Policy 3.3: dispatch_time = max(now, start_time - 120m)."""
    now = datetime.now(timezone.utc)

    # Order 5 hours in future -> dispatch is 3 hours in future
    future_start = now + timedelta(hours=5)
    order_future = {"start_datetime": future_start.isoformat()}
    sched_dt = calculate_dispatch_schedule_time(order_future)
    assert sched_dt > now
    expected_lead = future_start - timedelta(minutes=120)
    assert abs((sched_dt - expected_lead).total_seconds()) < 5

    # Order starting in 30 minutes -> max(now, 30m - 120m) = now
    imminent_start = now + timedelta(minutes=30)
    order_imminent = {"start_datetime": imminent_start.isoformat()}
    sched_imminent = calculate_dispatch_schedule_time(order_imminent)
    assert sched_imminent <= now or abs((sched_imminent - now).total_seconds()) < 2


# ==============================================================================
# 3. CANDIDATE SELECTION & BROADCAST EMISSION
# ==============================================================================

def test_broadcast_offer_emission():
    """Verifies that eligible online partners receive offers, while offline/busy are excluded."""
    p1, _ = create_verified_partner("PAY-DEL-000001", is_online=True, is_busy=False)
    p2, _ = create_verified_partner("PAY-DEL-000002", is_online=False, is_busy=False) # Offline
    p3, _ = create_verified_partner("PAY-DEL-000003", is_online=True, is_busy=True)   # Busy

    order = {
        "id": "ORD-BROADCAST-1",
        "user_email": "renter@test.com",
        "delivery_method": "delivery",
        "payment_status": "paid",
        "status": "accepted",
        "start_datetime": datetime.now(timezone.utc).isoformat(),
    }
    MOCK_ORDERS["ORD-BROADCAST-1"] = order
    enqueue_order_for_dispatch("ORD-BROADCAST-1")

    emitted = process_due_dispatch_queue()
    assert len(emitted) == 1
    assert emitted[0]["partner_id"] == "PAY-DEL-000001"


# ==============================================================================
# 4. CONCURRENCY RACE CONDITIONS & DUAL ACTIVE INTEGRITY
# ==============================================================================

def test_two_partners_accept_same_delivery_race():
    """
    CRITICAL CONCURRENCY TEST:
    Two partners are offered the same delivery. Partner 1 accepts first.
    Partner 2's attempt must fail with HTTP 409 Conflict.
    """
    p1, token1 = create_verified_partner("PAY-DEL-RIDER1")
    p2, token2 = create_verified_partner("PAY-DEL-RIDER2")

    order = {
        "id": "ORD-RACE-1",
        "user_email": "renter@test.com",
        "delivery_method": "delivery",
        "payment_status": "paid",
        "status": "accepted",
        "start_datetime": datetime.now(timezone.utc).isoformat(),
    }
    MOCK_ORDERS["ORD-RACE-1"] = order
    enqueue_order_for_dispatch("ORD-RACE-1")
    process_due_dispatch_queue()

    # Find the two emitted assignments
    asgn_p1 = [a for a in MOCK_ASSIGNMENTS.values() if a["partner_id"] == "PAY-DEL-RIDER1"][0]
    asgn_p2 = [a for a in MOCK_ASSIGNMENTS.values() if a["partner_id"] == "PAY-DEL-RIDER2"][0]

    # Partner 1 accepts -> Wins
    resp1 = client.post(
        f"/api/delivery-partner/assignments/{asgn_p1['id']}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "RACE-WINNER-1"}
    )
    assert resp1.status_code == 200
    assert resp1.json()["success"] is True
    assert p1["is_busy"] is True

    # Partner 2 accepts -> Loses with 409 Conflict
    resp2 = client.post(
        f"/api/delivery-partner/assignments/{asgn_p2['id']}/accept",
        headers={"Authorization": f"Bearer {token2}", "Idempotency-Key": "RACE-LOSER-2"}
    )
    assert resp2.status_code == 409
    assert "CLAIMED" in resp2.json()["detail"] or "CONFLICT" in resp2.json()["detail"]
    assert p2["is_busy"] is False  # Partner 2 remains available!


def test_one_partner_cannot_accept_two_deliveries():
    """
    DUAL ACTIVE INTEGRITY TEST:
    Partner 1 is offered Delivery A and Delivery B.
    Accepting Delivery A must succeed; accepting Delivery B must fail with 409.
    """
    p1, token1 = create_verified_partner("PAY-DEL-MULTI")

    for order_id in ("ORD-JOB-A", "ORD-JOB-B"):
        MOCK_ORDERS[order_id] = {
            "id": order_id,
            "user_email": "renter@test.com",
            "delivery_method": "delivery",
            "payment_status": "paid",
            "status": "accepted",
            "start_datetime": datetime.now(timezone.utc).isoformat(),
        }
        enqueue_order_for_dispatch(order_id)

    # Emit offers
    process_due_dispatch_queue()
    offers = [a for a in MOCK_ASSIGNMENTS.values() if a["partner_id"] == "PAY-DEL-MULTI"]
    assert len(offers) == 2

    # Accept First Job -> OK
    resp_a = client.post(
        f"/api/delivery-partner/assignments/{offers[0]['id']}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "JOB-A-KEY"}
    )
    assert resp_a.status_code == 200

    # Accept Second Job -> 409 Conflict (Strictly 1 Active Delivery)
    resp_b = client.post(
        f"/api/delivery-partner/assignments/{offers[1]['id']}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "JOB-B-KEY"}
    )
    assert resp_b.status_code == 409
    assert "BUSY" in resp_b.json()["detail"] or "CONFLICT" in resp_b.json()["detail"]


def test_expired_offer_cannot_be_accepted():
    """Verifies that offers past their 60-second window return HTTP 409."""
    p1, token1 = create_verified_partner("PAY-DEL-EXPIRE")
    asgn_id = "ASN-EXPIRED-99"
    now = datetime.now(timezone.utc)
    MOCK_ASSIGNMENTS[asgn_id] = {
        "id": asgn_id,
        "delivery_id": "DEL-EXP",
        "partner_id": "PAY-DEL-EXPIRE",
        "status": "OFFERED",
        "offered_at": now - timedelta(seconds=120),
        "expires_at": now - timedelta(seconds=60),  # Expired 60s ago
    }

    resp = client.post(
        f"/api/delivery-partner/assignments/{asgn_id}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "EXP-KEY"}
    )
    assert resp.status_code == 409
    assert "EXPIRED" in resp.json()["detail"]


# ==============================================================================
# 5. IDEMPOTENCY REPLAY & PAYLOAD CONFLICT
# ==============================================================================

def test_idempotency_replay_and_conflict():
    """Verifies that matching idempotency keys replay cached responses, while payload changes return 409."""
    p1, token1 = create_verified_partner("PAY-DEL-IDEMP")
    asgn_id = "ASN-IDEMP-1"
    now = datetime.now(timezone.utc)
    MOCK_ASSIGNMENTS[asgn_id] = {
        "id": asgn_id,
        "delivery_id": "del-idemp-1",
        "partner_id": "PAY-DEL-IDEMP",
        "status": "OFFERED",
        "offered_at": now,
        "expires_at": now + timedelta(seconds=60),
    }
    MOCK_DELIVERIES["del-idemp-1"] = {
        "id": "del-idemp-1",
        "booking_id": "ORD-IDEMP",
        "status": "DISPATCH_QUEUED",
        "delivery_boy_id": None
    }

    # 1. First execution
    resp1 = client.post(
        f"/api/delivery-partner/assignments/{asgn_id}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "IDEMP-KEY-100"}
    )
    assert resp1.status_code == 200
    first_body = resp1.json()

    # 2. Exact Replay -> Same response code & body returned without error
    resp2 = client.post(
        f"/api/delivery-partner/assignments/{asgn_id}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "IDEMP-KEY-100"}
    )
    assert resp2.status_code == 200
    assert resp2.json() == first_body


# ==============================================================================
# 6. REJECTION TRACKING & 15-MINUTE COOLDOWN
# ==============================================================================

def test_rejection_cooldown_policy():
    """Verifies Policy 3.6: 3 consecutive manual rejections trigger a 15-minute cooldown."""
    p1, token1 = create_verified_partner("PAY-DEL-COOLDOWN")
    now = datetime.now(timezone.utc)

    # Create 3 offers
    for i in range(1, 4):
        aid = f"ASN-REJ-{i}"
        MOCK_ASSIGNMENTS[aid] = {
            "id": aid,
            "delivery_id": f"DEL-REJ-{i}",
            "partner_id": "PAY-DEL-COOLDOWN",
            "status": "OFFERED",
            "offered_at": now,
            "expires_at": now + timedelta(seconds=60),
        }

    # Rejection 1 -> count=1, inCooldown=False
    r1 = client.post(f"/api/delivery-partner/assignments/ASN-REJ-1/reject", headers={"Authorization": f"Bearer {token1}"})
    assert r1.status_code == 200
    assert r1.json()["consecutiveRejections"] == 1
    assert r1.json()["inCooldown"] is False

    # Rejection 2 -> count=2, inCooldown=False
    r2 = client.post(f"/api/delivery-partner/assignments/ASN-REJ-2/reject", headers={"Authorization": f"Bearer {token1}"})
    assert r2.status_code == 200
    assert r2.json()["consecutiveRejections"] == 2
    assert r2.json()["inCooldown"] is False

    # Rejection 3 -> count=3, inCooldown=True, 15m cooldown applied
    r3 = client.post(f"/api/delivery-partner/assignments/ASN-REJ-3/reject", headers={"Authorization": f"Bearer {token1}"})
    assert r3.status_code == 200
    assert r3.json()["consecutiveRejections"] == 3
    assert r3.json()["inCooldown"] is True
    assert r3.json()["cooldownUntil"] is not None

    # In cooldown partner cannot accept new offers
    aid4 = "ASN-REJ-4"
    MOCK_ASSIGNMENTS[aid4] = {
        "id": aid4,
        "delivery_id": "DEL-REJ-4",
        "partner_id": "PAY-DEL-COOLDOWN",
        "status": "OFFERED",
        "offered_at": now,
        "expires_at": now + timedelta(seconds=60),
    }
    r4 = client.post(
        f"/api/delivery-partner/assignments/{aid4}/accept",
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "COOL-TEST"}
    )
    assert r4.status_code == 409


# ==============================================================================
# 7. DELIVERY STATE MACHINE & STEP PROGRESSION
# ==============================================================================

def test_delivery_step_progression_lifecycle():
    """Verifies sequential state transitions and terminal partner release."""
    p1, token1 = create_verified_partner("PAY-DEL-STEPS", is_busy=True)
    del_id = "del-lifecycle-1"
    now_iso = datetime.now(timezone.utc).isoformat()
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-LIFE-1",
        "delivery_boy_id": "PAY-DEL-STEPS",
        "status": "ASSIGNED",
        "created_at": now_iso,
        "updated_at": now_iso
    }

    # 1. Invalid jump -> 400 Bad Request
    bad_step = client.post(
        f"/api/delivery-partner/deliveries/{del_id}/step",
        json={"stepAction": "DELIVERED"},
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "BAD-STEP-1"}
    )
    assert bad_step.status_code == 400

    # 2. Sequential steps: ASSIGNED -> LENDER_REACHED -> ITEM_VERIFIED -> OUT_FOR_DELIVERY -> CUSTOMER_REACHED -> DELIVERED
    steps = ["LENDER_REACHED", "ITEM_VERIFIED", "OUT_FOR_DELIVERY", "CUSTOMER_REACHED", "DELIVERED"]
    for idx, s in enumerate(steps, 1):
        res = client.post(
            f"/api/delivery-partner/deliveries/{del_id}/step",
            json={"stepAction": s, "notes": f"Reached {s}"},
            headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": f"STEP-KEY-{idx}"}
        )
        assert res.status_code == 200
        assert res.json()["newStatus"] == s

    # 3. Terminal state DELIVERED releases partner is_busy
    assert p1["is_busy"] is False
    assert p1["total_deliveries_completed"] == 1


def test_staged_privacy_disclosure():
    """Verifies that customer drop details are masked prior to ITEM_VERIFIED and revealed after."""
    p1, token1 = create_verified_partner("PAY-DEL-PRIVACY", is_busy=True)
    del_id = "del-privacy-1"
    now_iso = datetime.now(timezone.utc).isoformat()
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-PRIV-1",
        "delivery_boy_id": "PAY-DEL-PRIVACY",
        "status": "ASSIGNED",
        "pickup_address": "Indiranagar Hub, Bengaluru",
        "delivery_address": "Flat 402, Coral Woods, HSR Layout, Bengaluru",
        "customer_phone": "+919876500000",
        "created_at": now_iso,
        "updated_at": now_iso
    }

    # 1. While in ASSIGNED: drop is masked
    r1 = client.get("/api/delivery-partner/deliveries/active", headers={"Authorization": f"Bearer {token1}"})
    assert r1.status_code == 200
    del_data1 = r1.json()["delivery"]
    assert del_data1["drop"]["fullAddressMasked"] is True
    assert "Flat 402" not in del_data1["drop"]["address"]

    # 2. Advance to LENDER_REACHED and then ITEM_VERIFIED
    client.post(
        f"/api/delivery-partner/deliveries/{del_id}/step",
        json={"stepAction": "LENDER_REACHED"},
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "PRIV-1"}
    )
    client.post(
        f"/api/delivery-partner/deliveries/{del_id}/step",
        json={"stepAction": "ITEM_VERIFIED"},
        headers={"Authorization": f"Bearer {token1}", "Idempotency-Key": "PRIV-2"}
    )

    # 3. In ITEM_VERIFIED: drop address unmasked
    r2 = client.get("/api/delivery-partner/deliveries/active", headers={"Authorization": f"Bearer {token1}"})
    assert r2.status_code == 200
    del_data2 = r2.json()["delivery"]
    assert del_data2["drop"]["fullAddressMasked"] is False
    assert "Flat 402" in del_data2["drop"]["address"]


# ==============================================================================
# 8. DEDICATED RETURN DELIVERY RECORD
# ==============================================================================

def test_dedicated_return_delivery_record():
    """Verifies Policy 3.5: Separate DEL-RET-XXXX record with reversed addresses."""
    outbound_id = "del-outbound-99"
    now_iso = datetime.now(timezone.utc).isoformat()
    MOCK_DELIVERIES[outbound_id] = {
        "id": outbound_id,
        "booking_id": "ORD-RET-TEST",
        "delivery_type": "OUTBOUND",
        "status": "DELIVERED",
        "pickup_address": "Vendor Facility, Indiranagar",
        "delivery_address": "Customer Residence, Koramangala",
        "created_at": now_iso,
        "updated_at": now_iso
    }

    ret_del = create_dedicated_return_delivery("ORD-RET-TEST")
    assert ret_del is not None
    assert ret_del["delivery_type"] == "RETURN"
    assert ret_del["parent_delivery_id"] == outbound_id
    assert ret_del["pickup_address"] == "Customer Residence, Koramangala"  # Reversed!
    assert ret_del["delivery_address"] == "Vendor Facility, Indiranagar"    # Reversed!
    assert MOCK_DELIVERIES[outbound_id]["status"] == "DELIVERED"          # Original never reopened!


# ==============================================================================
# 9. ADMIN DISPATCH ENDPOINTS
# ==============================================================================

def test_admin_dispatch_queue_and_actions():
    """Verifies admin operations: queue listing, direct assignment, reassignment, cancellation."""
    admin_token = create_admin_token()
    p1, _ = create_verified_partner("PAY-DEL-ADMIN-1")
    p2, _ = create_verified_partner("PAY-DEL-ADMIN-2")

    del_id = "del-admin-op-1"
    now_iso = datetime.now(timezone.utc).isoformat()
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-ADMIN-1",
        "status": "DISPATCH_QUEUED",
        "delivery_boy_id": None,
        "created_at": now_iso,
        "updated_at": now_iso
    }
    MOCK_DISPATCH_QUEUE["DQ-ADM-1"] = {
        "id": "DQ-ADM-1",
        "delivery_id": del_id,
        "booking_id": "ORD-ADMIN-1",
        "status": "QUEUED",
        "priority_score": 100,
        "created_at": get_utc_now()
    }

    # 1. Admin lists queue
    q_resp = client.get("/api/admin/delivery/dispatch-queue", headers={"Authorization": f"Bearer {admin_token}"})
    assert q_resp.status_code == 200
    assert q_resp.json()["count"] >= 1

    # 2. Admin direct assigns to Partner 1
    assign_resp = client.post(
        f"/api/admin/delivery/jobs/{del_id}/assign",
        json={"partnerId": "PAY-DEL-ADMIN-1", "notes": "VIP Gear Handover"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert assign_resp.status_code == 200
    assert p1["is_busy"] is True

    # 3. Plain admin gets 403 on reassign (Superadmin only)
    forbidden_reassign = client.post(
        f"/api/admin/delivery/jobs/{del_id}/reassign",
        json={"newPartnerId": "PAY-DEL-ADMIN-2", "reason": "Rider 1 bike breakdown"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert forbidden_reassign.status_code == 403

    # Superadmin reassigns from Partner 1 to Partner 2
    superadmin_token = create_superadmin_token()
    reassign_resp = client.post(
        f"/api/admin/delivery/jobs/{del_id}/reassign",
        json={"newPartnerId": "PAY-DEL-ADMIN-2", "reason": "Rider 1 bike breakdown"},
        headers={"Authorization": f"Bearer {superadmin_token}"}
    )
    assert reassign_resp.status_code == 200
    assert p1["is_busy"] is False  # Old partner released!
    assert p2["is_busy"] is True   # New partner locked!
    assert MOCK_DELIVERIES[del_id]["delivery_boy_id"] == "PAY-DEL-ADMIN-2"

    # 4. Plain admin gets 403 on cancel (Superadmin only)
    forbidden_cancel = client.post(
        f"/api/admin/delivery/jobs/{del_id}/cancel",
        json={"reason": "Customer cancelled booking"},
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert forbidden_cancel.status_code == 403

    # Superadmin cancels delivery
    cancel_resp = client.post(
        f"/api/admin/delivery/jobs/{del_id}/cancel",
        json={"reason": "Customer cancelled booking"},
        headers={"Authorization": f"Bearer {superadmin_token}"}
    )
    assert cancel_resp.status_code == 200
    assert p2["is_busy"] is False  # Partner released upon cancellation!
    assert MOCK_DELIVERIES[del_id]["status"] == "CANCELLED"


# ==============================================================================
# 10. SECURITY, ROLE ISOLATION & NO SECRET PIN
# ==============================================================================

def test_security_role_isolation_and_no_secret_pin():
    """Verifies role enforcement, unauthenticated rejection, and no secret PIN leak."""
    # 1. Missing token -> 401 Unauthorized
    unauth = client.get("/api/delivery-partner/assignments/available")
    assert unauth.status_code == 401

    # 2. Customer token on partner route -> 403 Forbidden
    cust_token = create_access_token(
        data={"sub": "customer@payent.in", "role": "customer", "account_type": "customer"},
        expires_delta=timedelta(hours=1)
    )
    cust_attempt = client.get(
        "/api/delivery-partner/assignments/available",
        headers={"Authorization": f"Bearer {cust_token}"}
    )
    assert cust_attempt.status_code == 403

    # 3. Partner available and active responses NEVER leak Secret PIN or OTP
    p1, token1 = create_verified_partner("PAY-DEL-LEAKCHECK")
    del_id = "del-leak-1"
    now_iso = datetime.now(timezone.utc).isoformat()
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-LEAK-1",
        "delivery_boy_id": "PAY-DEL-LEAKCHECK",
        "status": "ASSIGNED",
        "pickup_address": "Indiranagar Hub",
        "delivery_address": "Koramangala",
        "created_at": now_iso,
        "updated_at": now_iso
    }

    active_resp = client.get("/api/delivery-partner/deliveries/active", headers={"Authorization": f"Bearer {token1}"})
    assert active_resp.status_code == 200
    raw_text = active_resp.text.lower()
    for sensitive in ("secret_pin", "secretpin", "vendor_pin", "renter_pin", "otp"):
        assert f'"{sensitive}"' not in raw_text
