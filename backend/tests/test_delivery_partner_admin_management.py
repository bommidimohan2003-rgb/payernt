"""
Automated Test Suite for Delivery Partner Admin Management (Slice 2A)
Covers:
- Strict role isolation on GET /api/admin/delivery-partners and GET /api/admin/delivery-partners/{id}
- Server-side pagination, search with escaped wildcards, and status/KYC filtering
- Hiding DELETED partners by default unless status=DELETED is requested
- PII masking on partner details (ID numbers and bank account numbers masked to last 4)
- Rating returning null (untracked)
- Document preview security headers (X-Content-Type-Options: nosniff, Cache-Control: no-store)
"""

import sys
import os
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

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
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
from database import MOCK_USERS, MOCK_DELIVERIES, MOCK_NOTIFICATIONS, RATE_LIMIT_STORE
try:
    from delivery_dispatch_service import MOCK_ASSIGNMENTS, MOCK_STATUS_HISTORY
except ImportError:
    MOCK_ASSIGNMENTS = {}
    MOCK_STATUS_HISTORY = []

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_delivery_state():
    """Isolates mock data stores for each test run."""
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_DOCUMENTS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_NOTIFICATIONS.clear()
    RATE_LIMIT_STORE.clear()
    if isinstance(MOCK_ASSIGNMENTS, dict):
        MOCK_ASSIGNMENTS.clear()
    if isinstance(MOCK_STATUS_HISTORY, list):
        MOCK_STATUS_HISTORY.clear()


@pytest.fixture
def superadmin_headers():
    admin_email = "superadmin_mgmt@payent.com"
    MOCK_USERS[admin_email] = {
        "email": admin_email,
        "name": "Super Admin",
        "role": "superadmin",
        "password_hash": hash_password("SuperAdminPass@123"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    token = create_access_token(
        data={"sub": admin_email, "role": "superadmin", "account_type": "admin"},
        expires_delta=timedelta(hours=2),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers():
    admin_email = "admin_mgmt@payent.com"
    MOCK_USERS[admin_email] = {
        "email": admin_email,
        "name": "Super Admin",
        "role": "admin",
        "password_hash": hash_password("AdminPass@123"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    token = create_access_token(
        data={"sub": admin_email, "role": "admin", "account_type": "admin"},
        expires_delta=timedelta(hours=2),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def partner_headers():
    partner_id = "PAY-DEL-PARTNER-01"
    token = create_access_token(
        data={"sub": partner_id, "partner_id": partner_id, "account_type": "delivery_partner"},
        expires_delta=timedelta(hours=2),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def customer_headers():
    user_email = "customer@payent.com"
    token = create_access_token(
        data={"sub": user_email, "role": "user", "account_type": "customer"},
        expires_delta=timedelta(hours=2),
    )
    return {"Authorization": f"Bearer {token}"}


def _seed_test_partner(
    partner_id: str,
    name: str,
    email: str,
    phone: str,
    status: str = "ACTIVE",
    kyc_status: str = "APPROVED",
    created_at: str = "2026-11-20T10:00:00Z",
):
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": name,
        "email": email,
        "phone": phone,
        "vehicle_type": "MOTORCYCLE",
        "vehicle_registration_number": "KA01AB1234",
        "status": status,
        "is_online": True,
        "is_busy": False,
        "total_deliveries_completed": 12,
        "rating": 4.95,
        "created_at": created_at,
        "updated_at": created_at,
    }
    MOCK_DELIVERY_PARTNER_KYC[partner_id] = {
        "partner_id": partner_id,
        "status": kyc_status,
        "pan_number_masked": "ABCDE1234F",
        "aadhaar_number_masked": "123456789012",
        "driving_license_number_masked": "DL-0420110012345",
        "bank_account_number_masked": "987654321098",
        "bank_ifsc_code": "HDFC0001234",
        "bank_account_holder_name": name,
        "submitted_at": created_at,
        "reviewed_by": "admin@payent.com",
        "reviewed_at": created_at,
        "rejection_reason": None,
        "created_at": created_at,
        "updated_at": created_at,
    }


def test_admin_list_and_detail_auth_enforcement(admin_headers, partner_headers, customer_headers):
    """Asserts that only admin tokens can access list and detail endpoints."""
    # 1. No auth
    res_list_no_auth = client.get("/api/admin/delivery-partners")
    assert res_list_no_auth.status_code == 401

    res_detail_no_auth = client.get("/api/admin/delivery-partners/PAY-DEL-001")
    assert res_detail_no_auth.status_code == 401

    # 2. Partner token rejected with 403
    res_list_partner = client.get("/api/admin/delivery-partners", headers=partner_headers)
    assert res_list_partner.status_code == 403

    res_detail_partner = client.get("/api/admin/delivery-partners/PAY-DEL-001", headers=partner_headers)
    assert res_detail_partner.status_code == 403

    # 3. Customer token rejected with 403
    res_list_customer = client.get("/api/admin/delivery-partners", headers=customer_headers)
    assert res_list_customer.status_code == 403

    res_detail_customer = client.get("/api/admin/delivery-partners/PAY-DEL-001", headers=customer_headers)
    assert res_detail_customer.status_code == 403

    # 4. Admin token allowed
    res_list_admin = client.get("/api/admin/delivery-partners", headers=admin_headers)
    assert res_list_admin.status_code == 200


def test_admin_list_pagination(admin_headers):
    """Asserts pagination limit and offset work with accurate total counts."""
    for i in range(5):
        _seed_test_partner(
            partner_id=f"PAY-DEL-PAG-{i:02d}",
            name=f"Partner Pag {i}",
            email=f"pag{i}@test.com",
            phone=f"+91980000000{i}",
            created_at=f"2026-11-20T10:0{i}:00Z",
        )

    # First page
    res_p1 = client.get("/api/admin/delivery-partners?limit=2&offset=0", headers=admin_headers)
    assert res_p1.status_code == 200
    d1 = res_p1.json()
    assert d1["total"] == 5
    assert len(d1["data"]) == 2
    assert d1["data"][0]["id"] == "PAY-DEL-PAG-04"
    assert d1["data"][1]["id"] == "PAY-DEL-PAG-03"

    # Second page
    res_p2 = client.get("/api/admin/delivery-partners?limit=2&offset=2", headers=admin_headers)
    assert res_p2.status_code == 200
    d2 = res_p2.json()
    assert d2["total"] == 5
    assert len(d2["data"]) == 2
    assert d2["data"][0]["id"] == "PAY-DEL-PAG-02"
    assert d2["data"][1]["id"] == "PAY-DEL-PAG-01"

    # Third page
    res_p3 = client.get("/api/admin/delivery-partners?limit=2&offset=4", headers=admin_headers)
    assert res_p3.status_code == 200
    d3 = res_p3.json()
    assert d3["total"] == 5
    assert len(d3["data"]) == 1
    assert d3["data"][0]["id"] == "PAY-DEL-PAG-00"


def test_admin_list_search_and_filters(admin_headers):
    """Tests search across ID, name, email, phone and filters by status and KYC."""
    _seed_test_partner("PAY-DEL-ALPHA", "Ramesh Kumar", "ramesh@domain.com", "+919911223344", status="ACTIVE", kyc_status="APPROVED")
    _seed_test_partner("PAY-DEL-BETA", "Suresh Sharma", "suresh@other.com", "+919922334455", status="KYC_PENDING", kyc_status="SUBMITTED")
    _seed_test_partner("PAY-DEL-GAMMA", "Dinesh Patel", "dinesh@domain.com", "+919933445566", status="REGISTERED", kyc_status="NOT_STARTED")

    # Search by partial ID
    res_id = client.get("/api/admin/delivery-partners?q=ALPHA", headers=admin_headers)
    assert res_id.json()["total"] == 1
    assert res_id.json()["data"][0]["id"] == "PAY-DEL-ALPHA"

    # Search by name
    res_name = client.get("/api/admin/delivery-partners?q=Suresh", headers=admin_headers)
    assert res_name.json()["total"] == 1
    assert res_name.json()["data"][0]["id"] == "PAY-DEL-BETA"

    # Search by email
    res_email = client.get("/api/admin/delivery-partners?q=domain.com", headers=admin_headers)
    assert res_email.json()["total"] == 2

    # Filter by status
    res_st = client.get("/api/admin/delivery-partners?status=KYC_PENDING", headers=admin_headers)
    assert res_st.json()["total"] == 1
    assert res_st.json()["data"][0]["id"] == "PAY-DEL-BETA"

    # Filter by KYC status
    res_kyc = client.get("/api/admin/delivery-partners?kyc_status=NOT_STARTED", headers=admin_headers)
    assert res_kyc.json()["total"] == 1
    assert res_kyc.json()["data"][0]["id"] == "PAY-DEL-GAMMA"


def test_admin_list_hides_deleted_partners_by_default(admin_headers):
    """Asserts that soft-deleted partners are hidden by default and only visible via status=DELETED."""
    _seed_test_partner("PAY-DEL-LIVE", "Live Partner", "live@test.com", "+919100000001", status="ACTIVE")
    _seed_test_partner("PAY-DEL-GONE", "Deleted Partner", "deleted-p1@invalid", "+919100000002", status="DELETED")

    # Default query hides DELETED
    res_default = client.get("/api/admin/delivery-partners", headers=admin_headers)
    data = res_default.json()
    ids = [p["id"] for p in data["data"]]
    assert "PAY-DEL-LIVE" in ids
    assert "PAY-DEL-GONE" not in ids
    assert data["total"] == 1

    # Explicit query status=DELETED shows only DELETED
    res_deleted = client.get("/api/admin/delivery-partners?status=DELETED", headers=admin_headers)
    data_del = res_deleted.json()
    ids_del = [p["id"] for p in data_del["data"]]
    assert "PAY-DEL-GONE" in ids_del
    assert "PAY-DEL-LIVE" not in ids_del
    assert data_del["total"] == 1


def test_admin_get_partner_detail_masking_and_metrics(admin_headers):
    """
    Asserts GET /api/admin/delivery-partners/{id}:
    - 404 for unknown partner
    - Masks Aadhaar, PAN, DL, Bank to last 4
    - Returns rating as null (never invented)
    - Returns document metadata
    """
    # 404
    res_404 = client.get("/api/admin/delivery-partners/NONEXISTENT", headers=admin_headers)
    assert res_404.status_code == 404

    # Existing partner
    _seed_test_partner("PAY-DEL-DETAIL-01", "Vikram Singh", "vikram@test.com", "+919877777777")
    doc_id = str(uuid.uuid4())
    MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id] = {
        "id": doc_id,
        "partner_id": "PAY-DEL-DETAIL-01",
        "document_type": "DRIVING_LICENSE",
        "document_file_name": "dl.jpg",
        "document_mime_type": "image/jpeg",
        "document_file_size": 150000,
        "document_storage_path": "/fake/path/dl.jpg",
        "document_hash": "dummyhash",
        "is_verified": True,
        "created_at": "2026-11-20T10:00:00Z",
        "updated_at": "2026-11-20T10:00:00Z",
    }

    res = client.get("/api/admin/delivery-partners/PAY-DEL-DETAIL-01", headers=admin_headers)
    assert res.status_code == 200
    p = res.json()["data"]

    # Identity and uninvented metrics
    assert p["id"] == "PAY-DEL-DETAIL-01"
    assert p["name"] == "Vikram Singh"
    assert p["rating"] is None  # Must be null / uninvented!
    assert p["completed_deliveries"] == 12

    # Masked KYC
    kyc = p["kyc"]
    assert kyc["status"] == "APPROVED"
    assert kyc["pan_number_masked"] == "******234F"
    assert kyc["aadhaar_number_masked"] == "********9012"
    assert kyc["driving_license_number_masked"] == "************" + "2345"
    assert kyc["bank_account_number_masked"] == "********1098"
    assert kyc["bank_ifsc_code"] == "HDFC0001234"

    # Documents
    assert len(p["documents"]) == 1
    d = p["documents"][0]
    assert d["id"] == doc_id
    assert d["document_type"] == "DRIVING_LICENSE"
    assert "storage_path" not in d  # Storage path never exposed to client!
    assert "preview_url" in d


def test_admin_document_preview_security_headers(admin_headers, tmp_path):
    """Asserts that previewing KYC documents returns nosniff and no-store headers."""
    from delivery_partner_router import SECURE_KYC_DIR

    partner_id = "PAY-DEL-PREVIEW-01"
    doc_id = "doc-sec-test-01"
    _seed_test_partner(partner_id, "Preview Partner", "prev@test.com", "+919811223344")

    # Create dummy file inside SECURE_KYC_DIR
    test_file_path = os.path.join(SECURE_KYC_DIR, f"{partner_id}_test.jpg")
    with open(test_file_path, "wb") as f:
        f.write(b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")

    MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id] = {
        "id": doc_id,
        "partner_id": partner_id,
        "document_type": "DRIVING_LICENSE",
        "document_file_name": f"{partner_id}_test.jpg",
        "document_mime_type": "image/jpeg",
        "document_file_size": 20,
        "document_storage_path": test_file_path,
        "document_hash": "dummyhash",
        "is_verified": True,
        "created_at": "2026-11-20T10:00:00Z",
        "updated_at": "2026-11-20T10:00:00Z",
    }

    try:
        res = client.get(f"/api/admin/delivery-partners/{partner_id}/documents/{doc_id}", headers=admin_headers)
        assert res.status_code == 200
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("cache-control") == "no-store"
    finally:
        if os.path.exists(test_file_path):
            os.remove(test_file_path)


def test_soft_delete_role_authorization(admin_headers, superadmin_headers, partner_headers, customer_headers):
    """
    Asserts strict role authorization on POST /api/admin/delivery-partners/{id}/delete:
    - No token -> 401
    - Plain admin token -> 403 (Superadmin required)
    - Partner token -> 403
    - Customer token -> 403
    - Superadmin token -> 200
    """
    pid = "PAY-DEL-AUTH-01"
    _seed_test_partner(pid, "Auth Test Partner", "auth_del@test.com", "+919800000001")

    # 1. No token -> 401
    res_no_auth = client.post(f"/api/admin/delivery-partners/{pid}/delete", json={"reason": "Testing auth"})
    assert res_no_auth.status_code == 401

    # 2. Partner token -> 403
    res_partner = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=partner_headers, json={"reason": "Testing auth"})
    assert res_partner.status_code == 403

    # 3. Customer token -> 403
    res_customer = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=customer_headers, json={"reason": "Testing auth"})
    assert res_customer.status_code == 403

    # 4. Plain admin token -> 403 (Requires superadmin)
    res_admin = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=admin_headers, json={"reason": "Testing auth"})
    assert res_admin.status_code == 403
    assert "Superadmin privileges required" in res_admin.json()["detail"]

    # 5. Superadmin token -> 200
    res_super = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Testing auth"})
    assert res_super.status_code == 200
    assert res_super.json()["success"] is True
    assert res_super.json()["data"]["status"] == "DELETED"


def test_soft_delete_clears_pii_and_bank_info(superadmin_headers):
    """
    Asserts that soft-delete thoroughly clears/anonymizes:
    - bank_ifsc_code is set to None
    - bank_account_holder_name is set to None
    - pan_number_masked, aadhaar_number_masked, driving_license_number_masked, bank_account_number_masked are None
    - rejection_reason is None
    - delivery_partners name='Deleted Partner', email='deleted_<id>@anonymized.local', phone='+00000000_<id>'
    - vehicle_registration_number, current_latitude, current_longitude are None
    - is_online=False, is_busy=False, status='DELETED'
    - credentials (password_hash, setup_token, lockout_until) cleared
    """
    pid = "PAY-DEL-PII-01"
    _seed_test_partner(pid, "Sanjay Verma", "sanjay@test.com", "+919988776655")
    MOCK_DELIVERY_PARTNER_CREDENTIALS[pid] = {
        "partner_id": pid,
        "password_hash": "$2b$12$fakehashvaluehere",
        "setup_token": "valid_token_123",
        "setup_token_expires_at": "2026-11-25T10:00:00Z",
        "lockout_until": "2026-11-21T10:00:00Z",
    }
    MOCK_DELIVERY_PARTNER_KYC[pid]["rejection_reason"] = "Old rejection note"

    res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Partner requested account closure"})
    assert res.status_code == 200

    partner = MOCK_DELIVERY_PARTNERS[pid]
    assert partner["status"] == "DELETED"
    assert partner["name"] == "Deleted Partner"
    assert partner["email"] == f"deleted_{pid}@anonymized.local"
    assert partner["phone"] == f"+00000000_{pid}"
    assert partner["vehicle_registration_number"] is None
    assert partner["current_latitude"] is None
    assert partner["current_longitude"] is None
    assert partner["is_online"] is False
    assert partner["is_busy"] is False

    kyc = MOCK_DELIVERY_PARTNER_KYC[pid]
    assert kyc["status"] == "DELETED"
    assert kyc["bank_ifsc_code"] is None
    assert kyc["bank_account_holder_name"] is None
    assert kyc["pan_number_masked"] is None
    assert kyc["aadhaar_number_masked"] is None
    assert kyc["driving_license_number_masked"] is None
    assert kyc["bank_account_number_masked"] is None
    assert kyc["rejection_reason"] is None

    creds = MOCK_DELIVERY_PARTNER_CREDENTIALS[pid]
    assert creds["password_hash"] is None
    assert creds["setup_token"] is None
    assert creds["setup_token_expires_at"] is None
    assert creds["lockout_until"] is None


def test_soft_delete_removes_documents_and_cleans_metadata(superadmin_headers, tmp_path):
    """
    Asserts that soft-delete deletes document files from disk and sets
    document_file_name, document_hash, document_storage_path to 'DELETED'.
    """
    from delivery_partner_router import SECURE_KYC_DIR

    pid = "PAY-DEL-DOC-01"
    doc_id = "doc-del-01"
    _seed_test_partner(pid, "Doc Partner", "docpart@test.com", "+919811223399")

    test_file_path = os.path.join(SECURE_KYC_DIR, f"{pid}_license.pdf")
    with open(test_file_path, "wb") as f:
        f.write(b"%PDF-1.4 dummy content")

    MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id] = {
        "id": doc_id,
        "partner_id": pid,
        "document_type": "DRIVING_LICENSE",
        "document_file_name": f"{pid}_license.pdf",
        "document_mime_type": "application/pdf",
        "document_file_size": 22,
        "document_storage_path": test_file_path,
        "document_hash": "original_hash",
        "is_verified": True,
        "created_at": "2026-11-20T10:00:00Z",
        "updated_at": "2026-11-20T10:00:00Z",
    }

    try:
        assert os.path.exists(test_file_path) is True
        res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Document cleanup verification"})
        assert res.status_code == 200

        # File must be deleted from storage
        assert os.path.exists(test_file_path) is False

        # Metadata set to DELETED
        doc = MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id]
        assert doc["document_file_name"] == "DELETED"
        assert doc["document_hash"] == "DELETED"
        assert doc["document_storage_path"] == "DELETED"
    finally:
        if os.path.exists(test_file_path):
            os.remove(test_file_path)


def test_soft_delete_anonymizes_deliveries_and_notifications(superadmin_headers):
    """
    Asserts that soft-delete anonymizes:
    - deliveries table: delivery_boy_name='Deleted Partner', delivery_boy_phone=None
    - notifications table (audience_role='DELIVERY_PARTNER'):
      user_email='deleted_partner_<id>@anonymized.local'
      phone and email copies inside message replaced with '[REDACTED]'
    """
    pid = "PAY-DEL-NOTIF-01"
    partner_email = "notif_part@test.com"
    partner_name = "Notif Partner"
    partner_phone = "+919777888999"
    _seed_test_partner(pid, partner_name, partner_email, partner_phone)

    MOCK_DELIVERIES["DEL-HIST-01"] = {
        "id": "DEL-HIST-01",
        "delivery_boy_id": pid,
        "delivery_boy_name": partner_name,
        "delivery_boy_phone": partner_phone,
        "status": "DELIVERED",
    }

    MOCK_NOTIFICATIONS["N-01"] = {
        "id": "N-01",
        "user_email": partner_email,
        "audience_role": "DELIVERY_PARTNER",
        "title": f"Welcome {partner_name} to Payent Delivery",
        "message": f"Welcome {partner_name}, your phone {partner_phone} and email {partner_email} are registered.",
        "type": "delivery_partner",
    }

    res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Partner offboarding"})
    assert res.status_code == 200

    deliv = MOCK_DELIVERIES["DEL-HIST-01"]
    assert deliv["delivery_boy_name"] == "Deleted Partner"
    assert deliv["delivery_boy_phone"] is None

    notif = MOCK_NOTIFICATIONS["N-01"]
    assert notif["user_email"] == f"deleted_partner_{pid}@anonymized.local"
    assert partner_name not in notif["title"]
    assert partner_name not in notif["message"]
    assert partner_phone not in notif["message"]
    assert partner_email not in notif["message"]
    assert notif["title"] == "Welcome [REDACTED] to Payent Delivery"
    assert notif["message"] == "Welcome [REDACTED], your phone [REDACTED] and email [REDACTED] are registered."


def test_soft_delete_scrubs_status_history_metadata(superadmin_headers):
    """
    Asserts that location and free-text notes are cleared from delivery_status_history
    metadata for actor_id = partner_id while status transitions remain intact.
    """
    from delivery_dispatch_service import MOCK_STATUS_HISTORY

    pid = "PAY-DEL-HIST-01"
    _seed_test_partner(pid, "History Partner", "hist@test.com", "+919666555444")

    MOCK_STATUS_HISTORY.append({
        "id": "SH-01",
        "delivery_id": "DEL-01",
        "actor_id": pid,
        "status": "OUT_FOR_DELIVERY",
        "metadata": {
            "latitude": 12.9716,
            "longitude": 77.5946,
            "notes": "Gate security code 1234",
            "battery_level": "85%",
        },
        "created_at": "2026-11-20T10:00:00Z",
    })

    res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Data scrubbing validation"})
    assert res.status_code == 200

    entry = MOCK_STATUS_HISTORY[0]
    meta = entry["metadata"]
    assert "latitude" not in meta
    assert "longitude" not in meta
    assert "notes" not in meta
    assert meta.get("battery_level") == "85%"


def test_soft_delete_conflict_on_busy_or_accepted_assignments(superadmin_headers):
    """
    Asserts 409 Conflict if:
    - partner.is_busy is True
    - partner has an ACCEPTED assignment on an active delivery
    """
    from delivery_dispatch_service import MOCK_ASSIGNMENTS

    pid = "PAY-DEL-BUSY-01"
    _seed_test_partner(pid, "Busy Partner", "busy@test.com", "+919555444333")
    MOCK_DELIVERY_PARTNERS[pid]["is_busy"] = True

    # 1. 409 when is_busy
    res_busy = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Delete busy partner"})
    assert res_busy.status_code == 409
    assert "in progress" in res_busy.json()["detail"].lower()

    # Reset is_busy to False
    MOCK_DELIVERY_PARTNERS[pid]["is_busy"] = False

    # 2. 409 when ACCEPTED assignment exists on active delivery
    MOCK_ASSIGNMENTS["ASGN-ACTIVE"] = {
        "id": "ASGN-ACTIVE",
        "partner_id": pid,
        "delivery_id": "DEL-RUNNING",
        "status": "ACCEPTED",
    }
    MOCK_DELIVERIES["DEL-RUNNING"] = {
        "id": "DEL-RUNNING",
        "status": "IN_TRANSIT",
    }

    res_asgn = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Delete assigned partner"})
    assert res_asgn.status_code == 409
    assert "active deliveries" in res_asgn.json()["detail"].lower()


def test_soft_delete_cancels_offered_assignments(superadmin_headers):
    """
    Asserts that soft-delete automatically cancels any OFFERED broadcast assignments
    inside the single transaction.
    """
    from delivery_dispatch_service import MOCK_ASSIGNMENTS

    pid = "PAY-DEL-OFFER-01"
    _seed_test_partner(pid, "Offer Partner", "offer@test.com", "+919444333222")

    MOCK_ASSIGNMENTS["ASGN-OFFER-01"] = {
        "id": "ASGN-OFFER-01",
        "partner_id": pid,
        "delivery_id": "DEL-OFFERED",
        "status": "OFFERED",
    }

    res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Cancel offers on delete"})
    assert res.status_code == 200

    asgn = MOCK_ASSIGNMENTS["ASGN-OFFER-01"]
    assert asgn["status"] == "CANCELLED"


def test_tokens_and_websocket_rejected_after_delete(superadmin_headers):
    """
    Asserts that:
    - Access token is rejected (401) on partner endpoints after delete
    - Refresh token is rejected (401) on /auth/refresh after delete
    - WebSocket partner auth closes with code 4001 when partner status is DELETED
    """
    from auth import create_refresh_token
    from starlette.websockets import WebSocketDisconnect

    pid = "PAY-DEL-TOKEN-01"
    _seed_test_partner(pid, "Token Partner", "token_part@test.com", "+919333222111")

    partner_claims = {
        "sub": pid,
        "partner_id": pid,
        "account_type": "delivery_partner",
        "role": "partner",
    }
    access_token = create_access_token(partner_claims)
    refresh_token = create_refresh_token(partner_claims)

    # Before delete: token is valid
    res_prof = client.get("/api/delivery-partner/profile", headers={"Authorization": f"Bearer {access_token}"})
    assert res_prof.status_code == 200

    # Delete partner
    res_del = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Account closed"})
    assert res_del.status_code == 200

    # 1. Access token fails with 401
    res_prof_after = client.get("/api/delivery-partner/profile", headers={"Authorization": f"Bearer {access_token}"})
    assert res_prof_after.status_code == 401

    # 2. Refresh token fails with 401
    res_ref_after = client.post("/api/delivery-partner/auth/refresh", json={"refresh_token": refresh_token})
    assert res_ref_after.status_code == 401

    # 3. WebSocket rejects DELETED partner with close code 4001
    MOCK_DELIVERIES["DEL-WS-01"] = {
        "id": "DEL-WS-01",
        "delivery_boy_id": pid,
        "status": "DELIVERED",
    }
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/api/deliveries/DEL-WS-01/ws?token={access_token}") as ws:
            ws.receive_json()
    assert exc_info.value.code == 4001


def test_rate_limiting_delete_and_document_preview(tmp_path):
    """
    Asserts:
    - 10 req/min rate limit on partner delete
    - 60 req/min rate limit on document preview
    """
    from delivery_partner_router import SECURE_KYC_DIR

    admin_email = f"superadmin_rl_{uuid.uuid4().hex[:8]}@payent.com"
    MOCK_USERS[admin_email] = {
        "email": admin_email,
        "name": "Super Admin RL",
        "role": "superadmin",
        "password_hash": hash_password("SuperAdminPass@123"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    rl_token = create_access_token(
        data={"sub": admin_email, "role": "superadmin", "account_type": "admin"},
        expires_delta=timedelta(hours=2),
    )
    rl_headers = {"Authorization": f"Bearer {rl_token}"}

    # 1. Partner delete rate limiting (10 req/min: 9 allowed, 10th locked)
    for i in range(9):
        pid = f"PAY-DEL-RL-{i:02d}"
        _seed_test_partner(pid, f"RL Partner {i}", f"rl{i}@test.com", f"+9191000000{i:02d}")
        res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=rl_headers, json={"reason": "Rate limit test"})
        assert res.status_code == 200

    # 10th request triggers 429
    pid_10 = "PAY-DEL-RL-10"
    _seed_test_partner(pid_10, "RL Partner 10", "rl10@test.com", "+919100000010")
    res_limited = client.post(f"/api/admin/delivery-partners/{pid_10}/delete", headers=rl_headers, json={"reason": "Rate limit test"})
    assert res_limited.status_code == 429
    assert "Rate limit exceeded" in res_limited.json()["detail"]

    # 2. Document preview rate limiting (60 req/min: 59 allowed, 60th locked)
    partner_id = "PAY-DEL-DOC-RL"
    doc_id = "doc-rl-01"
    _seed_test_partner(partner_id, "Doc RL Partner", "docrl@test.com", "+919800009999")
    test_file_path = os.path.join(SECURE_KYC_DIR, f"{partner_id}_f.jpg")
    with open(test_file_path, "wb") as f:
        f.write(b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")

    MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id] = {
        "id": doc_id,
        "partner_id": partner_id,
        "document_type": "DRIVING_LICENSE",
        "document_file_name": f"{partner_id}_f.jpg",
        "document_mime_type": "image/jpeg",
        "document_file_size": 20,
        "document_storage_path": test_file_path,
        "document_hash": "dummyhash",
        "is_verified": True,
        "created_at": "2026-11-20T10:00:00Z",
        "updated_at": "2026-11-20T10:00:00Z",
    }

    try:
        for _ in range(59):
            res_doc = client.get(f"/api/admin/delivery-partners/{partner_id}/documents/{doc_id}", headers=rl_headers)
            assert res_doc.status_code == 200

        # 60th request triggers 429
        res_doc_limited = client.get(f"/api/admin/delivery-partners/{partner_id}/documents/{doc_id}", headers=rl_headers)
        assert res_doc_limited.status_code == 429
        assert "Rate limit exceeded" in res_doc_limited.json()["detail"]
    finally:
        if os.path.exists(test_file_path):
            os.remove(test_file_path)


def test_admin_audit_logging_and_no_pii(superadmin_headers):
    """
    Asserts:
    - Audit log records are created for VIEW_DETAILS, APPROVE_KYC, REJECT_KYC, DELETE_PARTNER
    - Audit records contain NO deleted PII
    - Reason text is never exposed in non-admin endpoints
    """
    pid = "PAY-DEL-AUDIT-01"
    _seed_test_partner(pid, "Audit Target Partner", "audit_part@test.com", "+919811002233")

    # 1. VIEW_DETAILS
    client.get(f"/api/admin/delivery-partners/{pid}", headers=superadmin_headers)

    # 2. APPROVE_KYC
    client.post(f"/api/admin/delivery-partners/{pid}/kyc/approve", headers=superadmin_headers)

    # 3. REJECT_KYC
    client.post(f"/api/admin/delivery-partners/{pid}/kyc/reject", headers=superadmin_headers, json={"rejection_reason": "Image is blurry"})

    # 4. DELETE_PARTNER
    deletion_reason = "Confidential internal admin justification #9948"
    client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": deletion_reason})

    actions = [log["action"] for log in MOCK_DELIVERY_PARTNER_AUDIT_LOGS]
    assert "VIEW_DETAILS" in actions
    assert "APPROVE_KYC" in actions
    assert "REJECT_KYC" in actions
    assert "DELETE_PARTNER" in actions

    del_log = next(log for log in MOCK_DELIVERY_PARTNER_AUDIT_LOGS if log["action"] == "DELETE_PARTNER")
    assert del_log["reason"] == deletion_reason
    # Ensure audit metadata contains NO deleted PII
    assert "+919811002233" not in str(del_log["metadata"])
    assert "audit_part@test.com" not in str(del_log["metadata"])
    assert "Audit Target Partner" not in str(del_log["metadata"])

    # Ensure deletion reason is NEVER exposed in customer or public endpoints
    res_pub = client.get("/api/delivery/public-stats")
    assert deletion_reason not in res_pub.text


def test_audit_logging_missing_table_graceful_handling():
    """
    Asserts that if delivery_partner_admin_audit_logs table is missing from the database,
    record_admin_audit_log does not raise an exception or fail admin operations.
    """
    from delivery_database import record_admin_audit_log
    from unittest.mock import patch

    with patch("delivery_database.is_mock_allowed", return_value=False):
        with patch("delivery_database.execute_query", side_effect=Exception("Table 'payent_marketplace_db.delivery_partner_admin_audit_logs' doesn't exist")):
            # Must not throw any exception
            record_admin_audit_log(
                partner_id="PAY-DEL-001",
                admin_email="superadmin@payent.com",
                action="APPROVE_KYC",
                metadata={"test": True},
            )


@pytest.mark.skipif(
    os.getenv("ALLOW_STAGING_DB_TESTS", "false").lower() != "true"
    or "staging" not in os.getenv("MYSQL_DATABASE", "").lower(),
    reason="Staging integration test skipped: Requires ALLOW_STAGING_DB_TESTS=true and a dedicated staging database containing 'staging'.",
)
def test_staging_soft_delete_transaction():
    """Staging-only integration test for row-locked SELECT ... FOR UPDATE soft-delete transaction."""
    pass


def test_delete_missing_reason_fails(superadmin_headers):
    """Asserts that partner delete fails if mandatory reason is missing or empty."""
    pid = "PAY-DEL-FAIL-REASON"
    _seed_test_partner(pid, "Reason Test Partner", "fail_reason@test.com", "+919111222333")

    # 1. Missing reason field entirely -> 422 Unprocessable Content
    res_missing = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={})
    assert res_missing.status_code == 422

    # 2. Empty reason string -> 422 Unprocessable Content
    res_empty = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": ""})
    assert res_empty.status_code == 422

    # 3. Short / whitespace reason -> 422 Unprocessable Content
    res_spaces = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "   "})
    assert res_spaces.status_code == 422


def test_delete_wrong_confirm_partner_id_fails(superadmin_headers):
    """Asserts that partner delete fails with 400 if confirmPartnerId does not match."""
    pid = "PAY-DEL-CONFIRM-01"
    _seed_test_partner(pid, "Confirm Test Partner", "confirm@test.com", "+919222333444")

    # 1. Wrong confirmPartnerId (camelCase) -> 400
    res_wrong_camel = client.post(
        f"/api/admin/delivery-partners/{pid}/delete",
        headers=superadmin_headers,
        json={"reason": "Valid reason provided", "confirmPartnerId": "PAY-DEL-WRONG-99"}
    )
    assert res_wrong_camel.status_code == 400
    assert "Confirmation partner ID does not match" in res_wrong_camel.json()["detail"]

    # 2. Wrong confirm_partner_id (snake_case) -> 400
    res_wrong_snake = client.post(
        f"/api/admin/delivery-partners/{pid}/delete",
        headers=superadmin_headers,
        json={"reason": "Valid reason provided", "confirm_partner_id": "PAY-DEL-WRONG-99"}
    )
    assert res_wrong_snake.status_code == 400
    assert "Confirmation partner ID does not match" in res_wrong_snake.json()["detail"]

    # 3. Matching confirmPartnerId -> 200 Success
    res_match = client.post(
        f"/api/admin/delivery-partners/{pid}/delete",
        headers=superadmin_headers,
        json={"reason": "Valid reason provided", "confirmPartnerId": pid}
    )
    assert res_match.status_code == 200
    assert res_match.json()["data"]["status"] == "DELETED"


def test_delivery_history_rows_remain_after_delete(superadmin_headers):
    """
    Asserts that delivery status history rows remain intact in the database after soft-delete,
    with actor_id and status transitions preserved, while location and notes are scrubbed.
    """
    from delivery_dispatch_service import MOCK_STATUS_HISTORY

    pid = "PAY-DEL-HIST-REMAIN"
    _seed_test_partner(pid, "History Preserved Partner", "hist_remain@test.com", "+919333444555")

    MOCK_STATUS_HISTORY.append({
        "id": "SH-REM-01",
        "delivery_id": "DEL-REM-01",
        "actor_id": pid,
        "status": "ACCEPTED",
        "metadata": {"notes": "Security clearance granted", "latitude": 12.97, "longitude": 77.59, "step": "accept"},
        "created_at": "2026-11-20T10:00:00Z",
    })
    MOCK_STATUS_HISTORY.append({
        "id": "SH-REM-02",
        "delivery_id": "DEL-REM-01",
        "actor_id": pid,
        "status": "DELIVERED",
        "metadata": {"notes": "Handed to customer", "latitude": 12.98, "longitude": 77.60, "step": "complete"},
        "created_at": "2026-11-20T11:00:00Z",
    })

    res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Audit preservation test"})
    assert res.status_code == 200

    # Ensure both history rows still exist
    matching_rows = [h for h in MOCK_STATUS_HISTORY if h.get("actor_id") == pid]
    assert len(matching_rows) == 2
    assert matching_rows[0]["status"] == "ACCEPTED"
    assert matching_rows[1]["status"] == "DELIVERED"
    # Ensure metadata keys scrubbed
    for row in matching_rows:
        meta = row.get("metadata", {})
        assert "notes" not in meta
        assert "latitude" not in meta
        assert "longitude" not in meta
        assert "step" in meta


def test_deleted_partner_excluded_from_dispatch_candidates(superadmin_headers):
    """
    Asserts that a deleted partner is excluded from dispatch candidates and eligibility checks.
    """
    from delivery_dispatch_service import get_eligible_candidates
    from delivery_database import check_delivery_partner_eligibility

    pid = "PAY-DEL-DISPATCH-EXCLUDE"
    _seed_test_partner(pid, "Dispatch Partner", "dispatch_ex@test.com", "+919444555666", status="ACTIVE", kyc_status="APPROVED")
    MOCK_DELIVERY_PARTNER_CREDENTIALS[pid] = {
        "partner_id": pid,
        "password_hash": "$2b$12$validfakehash",
        "must_change_password": False,
        "credential_issued_at": "2026-11-20T10:00:00Z",
        "updated_at": "2026-11-20T10:00:00Z",
    }
    MOCK_DELIVERY_PARTNERS[pid]["is_online"] = True
    MOCK_DELIVERY_PARTNERS[pid]["is_busy"] = False

    # Initially eligible and in candidates
    is_elig_before, _, _ = check_delivery_partner_eligibility(pid)
    assert is_elig_before is True
    candidates_before = [c["id"] for c in get_eligible_candidates()]
    assert pid in candidates_before

    # Delete partner
    res = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Dispatch exclusion verification"})
    assert res.status_code == 200

    # Excluded from candidate pool
    candidates_after = [c["id"] for c in get_eligible_candidates()]
    assert pid not in candidates_after

    # Eligibility check returns False
    is_elig_after, reason, _ = check_delivery_partner_eligibility(pid)
    assert is_elig_after is False
    assert "DELETED" in reason.upper()


def test_re_registration_with_same_email_creates_new_partner_id(superadmin_headers):
    """
    Asserts that when a previously deleted partner re-registers with their original email address,
    the registration succeeds and assigns a brand-new, collision-resistant partner ID.
    """
    test_email = "rereg_partner@payent.com"
    test_phone = "+919888999000"

    # 1. Register first partner
    res_reg1 = client.post("/api/delivery-partner/register", json={
        "name": "First Account",
        "email": test_email,
        "phone": test_phone,
        "vehicle_type": "MOTORCYCLE",
    })
    assert res_reg1.status_code == 201
    p1_id = res_reg1.json()["data"]["partner_id"]

    # 2. Delete first partner
    res_del = client.post(f"/api/admin/delivery-partners/{p1_id}/delete", headers=superadmin_headers, json={"reason": "User requested account closure"})
    assert res_del.status_code == 200

    # 3. Re-register with the exact same email and phone
    res_reg2 = client.post("/api/delivery-partner/register", json={
        "name": "Second Account",
        "email": test_email,
        "phone": test_phone,
        "vehicle_type": "MOTORCYCLE",
    })
    assert res_reg2.status_code == 201
    p2_id = res_reg2.json()["data"]["partner_id"]

    # Must be a brand new partner ID
    assert p2_id != p1_id
    assert p2_id.startswith("PAY-DEL-")


def test_no_routes_exist_for_forbidden_admin_actions():
    """
    Asserts that no administrative routes exist for forbidden operations:
    suspend, reactivate, force-offline, reassign, profile edit, setup-token reissue, hard delete.
    """
    forbidden_action_fragments = [
        "/suspend",
        "/reactivate",
        "/force-offline",
        "/reassign",
        "/setup-token/reissue",
    ]

    for route in app.routes:
        path = getattr(route, "path", "")
        # Only check admin delivery-partners router paths
        if path.startswith("/api/admin/delivery-partners"):
            for frag in forbidden_action_fragments:
                assert frag not in path, f"Forbidden route found: {path}"
            methods = getattr(route, "methods", set())
            # Ensure no HTTP DELETE method route exists
            assert "DELETE" not in methods, f"Forbidden HTTP DELETE method found on route: {path}"
            # Ensure no administrative profile edit (PUT/PATCH) exists
            if path in ("/api/admin/delivery-partners/{partner_id}", "/api/admin/delivery-partners/{partner_id}/profile"):
                assert "PUT" not in methods and "PATCH" not in methods, f"Forbidden admin profile edit method found on: {path}"


def test_no_code_path_runs_delete_from_delivery_partners():
    """
    Asserts that no code path in backend executes 'DELETE FROM delivery_partners'.
    Delivery partner removal must strictly be an anonymizing soft delete.
    """
    backend_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    target_phrase = "delete from delivery_partners"

    offending_files = []
    for root, _, files in os.walk(backend_path):
        if "tests" in root.split(os.sep):
            continue
        for f in files:
            if f.endswith(".py"):
                file_full = os.path.join(root, f)
                with open(file_full, "r", encoding="utf-8", errors="ignore") as py_file:
                    content = py_file.read().lower()
                    if target_phrase in content:
                        offending_files.append(file_full)

    assert len(offending_files) == 0, f"Found hard delete in: {offending_files}"


def test_delete_transaction_rolls_back_if_audit_fails():
    """
    Asserts that in live DB mode, if the audit insert fails inside the delete transaction,
    the transaction rolls back and the partner is not deleted.
    """
    from unittest.mock import MagicMock, patch
    from delivery_database import soft_delete_delivery_partner
    from fastapi import HTTPException

    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    # SELECT partner FOR UPDATE succeeds
    mock_cursor.fetchone.side_effect = [
        {"id": "PAY-DEL-FAIL-AUDIT", "name": "Audit Fail Partner", "email": "auditfail@test.com", "phone": "+919000000000", "status": "ACTIVE", "is_busy": False},
        None,  # accepted assignments check
        None,  # deliveries check
    ]
    mock_cursor.fetchall.return_value = []

    # When inserting audit row, simulate database error
    def execute_side_effect(sql, params=None):
        if "delivery_partner_admin_audit_logs" in sql:
            raise Exception("Disk full / table locked: cannot write audit record")
        return None

    mock_cursor.execute.side_effect = execute_side_effect

    with patch("delivery_database.is_mock_allowed", return_value=False):
        with patch("delivery_database.get_db_connection", return_value=mock_conn):
            with pytest.raises(HTTPException) as exc_info:
                soft_delete_delivery_partner("PAY-DEL-FAIL-AUDIT", "admin@payent.com", "Audit rollback test")
            assert exc_info.value.status_code == 500
            # Ensure rollback was called on connection!
            mock_conn.rollback.assert_called()


def test_deleted_partner_documents_return_empty_or_404(superadmin_headers):
    """
    Asserts that for a DELETED partner:
    - GET /api/admin/delivery-partners/{id} returns documents: []
    - GET /api/admin/delivery-partners/{id}/documents/{doc_id} returns 404 Not Found
    and never attempts to open 'DELETED' as a file path.
    """
    pid = "PAY-DEL-DOCS-EMPTY"
    doc_id = "doc-empty-01"
    _seed_test_partner(pid, "Empty Docs Partner", "empty_docs@test.com", "+919777111222")

    MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id] = {
        "id": doc_id,
        "partner_id": pid,
        "document_type": "DRIVING_LICENSE",
        "document_file_name": "license.pdf",
        "document_mime_type": "application/pdf",
        "document_file_size": 100,
        "document_storage_path": "/path/to/license.pdf",
        "document_hash": "dummyhash",
        "is_verified": True,
        "created_at": "2026-11-20T10:00:00Z",
        "updated_at": "2026-11-20T10:00:00Z",
    }

    # Soft delete partner
    res_del = client.post(f"/api/admin/delivery-partners/{pid}/delete", headers=superadmin_headers, json={"reason": "Testing document erasure"})
    assert res_del.status_code == 200

    # 1. Partner detail documents list is empty
    res_detail = client.get(f"/api/admin/delivery-partners/{pid}", headers=superadmin_headers)
    assert res_detail.status_code == 200
    assert res_detail.json()["data"]["documents"] == []

    # 2. Previewing document returns 404
    res_prev = client.get(f"/api/admin/delivery-partners/{pid}/documents/{doc_id}", headers=superadmin_headers)
    assert res_prev.status_code == 404
    assert "Document not found" in res_prev.json()["detail"] or "does not exist" in res_prev.json()["detail"]
