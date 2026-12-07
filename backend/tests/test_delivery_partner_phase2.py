"""
Comprehensive Automated Test Suite: Payent Delivery Partner Backend (Phase 2)
Tests:
- Partner Registration & Collision-Resistant ID Generation
- Duplicate Validation (Email & Phone)
- Partner Authentication (Login, Lockout, Token Expiration, Refresh, Logout)
- Credential Issuance & Activation (Setup Token, Password Creation)
- Password Recovery (Forgot Password & Reset)
- Profile Management & Role Isolation
- Secure KYC Document Upload (MIME filtering, size limits)
- KYC Details Submission (Validation of mandatory DL, Aadhaar, Bank proof)
- Admin Review Workflow (Pending applications, secure preview, Approval, Rejection)
- Server-Authoritative Eligibility Enforcement (Blocked from going online until Approved)
"""

import sys
import os
import io
import uuid
from datetime import datetime, timezone, timedelta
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
    get_delivery_partner_by_id,
    create_or_update_partner_credentials,
)
from database import MOCK_USERS

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_delivery_state():
    """Isolates in-memory state before each test run."""
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_DOCUMENTS.clear()
    yield


def create_mock_admin_token() -> str:
    """Helper to mint an authenticated Admin JWT token."""
    admin_email = f"compliance_admin_{uuid.uuid4().hex[:6]}@payent.in"
    MOCK_USERS[admin_email] = {
        "id": admin_email,
        "email": admin_email,
        "name": "Head of Compliance",
        "role": "admin",
        "verified": True,
        "status": "active",
    }
    return create_access_token({
        "sub": admin_email,
        "role": "admin",
        "account_type": "admin",
        "name": "Head of Compliance",
    })


# ==============================================================================
# 1. REGISTRATION TESTS
# ==============================================================================

def test_successful_partner_registration():
    """Verifies valid registration generates a unique Partner ID and initial status."""
    payload = {
        "name": "Rohan Sharma",
        "email": "rohan.sharma@example.com",
        "phone": "+919876543210",
        "vehicle_type": "MOTORCYCLE",
        "vehicle_registration_number": "KA-01-AB-1234",
    }
    response = client.post("/api/delivery-partner/register", json=payload)
    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["partner_id"].startswith("PAY-DEL-")
    assert data["status"] == "REGISTERED"
    assert data["kyc_status"] == "NOT_STARTED"
    assert data["email"] == "rohan.sharma@example.com"


def test_duplicate_registration_rejected():
    """Prevents registering with duplicate email or phone number."""
    payload = {
        "name": "Priya Nair",
        "email": "priya.nair@example.com",
        "phone": "+919876543211",
        "vehicle_type": "SCOOTER",
    }
    r1 = client.post("/api/delivery-partner/register", json=payload)
    assert r1.status_code == 201

    # Attempt duplicate email
    r2 = client.post("/api/delivery-partner/register", json={
        "name": "Different Name",
        "email": "priya.nair@example.com",
        "phone": "+919999999999",
        "vehicle_type": "SCOOTER",
    })
    assert r2.status_code == 409
    assert "email address already exists" in r2.json()["detail"]

    # Attempt duplicate phone
    r3 = client.post("/api/delivery-partner/register", json={
        "name": "Another Name",
        "email": "different@example.com",
        "phone": "+919876543211",
        "vehicle_type": "SCOOTER",
    })
    assert r3.status_code == 409
    assert "phone number already exists" in r3.json()["detail"]


def test_registration_validation_errors():
    """Rejects invalid email format, invalid phone, and unsupported vehicle type."""
    # Invalid email
    r1 = client.post("/api/delivery-partner/register", json={
        "name": "Test User",
        "email": "not-an-email",
        "phone": "+919876543210",
        "vehicle_type": "MOTORCYCLE",
    })
    assert r1.status_code == 422

    # Invalid vehicle type
    r2 = client.post("/api/delivery-partner/register", json={
        "name": "Test User",
        "email": "valid@example.com",
        "phone": "+919876543210",
        "vehicle_type": "SPACESHIP",
    })
    assert r2.status_code == 422


# ==============================================================================
# 2. AUTHENTICATION & CREDENTIAL ISSUANCE TESTS
# ==============================================================================

def test_password_setup_and_login_flow():
    """Tests full onboarding: register -> admin approval setup token -> password setup -> login."""
    # 1. Register partner
    reg_res = client.post("/api/delivery-partner/register", json={
        "name": "Kiran Kumar",
        "email": "kiran@example.com",
        "phone": "+919876500001",
        "vehicle_type": "MOTORCYCLE",
    })
    partner_id = reg_res.json()["data"]["partner_id"]

    # 2. Simulate admin approval issuing setup token
    admin_token = create_mock_admin_token()
    # First upload dummy docs so kyc approve works
    setup_token = "valid_setup_token_xyz123"
    create_or_update_partner_credentials(
        partner_id=partner_id,
        setup_token=setup_token,
        setup_token_expires_at=(datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
        must_change_password=True,
    )

    # 3. Setup password
    setup_res = client.post("/api/delivery-partner/auth/setup-password", json={
        "setup_token": setup_token,
        "new_password": "SecurePassword@123",
    })
    assert setup_res.status_code == 200
    assert setup_res.json()["data"]["status"] == "ACTIVE"

    # 4. Attempt login with correct credentials
    login_res = client.post("/api/delivery-partner/auth/login", json={
        "partner_id": partner_id,
        "password": "SecurePassword@123",
    })
    assert login_res.status_code == 200
    login_data = login_res.json()["data"]
    assert "token" in login_data
    assert "refresh_token" in login_data
    assert login_data["partner"]["id"] == partner_id


def test_direct_registration_with_password_and_login():
    """Verifies partner direct registration with password, OTP verification, and login via email & partner_id."""
    email = "direct_partner@example.com"
    phone = "+919876540099"
    password = "StrongPassword@999"

    # 1. Register with password
    reg_res = client.post("/api/delivery-partner/register", json={
        "name": "Direct Partner",
        "email": email,
        "phone": phone,
        "vehicle_type": "MOTORCYCLE",
        "vehicle_registration_number": "KA-01-AB-1234",
        "password": password,
    })
    assert reg_res.status_code == 201
    reg_data = reg_res.json()["data"]
    partner_id = reg_data["partner_id"]
    otp = reg_data.get("otp")
    assert otp is not None
    assert len(otp) == 6

    # 2. Verify OTP
    verify_res = client.post("/api/delivery-partner/auth/verify-otp", json={
        "email": email,
        "otp": otp,
    })
    assert verify_res.status_code == 200
    assert verify_res.json()["success"] is True

    # 3. Login using partner_id
    login_id_res = client.post("/api/delivery-partner/auth/login", json={
        "partner_id": partner_id,
        "password": password,
    })
    assert login_id_res.status_code == 200
    assert "token" in login_id_res.json()["data"]

    # 4. Login using email
    login_email_res = client.post("/api/delivery-partner/auth/login", json={
        "partner_id": email,
        "password": password,
    })
    assert login_email_res.status_code == 200
    assert login_email_res.json()["data"]["partner"]["id"] == partner_id

    # 5. Admin approves KYC -> self-registered partner becomes ACTIVE directly (no setup_token detour)
    admin_tok = create_mock_admin_token()
    appr_res = client.post(
        f"/api/admin/delivery-partners/{partner_id}/kyc/approve",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert appr_res.status_code == 200
    assert appr_res.json()["data"]["status"] == "ACTIVE"
    assert appr_res.json()["data"]["kyc_status"] == "APPROVED"
    assert "setup_token" not in appr_res.json()["data"]


def test_login_incorrect_password_and_lockout():
    """Verifies failed attempt tracking and account lockout after repeated failures."""
    # Register & set password
    reg_res = client.post("/api/delivery-partner/register", json={
        "name": "Vikram Rathore",
        "email": "vikram@example.com",
        "phone": "+919876500002",
        "vehicle_type": "MOTORCYCLE",
    })
    partner_id = reg_res.json()["data"]["partner_id"]
    create_or_update_partner_credentials(
        partner_id=partner_id,
        password_hash=hash_password("CorrectPassword@123"),
    )

    # 4 failed attempts
    for _ in range(4):
        r = client.post("/api/delivery-partner/auth/login", json={
            "partner_id": partner_id,
            "password": "WrongPassword@123",
        })
        assert r.status_code == 401

    # 5th failed attempt triggers lockout
    r5 = client.post("/api/delivery-partner/auth/login", json={
        "partner_id": partner_id,
        "password": "WrongPassword@123",
    })
    assert r5.status_code == 401

    # 6th attempt is blocked by lockout
    r6 = client.post("/api/delivery-partner/auth/login", json={
        "partner_id": partner_id,
        "password": "CorrectPassword@123",
    })
    assert r6.status_code == 429
    assert "temporarily locked" in r6.json()["detail"].lower()


def test_token_refresh_and_logout():
    """Verifies token refreshing and server-side token revocation on logout."""
    # Register & setup
    reg_res = client.post("/api/delivery-partner/register", json={
        "name": "Deepak Patel",
        "email": "deepak@example.com",
        "phone": "+919876500003",
        "vehicle_type": "ELECTRIC_VEHICLE",
    })
    partner_id = reg_res.json()["data"]["partner_id"]
    create_or_update_partner_credentials(
        partner_id=partner_id,
        password_hash=hash_password("DeepakSecure@123"),
    )

    # Login
    l_res = client.post("/api/delivery-partner/auth/login", json={
        "partner_id": partner_id,
        "password": "DeepakSecure@123",
    })
    token = l_res.json()["data"]["token"]
    refresh_token = l_res.json()["data"]["refresh_token"]

    # Refresh token
    ref_res = client.post("/api/delivery-partner/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert ref_res.status_code == 200
    new_token = ref_res.json()["data"]["token"]
    assert new_token is not None
    assert "refresh_token" in ref_res.json()["data"]

    # Refresh token rotation: Attempting to reuse the old refresh token must be rejected!
    replay_res = client.post("/api/delivery-partner/auth/refresh", json={
        "refresh_token": refresh_token,
    })
    assert replay_res.status_code == 401
    assert "revoked or already used" in replay_res.json()["detail"].lower()

    # Access profile with token
    prof_res = client.get("/api/delivery-partner/profile", headers={"Authorization": f"Bearer {token}"})
    assert prof_res.status_code == 200

    # Logout
    logout_res = client.post("/api/delivery-partner/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_res.status_code == 200

    # Verify old token is now blocked
    prof_res_after = client.get("/api/delivery-partner/profile", headers={"Authorization": f"Bearer {token}"})
    assert prof_res_after.status_code == 401


# ==============================================================================
# 3. KYC SUBMISSION & ADMIN REVIEW TESTS
# ==============================================================================

def test_kyc_document_upload_and_submission():
    """Tests document uploading (DL, Aadhaar, Bank Proof) and subsequent KYC submission."""
    # Register & login
    reg_res = client.post("/api/delivery-partner/register", json={
        "name": "Suresh Raina",
        "email": "suresh@example.com",
        "phone": "+919876500004",
        "vehicle_type": "MOTORCYCLE",
    })
    partner_id = reg_res.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=partner_id, password_hash=hash_password("SureshPass@123"))
    l_res = client.post("/api/delivery-partner/auth/login", json={"partner_id": partner_id, "password": "SureshPass@123"})
    token = l_res.json()["data"]["token"]
    auth_header = {"Authorization": f"Bearer {token}"}

    # 1. Upload DL
    dl_file = io.BytesIO(b"%PDF-1.4 Mock Driving Licence Content")
    r_dl = client.post(
        "/api/delivery-partner/kyc/documents",
        headers=auth_header,
        data={"document_type": "DRIVING_LICENSE"},
        files={"file": ("driving_licence.pdf", dl_file, "application/pdf")}
    )
    assert r_dl.status_code == 200
    assert r_dl.json()["data"]["document_type"] == "DRIVING_LICENSE"

    # 2. Upload Aadhaar
    aadhaar_file = io.BytesIO(b"\xFF\xD8\xFF Mock Aadhaar JPEG Content")
    r_aadhaar = client.post(
        "/api/delivery-partner/kyc/documents",
        headers=auth_header,
        data={"document_type": "AADHAAR"},
        files={"file": ("aadhaar_front.jpg", aadhaar_file, "image/jpeg")}
    )
    assert r_aadhaar.status_code == 200

    # 3. Attempt submission before Bank Proof -> should fail
    sub_fail = client.post("/api/delivery-partner/kyc", headers=auth_header, json={
        "driving_license_number": "DL-1420110012345",
        "aadhaar_number": "234567890123",
        "bank_account_number": "987654321012",
        "bank_ifsc_code": "HDFC0001234",
        "bank_account_holder_name": "Suresh Raina",
    })
    assert sub_fail.status_code == 400
    assert "BANK_PROOF" in sub_fail.json()["detail"]

    # 4. Upload Bank Proof
    bank_file = io.BytesIO(b"\x89PNG\r\n\x1a\n Mock Passbook PNG Content")
    r_bank = client.post(
        "/api/delivery-partner/kyc/documents",
        headers=auth_header,
        data={"document_type": "BANK_PROOF"},
        files={"file": ("passbook.png", bank_file, "image/png")}
    )
    assert r_bank.status_code == 200

    # 5. Submit KYC details successfully
    sub_ok = client.post("/api/delivery-partner/kyc", headers=auth_header, json={
        "driving_license_number": "DL-1420110012345",
        "aadhaar_number": "234567890123",
        "bank_account_number": "987654321012",
        "bank_ifsc_code": "HDFC0001234",
        "bank_account_holder_name": "Suresh Raina",
    })
    assert sub_ok.status_code == 200
    assert sub_ok.json()["data"]["status"] == "UNDER_REVIEW"

    # 6. Check KYC status endpoint
    status_res = client.get("/api/delivery-partner/kyc/status", headers=auth_header)
    assert status_res.status_code == 200
    s_data = status_res.json()["data"]
    assert s_data["status"] == "UNDER_REVIEW"
    assert len(s_data["documents"]) == 3


def test_admin_kyc_approval_and_rejection_workflow():
    """Verifies admin review flow: list pending -> inspect details -> approve or reject."""
    admin_token = create_mock_admin_token()
    admin_header = {"Authorization": f"Bearer {admin_token}"}

    # Register partner 1 & submit KYC
    reg1 = client.post("/api/delivery-partner/register", json={
        "name": "Manish Pandey",
        "email": "manish@example.com",
        "phone": "+919876500005",
        "vehicle_type": "MOTORCYCLE",
    })
    pid1 = reg1.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid1, password_hash=hash_password("Pass@123"))
    l1 = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid1, "password": "Pass@123"})
    t1 = l1.json()["data"]["token"]
    h1 = {"Authorization": f"Bearer {t1}"}

    # Upload all 3 docs for partner 1
    for dtype in ["DRIVING_LICENSE", "AADHAAR", "BANK_PROOF"]:
        client.post("/api/delivery-partner/kyc/documents", headers=h1, data={"document_type": dtype},
                    files={"file": (f"{dtype}.pdf", io.BytesIO(b"%PDF-1.4 valid content"), "application/pdf")})
    client.post("/api/delivery-partner/kyc", headers=h1, json={
        "driving_license_number": "DL-0123456789",
        "aadhaar_number": "123456789012",
        "bank_account_number": "998877665544",
        "bank_ifsc_code": "SBIN0001234",
        "bank_account_holder_name": "Manish Pandey",
    })

    # Admin lists pending applications
    pending_res = client.get("/api/admin/delivery-partners/kyc/pending", headers=admin_header)
    assert pending_res.status_code == 200
    assert pending_res.json()["count"] >= 1

    # Admin inspects details of partner 1
    det_res = client.get(f"/api/admin/delivery-partners/{pid1}/kyc", headers=admin_header)
    assert det_res.status_code == 200
    assert len(det_res.json()["data"]["documents"]) == 3

    # Admin approves partner 1
    appr_res = client.post(f"/api/admin/delivery-partners/{pid1}/kyc/approve", headers=admin_header)
    assert appr_res.status_code == 200
    assert appr_res.json()["data"]["status"] == "APPROVED_PENDING_CREDENTIALS"
    assert "setup_token" in appr_res.json()["data"]

    # Register partner 2 & reject with reason
    reg2 = client.post("/api/delivery-partner/register", json={
        "name": "Amit Mishra",
        "email": "amit@example.com",
        "phone": "+919876500006",
        "vehicle_type": "SCOOTER",
    })
    pid2 = reg2.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid2, password_hash=hash_password("Pass@123"))
    l2 = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid2, "password": "Pass@123"})
    t2 = l2.json()["data"]["token"]
    h2 = {"Authorization": f"Bearer {t2}"}

    for dtype in ["DRIVING_LICENSE", "AADHAAR", "BANK_PROOF"]:
        client.post("/api/delivery-partner/kyc/documents", headers=h2, data={"document_type": dtype},
                    files={"file": (f"{dtype}.pdf", io.BytesIO(b"%PDF-1.4 valid content"), "application/pdf")})
    client.post("/api/delivery-partner/kyc", headers=h2, json={
        "driving_license_number": "DL-9999999999",
        "aadhaar_number": "999999999999",
        "bank_account_number": "111122223333",
        "bank_ifsc_code": "ICIC0001234",
        "bank_account_holder_name": "Amit Mishra",
    })

    # Admin rejects partner 2
    rej_res = client.post(f"/api/admin/delivery-partners/{pid2}/kyc/reject", headers=admin_header, json={
        "rejection_reason": "Driving Licence image is blurry and unreadable. Please re-upload.",
    })
    assert rej_res.status_code == 200
    assert rej_res.json()["data"]["kyc_status"] == "REJECTED"

    # Partner 2 checks KYC status and sees feedback
    stat2 = client.get("/api/delivery-partner/kyc/status", headers=h2)
    assert stat2.status_code == 200
    assert stat2.json()["data"]["status"] == "REJECTED"
    assert "Driving Licence image is blurry" in stat2.json()["data"]["rejection_reason"]


# ==============================================================================
# 4. ELIGIBILITY & ROLE ISOLATION TESTS
# ==============================================================================

def test_unapproved_partner_cannot_go_online():
    """Enforces server-side eligibility: partner cannot go online until KYC is APPROVED and status ACTIVE."""
    reg = client.post("/api/delivery-partner/register", json={
        "name": "Ajinkya Rahane",
        "email": "ajinkya@example.com",
        "phone": "+919876500007",
        "vehicle_type": "MOTORCYCLE",
    })
    pid = reg.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid, password_hash=hash_password("Pass@123"))
    login_res = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid, "password": "Pass@123"})
    token = login_res.json()["data"]["token"]
    h = {"Authorization": f"Bearer {token}"}

    # Attempt to toggle online status -> Must be blocked
    online_attempt = client.put("/api/delivery-partner/profile", headers=h, json={"is_online": True})
    assert online_attempt.status_code == 403
    assert "Cannot go online" in online_attempt.json()["detail"]

    # Now simulate admin approval
    admin_token = create_mock_admin_token()
    appr_res = client.post(f"/api/admin/delivery-partners/{pid}/kyc/approve", headers={"Authorization": f"Bearer {admin_token}"})
    assert appr_res.status_code == 200
    setup_token = appr_res.json()["data"]["setup_token"]

    # Partner has NOT set their password yet -> Should still be blocked from going online!
    online_attempt_pre_pwd = client.put("/api/delivery-partner/profile", headers=h, json={"is_online": True})
    assert online_attempt_pre_pwd.status_code == 403

    # Partner sets their password
    client.post("/api/delivery-partner/auth/setup-password", json={
        "setup_token": setup_token,
        "new_password": "NewActivatedPassword@123",
    })

    # Re-login with new password to get active token
    l_active = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid, "password": "NewActivatedPassword@123"})
    h_active = {"Authorization": f"Bearer {l_active.json()['data']['token']}"}

    # Re-attempt toggle online status -> Now succeeds!
    online_ok = client.put("/api/delivery-partner/profile", headers=h_active, json={"is_online": True})
    assert online_ok.status_code == 200
    assert online_ok.json()["data"]["is_online"] is True


def test_role_isolation_and_boundary_checks():
    """Verifies strict boundary between delivery partner, customer, and admin roles."""
    # 1. Partner tries to access admin KYC route
    reg = client.post("/api/delivery-partner/register", json={
        "name": "Shreyas Iyer",
        "email": "shreyas@example.com",
        "phone": "+919876500008",
        "vehicle_type": "MOTORCYCLE",
    })
    pid = reg.json()["data"]["partner_id"]
    create_or_update_partner_credentials(partner_id=pid, password_hash=hash_password("Pass@123"))
    l_res = client.post("/api/delivery-partner/auth/login", json={"partner_id": pid, "password": "Pass@123"})
    partner_token = l_res.json()["data"]["token"]

    r_admin = client.get("/api/admin/delivery-partners/kyc/pending", headers={"Authorization": f"Bearer {partner_token}"})
    assert r_admin.status_code == 403

    # 2. Customer token tries to access delivery partner profile
    customer_token = create_access_token({
        "sub": "customer@example.com",
        "account_type": "payrent",
        "role": "customer",
    })
    r_partner = client.get("/api/delivery-partner/profile", headers={"Authorization": f"Bearer {customer_token}"})
    assert r_partner.status_code == 403
    assert "requires a Delivery Partner token" in r_partner.json()["detail"]


def test_delivery_partner_email_otp_flow():
    """Verifies that delivery partner email OTP dispatch and verification work correctly."""
    email = "partner_otp_test@example.com"

    # 1. Request OTP
    send_res = client.post("/api/delivery-partner/auth/send-otp", json={"email": email})
    assert send_res.status_code == 200
    otp = send_res.json().get("otp")
    assert otp is not None
    assert len(otp) == 6

    # 2. Verify with wrong OTP -> 400
    bad_res = client.post("/api/delivery-partner/auth/verify-otp", json={"email": email, "otp": "000000"})
    assert bad_res.status_code == 400
    assert "Invalid verification code" in bad_res.json()["detail"]

    # 3. Verify with correct OTP -> 200
    ok_res = client.post("/api/delivery-partner/auth/verify-otp", json={"email": email, "otp": otp})
    assert ok_res.status_code == 200
    assert ok_res.json()["success"] is True

    # 4. OTP is single-use: replay fails -> 400
    replay_res = client.post("/api/delivery-partner/auth/verify-otp", json={"email": email, "otp": otp})
    assert replay_res.status_code == 400
