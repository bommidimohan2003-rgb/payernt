"""
Payent Delivery Admin KYC Summary Router Tests (Task A)
Tests:
- Admin-only access (401 without token, 403 for partner/customer tokens)
- Summary counts reflect mock KYC state
- Oldest pending submitted_at returned correctly
- DELETED partners excluded from summary
- Missing table returns 503
"""

import sys
import os
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, hash_password
from database import MOCK_USERS
import delivery_database
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_KYC,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_state():
    MOCK_USERS.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    yield
    MOCK_USERS.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()


def admin_token(email: str = "admin@payent.in", role: str = "admin") -> str:
    MOCK_USERS[email] = {"email": email, "full_name": "Admin", "role": role, "password_hash": hash_password("Pass123!")}
    return create_access_token(data={"sub": email, "role": role}, expires_delta=timedelta(hours=2))


def partner_token() -> str:
    return create_access_token(
        data={"sub": "P-1", "partner_id": "P-1", "account_type": "delivery_partner", "role": "delivery_partner"},
        expires_delta=timedelta(hours=2),
    )


def customer_token() -> str:
    MOCK_USERS["cust@example.com"] = {"email": "cust@example.com", "full_name": "Customer", "role": "customer", "password_hash": hash_password("Pass123!")}
    return create_access_token(data={"sub": "cust@example.com", "role": "customer", "account_type": "customer"}, expires_delta=timedelta(hours=2))


def seed_partner(pid: str, name: str = "Rider", status: str = "ACTIVE"):
    MOCK_DELIVERY_PARTNERS[pid] = {
        "id": pid, "name": name, "phone": f"+91999{pid[-4:]}", "email": f"{pid}@test.in",
        "status": status, "is_online": False, "is_busy": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def seed_kyc(pid: str, kyc_status: str, submitted_at: str = None):
    MOCK_DELIVERY_PARTNER_KYC[pid] = {
        "partner_id": pid, "status": kyc_status,
        "submitted_at": submitted_at or datetime.now(timezone.utc).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# 1. Auth tests
def test_kyc_summary_auth():
    tok_admin = admin_token()
    tok_sa = admin_token("sa@payent.in", "superadmin")

    # No token -> 401
    r = client.get("/api/admin/delivery/kyc/summary")
    assert r.status_code == 401

    # Partner token -> 403
    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {partner_token()}"})
    assert r.status_code == 403

    # Customer token -> 403
    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {customer_token()}"})
    assert r.status_code == 403

    # Admin -> 200
    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {tok_admin}"})
    assert r.status_code == 200

    # Superadmin -> 200
    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {tok_sa}"})
    assert r.status_code == 200


# 2. Counts test
def test_kyc_summary_counts():
    tok = admin_token()
    seed_partner("P1")
    seed_partner("P2")
    seed_partner("P3")
    seed_partner("P4")

    seed_kyc("P1", "SUBMITTED", submitted_at="2026-01-01T10:00:00Z")
    seed_kyc("P2", "SUBMITTED", submitted_at="2026-01-02T10:00:00Z")
    seed_kyc("P3", "APPROVED")
    seed_kyc("P4", "REJECTED")

    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    summary = data["summary"]
    counts = summary["counts"]
    assert counts.get("SUBMITTED", 0) == 2
    assert counts.get("APPROVED", 0) == 1
    assert counts.get("REJECTED", 0) == 1
    assert summary["pending_count"] == 2
    # Oldest pending is P1 at 2026-01-01
    assert summary["oldest_pending_submitted_at"] is not None
    assert "2026-01-01" in str(summary["oldest_pending_submitted_at"])


# 3. DELETED partners excluded
def test_kyc_summary_excludes_deleted():
    tok = admin_token()
    seed_partner("ACTIVE1")
    seed_partner("DELETED1", status="DELETED")
    seed_kyc("ACTIVE1", "SUBMITTED")
    seed_kyc("DELETED1", "SUBMITTED")  # should be excluded

    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    summary = r.json()["summary"]
    # Only 1 SUBMITTED (DELETED1 excluded)
    assert summary["counts"].get("SUBMITTED", 0) == 1
    assert summary["pending_count"] == 1


# 4. Empty state
def test_kyc_summary_empty():
    tok = admin_token()
    r = client.get("/api/admin/delivery/kyc/summary", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["pending_count"] == 0
    assert data["summary"]["oldest_pending_submitted_at"] is None


# 5. KYC detail endpoint tests (Point 2)
def test_kyc_detail_auth():
    tok_admin = admin_token()
    seed_partner("P-AUTH", "Auth Partner", "ACTIVE")
    seed_kyc("P-AUTH", "SUBMITTED")

    # No token -> 401
    r = client.get("/api/admin/delivery/kyc/P-AUTH")
    assert r.status_code == 401

    # Partner token -> 403
    r = client.get("/api/admin/delivery/kyc/P-AUTH", headers={"Authorization": f"Bearer {partner_token()}"})
    assert r.status_code == 403

    # Customer token -> 403
    r = client.get("/api/admin/delivery/kyc/P-AUTH", headers={"Authorization": f"Bearer {customer_token()}"})
    assert r.status_code == 403

    # Admin -> 200
    r = client.get("/api/admin/delivery/kyc/P-AUTH", headers={"Authorization": f"Bearer {tok_admin}"})
    assert r.status_code == 200


def test_kyc_detail_masks_id_and_bank_numbers():
    tok = admin_token("reviewer@payent.in")
    pid = "P-MASK-TEST"
    seed_partner(pid, "Mask Test", "ACTIVE")

    # KYC with sensitive unmasked numbers
    MOCK_DELIVERY_PARTNER_KYC[pid] = {
        "partner_id": pid,
        "status": "SUBMITTED",
        "pan_number": "ABCDE1234F",
        "aadhaar_number": "123456789012",
        "driving_license_number": "DL1420110012345",
        "bank_account_number": "98765432109876",
        "bank_ifsc_code": "HDFC0001234",
        "bank_account_holder_name": "Mask Test",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }

    r = client.get(f"/api/admin/delivery/kyc/{pid}", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    data = r.json()["data"]
    kyc = data["kyc"]

    # ID numbers must be masked, retaining only visible suffix (last 4 chars)
    assert kyc["pan_number_masked"] is not None
    assert kyc["pan_number_masked"].endswith("234F")
    assert kyc["pan_number_masked"].startswith("******")
    assert "ABCDE" not in kyc["pan_number_masked"]

    assert kyc["aadhaar_number_masked"] is not None
    assert kyc["aadhaar_number_masked"].endswith("9012")
    assert kyc["aadhaar_number_masked"].startswith("********")
    assert "12345678" not in kyc["aadhaar_number_masked"]

    assert kyc["driving_license_number_masked"] is not None
    assert kyc["driving_license_number_masked"].endswith("2345")
    assert kyc["driving_license_number_masked"].startswith("***********")

    assert kyc["bank_account_number_masked"] is not None
    assert kyc["bank_account_number_masked"].endswith("9876")
    assert kyc["bank_account_number_masked"].startswith("**********")
    assert "9876543210" not in kyc["bank_account_number_masked"]

    # Bank IFSC and account holder name retained
    assert kyc["bank_ifsc_code"] == "HDFC0001234"
    assert kyc["bank_account_holder_name"] == "Mask Test"


def test_kyc_detail_writes_view_audit_record():
    admin_email = "auditor@payent.in"
    tok = admin_token(admin_email)
    pid = "P-AUDIT-TEST"
    seed_partner(pid, "Audit Test", "ACTIVE")
    seed_kyc(pid, "SUBMITTED")

    initial_audit_count = len(MOCK_DELIVERY_PARTNER_AUDIT_LOGS)

    r = client.get(f"/api/admin/delivery/kyc/{pid}", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200

    # Verify audit record written
    assert len(MOCK_DELIVERY_PARTNER_AUDIT_LOGS) == initial_audit_count + 1
    latest_audit = MOCK_DELIVERY_PARTNER_AUDIT_LOGS[-1]
    assert latest_audit["partner_id"] == pid
    assert latest_audit["admin_email"] == admin_email
    assert latest_audit["action"] == "VIEW_KYC_DETAIL"

    # Audit metadata must contain NO PII (only partner_id)
    metadata = latest_audit.get("metadata", {})
    if isinstance(metadata, str):
        import json
        metadata = json.loads(metadata)
    assert "partner_id" in metadata
    assert "phone" not in metadata
    assert "email" not in metadata
    assert "name" not in metadata


def test_kyc_detail_returns_404_for_deleted_partner():
    tok = admin_token()
    pid = "P-DELETED-TEST"
    seed_partner(pid, "Deleted Partner", "DELETED")
    seed_kyc(pid, "SUBMITTED")

    r = client.get(f"/api/admin/delivery/kyc/{pid}", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 404
    assert "not found" in r.json()["detail"].lower()


def test_kyc_detail_returns_404_for_nonexistent_partner():
    tok = admin_token()
    r = client.get("/api/admin/delivery/kyc/DOES_NOT_EXIST", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 404
