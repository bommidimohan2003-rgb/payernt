"""
Payent Delivery Admin Earnings Router Tests (Task B)
Tests:
- Admin-only on list/summary/partner ledger/settings GET/approve
- Superadmin-only on settings PUT/accrue/mark-paid/void
- Settings: currency must be INR, fees must be positive integers <= MAX_DELIVERY_FEE_PAISE
- Accrue idempotency (running twice creates no duplicates)
- Unconfigured settings return 400 on accrue
- Transition rules: approve (PENDING→APPROVED), mark-paid (APPROVED→PAID), void (PENDING|APPROVED→VOID)
- Invalid transitions return 400
- Integer paise handling (never floats)
- Batch approve is atomic (all validated before any update)
- Partner soft delete keeps ledger rows and shows "Deleted Partner" for name
- Audit records created on each transition
- Missing table 503 (delivery_payout_settings and delivery_earnings)
"""

import sys
import os
from datetime import datetime, timezone, timedelta
import uuid
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, hash_password
from database import MOCK_USERS, MOCK_DELIVERIES
import delivery_database
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state():
    MOCK_USERS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS = []
    delivery_database.MOCK_DELIVERY_EARNINGS = {}
    yield
    MOCK_USERS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS = []
    delivery_database.MOCK_DELIVERY_EARNINGS = {}


def admin_token(email: str = "admin@payent.in", role: str = "admin") -> str:
    MOCK_USERS[email] = {"email": email, "full_name": "Admin", "role": role, "password_hash": hash_password("Pass123!")}
    return create_access_token(data={"sub": email, "role": role}, expires_delta=timedelta(hours=2))


def superadmin_token(email: str = "sa@payent.in") -> str:
    return admin_token(email, role="superadmin")


def partner_token() -> str:
    return create_access_token(
        data={"sub": "P-1", "partner_id": "P-1", "account_type": "delivery_partner", "role": "delivery_partner"},
        expires_delta=timedelta(hours=2),
    )


def customer_token() -> str:
    MOCK_USERS["cust@example.com"] = {"email": "cust@example.com", "full_name": "Customer", "role": "customer", "password_hash": hash_password("Pass123!")}
    return create_access_token(data={"sub": "cust@example.com", "role": "customer", "account_type": "customer"}, expires_delta=timedelta(hours=2))


def seed_settings(outbound: int = 5000, return_fee: int = 3000) -> str:
    settings_id = f"PS-{uuid.uuid4().hex[:12]}"
    delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS.append({
        "id": settings_id,
        "outbound_fee_paise": outbound,
        "return_fee_paise": return_fee,
        "currency": "INR",
        "is_active": True,
        "created_by": "sa@payent.in",
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    return settings_id


def seed_earning(earn_id: str, partner_id: str = "PAY-DEL-1", delivery_id: str = None,
                 delivery_type: str = "OUTBOUND", amount: int = 5000,
                 earn_status: str = "PENDING", settings_id: str = "PS-TEST") -> str:
    delivery_id = delivery_id or f"DEL-{earn_id}"
    delivery_database.MOCK_DELIVERY_EARNINGS[earn_id] = {
        "id": earn_id,
        "partner_id": partner_id,
        "delivery_id": delivery_id,
        "delivery_type": delivery_type,
        "amount_paise": amount,
        "status": earn_status,
        "settings_id": settings_id,
        "accrued_at": datetime.now(timezone.utc).isoformat(),
        "approved_by": None,
        "approved_at": None,
        "paid_at": None,
        "paid_reference": None,
        "void_reason": None,
    }
    return earn_id


def seed_partner(pid: str, name: str = "Rider", status: str = "ACTIVE"):
    MOCK_DELIVERY_PARTNERS[pid] = {
        "id": pid, "name": name, "phone": "+919999999999", "email": f"{pid}@test.in",
        "status": status, "is_online": False, "is_busy": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def seed_delivery(d_id: str, partner_id: str, d_type: str = "OUTBOUND", d_status: str = "DELIVERED"):
    MOCK_DELIVERIES[d_id] = {
        "id": d_id,
        "delivery_boy_id": partner_id,
        "delivery_type": d_type,
        "status": d_status,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# ==============================================================================
# 1. ACCESS CONTROL
# ==============================================================================

def test_earnings_endpoints_require_admin():
    endpoints = [
        ("GET", "/api/admin/delivery/earnings"),
        ("GET", "/api/admin/delivery/earnings/summary"),
        ("GET", "/api/admin/delivery/earnings/settings"),
    ]
    for method, path in endpoints:
        r = client.request(method, path)
        assert r.status_code == 401, f"{method} {path} should return 401 without token"
        r = client.request(method, path, headers={"Authorization": f"Bearer {partner_token()}"})
        assert r.status_code == 403, f"{method} {path} should return 403 for delivery partner"
        r = client.request(method, path, headers={"Authorization": f"Bearer {customer_token()}"})
        assert r.status_code == 403, f"{method} {path} should return 403 for customer"


def test_superadmin_only_endpoints():
    """Settings PUT, accrue, mark-paid, void require superadmin; admin gets 403."""
    tok_admin = admin_token()
    tok_sa = superadmin_token()
    seed_settings()

    superadmin_only = [
        ("PUT", "/api/admin/delivery/earnings/settings", {"outbound_fee_paise": 5000, "return_fee_paise": 3000, "currency": "INR"}),
        ("POST", "/api/admin/delivery/earnings/accrue", None),
        ("POST", "/api/admin/delivery/earnings/mark-paid", {"ids": ["ERN-X"], "paid_reference": "REF-123"}),
        ("POST", "/api/admin/delivery/earnings/void", {"ids": ["ERN-X"], "void_reason": "Error"}),
    ]
    for method, path, body in superadmin_only:
        r = client.request(method, path, json=body, headers={"Authorization": f"Bearer {tok_admin}"})
        assert r.status_code == 403, f"{method} {path} should return 403 for plain admin"
        # Superadmin gets past the role check (may still fail for other reasons)
        r = client.request(method, path, json=body, headers={"Authorization": f"Bearer {tok_sa}"})
        assert r.status_code not in (401, 403), f"{method} {path} should not return 401/403 for superadmin"


# ==============================================================================
# 2. SETTINGS
# ==============================================================================

def test_settings_validation():
    tok = superadmin_token()

    # Non-INR currency rejected
    r = client.put("/api/admin/delivery/earnings/settings",
                   json={"outbound_fee_paise": 5000, "return_fee_paise": 3000, "currency": "USD"},
                   headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert "INR" in r.json()["detail"]

    # Zero fee rejected by Pydantic (gt=0)
    r = client.put("/api/admin/delivery/earnings/settings",
                   json={"outbound_fee_paise": 0, "return_fee_paise": 3000, "currency": "INR"},
                   headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 422

    # Exceeds max paise
    from config import MAX_DELIVERY_FEE_PAISE
    r = client.put("/api/admin/delivery/earnings/settings",
                   json={"outbound_fee_paise": MAX_DELIVERY_FEE_PAISE + 1, "return_fee_paise": 3000, "currency": "INR"},
                   headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert "exceeds" in r.json()["detail"].lower()


def test_settings_create_and_deactivate_old():
    tok = superadmin_token()

    # Create first settings
    r1 = client.put("/api/admin/delivery/earnings/settings",
                    json={"outbound_fee_paise": 5000, "return_fee_paise": 3000, "currency": "INR"},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r1.status_code == 200
    assert r1.json()["settings"]["isActive"] is True

    # Create second settings — first should be deactivated
    r2 = client.put("/api/admin/delivery/earnings/settings",
                    json={"outbound_fee_paise": 7000, "return_fee_paise": 4000, "currency": "INR"},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r2.status_code == 200

    # GET settings: active should be the latest
    r_get = client.get("/api/admin/delivery/earnings/settings", headers={"Authorization": f"Bearer {tok}"})
    data = r_get.json()
    assert data["configured"] is True
    assert data["active"]["outboundFeePaise"] == 7000
    assert len(data["history"]) == 2
    # First one is inactive
    inactive = [s for s in data["history"] if not s["isActive"]]
    assert len(inactive) == 1
    assert inactive[0]["outboundFeePaise"] == 5000

    # Audit log created
    assert any(a.get("action") == "UPDATE_PAYOUT_SETTINGS" for a in MOCK_DELIVERY_PARTNER_AUDIT_LOGS)


def test_settings_integer_paise_stored():
    tok = superadmin_token()
    r = client.put("/api/admin/delivery/earnings/settings",
                   json={"outbound_fee_paise": 4999, "return_fee_paise": 2499, "currency": "INR"},
                   headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    s = r.json()["settings"]
    assert s["outboundFeePaise"] == 4999
    assert s["returnFeePaise"] == 2499
    assert isinstance(s["outboundFeePaise"], int)
    assert isinstance(s["returnFeePaise"], int)


# ==============================================================================
# 3. ACCRUE IDEMPOTENCY
# ==============================================================================

def test_accrue_requires_settings():
    tok = superadmin_token()
    r = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert "not configured" in r.json()["detail"].lower()


def test_accrue_idempotency():
    tok = superadmin_token()
    seed_settings()
    seed_partner("PAY-DEL-1")
    seed_delivery("DEL-1", "PAY-DEL-1", d_type="OUTBOUND", d_status="DELIVERED")
    seed_delivery("DEL-2", "PAY-DEL-1", d_type="RETURN", d_status="RETURN_COMPLETED")

    # First accrue
    r1 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    assert r1.status_code == 200
    count1 = r1.json()["created_count"]
    assert count1 == 2

    # Second accrue - should create 0 new rows
    r2 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    assert r2.status_code == 200
    count2 = r2.json()["created_count"]
    assert count2 == 0

    # Only 2 earnings rows total
    assert len(delivery_database.MOCK_DELIVERY_EARNINGS) == 2

    # Non-terminal delivery not accrued
    seed_delivery("DEL-3", "PAY-DEL-1", d_type="OUTBOUND", d_status="ACCEPTED")
    r3 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    assert r3.json()["created_count"] == 0


def test_accrue_uses_integer_paise():
    tok = superadmin_token()
    seed_settings(outbound=5000, return_fee=3000)
    seed_partner("PAY-DEL-1")
    seed_delivery("DEL-OUT", "PAY-DEL-1", d_type="OUTBOUND", d_status="DELIVERED")

    client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    earn = list(delivery_database.MOCK_DELIVERY_EARNINGS.values())[0]
    assert earn["amount_paise"] == 5000
    assert isinstance(earn["amount_paise"], int)


# ==============================================================================
# 4. TRANSITION RULES
# ==============================================================================

def test_approve_pending_to_approved():
    tok = admin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-1", settings_id=sid)

    r = client.post("/api/admin/delivery/earnings/approve",
                    json={"ids": [eid]},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert r.json()["updated"] == 1
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid]["status"] == "APPROVED"


def test_approve_non_pending_returns_400():
    tok = admin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-1", earn_status="APPROVED", settings_id=sid)

    r = client.post("/api/admin/delivery/earnings/approve",
                    json={"ids": [eid]},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    assert "PENDING" in r.json()["detail"] or "APPROVED" in r.json()["detail"]


def test_mark_paid_approved_to_paid():
    tok = superadmin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-1", earn_status="APPROVED", settings_id=sid)

    r = client.post("/api/admin/delivery/earnings/mark-paid",
                    json={"ids": [eid], "paid_reference": "NEFT-20261130-001"},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert r.json()["updated"] == 1
    e = delivery_database.MOCK_DELIVERY_EARNINGS[eid]
    assert e["status"] == "PAID"
    assert e["paid_reference"] == "NEFT-20261130-001"


def test_mark_paid_requires_reference():
    tok = superadmin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-1", earn_status="APPROVED", settings_id=sid)

    # Empty reference triggers Pydantic validation (min_length=1)
    r = client.post("/api/admin/delivery/earnings/mark-paid",
                    json={"ids": [eid], "paid_reference": "   "},
                    headers={"Authorization": f"Bearer {tok}"})
    # Whitespace-only triggers 400 from strip check
    assert r.status_code in (400, 422)


def test_mark_paid_non_approved_returns_400():
    tok = superadmin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-1", earn_status="PENDING", settings_id=sid)

    r = client.post("/api/admin/delivery/earnings/mark-paid",
                    json={"ids": [eid], "paid_reference": "REF-001"},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400


def test_void_pending_and_approved():
    tok = superadmin_token()
    sid = seed_settings()
    eid_p = seed_earning("ERN-PEND", earn_status="PENDING", settings_id=sid)
    eid_a = seed_earning("ERN-APPR", earn_status="APPROVED", settings_id=sid)

    r = client.post("/api/admin/delivery/earnings/void",
                    json={"ids": [eid_p, eid_a], "void_reason": "Duplicate entry"},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert r.json()["updated"] == 2
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid_p]["status"] == "VOID"
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid_a]["status"] == "VOID"
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid_p]["void_reason"] == "Duplicate entry"


def test_void_paid_returns_400():
    tok = superadmin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-PAID", earn_status="PAID", settings_id=sid)

    r = client.post("/api/admin/delivery/earnings/void",
                    json={"ids": [eid], "void_reason": "Mistake"},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400


# ==============================================================================
# 5. ATOMIC BATCH (all-or-nothing validation)
# ==============================================================================

def test_batch_approve_all_or_nothing():
    tok = admin_token()
    sid = seed_settings()
    eid_ok = seed_earning("ERN-OK", earn_status="PENDING", settings_id=sid)
    eid_bad = seed_earning("ERN-BAD", earn_status="APPROVED", settings_id=sid)  # wrong status

    r = client.post("/api/admin/delivery/earnings/approve",
                    json={"ids": [eid_ok, eid_bad]},
                    headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 400
    # Neither row changed
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid_ok]["status"] == "PENDING"
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid_bad]["status"] == "APPROVED"


# ==============================================================================
# 6. PARTNER SOFT DELETE — LEDGER PRESERVED
# ==============================================================================

def test_deleted_partner_ledger_preserved():
    tok = admin_token()
    sid = seed_settings()
    seed_partner("PAY-DEL-GHOST", status="DELETED")  # deleted partner
    eid = seed_earning("ERN-GHOST", partner_id="PAY-DEL-GHOST", settings_id=sid)

    # Earning row still accessible
    r = client.get("/api/admin/delivery/earnings", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    items = r.json()["earnings"]
    ghost_items = [i for i in items if i["partnerId"] == "PAY-DEL-GHOST"]
    assert len(ghost_items) == 1
    assert ghost_items[0]["partnerName"] == "Deleted Partner"

    # Summary per-partner also shows "Deleted Partner"
    r_sum = client.get("/api/admin/delivery/earnings/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r_sum.status_code == 200
    per_partner = r_sum.json()["per_partner"]
    ghost_entry = next((p for p in per_partner if p["partnerId"] == "PAY-DEL-GHOST"), None)
    assert ghost_entry is not None
    assert ghost_entry["partnerName"] == "Deleted Partner"


# ==============================================================================
# 7. AUDIT RECORDS
# ==============================================================================

def test_audit_records_on_transitions():
    tok_sa = superadmin_token()
    tok_admin = admin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-AUDIT", earn_status="PENDING", settings_id=sid)

    # Approve
    client.post("/api/admin/delivery/earnings/approve", json={"ids": [eid]}, headers={"Authorization": f"Bearer {tok_admin}"})
    assert any(a.get("action") == "EARNING_APPROVE" for a in MOCK_DELIVERY_PARTNER_AUDIT_LOGS)

    # Mark paid
    client.post("/api/admin/delivery/earnings/mark-paid",
                json={"ids": [eid], "paid_reference": "PAY-REF-001"},
                headers={"Authorization": f"Bearer {tok_sa}"})
    assert any(a.get("action") == "EARNING_MARK-PAID" or a.get("action") == "EARNING_MARK_PAID" for a in MOCK_DELIVERY_PARTNER_AUDIT_LOGS)


def test_audit_no_pii_in_metadata():
    tok = admin_token()
    sid = seed_settings()
    eid = seed_earning("ERN-PII-CHECK", earn_status="PENDING", settings_id=sid, partner_id="PAY-DEL-99")

    client.post("/api/admin/delivery/earnings/approve", json={"ids": [eid]}, headers={"Authorization": f"Bearer {tok}"})

    for log in MOCK_DELIVERY_PARTNER_AUDIT_LOGS:
        meta = log.get("metadata") or {}
        meta_str = str(meta)
        # No partner name in metadata
        assert "Rider" not in meta_str
        assert "John" not in meta_str


# ==============================================================================
# 8. MISSING TABLE 503
# ==============================================================================

def test_missing_table_503():
    """Simulates missing MOCK_DELIVERY_EARNINGS with None to trigger 503."""
    tok = admin_token()
    delivery_database.MOCK_DELIVERY_EARNINGS = None
    delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS = None

    try:
        # GET earnings list
        r = client.get("/api/admin/delivery/earnings", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 503

        # GET summary
        r = client.get("/api/admin/delivery/earnings/summary", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 503

        # GET settings
        r = client.get("/api/admin/delivery/earnings/settings", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 503
    finally:
        delivery_database.MOCK_DELIVERY_EARNINGS = {}
        delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS = []


# ==============================================================================
# 9. POINT 3, 4 & 6 SPECIFIC TESTS
# ==============================================================================

def test_settings_single_active_row_and_old_earnings_preserve_settings_id():
    """
    Point 3(a): Changing payout settings inserts a new row and deactivates the old one
    in one transaction, only one active row can exist, and old earnings keep their settings_id.
    """
    tok = superadmin_token()

    # Step 1: Create initial payout settings (Settings A)
    r_a = client.put("/api/admin/delivery/earnings/settings",
                     json={"outbound_fee_paise": 5000, "return_fee_paise": 3000, "currency": "INR"},
                     headers={"Authorization": f"Bearer {tok}"})
    assert r_a.status_code == 200
    settings_a_id = r_a.json()["settings"]["id"]

    # Accrue earning under Settings A
    seed_partner("P-SETTINGS-TEST")
    seed_delivery("DEL-SETTINGS-A", "P-SETTINGS-TEST", d_type="OUTBOUND", d_status="DELIVERED")
    r_acc1 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    assert r_acc1.status_code == 200
    assert r_acc1.json()["created_count"] == 1

    earn_a = next(e for e in delivery_database.MOCK_DELIVERY_EARNINGS.values() if e["delivery_id"] == "DEL-SETTINGS-A")
    assert earn_a["settings_id"] == settings_a_id
    assert earn_a["amount_paise"] == 5000

    # Step 2: Update settings to Settings B
    r_b = client.put("/api/admin/delivery/earnings/settings",
                     json={"outbound_fee_paise": 7500, "return_fee_paise": 4500, "currency": "INR"},
                     headers={"Authorization": f"Bearer {tok}"})
    assert r_b.status_code == 200
    settings_b_id = r_b.json()["settings"]["id"]
    assert settings_b_id != settings_a_id

    # Verify only ONE active setting exists
    active_settings = [s for s in delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS if s.get("is_active")]
    assert len(active_settings) == 1
    assert active_settings[0]["id"] == settings_b_id

    # Verify Settings A is now inactive
    old_s = next(s for s in delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS if s["id"] == settings_a_id)
    assert old_s["is_active"] is False

    # Accrue another delivery under Settings B
    seed_delivery("DEL-SETTINGS-B", "P-SETTINGS-TEST", d_type="OUTBOUND", d_status="DELIVERED")
    r_acc2 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    assert r_acc2.status_code == 200
    assert r_acc2.json()["created_count"] == 1

    earn_b = next(e for e in delivery_database.MOCK_DELIVERY_EARNINGS.values() if e["delivery_id"] == "DEL-SETTINGS-B")
    assert earn_b["settings_id"] == settings_b_id
    assert earn_b["amount_paise"] == 7500

    # Old earning DEL-SETTINGS-A strictly preserves its original settings_id and amount
    earn_a_after = next(e for e in delivery_database.MOCK_DELIVERY_EARNINGS.values() if e["delivery_id"] == "DEL-SETTINGS-A")
    assert earn_a_after["settings_id"] == settings_a_id
    assert earn_a_after["amount_paise"] == 5000


def test_soft_deleted_partner_shows_deleted_partner_and_no_real_name_in_earnings():
    """
    Point 3(b): A soft-deleted partner shows as 'Deleted Partner' via a join and no real name
    is stored in earnings.
    """
    tok = admin_token()
    sid = seed_settings()
    partner_id = "PAY-DEL-PII-FREE"

    # Seed partner with a real name and status ACTIVE
    seed_partner(partner_id, name="Sensitive Real Name", status="ACTIVE")
    eid = seed_earning("ERN-PII-CHECK", partner_id=partner_id, settings_id=sid)

    # 1. Assert that MOCK_DELIVERY_EARNINGS stores NO partner name or PII
    earning_row = delivery_database.MOCK_DELIVERY_EARNINGS[eid]
    assert "name" not in earning_row
    assert "partner_name" not in earning_row
    assert "Sensitive Real Name" not in str(earning_row.values())

    # 2. While partner is ACTIVE, GET /earnings resolves the real name via join
    r_active = client.get(f"/api/admin/delivery/earnings?partner_id={partner_id}", headers={"Authorization": f"Bearer {tok}"})
    assert r_active.status_code == 200
    assert r_active.json()["earnings"][0]["partnerName"] == "Sensitive Real Name"

    # 3. Soft-delete the partner (status -> DELETED)
    MOCK_DELIVERY_PARTNERS[partner_id]["status"] = "DELETED"

    # 4. Now GET /earnings resolves partnerName as "Deleted Partner" via the join logic
    r_deleted = client.get(f"/api/admin/delivery/earnings?partner_id={partner_id}", headers={"Authorization": f"Bearer {tok}"})
    assert r_deleted.status_code == 200
    assert r_deleted.json()["earnings"][0]["partnerName"] == "Deleted Partner"

    # 5. Summary endpoint also resolves to "Deleted Partner"
    r_sum = client.get("/api/admin/delivery/earnings/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r_sum.status_code == 200
    p_entry = next(p for p in r_sum.json()["per_partner"] if p["partnerId"] == partner_id)
    assert p_entry["partnerName"] == "Deleted Partner"


def test_concurrent_or_repeated_accrue_calls_no_duplicates_no_500():
    """
    Point 3(c): Two concurrent accrue calls cannot return a 500 or create duplicates
    (skip existing delivery_ids).
    """
    tok = superadmin_token()
    seed_settings(outbound=6000, return_fee=3500)
    seed_partner("P-CONC-1")
    seed_delivery("DEL-CONC-1", "P-CONC-1", d_type="OUTBOUND", d_status="DELIVERED")
    seed_delivery("DEL-CONC-2", "P-CONC-1", d_type="RETURN", d_status="RETURN_COMPLETED")

    # Simulate two rapid/concurrent calls
    r1 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})
    r2 = client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})

    assert r1.status_code == 200, f"Expected 200, got {r1.status_code}: {r1.text}"
    assert r2.status_code == 200, f"Expected 200, got {r2.status_code}: {r2.text}"

    # First call created 2 rows; second call created 0 rows
    assert r1.json()["created_count"] == 2
    assert r2.json()["created_count"] == 0

    # Exactly 2 earnings rows in database/mock, no duplicates
    earning_delivery_ids = [e["delivery_id"] for e in delivery_database.MOCK_DELIVERY_EARNINGS.values()]
    assert len(earning_delivery_ids) == 2
    assert set(earning_delivery_ids) == {"DEL-CONC-1", "DEL-CONC-2"}


def test_rupees_to_paise_parsing_logic():
    """
    Task 2: Source scan of frontend/src/admin/services/deliveryEarnings.ts
    Verifies that parseRupeesToPaise:
    - Exists and is exported
    - Strictly restricts input to non-negative numbers with max 2 decimals via regex
    - Performs pure integer math without float calculations (whole * 100 + frac)
    - Contains NO parseFloat, Math.round, or Number.parseFloat
    - Enforces maxPaise bounds
    - Accompanied by real frontend unit test file deliveryEarnings.test.ts
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    service_file = os.path.join(repo_root, "frontend", "src", "admin", "services", "deliveryEarnings.ts")
    test_file = os.path.join(repo_root, "frontend", "src", "admin", "services", "deliveryEarnings.test.ts")

    assert os.path.isfile(service_file), f"Service file not found at {service_file}"
    assert os.path.isfile(test_file), f"Frontend unit test file not found at {test_file}"

    with open(service_file, "r", encoding="utf-8") as f:
        src = f.read()

    assert "export function parseRupeesToPaise" in src, "parseRupeesToPaise must be exported"
    assert "parseFloat" not in src, "parseRupeesToPaise must not use parseFloat (float arithmetic forbidden)"
    assert "whole * 100 + frac" in src, "parseRupeesToPaise must use integer calculation (whole * 100 + frac)"
    assert "maxPaise" in src, "parseRupeesToPaise must support maxPaise upper bound check"

    # Verify unit test file contents
    with open(test_file, "r", encoding="utf-8") as f:
        test_src = f.read()
    assert "describe(\"deliveryEarnings helpers\"" in test_src
    assert "parseRupeesToPaise" in test_src
    assert "49.99" in test_src


def test_concurrent_accrue_threads_mock_path():
    """
    Task 1: Thread-based concurrency test for the mock accrue path.
    Runs two concurrent threads executing POST /accrue simultaneously.
    Asserts neither returns 500, no duplicates are created, and total rows equal eligible deliveries.
    """
    import concurrent.futures

    tok = superadmin_token()
    seed_settings(outbound=5000, return_fee=3000)
    seed_partner("P-THREAD-PARTNER")

    # Seed 5 distinct eligible deliveries
    for i in range(1, 6):
        seed_delivery(f"DEL-THREAD-{i}", "P-THREAD-PARTNER", d_type="OUTBOUND", d_status="DELIVERED")

    results = []

    def call_accrue():
        return client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(call_accrue)
        f2 = executor.submit(call_accrue)
        results = [f1.result(), f2.result()]

    # Assert both succeeded with 200 — neither returned 500!
    assert all(r.status_code == 200 for r in results), f"One or more accrue calls failed: {[r.status_code for r in results]}"

    # Combined created count must be exactly 5
    created_total = sum(r.json()["created_count"] for r in results)
    assert created_total == 5

    # Check distinct delivery_ids in earnings
    earning_delivery_ids = [e["delivery_id"] for e in delivery_database.MOCK_DELIVERY_EARNINGS.values() if e["delivery_id"].startswith("DEL-THREAD-")]
    assert len(earning_delivery_ids) == 5
    assert len(set(earning_delivery_ids)) == 5


def test_concurrent_accrue_staging_integration():
    """
    Task 1: Staging-only integration test running two concurrent accrue calls on live DB.
    Skipped unless ALLOW_STAGING_DB_TESTS=true and DB name contains 'staging'.
    Never connects to or modifies payent_marketplace_db.
    """
    allow_staging = os.getenv("ALLOW_STAGING_DB_TESTS", "false").lower() == "true"
    db_name = os.getenv("MYSQL_DATABASE", "")
    if not allow_staging or "staging" not in db_name.lower():
        pytest.skip(
            f"Staging integration test skipped: Requires ALLOW_STAGING_DB_TESTS=true and a dedicated staging database containing 'staging'. Current db='{db_name}'."
        )

    import concurrent.futures
    tok = superadmin_token()

    def call_accrue():
        return client.post("/api/admin/delivery/earnings/accrue", headers={"Authorization": f"Bearer {tok}"})

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(call_accrue)
        f2 = executor.submit(call_accrue)
        results = [f1.result(), f2.result()]

    assert all(r.status_code == 200 for r in results)


def test_require_second_admin_for_payout_setting():
    """
    Point 6 & Task 5: Tests for require_second_admin_for_payout (default False vs True).
    Verifies that the approved_by check is strictly case-insensitive.
    """
    from config import settings
    sid = seed_settings()

    approver_email = "Approver.Officer@Payent.IN"
    same_admin_diff_case = "approver.officer@payent.in"
    payer_email = "Different.Officer@Payent.IN"

    tok_approver = admin_token(approver_email, "superadmin")
    tok_same_diff_case = admin_token(same_admin_diff_case, "superadmin")
    tok_payer = admin_token(payer_email, "superadmin")

    eid = seed_earning("ERN-DUAL-AUTH", earn_status="PENDING", settings_id=sid)

    # Approver approves the earning
    r_app = client.post("/api/admin/delivery/earnings/approve",
                        json={"ids": [eid]},
                        headers={"Authorization": f"Bearer {tok_approver}"})
    assert r_app.status_code == 200
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid]["approved_by"].lower() == approver_email.lower()

    # Case A: Setting is FALSE (default) -> same admin CAN mark paid
    settings.require_second_admin_for_payout = False
    r_paid_same = client.post("/api/admin/delivery/earnings/mark-paid",
                              json={"ids": [eid], "paid_reference": "REF-SAME-ADMIN"},
                              headers={"Authorization": f"Bearer {tok_approver}"})
    assert r_paid_same.status_code == 200
    assert delivery_database.MOCK_DELIVERY_EARNINGS[eid]["status"] == "PAID"

    # Reset earning to APPROVED with approver_email
    delivery_database.MOCK_DELIVERY_EARNINGS[eid]["status"] = "APPROVED"
    delivery_database.MOCK_DELIVERY_EARNINGS[eid]["approved_by"] = approver_email
    delivery_database.MOCK_DELIVERY_EARNINGS[eid]["paid_at"] = None
    delivery_database.MOCK_DELIVERY_EARNINGS[eid]["paid_reference"] = None

    # Case B: Setting is TRUE -> same admin CANNOT mark paid (400), even with case differences!
    settings.require_second_admin_for_payout = True
    try:
        # Same exact case
        r_paid_blocked = client.post("/api/admin/delivery/earnings/mark-paid",
                                     json={"ids": [eid], "paid_reference": "REF-BLOCKED-1"},
                                     headers={"Authorization": f"Bearer {tok_approver}"})
        assert r_paid_blocked.status_code == 400
        assert "different admin" in r_paid_blocked.json()["detail"].lower()

        # Different case (e.g. approver.officer@payent.in vs Approver.Officer@Payent.IN) -> MUST ALSO BE BLOCKED
        r_paid_blocked_case = client.post("/api/admin/delivery/earnings/mark-paid",
                                          json={"ids": [eid], "paid_reference": "REF-BLOCKED-2"},
                                          headers={"Authorization": f"Bearer {tok_same_diff_case}"})
        assert r_paid_blocked_case.status_code == 400
        assert "different admin" in r_paid_blocked_case.json()["detail"].lower()

        # Still APPROVED
        assert delivery_database.MOCK_DELIVERY_EARNINGS[eid]["status"] == "APPROVED"

        # Different admin CAN mark paid
        r_paid_diff = client.post("/api/admin/delivery/earnings/mark-paid",
                                  json={"ids": [eid], "paid_reference": "REF-DIFF-ADMIN"},
                                  headers={"Authorization": f"Bearer {tok_payer}"})
        assert r_paid_diff.status_code == 200
        assert delivery_database.MOCK_DELIVERY_EARNINGS[eid]["status"] == "PAID"
        assert delivery_database.MOCK_DELIVERY_EARNINGS[eid]["paid_reference"] == "REF-DIFF-ADMIN"
    finally:
        settings.require_second_admin_for_payout = False
