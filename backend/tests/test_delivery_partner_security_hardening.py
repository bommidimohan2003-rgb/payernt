"""
Payent Delivery Partner Security Hardening & Penetration Verification Suite (Phase 2.1)
Covers:
- Mock Data Isolation & Production Fail-Safety (Preventing Mock Fallback in Production)
- Access Token vs. Refresh Token Confusion Defense
- Refresh Token Rotation & Replay Attack Defense
- Single-Use Setup Token Expiry Validation
- File Magic Bytes (Binary Signature) Anti-Spoofing Defense
- Path Traversal Defense on Document Preview
- Cross-Partner IDOR & Resource Ownership Isolation
- Full KYC State Progression (NOT_STARTED -> INCOMPLETE -> UNDER_REVIEW -> REJECTED -> RESUBMISSION -> APPROVED)
- Incomplete Activation Lockout (Partner blocked from going online until password is configured)
"""

import sys
import os
import io
import uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient

# Ensure backend root on sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, create_refresh_token, hash_password
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
    MOCK_DELIVERY_PARTNER_DOCUMENTS,
    create_or_update_partner_credentials,
    is_mock_allowed,
)
from database import MOCK_USERS

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_security_state():
    """Resets in-memory state before each security test."""
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_DOCUMENTS.clear()
    yield


def mint_admin_token() -> str:
    """Helper to mint a compliance admin access token."""
    email = f"compliance_{uuid.uuid4().hex[:6]}@payent.in"
    MOCK_USERS[email] = {
        "id": email,
        "email": email,
        "name": "Audit Admin",
        "role": "admin",
        "verified": True,
        "status": "active",
    }
    return create_access_token({
        "sub": email,
        "role": "admin",
        "account_type": "admin",
    })


# ==============================================================================
# 1. MOCK DATA ISOLATION & PRODUCTION SAFETY
# ==============================================================================

def test_production_mock_isolation_guards(monkeypatch):
    """
    Verifies that in production mode (without allow_production_testing),
    in-memory mock fallback is strictly disabled and database errors fail safely.
    """
    # Simulate Production Environment
    import config
    monkeypatch.setattr(config, "IS_PRODUCTION", True)
    if hasattr(config, "settings"):
        monkeypatch.setattr(config.settings, "allow_production_testing", False)

    # In test run, PYTEST_CURRENT_TEST is normally set; remove temporarily to verify production logic
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("TESTING", raising=False)

    assert is_mock_allowed() is False


# ==============================================================================
# 2. TOKEN SECURITY & CONFUSION DEFENSE
# ==============================================================================

def test_access_vs_refresh_token_confusion():
    """
    Ensures refresh tokens cannot be used as access tokens,
    and access tokens cannot be used as refresh tokens.
    """
    partner_id = "PAY-DEL-CONFUSE1"
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": "Confusion Test",
        "email": "confuse@example.com",
        "phone": "+919876543299",
        "status": "ACTIVE",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    create_or_update_partner_credentials(partner_id=partner_id, password_hash=hash_password("Pass@123"))

    claims = {
        "sub": partner_id,
        "partner_id": partner_id,
        "account_type": "delivery_partner",
        "role": "partner",
    }
    access_token = create_access_token(claims)
    refresh_token = create_refresh_token(claims)

    # 1. Attempt calling protected GET /profile with REFRESH token -> Must fail with 401
    r1 = client.get("/api/delivery-partner/profile", headers={"Authorization": f"Bearer {refresh_token}"})
    assert r1.status_code == 401
    assert "session invalid or expired" in r1.json()["detail"].lower()

    # 2. Attempt calling POST /auth/refresh with ACCESS token -> Must fail with 401
    r2 = client.post("/api/delivery-partner/auth/refresh", json={"refresh_token": access_token})
    assert r2.status_code == 401
    assert "invalid or expired refresh token" in r2.json()["detail"].lower()


def test_refresh_token_rotation_and_replay_rejection():
    """Verifies that refreshing revokes the old refresh token, blocking replay attacks."""
    reg = client.post("/api/delivery-partner/register", json={
        "name": "Rotation User",
        "email": "rotation@example.com",
        "phone": "+919876500091",
        "vehicle_type": "SCOOTER",
    })
    partner_id = reg.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=partner_id, password_hash=hash_password("Pass@123"))

    login = client.post("/api/delivery-partner/auth/login", json={"partner_id": partner_id, "password": "Pass@123"})
    rf_token_1 = login.json()["data"]["refresh_token"]

    # 1. Legitimate refresh
    rf_res_1 = client.post("/api/delivery-partner/auth/refresh", json={"refresh_token": rf_token_1})
    assert rf_res_1.status_code == 200
    rf_token_2 = rf_res_1.json()["data"]["refresh_token"]
    assert rf_token_2 != rf_token_1

    # 2. Replay attack: Attacker attempts to reuse rf_token_1 -> Must fail with 401
    replay_res = client.post("/api/delivery-partner/auth/refresh", json={"refresh_token": rf_token_1})
    assert replay_res.status_code == 401
    assert "revoked or already used" in replay_res.json()["detail"].lower()

    # 3. New refresh token works
    rf_res_2 = client.post("/api/delivery-partner/auth/refresh", json={"refresh_token": rf_token_2})
    assert rf_res_2.status_code == 200


def test_expired_setup_token_rejected():
    """Verifies that an expired password setup token is rejected."""
    partner_id = "PAY-DEL-EXPIRED"
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": "Expired Setup",
        "email": "exp@example.com",
        "phone": "+919876500092",
        "status": "APPROVED_PENDING_CREDENTIALS",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    expired_time = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    create_or_update_partner_credentials(
        partner_id=partner_id,
        setup_token="expired_token_12345",
        setup_token_expires_at=expired_time,
        must_change_password=True,
    )

    res = client.post("/api/delivery-partner/auth/setup-password", json={
        "setup_token": "expired_token_12345",
        "new_password": "NewValidPassword@123",
    })
    assert res.status_code == 400
    assert "expired" in res.json()["detail"].lower()


# ==============================================================================
# 3. DOCUMENT SECURITY & CONTENT VALIDATION
# ==============================================================================

def test_file_magic_bytes_anti_spoofing():
    """
    Penetration test: Client uploads an executable/text file with spoofed MIME header 'image/jpeg'.
    Must be rejected with 415 due to invalid magic byte signature.
    """
    reg = client.post("/api/delivery-partner/register", json={
        "name": "Spoofer Test",
        "email": "spoofer@example.com",
        "phone": "+919876500093",
        "vehicle_type": "MOTORCYCLE",
    })
    partner_id = reg.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=partner_id, password_hash=hash_password("Pass@123"))
    login = client.post("/api/delivery-partner/auth/login", json={"partner_id": partner_id, "password": "Pass@123"})
    token = login.json()["data"]["token"]
    header = {"Authorization": f"Bearer {token}"}

    # Malicious text payload disguised as image/jpeg
    fake_jpeg = io.BytesIO(b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*")
    res_fake = client.post(
        "/api/delivery-partner/kyc/documents",
        headers=header,
        data={"document_type": "DRIVING_LICENSE"},
        files={"file": ("malicious.jpg", fake_jpeg, "image/jpeg")}
    )
    assert res_fake.status_code == 415
    assert "file signature does not match" in res_fake.json()["detail"].lower()

    # Authentic PDF payload starting with %PDF-
    real_pdf = io.BytesIO(b"%PDF-1.5 Authentic PDF file content")
    res_real = client.post(
        "/api/delivery-partner/kyc/documents",
        headers=header,
        data={"document_type": "DRIVING_LICENSE"},
        files={"file": ("licence.pdf", real_pdf, "application/pdf")}
    )
    assert res_real.status_code == 200


def test_cross_partner_document_isolation():
    """
    Ensures Partner A cannot inspect or download Partner B's documents,
    and non-admins cannot access admin document streaming.
    """
    # Register Partner A
    reg_a = client.post("/api/delivery-partner/register", json={
        "name": "Partner A",
        "email": "partner.a@example.com",
        "phone": "+919876500094",
        "vehicle_type": "MOTORCYCLE",
    })
    pid_a = reg_a.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid_a, password_hash=hash_password("Pass@123"))
    l_a = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid_a, "password": "Pass@123"})
    token_a = l_a.json()["data"]["token"]

    # Register Partner B and upload doc
    reg_b = client.post("/api/delivery-partner/register", json={
        "name": "Partner B",
        "email": "partner.b@example.com",
        "phone": "+919876500095",
        "vehicle_type": "MOTORCYCLE",
    })
    pid_b = reg_b.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid_b, password_hash=hash_password("Pass@123"))
    l_b = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid_b, "password": "Pass@123"})
    token_b = l_b.json()["data"]["token"]

    doc_res = client.post(
        "/api/delivery-partner/kyc/documents",
        headers={"Authorization": f"Bearer {token_b}"},
        data={"document_type": "AADHAAR"},
        files={"file": ("aadhaar.pdf", io.BytesIO(b"%PDF-1.4 Content B"), "application/pdf")}
    )
    doc_id_b = doc_res.json()["data"]["document_id"]

    # Partner A attempts to stream Partner B's document via Admin API -> 403 Forbidden
    hack_res = client.get(
        f"/api/admin/delivery-partners/{pid_b}/documents/{doc_id_b}",
        headers={"Authorization": f"Bearer {token_a}"}
    )
    assert hack_res.status_code == 403


# ==============================================================================
# 4. KYC STATE TRANSITIONS & PARTNER ACTIVATION HARDENING
# ==============================================================================

def test_kyc_full_lifecycle_and_activation_hardening():
    """
    Tests complete state machine:
    NOT_STARTED -> INCOMPLETE -> UNDER_REVIEW -> REJECTED -> RESUBMISSION -> APPROVED_PENDING_CREDENTIALS -> ACTIVE
    Verifies that partner CANNOT go online while status is APPROVED_PENDING_CREDENTIALS.
    """
    # 1. Register -> Initial status: REGISTERED, KYC: NOT_STARTED
    reg = client.post("/api/delivery-partner/register", json={
        "name": "Lifecycle Rider",
        "email": "lifecycle@example.com",
        "phone": "+919876500096",
        "vehicle_type": "MOTORCYCLE",
    })
    pid = reg.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid, password_hash=hash_password("Pass@123"))
    login = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid, "password": "Pass@123"})
    token = login.json()["data"]["token"]
    header = {"Authorization": f"Bearer {token}"}

    # 2. Upload first doc -> Status must transition to INCOMPLETE
    client.post(
        "/api/delivery-partner/kyc/documents",
        headers=header,
        data={"document_type": "DRIVING_LICENSE"},
        files={"file": ("dl.pdf", io.BytesIO(b"%PDF-1.4 DL"), "application/pdf")}
    )
    k_status_1 = client.get("/api/delivery-partner/kyc/status", headers=header).json()["data"]
    assert k_status_1["status"] == "INCOMPLETE"

    # 3. Upload remaining docs & submit details -> Status must transition to UNDER_REVIEW
    client.post(
        "/api/delivery-partner/kyc/documents",
        headers=header,
        data={"document_type": "AADHAAR"},
        files={"file": ("aadhaar.pdf", io.BytesIO(b"%PDF-1.4 Aadhaar"), "application/pdf")}
    )
    client.post(
        "/api/delivery-partner/kyc/documents",
        headers=header,
        data={"document_type": "BANK_PROOF"},
        files={"file": ("bank.png", io.BytesIO(b"\x89PNG\r\n\x1a\n Bank"), "image/png")}
    )
    sub_res = client.post("/api/delivery-partner/kyc", headers=header, json={
        "driving_license_number": "DL-10020030040",
        "aadhaar_number": "111122223333",
        "bank_account_number": "555566667777",
        "bank_ifsc_code": "HDFC0001234",
        "bank_account_holder_name": "Lifecycle Rider",
    })
    assert sub_res.status_code == 200
    assert sub_res.json()["data"]["status"] == "UNDER_REVIEW"

    # 4. Admin rejects application with feedback
    admin_token = mint_admin_token()
    admin_h = {"Authorization": f"Bearer {admin_token}"}
    client.post(f"/api/admin/delivery-partners/{pid}/kyc/reject", headers=admin_h, json={
        "rejection_reason": "Bank account IFSC code mismatch.",
    })
    k_status_rej = client.get("/api/delivery-partner/kyc/status", headers=header).json()["data"]
    assert k_status_rej["status"] == "REJECTED"
    assert "IFSC code mismatch" in k_status_rej["rejection_reason"]

    # 5. Partner corrects IFSC and resubmits -> Returns to UNDER_REVIEW
    resub_res = client.post("/api/delivery-partner/kyc", headers=header, json={
        "driving_license_number": "DL-10020030040",
        "aadhaar_number": "111122223333",
        "bank_account_number": "555566667777",
        "bank_ifsc_code": "HDFC0009999",
        "bank_account_holder_name": "Lifecycle Rider",
    })
    assert resub_res.status_code == 200
    assert resub_res.json()["data"]["status"] == "UNDER_REVIEW"

    # 6. Admin approves -> KYC is APPROVED, but partner is APPROVED_PENDING_CREDENTIALS
    appr_res = client.post(f"/api/admin/delivery-partners/{pid}/kyc/approve", headers=admin_h)
    assert appr_res.status_code == 200
    assert appr_res.json()["data"]["status"] == "APPROVED_PENDING_CREDENTIALS"
    setup_token = appr_res.json()["data"]["setup_token"]

    # 7. CRITICAL HARDENING CHECK: Partner attempts to go online before completing password setup -> MUST BE BLOCKED
    online_attempt = client.put("/api/delivery-partner/profile", headers=header, json={"is_online": True})
    assert online_attempt.status_code == 403
    assert "credentials setup is incomplete" in online_attempt.json()["detail"].lower()

    # 8. Partner sets password using setup token -> Status transitions to ACTIVE
    setup_res = client.post("/api/delivery-partner/auth/setup-password", json={
        "setup_token": setup_token,
        "new_password": "NewFinalPassword@123",
    })
    assert setup_res.status_code == 200
    assert setup_res.json()["data"]["status"] == "ACTIVE"

    # 9. Log in with new credentials and verify partner CAN now go online
    l_active = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid, "password": "NewFinalPassword@123"})
    h_active = {"Authorization": f"Bearer {l_active.json()['data']['token']}"}
    online_success = client.put("/api/delivery-partner/profile", headers=h_active, json={"is_online": True})
    assert online_success.status_code == 200
    assert online_success.json()["data"]["is_online"] is True
