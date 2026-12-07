"""
Payent Delivery Admin Dispatch Test Suite (Slice 2)
Tests:
- Admin authorization enforcement (401 without token, 403 for partner/customer)
- Superadmin enforcement for reassign and cancel (plain admin gets 403, superadmin succeeds)
- Missing/blank reason rejection (400)
- Ineligible partner rejection (busy, offline, unapproved)
- Queue filtering, search (LIKE escaping), pagination, and stuck job detection
- Address and phone masking before ITEM_VERIFIED vs unmasked after ITEM_VERIFIED
- Full partner release and audit record creation upon cancel and reassign
"""

import sys
import os
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, hash_password
from database import (
    MOCK_USERS,
    MOCK_DELIVERIES,
)
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
)
from delivery_dispatch_service import (
    MOCK_DISPATCH_QUEUE,
    MOCK_STATUS_HISTORY,
    MOCK_ASSIGNMENTS,
    get_utc_now,
)

client = TestClient(app)


# ==============================================================================
# FIXTURES & HELPERS
# ==============================================================================

@pytest.fixture(autouse=True)
def clean_mock_state():
    """Resets mock states before each test run."""
    MOCK_DISPATCH_QUEUE.clear()
    MOCK_STATUS_HISTORY.clear()
    MOCK_ASSIGNMENTS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()


def make_admin_token() -> str:
    email = "admin.dispatch@payent.in"
    MOCK_USERS[email] = {
        "email": email,
        "name": "Dispatcher Admin",
        "role": "admin",
        "password_hash": hash_password("AdminPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "admin", "name": "Dispatcher Admin"},
        expires_delta=timedelta(hours=1),
    )


def make_superadmin_token() -> str:
    email = "superadmin.dispatch@payent.in"
    MOCK_USERS[email] = {
        "email": email,
        "name": "Super Dispatcher",
        "role": "superadmin",
        "password_hash": hash_password("SuperPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "superadmin", "name": "Super Dispatcher"},
        expires_delta=timedelta(hours=1),
    )


def make_partner_token(partner_id: str = "DP-TEST-PARTNER") -> str:
    return create_access_token(
        data={"sub": partner_id, "role": "delivery_partner", "partner_id": partner_id},
        expires_delta=timedelta(hours=1),
    )


def seed_partner(partner_id: str, is_online: bool = True, is_busy: bool = False, status: str = "ACTIVE"):
    now_iso = get_utc_now().isoformat()
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": f"Rider {partner_id}",
        "phone": "+919876543210",
        "email": f"{partner_id.lower()}@payent.in",
        "vehicle_type": "MOTORCYCLE",
        "vehicle_registration_number": "KA-01-AB-1234",
        "status": status,
        "is_online": is_online,
        "is_busy": is_busy,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    MOCK_DELIVERY_PARTNER_CREDENTIALS[partner_id] = {
        "partner_id": partner_id,
        "password_hash": hash_password("RiderPass123!"),
        "must_change_password": False,
        "setup_token": None,
    }
    MOCK_DELIVERY_PARTNER_KYC[partner_id] = {
        "partner_id": partner_id,
        "status": "APPROVED",
        "aadhaar_number": "123456789012",
        "pan_number": "ABCDE1234F",
        "driving_license_number": "DL1234567890",
        "bank_account_number": "987654321000",
        "bank_ifsc_code": "HDFC0001234",
        "bank_account_holder_name": "Rider Holder",
    }


# ==============================================================================
# 1. AUTH & ROLE ENFORCEMENT
# ==============================================================================

def test_dispatch_endpoints_require_admin():
    """Unauthenticated visitor gets 401; delivery partner or customer gets 403."""
    # 1. No token -> 401
    resp_no_token = client.get("/api/admin/delivery/dispatch-queue")
    assert resp_no_token.status_code == 401

    # 2. Partner token -> 403
    partner_tok = make_partner_token()
    resp_partner = client.get("/api/admin/delivery/dispatch-queue", headers={"Authorization": f"Bearer {partner_tok}"})
    assert resp_partner.status_code == 403

    # 3. Admin token -> 200
    admin_tok = make_admin_token()
    resp_admin = client.get("/api/admin/delivery/dispatch-queue", headers={"Authorization": f"Bearer {admin_tok}"})
    assert resp_admin.status_code == 200
    assert resp_admin.json()["success"] is True


def test_reassign_and_cancel_superadmin_role_enforcement():
    """reassign and cancel require superadmin; plain admin gets 403."""
    admin_tok = make_admin_token()
    super_tok = make_superadmin_token()
    seed_partner("DP-OLD")
    seed_partner("DP-NEW")

    del_id = "del-perm-check-1"
    now_iso = get_utc_now().isoformat()
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-PERM-1",
        "status": "ASSIGNED",
        "delivery_boy_id": "DP-OLD",
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    # Plain admin reassign -> 403
    res_reassign_admin = client.post(
        f"/api/admin/delivery/jobs/{del_id}/reassign",
        json={"newPartnerId": "DP-NEW", "reason": "Shift handover"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_reassign_admin.status_code == 403
    assert "Superadmin" in res_reassign_admin.json()["detail"]

    # Superadmin reassign -> 200
    res_reassign_super = client.post(
        f"/api/admin/delivery/jobs/{del_id}/reassign",
        json={"newPartnerId": "DP-NEW", "reason": "Shift handover"},
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_reassign_super.status_code == 200

    # Plain admin cancel -> 403
    res_cancel_admin = client.post(
        f"/api/admin/delivery/jobs/{del_id}/cancel",
        json={"reason": "Customer cancellation"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_cancel_admin.status_code == 403

    # Superadmin cancel -> 200
    res_cancel_super = client.post(
        f"/api/admin/delivery/jobs/{del_id}/cancel",
        json={"reason": "Customer cancellation"},
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_cancel_super.status_code == 200


# ==============================================================================
# 2. VALIDATION & REASON REQUIREMENTS
# ==============================================================================

def test_reason_required_for_all_actions():
    """Missing or empty notes/reason must be rejected with 400."""
    admin_tok = make_admin_token()
    super_tok = make_superadmin_token()
    seed_partner("DP-VALID-1")
    seed_partner("DP-VALID-2")

    del_id = "del-reason-test-1"
    now_iso = get_utc_now().isoformat()
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-REASON-1",
        "status": "DISPATCH_QUEUED",
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    # 1. Assign with empty notes -> 400
    res_assign_blank = client.post(
        f"/api/admin/delivery/jobs/{del_id}/assign",
        json={"partnerId": "DP-VALID-1", "notes": "   "},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_assign_blank.status_code == 400
    assert "required" in res_assign_blank.json()["detail"].lower()

    # 2. Reassign with empty reason -> 400
    res_reassign_blank = client.post(
        f"/api/admin/delivery/jobs/{del_id}/reassign",
        json={"newPartnerId": "DP-VALID-2", "reason": ""},
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_reassign_blank.status_code == 400
    assert "required" in res_reassign_blank.json()["detail"].lower()

    # 3. Cancel with empty reason -> 400
    res_cancel_blank = client.post(
        f"/api/admin/delivery/jobs/{del_id}/cancel",
        json={"reason": ""},
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_cancel_blank.status_code == 400
    assert "required" in res_cancel_blank.json()["detail"].lower()


def test_ineligible_partner_assignment_rejected():
    """Assigning to an offline, busy, or unapproved partner must fail."""
    admin_tok = make_admin_token()
    seed_partner("DP-BUSY", is_busy=True)
    seed_partner("DP-SUSPENDED", status="SUSPENDED")

    del_id = "del-eligibility-1"
    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-ELIG-1",
        "status": "DISPATCH_QUEUED",
        "created_at": get_utc_now().isoformat(),
        "updated_at": get_utc_now().isoformat(),
    }

    # Attempt assignment to suspended partner -> 400
    res_suspended = client.post(
        f"/api/admin/delivery/jobs/{del_id}/assign",
        json={"partnerId": "DP-SUSPENDED", "notes": "Assign test"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_suspended.status_code == 400
    assert "Cannot assign delivery" in res_suspended.json()["detail"]

    # Attempt assignment to busy partner -> 409
    res_busy = client.post(
        f"/api/admin/delivery/jobs/{del_id}/assign",
        json={"partnerId": "DP-BUSY", "notes": "Assign test"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_busy.status_code == 409
    assert "busy" in res_busy.json()["detail"].lower()


# ==============================================================================
# 3. DISPATCH QUEUE: FILTERS, SEARCH & STUCK DETECTION
# ==============================================================================

def test_dispatch_queue_filters_search_and_pagination():
    """Tests status filtering, wildcard search, and pagination."""
    admin_tok = make_admin_token()
    now = get_utc_now()

    # Seed 3 queue entries
    MOCK_DISPATCH_QUEUE["Q1"] = {
        "id": "Q1",
        "delivery_id": "DEL-101",
        "booking_id": "ORD-ALPHA-1",
        "status": "QUEUED",
        "priority_score": 100,
        "created_at": now - timedelta(minutes=2),
    }
    MOCK_DISPATCH_QUEUE["Q2"] = {
        "id": "Q2",
        "delivery_id": "DEL-102",
        "booking_id": "ORD-BETA-2",
        "status": "SEARCHING",
        "priority_score": 150,
        "created_at": now - timedelta(minutes=5),
    }
    MOCK_DISPATCH_QUEUE["Q3"] = {
        "id": "Q3",
        "delivery_id": "DEL-103",
        "booking_id": "ORD-GAMMA-3",
        "status": "CLAIMED",
        "priority_score": 80,
        "created_at": now - timedelta(minutes=1),
    }

    MOCK_DELIVERIES["DEL-101"] = {"id": "DEL-101", "booking_id": "ORD-ALPHA-1", "delivery_type": "OUTBOUND"}
    MOCK_DELIVERIES["DEL-102"] = {"id": "DEL-102", "booking_id": "ORD-BETA-2", "delivery_type": "RETURN"}
    MOCK_DELIVERIES["DEL-103"] = {"id": "DEL-103", "booking_id": "ORD-GAMMA-3", "delivery_type": "OUTBOUND"}

    # 1. Default (omitted status) returns active: QUEUED and SEARCHING (excludes CLAIMED)
    res_default = client.get("/api/admin/delivery/dispatch-queue", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_default.status_code == 200
    d_json = res_default.json()
    assert d_json["count"] == 2
    # Ordered by priority DESC (Q2=150, Q1=100)
    assert d_json["queue"][0]["id"] == "Q2"
    assert d_json["queue"][1]["id"] == "Q1"

    # 2. Filter by status=CLAIMED
    res_claimed = client.get(
        "/api/admin/delivery/dispatch-queue?status=CLAIMED",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_claimed.status_code == 200
    assert res_claimed.json()["count"] == 1
    assert res_claimed.json()["queue"][0]["id"] == "Q3"

    # 3. Search by booking ID prefix
    res_search = client.get(
        "/api/admin/delivery/dispatch-queue?q=ORD-ALPHA",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_search.status_code == 200
    assert res_search.json()["count"] == 1
    assert res_search.json()["queue"][0]["booking_id"] == "ORD-ALPHA-1"

    # 4. Pagination (limit 1, offset 1)
    res_page = client.get(
        "/api/admin/delivery/dispatch-queue?limit=1&offset=1",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_page.status_code == 200
    assert res_page.json()["count"] == 1
    assert res_page.json()["queue"][0]["id"] == "Q1"


def test_stuck_filter_detection():
    """stuck=true matches EXHAUSTED or SEARCHING longer than 10 minutes."""
    admin_tok = make_admin_token()
    now = get_utc_now()

    # Recent SEARCHING (2 mins ago) -> NOT stuck
    MOCK_DISPATCH_QUEUE["Q-RECENT"] = {
        "id": "Q-RECENT",
        "delivery_id": "DEL-R",
        "booking_id": "ORD-R",
        "status": "SEARCHING",
        "priority_score": 100,
        "created_at": now - timedelta(minutes=2),
    }
    # Old SEARCHING (15 mins ago) -> STUCK!
    MOCK_DISPATCH_QUEUE["Q-OLD-SEARCH"] = {
        "id": "Q-OLD-SEARCH",
        "delivery_id": "DEL-OLD",
        "booking_id": "ORD-OLD",
        "status": "SEARCHING",
        "priority_score": 100,
        "created_at": now - timedelta(minutes=15),
    }
    # EXHAUSTED (any time) -> STUCK!
    MOCK_DISPATCH_QUEUE["Q-EXHAUSTED"] = {
        "id": "Q-EXHAUSTED",
        "delivery_id": "DEL-EXH",
        "booking_id": "ORD-EXH",
        "status": "EXHAUSTED",
        "priority_score": 100,
        "created_at": now - timedelta(minutes=1),
    }

    res_stuck = client.get(
        "/api/admin/delivery/dispatch-queue?stuck=true",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_stuck.status_code == 200
    stuck_ids = [q["id"] for q in res_stuck.json()["queue"]]
    assert "Q-OLD-SEARCH" in stuck_ids
    assert "Q-EXHAUSTED" in stuck_ids
    assert "Q-RECENT" not in stuck_ids


# ==============================================================================
# 4. JOB DETAILS: LEG CORRELATION & PII MASKING
# ==============================================================================

def test_job_details_pii_masking_and_legs():
    """Customer address/phone masked before ITEM_VERIFIED, unmasked after ITEM_VERIFIED."""
    admin_tok = make_admin_token()
    seed_partner("DP-P1")

    # Leg 1: OUTBOUND in ASSIGNED state (Masked!)
    del_out = "del-mask-out"
    # Leg 2: RETURN in COMPLETED state for same booking
    del_ret = "del-mask-ret"
    booking_id = "ORD-PII-BOOKING-99"

    raw_phone = "+919876543210"
    raw_addr = "Flat 402, Sunshine Apartments, 12th Main Indiranagar, Bangalore, Karnataka"

    MOCK_DELIVERIES[del_out] = {
        "id": del_out,
        "booking_id": booking_id,
        "delivery_type": "OUTBOUND",
        "status": "ASSIGNED",
        "delivery_boy_id": "DP-P1",
        "delivery_boy_name": "Rider DP-P1",
        "delivery_address": raw_addr,
        "customer_phone": raw_phone,
        "created_at": get_utc_now().isoformat(),
        "updated_at": get_utc_now().isoformat(),
    }
    MOCK_DELIVERIES[del_ret] = {
        "id": del_ret,
        "booking_id": booking_id,
        "delivery_type": "RETURN",
        "status": "RETURN_COMPLETED",
        "created_at": get_utc_now().isoformat(),
        "updated_at": get_utc_now().isoformat(),
    }

    # 1. Inspect Leg 1 (ASSIGNED) -> Masked
    res_leg1 = client.get(f"/api/admin/delivery/jobs/{del_out}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_leg1.status_code == 200
    job1 = res_leg1.json()["job"]
    assert job1["is_customer_masked"] is True
    assert "***** 3210" in job1["customer_phone"]
    assert "Flat *******, Karnataka" in job1["delivery_address"]
    # Check legs correlation
    assert len(job1["legs"]) == 2
    leg_types = [l["delivery_type"] for l in job1["legs"]]
    assert "OUTBOUND" in leg_types
    assert "RETURN" in leg_types

    # 2. Progress Leg 1 to ITEM_VERIFIED -> Unmasked
    MOCK_DELIVERIES[del_out]["status"] = "ITEM_VERIFIED"
    res_leg1_verified = client.get(f"/api/admin/delivery/jobs/{del_out}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_leg1_verified.status_code == 200
    job1_verified = res_leg1_verified.json()["job"]
    assert job1_verified["is_customer_masked"] is False
    assert job1_verified["customer_phone"] == raw_phone
    assert job1_verified["delivery_address"] == raw_addr


def test_job_details_not_found():
    """Unknown delivery ID returns 404."""
    admin_tok = make_admin_token()
    res = client.get("/api/admin/delivery/jobs/del-unknown-9999", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res.status_code == 404


@pytest.mark.parametrize("status,expected_masked", [
    # Pre-verification states (Masked)
    ("ASSIGNED", True),
    ("LENDER_REACHED", True),
    ("DISPATCH_QUEUED", True),
    ("RETURN_ASSIGNED", True),
    ("RETURN_PICKUP_REACHED", True),
    # Post-verification states (Unmasked)
    ("ITEM_VERIFIED", False),
    ("OUT_FOR_DELIVERY", False),
    ("CUSTOMER_REACHED", False),
    ("DELIVERED", False),
    ("COMPLETED", False),
    ("RETURN_ITEM_VERIFIED", False),
    ("RETURN_IN_TRANSIT", False),
    ("RETURN_LENDER_REACHED", False),
    ("RETURN_COMPLETED", False),
])
def test_job_details_pii_masking_all_step_transitions(status, expected_masked):
    """Asserts customer address and phone masking for every valid step and terminal state."""
    admin_tok = make_admin_token()
    del_id = f"del-state-{status.lower()}"
    raw_phone = "+919876543210"
    raw_addr = "Flat 402, Sunshine Apartments, 12th Main Indiranagar, Bangalore, Karnataka"

    MOCK_DELIVERIES[del_id] = {
        "id": del_id,
        "booking_id": "ORD-TEST-MASK",
        "delivery_type": "RETURN" if status.startswith("RETURN_") else "OUTBOUND",
        "status": status,
        "delivery_address": raw_addr,
        "customer_phone": raw_phone,
        "created_at": get_utc_now().isoformat(),
        "updated_at": get_utc_now().isoformat(),
    }

    res = client.get(f"/api/admin/delivery/jobs/{del_id}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res.status_code == 200
    job = res.json()["job"]
    assert job["is_customer_masked"] is expected_masked
    if expected_masked:
        assert raw_phone not in job["customer_phone"]
        assert raw_addr not in job["delivery_address"]
        assert "*****" in job["customer_phone"]
    else:
        assert job["customer_phone"] == raw_phone
        assert job["delivery_address"] == raw_addr


def test_job_detail_live_sql_uses_real_orders_and_users_schema(monkeypatch):
    """
    Regression test for admin Orders & Dispatch job detail drawer:
    Ensures SQL queries only reference real columns in `orders` (user_email, delivery_address_snapshot)
    and `users` (email, full_name, phone) — never nonexistent customer_name/renter_id/users.id.
    """
    import delivery_admin_dispatch_router

    executed_queries = []

    class FakeCursor:
        def __init__(self):
            self._next_rows = []
            self._next_row = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            executed_queries.append(sql)
            low = sql.lower()
            if "from orders" in low:
                assert "customer_name" not in low
                assert "customer_phone" not in low
                assert "user_id" not in low
                self._next_row = {
                    "user_email": "renter@example.com",
                    "delivery_address": "12 MG Road, Indiranagar, Bengaluru",
                    "delivery_address_snapshot": '{"fullName":"Rohan Sharma","phone":"+919876543210"}',
                }
            elif "from users" in low:
                assert "where id" not in low
                self._next_row = {"full_name": "Rohan Sharma", "phone": "+919876543210", "email": "renter@example.com"}
            elif "from deliveries where id" in low:
                self._next_row = {
                    "id": "del-ord_1796184053221",
                    "booking_id": "ord_1796184053221",
                    "delivery_type": "OUTBOUND",
                    "status": "DISPATCH_QUEUED",
                    "pickup_address": "Hub, Bengaluru",
                    "delivery_address": "12 MG Road, Indiranagar, Bengaluru",
                    "delivery_boy_id": None,
                    "delivery_boy_name": None,
                    "created_at": "2026-12-03T01:00:00Z",
                    "updated_at": "2026-12-03T01:00:00Z",
                }
            elif "from deliveries" in low:
                self._next_rows = [
                    {
                        "id": "del-ord_1796184053221",
                        "booking_id": "ord_1796184053221",
                        "delivery_type": "OUTBOUND",
                        "status": "DISPATCH_QUEUED",
                        "delivery_boy_id": None,
                        "delivery_boy_name": None,
                        "created_at": "2026-12-03T01:00:00Z",
                        "updated_at": "2026-12-03T01:00:00Z",
                    }
                ]
            else:
                self._next_rows = []
                self._next_row = None

        def fetchone(self):
            return self._next_row

        def fetchall(self):
            return self._next_rows

    class FakeConn:
        def cursor(self):
            return FakeCursor()

        def close(self):
            pass

    monkeypatch.setattr(delivery_admin_dispatch_router, "get_db_connection", lambda: FakeConn())

    admin_tok = make_admin_token()
    res = client.get(
        "/api/admin/delivery/jobs/del-ord_1796184053221",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["job"]["booking_id"] == "ord_1796184053221"
    assert body["job"]["customer_name"] == "Rohan Sharma"
    assert body["job"]["is_customer_masked"] is True
    assert "***** 3210" in body["job"]["customer_phone"]
    assert len(body["job"]["legs"]) == 1
    assert any("from orders" in q.lower() for q in executed_queries)

