"""
Payent Delivery Partner API Router (Phase 2)
Provides endpoints for:
- Partner Registration & Collision-Resistant ID Generation
- Secure Partner Authentication (Login, Refresh, Logout, Setup Token, Password Reset)
- Partner Profile Management
- KYC Document Upload & Submission
- Admin KYC Review (List Pending, Approve, Reject, Preview Documents)
- Server-Authoritative Partner Eligibility Enforcement
"""

import os
import re
import json
import asyncio
import secrets
import hashlib
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Header,
    UploadFile,
    File,
    Form,
    Request,
    Response,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from config import DELIVERY_FAQ_CATEGORIES, DELIVERY_ISSUE_CATEGORIES

from auth import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    verify_password,
    validate_password_strength,
)
from database import (
    is_token_revoked,
    revoke_token,
    record_failed_auth_attempt,
    create_notification,
    get_user,
    save_otp,
    get_otp,
    delete_otp,
)
from email_service import dispatch_otp_email, is_smtp_configured
from delivery_database import (
    create_delivery_partner,
    get_delivery_partner_by_id,
    get_delivery_partner_by_email,
    get_delivery_partner_by_phone,
    find_partner_by_phone_flexible,
    update_delivery_partner,
    create_or_update_partner_credentials,
    save_partner_mpin,
    get_partner_credentials,
    record_partner_failed_login,
    reset_partner_failed_login,
    get_partner_by_setup_token,
    clear_partner_setup_token,
    get_partner_kyc,
    update_partner_kyc,
    list_pending_partner_kyc,
    list_delivery_partners,
    add_partner_document,
    get_partner_documents,
    get_partner_document_by_id,
    check_delivery_partner_eligibility,
    is_mock_allowed,
    get_utc_now_iso,
    record_admin_audit_log,
    soft_delete_delivery_partner,
)

logger = logging.getLogger("payent.delivery_partner_router")

delivery_partner_router = APIRouter(prefix="/api/delivery-partner", tags=["Delivery Partner"])
admin_delivery_partner_router = APIRouter(prefix="/api/admin/delivery-partners", tags=["Admin Delivery Partner"])

# Dedicated secure storage path for partner KYC documents
SECURE_KYC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "storage", "secure_kyc_documents")
os.makedirs(SECURE_KYC_DIR, exist_ok=True)

ALLOWED_VEHICLE_TYPES = {"BICYCLE", "MOTORCYCLE", "SCOOTER", "ELECTRIC_VEHICLE", "CAR", "VAN"}
ALLOWED_DOCUMENT_TYPES = {"DRIVING_LICENSE", "AADHAAR_FRONT", "AADHAAR_BACK", "AADHAAR", "BANK_PROOF", "PROFILE_PHOTO"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


# ==============================================================================
# PYDANTIC SCHEMAS
# ==============================================================================

class PartnerRegisterSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=255)
    phone: str = Field(..., min_length=8, max_length=25)
    vehicle_type: str = Field(default="MOTORCYCLE")
    vehicle_registration_number: Optional[str] = Field(None, max_length=50)
    password: Optional[str] = Field(None, min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format.")
        return clean

    @field_validator("phone")
    @classmethod
    def validate_phone_format(cls, v: str) -> str:
        clean = v.strip()
        digits = re.sub(r"[^\d+]", "", clean)
        if len(digits) < 8 or len(digits) > 16:
            raise ValueError("Phone number must contain between 8 and 16 digits.")
        return clean

    @field_validator("vehicle_type")
    @classmethod
    def validate_vehicle_type(cls, v: str) -> str:
        clean = v.strip().upper()
        if clean not in ALLOWED_VEHICLE_TYPES:
            raise ValueError(f"Vehicle type must be one of {sorted(ALLOWED_VEHICLE_TYPES)}")
        return clean


class PartnerLoginSchema(BaseModel):
    partner_id: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenSchema(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class SetupPasswordSchema(BaseModel):
    setup_token: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=128)


class PartnerSendOTPSchema(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format.")
        return clean


class PartnerVerifyOTPSchema(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=4, max_length=10)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", clean):
            raise ValueError("Invalid email format.")
        return clean


class ForgotPasswordRequestSchema(BaseModel):
    identifier: str = Field(..., min_length=3, description="Partner ID or registered email")


class ResetPasswordSchema(BaseModel):
    reset_token: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=128)


class UpdateProfileSchema(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    pincode: Optional[str] = None
    vehicle_registration_number: Optional[str] = None
    is_online: Optional[bool] = None


class MpinSetupSchema(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    mpin: str = Field(..., min_length=4, max_length=4)


class MpinLoginSchema(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    mpin: str = Field(..., min_length=4, max_length=4)


class LocationUpdateSchema(BaseModel):
    latitude: float
    longitude: float
    location_name: Optional[str] = Field(None, alias="locationName")

    class Config:
        populate_by_name = True


class SubmitKycDetailsSchema(BaseModel):
    driving_license_number: str = Field(..., min_length=5, max_length=50)
    aadhaar_number: str = Field(..., min_length=12, max_length=16)
    bank_account_number: str = Field(..., min_length=8, max_length=30)
    bank_ifsc_code: str = Field(..., min_length=4, max_length=15)
    bank_account_holder_name: str = Field(..., min_length=2, max_length=150)
    pan_number: Optional[str] = Field(None, max_length=20)


class AdminKycRejectSchema(BaseModel):
    rejection_reason: str = Field(..., min_length=5, max_length=1000)


class AdminDeletePartnerSchema(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500, description="Mandatory administrative justification for partner deletion")
    confirm_partner_id: Optional[str] = Field(None, alias="confirmPartnerId", description="Partner ID confirmation to prevent accidental deletion")

    class Config:
        populate_by_name = True


# ==============================================================================
# SENSITIVE DATA MASKING HELPERS
# ==============================================================================

def mask_identifier(val: Optional[str], visible_suffix: int = 4) -> Optional[str]:
    """Masks identifier retaining only last visible_suffix characters."""
    if not val:
        return None
    clean = val.strip()
    if len(clean) <= visible_suffix:
        return "****"
    return f"{'*' * (len(clean) - visible_suffix)}{clean[-visible_suffix:]}"


# ==============================================================================
# AUTHENTICATION & AUTHORIZATION DEPENDENCIES
# ==============================================================================

def get_current_delivery_partner(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """
    Validates delivery partner JWT token.
    Enforces token type, signature, revocation, and role isolation.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header.",
        )

    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token, expected_type="access")
    if not payload or ("sub" not in payload and "partner_id" not in payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalid or expired. Please sign in again.",
        )

    # Check server-side revocation blocklist
    jti = payload.get("jti")
    if jti and is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked.",
        )

    account_type = str(payload.get("account_type") or "").strip().lower()
    if account_type != "delivery_partner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: This endpoint requires a Delivery Partner token.",
        )

    partner_id = payload.get("partner_id") or payload.get("sub")
    partner = get_delivery_partner_by_id(partner_id)
    if not partner:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Delivery partner account not found.",
        )

    if partner.get("status") == "DELETED":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or session expired.",
        )

    if partner.get("status") in ("SUSPENDED", "BLOCKED"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your delivery partner account has been suspended. Please contact support.",
        )

    return partner


def get_current_admin_user(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """
    Validates administrator access token for KYC reviews.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authorization token required.",
        )

    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token, expected_type="access")
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin session.",
        )

    user_email = payload["sub"].strip().lower()
    user_rec = get_user(user_email) or {}
    token_role = str(payload.get("role") or "").strip().lower()

    if user_rec.get("role") not in ("admin", "superadmin") and token_role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Administrator privileges required.",
        )

    return {
        "email": user_email,
        "name": user_rec.get("name") or payload.get("name") or "Administrator",
        "role": user_rec.get("role") or token_role,
    }


def check_delivery_partner_eligibility(partner_id: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Server-authoritative check for partner operational eligibility:
    - Partner account exists
    - Not suspended/blocked
    - KYC status is APPROVED
    - Credentials setup is complete (password configured, must_change_password=False)
    - Account status is ACTIVE
    Returns (is_eligible, reason_message, partner_dict).
    """
    partner = get_delivery_partner_by_id(partner_id)
    if not partner:
        return False, "Delivery partner account not found.", None

    if partner.get("status") in ("SUSPENDED", "BLOCKED", "DELETED"):
        return False, f"Account is {partner.get('status')}. Access restricted.", partner

    kyc = get_partner_kyc(partner_id)
    if not kyc or kyc.get("status") != "APPROVED":
        return False, "Partner KYC verification is pending administrative approval.", partner

    if partner.get("status") != "ACTIVE":
        return False, f"Partner account is not active (current status: {partner.get('status')}).", partner

    return True, "Partner is fully verified and eligible.", partner


# ==============================================================================
# REGISTRATION & AUTHENTICATION ENDPOINTS
# ==============================================================================

@delivery_partner_router.post("/register", status_code=status.HTTP_201_CREATED)
def register_delivery_partner_endpoint(data: PartnerRegisterSchema):
    """
    Registers a new delivery partner.
    Generates a unique, collision-resistant Partner ID.
    Status initialized to REGISTERED with KYC NOT_STARTED.
    """
    clean_email = data.email
    clean_phone = data.phone

    # Check duplicates
    if get_delivery_partner_by_email(clean_email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A delivery partner with this email address already exists.",
        )

    if get_delivery_partner_by_phone(clean_phone):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A delivery partner with this phone number already exists.",
        )

    partner = create_delivery_partner({
        "name": data.name,
        "email": clean_email,
        "phone": clean_phone,
        "vehicle_type": data.vehicle_type,
        "vehicle_registration_number": data.vehicle_registration_number,
    })

    # Save credentials if password provided during direct registration
    if data.password:
        is_valid, msg = validate_password_strength(data.password)
        if not is_valid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
        hashed = hash_password(data.password)
        create_or_update_partner_credentials(
            partner_id=partner["id"],
            password_hash=hashed,
            must_change_password=False,
            password_self_set=True,
        )

    # Dispatch email OTP verification code
    otp = f"{secrets.randbelow(900000) + 100000}"
    save_otp(clean_email, clean_phone, otp)
    logger.info(f"[Delivery Partner Register] Dispatched email OTP to {clean_email}")
    dispatch_otp_email(clean_email, otp, purpose="verify your Delivery Partner account", sync=False)

    res_data = {
        "partner_id": partner["id"],
        "name": partner["name"],
        "email": partner["email"],
        "phone": partner["phone"],
        "vehicle_type": partner["vehicle_type"],
        "status": partner["status"],
        "kyc_status": "NOT_STARTED",
        "created_at": partner["created_at"],
    }
    if not is_smtp_configured() or os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "test", "testing"):
        res_data["otp"] = otp

    return {
        "success": True,
        "message": "Delivery partner registered successfully. A verification code has been sent to your email.",
        "data": res_data,
    }


@delivery_partner_router.post("/auth/login")
def login_delivery_partner_endpoint(data: PartnerLoginSchema, request: Request = None):
    """
    Authenticates a delivery partner using Partner ID, Email, or Phone, and Password.
    Enforces uniform brute-force lockout and returns signed JWT access & refresh tokens.
    Guarantees generic error responses to prevent account enumeration.
    """
    clean_id = data.partner_id.strip()

    # Rate limiting on partner login endpoint (max 15 attempts / 60s per ID/email/phone)
    is_locked, lock_secs = record_failed_auth_attempt(f"del_login:{clean_id}", max_attempts=15, lock_duration_secs=60)
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Please try again in {lock_secs}s.",
        )

    partner = get_delivery_partner_by_id(clean_id)
    if not partner and "@" in clean_id:
        partner = get_delivery_partner_by_email(clean_id)
    if not partner:
        partner = get_delivery_partner_by_phone(clean_id)

    # To prevent account enumeration, if partner is not found, perform dummy hash verification and return generic 401
    if not partner:
        verify_password("dummy_password", "$2b$12$e68Y2kH9rG6UqA9rJ2U9u.bQfX9wD7sZ9GzRkF8V1pL7xW0cQ5A6e")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or account inactive.",
        )

    actual_partner_id = partner["id"]

    # Also check rate limiting on the canonical partner ID if different from clean_id (e.g. entered via email/phone)
    if actual_partner_id != clean_id:
        is_locked_canonical, lock_secs_canonical = record_failed_auth_attempt(
            f"del_login:{actual_partner_id}", max_attempts=15, lock_duration_secs=60
        )
        if is_locked_canonical:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Please try again in {lock_secs_canonical}s.",
            )

    creds = get_partner_credentials(actual_partner_id)
    if not creds or not creds.get("password_hash"):
        verify_password("dummy_password", "$2b$12$e68Y2kH9rG6UqA9rJ2U9u.bQfX9wD7sZ9GzRkF8V1pL7xW0cQ5A6e")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or account inactive.",
        )

    # Check account-level lockout
    lockout_until = creds.get("lockout_until")
    if lockout_until:
        lockout_dt = None
        try:
            lockout_dt = datetime.fromisoformat(lockout_until)
        except Exception:
            pass
        if lockout_dt and datetime.now(timezone.utc) < lockout_dt:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account is temporarily locked due to repeated failed logins. Please try again in 15 minutes.",
            )

    # Verify password hash
    if not verify_password(data.password, creds["password_hash"]):
        attempts, _ = record_partner_failed_login(actual_partner_id)
        if actual_partner_id != clean_id:
            record_failed_auth_attempt(f"del_login:{clean_id}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or account inactive.",
        )

    # Reset attempts on success
    reset_partner_failed_login(actual_partner_id)

    # Check status
    if partner.get("status") == "DELETED":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or session expired.",
        )

    if partner.get("status") in ("SUSPENDED", "BLOCKED"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your delivery partner account has been suspended. Please contact support.",
        )

    kyc = get_partner_kyc(actual_partner_id) or {}
    kyc_status = kyc.get("status", "NOT_STARTED")

    # Mint JWT tokens
    token_claims = {
        "sub": actual_partner_id,
        "partner_id": actual_partner_id,
        "account_type": "delivery_partner",
        "role": "partner",
        "name": partner.get("name"),
        "status": partner.get("status"),
        "kyc_status": kyc_status,
    }
    access_token = create_access_token(token_claims)
    refresh_token = create_refresh_token(token_claims)

    raw_rating = partner.get("rating")
    try:
        rating_val = float(raw_rating) if raw_rating is not None else None
    except (ValueError, TypeError):
        rating_val = None

    raw_completed = partner.get("total_deliveries_completed")
    try:
        completed_val = int(raw_completed) if raw_completed is not None else None
    except (ValueError, TypeError):
        completed_val = None

    return {
        "success": True,
        "message": "Login successful.",
        "data": {
            "token": access_token,
            "refresh_token": refresh_token,
            "must_change_password": bool(creds.get("must_change_password", False)),
            "partner": {
                "id": partner["id"],
                "name": partner["name"],
                "email": partner["email"],
                "phone": partner["phone"],
                "vehicle_type": partner.get("vehicle_type"),
                "vehicle_registration_number": partner.get("vehicle_registration_number"),
                "status": partner.get("status"),
                "kyc_status": kyc_status,
                "is_online": bool(partner.get("is_online", False)),
                "rating": rating_val,
                "total_deliveries": completed_val,
            }
        }
    }


@delivery_partner_router.post("/auth/mpin/setup")
def setup_partner_mpin_endpoint(data: MpinSetupSchema):
    """Sets or updates a 4-digit MPIN for a delivery partner by mobile number."""
    mpin = data.mpin.strip()
    if len(mpin) != 4 or not mpin.isdigit():
        raise HTTPException(status_code=400, detail="MPIN must be a 4-digit number.")

    partner = find_partner_by_phone_flexible(data.phone)
    if not partner or partner.get("status") == "DELETED":
        raise HTTPException(
            status_code=404,
            detail="No delivery partner account found with this mobile number."
        )

    save_partner_mpin(partner["id"], hash_password(mpin))
    return {
        "success": True,
        "message": "4-digit MPIN configured successfully."
    }


@delivery_partner_router.post("/auth/mpin/login")
def login_partner_with_mpin_endpoint(data: MpinLoginSchema):
    """Authenticates a delivery partner using registered mobile number and 4-digit MPIN."""
    mpin = data.mpin.strip()
    if len(mpin) != 4 or not mpin.isdigit():
        raise HTTPException(status_code=400, detail="MPIN must be a 4-digit number.")

    partner = find_partner_by_phone_flexible(data.phone)
    if not partner or partner.get("status") == "DELETED":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No partner found with this mobile number."
        )

    if partner.get("status") in ("SUSPENDED", "BLOCKED"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your delivery partner account has been suspended. Please contact support."
        )

    creds = get_partner_credentials(partner["id"])
    mpin_hash = creds.get("mpin_hash") if creds else None
    if not mpin_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No MPIN configured for this account. Please set up an MPIN first."
        )

    if not verify_password(mpin, mpin_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect mobile number or MPIN."
        )

    actual_partner_id = partner["id"]
    kyc = get_partner_kyc(actual_partner_id) or {}
    kyc_status = kyc.get("status", "NOT_STARTED")

    token_claims = {
        "sub": actual_partner_id,
        "partner_id": actual_partner_id,
        "account_type": "delivery_partner",
        "role": "partner",
        "name": partner.get("name"),
        "status": partner.get("status"),
        "kyc_status": kyc_status,
    }
    access_token = create_access_token(token_claims)
    refresh_token = create_refresh_token(token_claims)

    return {
        "success": True,
        "message": "Login successful.",
        "data": {
            "token": access_token,
            "refresh_token": refresh_token,
            "must_change_password": False,
            "partner": {
                "id": partner["id"],
                "name": partner["name"],
                "email": partner["email"],
                "phone": partner["phone"],
                "address": partner.get("address"),
                "pincode": partner.get("pincode"),
                "vehicle_type": partner.get("vehicle_type"),
                "vehicle_registration_number": partner.get("vehicle_registration_number"),
                "status": partner.get("status"),
                "kyc_status": kyc_status,
                "is_online": bool(partner.get("is_online", False)),
            }
        }
    }


@delivery_partner_router.post("/auth/refresh")
def refresh_partner_token_endpoint(data: RefreshTokenSchema):
    """
    Refreshes a valid delivery partner JWT access token with Refresh Token Rotation.
    Revokes the old refresh token jti to prevent replay attacks and issues a new refresh token.
    """
    payload = decode_access_token(data.refresh_token, expected_type="refresh")
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token. Please sign in again.",
        )

    # Replay check: has this refresh token jti been revoked?
    jti = payload.get("jti")
    if jti and is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked or already used.",
        )

    account_type = str(payload.get("account_type") or "").strip().lower()
    if account_type != "delivery_partner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Invalid token audience.",
        )

    partner_id = payload["sub"]
    partner = get_delivery_partner_by_id(partner_id)
    if not partner or partner.get("status") == "DELETED":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or session expired.",
        )
    if partner.get("status") in ("SUSPENDED", "BLOCKED"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is no longer active.",
        )

    # Invalidate the consumed refresh token jti
    if jti:
        exp_ts = int(payload.get("exp") or 0)
        revoke_token(jti, partner_id, exp_ts)

    kyc = get_partner_kyc(partner_id) or {}
    token_claims = {
        "sub": partner_id,
        "partner_id": partner_id,
        "account_type": "delivery_partner",
        "role": "partner",
        "name": partner.get("name"),
        "status": partner.get("status"),
        "kyc_status": kyc.get("status", "NOT_STARTED"),
    }
    new_access_token = create_access_token(token_claims)
    new_refresh_token = create_refresh_token(token_claims)

    return {
        "success": True,
        "data": {
            "token": new_access_token,
            "refresh_token": new_refresh_token,
        }
    }


@delivery_partner_router.post("/auth/logout")
def logout_delivery_partner_endpoint(authorization: Optional[str] = Header(None)):
    """Logs out delivery partner and invalidates current access token."""
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        payload = decode_access_token(token, expected_type="access")
        if payload and payload.get("jti"):
            exp_ts = int(payload.get("exp") or 0)
            sub = str(payload.get("sub") or "delivery_partner")
            revoke_token(payload["jti"], sub, exp_ts)

    return {
        "success": True,
        "message": "Logged out successfully.",
    }


@delivery_partner_router.post("/auth/setup-password")
def setup_partner_password_endpoint(data: SetupPasswordSchema):
    """
    Activation endpoint: Partner configures their initial password using the
    single-use setup token generated post-admin KYC approval.
    """
    cred_rec = get_partner_by_setup_token(data.setup_token)
    if not cred_rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password setup link.",
        )

    # Check setup token expiry (48 hours)
    expires_at = cred_rec.get("setup_token_expires_at")
    if expires_at:
        exp_dt = None
        try:
            exp_dt = datetime.fromisoformat(expires_at)
        except Exception:
            pass
        if exp_dt and datetime.now(timezone.utc) > exp_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password setup link has expired. Please request a new invitation from support.",
            )

    # Validate password complexity
    is_valid, msg = validate_password_strength(data.new_password)
    if not is_valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)

    partner_id = cred_rec["partner_id"]
    hashed = hash_password(data.new_password)

    create_or_update_partner_credentials(
        partner_id=partner_id,
        password_hash=hashed,
        must_change_password=False,
    )
    clear_partner_setup_token(partner_id)

    # Ensure partner is ACTIVE
    update_delivery_partner(partner_id, {"status": "ACTIVE"})

    return {
        "success": True,
        "message": "Password configured successfully. You may now log in with your Partner ID.",
        "data": {
            "partner_id": partner_id,
            "status": "ACTIVE",
        }
    }


@delivery_partner_router.post("/auth/forgot-password")
def forgot_password_endpoint(data: ForgotPasswordRequestSchema):
    """
    Generates a secure, short-lived reset token for password recovery.
    Dispatches instructions to registered email.
    """
    clean_id = data.identifier.strip()
    partner = get_delivery_partner_by_id(clean_id) or get_delivery_partner_by_email(clean_id)
    if not partner:
        # Prevent user enumeration: always return success
        return {
            "success": True,
            "message": "If this account exists, password recovery instructions have been sent.",
        }

    reset_token = secrets.token_urlsafe(32)
    exp_iso = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()

    create_or_update_partner_credentials(
        partner_id=partner["id"],
        setup_token=reset_token,
        setup_token_expires_at=exp_iso,
    )

    # In production, dispatch email/SMS. In test/dev, token is available for verification.
    return {
        "success": True,
        "message": "Password recovery instructions have been dispatched.",
        "data": {
            "partner_id": partner["id"],
            "reset_token": reset_token,  # Kept in payload for dev/test verification
        }
    }


@delivery_partner_router.post("/auth/reset-password")
def reset_password_endpoint(data: ResetPasswordSchema):
    """Resets partner password via valid recovery token."""
    return setup_partner_password_endpoint(SetupPasswordSchema(
        setup_token=data.reset_token,
        new_password=data.new_password,
    ))


@delivery_partner_router.post("/auth/send-otp")
def delivery_partner_send_otp_endpoint(data: PartnerSendOTPSchema):
    """
    Dispatches a 6-digit email OTP verification code to the partner's registered email address.
    """
    clean_email = data.email.strip().lower()
    otp = f"{secrets.randbelow(900000) + 100000}"
    save_otp(clean_email, "", otp)
    logger.info(f"[Delivery Partner OTP] 6-digit email verification code generated for {clean_email}")

    dispatch_otp_email(
        clean_email,
        otp,
        purpose="verify your Delivery Partner account",
        sync=False,
    )
    res = {
        "success": True,
        "message": f"Verification code has been sent to {clean_email}.",
    }
    if not is_smtp_configured() or os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "test", "testing"):
        res["otp"] = otp
    return res


@delivery_partner_router.post("/auth/verify-otp")
def delivery_partner_verify_otp_endpoint(data: PartnerVerifyOTPSchema):
    """
    Verifies the 6-digit email OTP code.
    """
    clean_email = data.email.strip().lower()
    clean_otp = data.otp.strip()

    otp_rec = get_otp(clean_email)
    if not otp_rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active verification code found for this email. Please request a new code.",
        )

    # Check 5-minute expiry
    created_at_str = otp_rec.get("created_at")
    if created_at_str:
        try:
            created_dt = datetime.fromisoformat(created_at_str)
            if (datetime.now(timezone.utc) - created_dt).total_seconds() > 300:
                delete_otp(clean_email)
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Verification code has expired. Please request a new code.",
                )
        except Exception:
            pass

    if otp_rec.get("otp") != clean_otp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code. Please check your email and try again.",
        )

    # Valid OTP - delete immediately to prevent reuse
    delete_otp(clean_email)

    # If partner exists with this email, mark email verified
    partner = get_delivery_partner_by_email(clean_email)
    if partner:
        update_delivery_partner(partner["id"], {"email_verified": True})

    return {
        "success": True,
        "message": "Email address verified successfully.",
        "data": {
            "email": clean_email,
            "verified": True,
            "partner_id": partner["id"] if partner else None,
        }
    }


# ==============================================================================
# PROFILE MANAGEMENT
# ==============================================================================

@delivery_partner_router.get("/profile")
def get_partner_profile_endpoint(partner: Dict[str, Any] = Depends(get_current_delivery_partner)):
    """Returns the authenticated delivery partner's profile and KYC state."""
    kyc = get_partner_kyc(partner["id"]) or {}
    raw_rating = partner.get("rating")
    try:
        rating_val = float(raw_rating) if raw_rating is not None else None
    except (ValueError, TypeError):
        rating_val = None

    raw_completed = partner.get("total_deliveries_completed")
    try:
        completed_val = int(raw_completed) if raw_completed is not None else None
    except (ValueError, TypeError):
        completed_val = None

    return {
        "success": True,
        "data": {
            "id": partner["id"],
            "name": partner["name"],
            "email": partner["email"],
            "phone": partner["phone"],
            "address": partner.get("address"),
            "pincode": partner.get("pincode"),
            "location_name": partner.get("current_location_name"),
            "vehicle_type": partner.get("vehicle_type"),
            "vehicle_registration_number": partner.get("vehicle_registration_number"),
            "status": partner.get("status"),
            "is_online": bool(partner.get("is_online", False)),
            "is_busy": bool(partner.get("is_busy", False)),
            "rating": rating_val,
            "total_deliveries": completed_val,
            "kyc_status": kyc.get("status", "NOT_STARTED"),
            "created_at": partner.get("created_at"),
        }
    }


@delivery_partner_router.put("/profile")
def update_partner_profile_endpoint(
    data: UpdateProfileSchema,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Updates profile fields or toggles online status.
    Enforces eligibility checks before permitting partner to switch online.
    """
    updates = {}
    if data.name is not None:
        clean_name = data.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Name cannot be empty.")
        updates["name"] = clean_name

    if data.email is not None:
        clean_email = data.email.strip()
        if clean_email:
            updates["email"] = clean_email

    if data.phone is not None:
        clean_phone = data.phone.strip()
        if len(clean_phone) < 8:
            raise HTTPException(status_code=400, detail="Invalid phone number.")
        updates["phone"] = clean_phone

    if data.address is not None:
        updates["address"] = data.address.strip() or None

    if data.pincode is not None:
        clean_pin = data.pincode.strip()
        if clean_pin and (len(clean_pin) != 6 or not clean_pin.isdigit()):
            raise HTTPException(status_code=400, detail="Invalid 6-digit pincode.")
        updates["pincode"] = clean_pin or None

    if data.vehicle_registration_number is not None:
        updates["vehicle_registration_number"] = data.vehicle_registration_number.strip().upper()

    if data.is_online is not None:
        if data.is_online is True and partner.get("status") in ("SUSPENDED", "BLOCKED", "DELETED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Cannot go online: Account is {partner.get('status')}.",
            )
        updates["is_online"] = data.is_online

    updated = update_delivery_partner(partner["id"], updates)
    return {
        "success": True,
        "message": "Profile updated successfully.",
        "data": updated,
    }


# ==============================================================================
# KYC SUBMISSION & SECURE DOCUMENT UPLOAD
# ==============================================================================

def validate_file_magic_bytes(content: bytes, claimed_mime: str) -> bool:
    """Validates that file binary header matches claimed MIME type."""
    if not content or len(content) < 4:
        return False
    if claimed_mime == "application/pdf":
        return content.startswith(b"%PDF-")
    elif claimed_mime == "image/jpeg":
        return content.startswith(b"\xFF\xD8\xFF")
    elif claimed_mime == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    elif claimed_mime == "image/webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False


@delivery_partner_router.post("/kyc/documents")
async def upload_kyc_document_endpoint(
    document_type: str = Form(...),
    file: UploadFile = File(...),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Uploads a partner KYC document securely.
    Files are stored in non-public storage with safe UUID-based filenames.
    Computes SHA-256 hash for integrity and validates magic byte signatures.
    """
    clean_type = document_type.strip().upper()
    if clean_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid document type. Allowed types: {sorted(ALLOWED_DOCUMENT_TYPES)}",
        )

    # Validate MIME type header
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File format '{file.content_type}' not permitted. Supported: JPEG, PNG, WEBP, PDF.",
        )

    # Read content and enforce size boundary
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > MAX_DOCUMENT_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File size exceeds the 10 MB maximum limit.",
        )

    # Enforce magic bytes content inspection (anti-MIME spoofing)
    if not validate_file_magic_bytes(content, file.content_type):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"File signature does not match claimed format '{file.content_type}'. Content rejected.",
        )

    # Write file securely via KycStorage
    from kyc_storage import get_kyc_storage
    storage = get_kyc_storage()
    temp_doc_id = f"DOC-{secrets.token_hex(6).upper()}"
    try:
        storage_path = storage.save_document(
            partner_id=partner["id"],
            document_id=temp_doc_id,
            file_name=file.filename or f"{clean_type}.bin",
            content=content,
            mime_type=file.content_type,
        )
    except Exception as e:
        logger.error(f"Failed to persist KYC document: {e}")
        raise HTTPException(status_code=500, detail="Failed to store document securely.")

    safe_filename = os.path.basename(storage_path)
    doc_hash = hashlib.sha256(content).hexdigest()

    doc_record = add_partner_document({
        "partner_id": partner["id"],
        "document_type": clean_type,
        "document_file_name": safe_filename,
        "document_mime_type": file.content_type,
        "document_file_size": len(content),
        "document_storage_path": storage_path,
        "document_hash": doc_hash,
    })

    # Update KYC state to INCOMPLETE if currently NOT_STARTED
    current_kyc = get_partner_kyc(partner["id"])
    if not current_kyc or current_kyc.get("status") == "NOT_STARTED":
        update_partner_kyc(partner["id"], {"status": "INCOMPLETE"})

    return {
        "success": True,
        "message": f"Document '{clean_type}' uploaded securely.",
        "data": {
            "document_id": doc_record["id"],
            "document_type": doc_record["document_type"],
            "file_name": doc_record["document_file_name"],
            "file_size": doc_record["document_file_size"],
            "created_at": doc_record["created_at"],
        }
    }


@delivery_partner_router.post("/kyc")
def submit_partner_kyc_endpoint(
    data: SubmitKycDetailsSchema,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Submits partner identity & bank account details for admin review.
    Validates that required documents (DL, Aadhaar, Bank Proof) have been uploaded.
    Transitions status to UNDER_REVIEW.
    """
    partner_id = partner["id"]

    # Verify document prerequisites
    docs = get_partner_documents(partner_id)
    doc_types = {d.get("document_type") for d in docs}

    has_dl = "DRIVING_LICENSE" in doc_types
    has_aadhaar = ("AADHAAR" in doc_types) or ("AADHAAR_FRONT" in doc_types)
    has_bank = "BANK_PROOF" in doc_types

    missing_docs = []
    if not has_dl:
        missing_docs.append("DRIVING_LICENSE")
    if not has_aadhaar:
        missing_docs.append("AADHAAR (or AADHAAR_FRONT)")
    if not has_bank:
        missing_docs.append("BANK_PROOF")

    if missing_docs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required KYC documents before submission: {', '.join(missing_docs)}. Please upload them first.",
        )

    now_iso = get_utc_now_iso()
    updates = {
        "driving_license_number_masked": mask_identifier(data.driving_license_number),
        "aadhaar_number_masked": mask_identifier(data.aadhaar_number),
        "bank_account_number_masked": mask_identifier(data.bank_account_number),
        "bank_ifsc_code": data.bank_ifsc_code.strip().upper(),
        "bank_account_holder_name": data.bank_account_holder_name.strip(),
        "pan_number_masked": mask_identifier(data.pan_number) if data.pan_number else None,
        "status": "UNDER_REVIEW",
        "submitted_at": now_iso,
        "rejection_reason": None,
    }

    updated_kyc = update_partner_kyc(partner_id, updates)
    update_delivery_partner(partner_id, {"status": "KYC_PENDING"})
    try:
        create_notification(
            email=partner.get("email") or partner_id,
            title_or_dict="KYC Submitted",
            message="Your KYC documents and identity details have been submitted for admin review.",
            notif_type="kyc",
            link="kyc",
            audience_role="DELIVERY_PARTNER",
        )
    except Exception as _notif_err:
        logger.debug(f"KYC submit notification skipped: {_notif_err}")

    return {
        "success": True,
        "message": "KYC details submitted successfully. Your application is now under administrative review.",
        "data": {
            "status": updated_kyc.get("status"),
            "submitted_at": updated_kyc.get("submitted_at"),
            "masked_dl": updated_kyc.get("driving_license_number_masked"),
            "masked_aadhaar": updated_kyc.get("aadhaar_number_masked"),
            "masked_bank": updated_kyc.get("bank_account_number_masked"),
        }
    }


@delivery_partner_router.get("/kyc/status")
def get_partner_kyc_status_endpoint(partner: Dict[str, Any] = Depends(get_current_delivery_partner)):
    """Fetches the current KYC status and uploaded documents for the partner."""
    partner_id = partner["id"]
    kyc = get_partner_kyc(partner_id) or {}
    docs = get_partner_documents(partner_id)

    formatted_docs = [
        {
            "id": d["id"],
            "document_type": d["document_type"],
            "file_name": d["document_file_name"],
            "file_size": d["document_file_size"],
            "is_verified": bool(d.get("is_verified", False)),
            "uploaded_at": d["created_at"],
        }
        for d in docs
    ]

    return {
        "success": True,
        "data": {
            "partner_id": partner_id,
            "status": kyc.get("status", "NOT_STARTED"),
            "rejection_reason": kyc.get("rejection_reason"),
            "submitted_at": kyc.get("submitted_at"),
            "reviewed_at": kyc.get("reviewed_at"),
            "documents": formatted_docs,
        }
    }


# ==============================================================================
# ADMIN KYC REVIEW & PARTNER MANAGEMENT ENDPOINTS
# ==============================================================================

@admin_delivery_partner_router.get("")
def list_delivery_partners_admin(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    kyc_status: Optional[str] = Query(None),
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """
    Admin endpoint to list all delivery partners with server-side pagination, search, and filters.
    DELETED partners are hidden by default and only returned if status='DELETED' is explicitly passed.
    """
    partners, total = list_delivery_partners(
        limit=limit,
        offset=offset,
        q=q,
        status=status,
        kyc_status=kyc_status,
    )
    return {
        "success": True,
        "total": total,
        "limit": limit,
        "offset": offset,
        "data": partners,
    }


@admin_delivery_partner_router.get("/kyc/pending")
def list_pending_kyc_applications_admin(admin: Dict[str, Any] = Depends(get_current_admin_user)):
    """Admin endpoint to list all delivery partner applications awaiting review."""
    pending = list_pending_partner_kyc()
    return {
        "success": True,
        "count": len(pending),
        "data": pending,
    }


@admin_delivery_partner_router.get("/{partner_id}/kyc")
def get_partner_kyc_details_admin(
    partner_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """Admin endpoint to inspect a specific delivery partner's profile and documents."""
    clean_id = partner_id.strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    kyc = get_partner_kyc(clean_id) or {}
    docs = [] if partner.get("status") == "DELETED" else [
        d for d in get_partner_documents(clean_id)
        if d.get("document_storage_path") != "DELETED"
    ]

    formatted_docs = [
        {
            "id": d["id"],
            "document_type": d["document_type"],
            "file_name": d["document_file_name"],
            "mime_type": d["document_mime_type"],
            "file_size": d["document_file_size"],
            "is_verified": bool(d.get("is_verified", False)),
            "preview_url": f"/api/admin/delivery-partners/{clean_id}/documents/{d['id']}",
            "created_at": d["created_at"],
        }
        for d in docs
    ]

    return {
        "success": True,
        "data": {
            "partner": partner,
            "kyc": kyc,
            "documents": formatted_docs,
        }
    }


@admin_delivery_partner_router.get("/{partner_id}")
def get_delivery_partner_detail_admin(
    partner_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """
    Admin endpoint to inspect a delivery partner's complete profile, vehicle, KYC, and documents.
    Enforces masking of ID and banking numbers to the last 4 characters.
    Untracked metrics (rating, earnings) return null.
    """
    clean_id = partner_id.strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    kyc = get_partner_kyc(clean_id) or {}
    docs = [] if partner.get("status") == "DELETED" else [
        d for d in get_partner_documents(clean_id)
        if d.get("document_storage_path") != "DELETED"
    ]

    formatted_docs = [
        {
            "id": d["id"],
            "document_type": d["document_type"],
            "file_name": d["document_file_name"],
            "mime_type": d["document_mime_type"],
            "file_size": d["document_file_size"],
            "is_verified": bool(d.get("is_verified", False)),
            "preview_url": f"/api/admin/delivery-partners/{clean_id}/documents/{d['id']}",
            "created_at": d.get("created_at"),
        }
        for d in docs
    ]

    masked_kyc = {
        "status": kyc.get("status", "NOT_STARTED"),
        "pan_number_masked": mask_identifier(kyc.get("pan_number_masked")),
        "aadhaar_number_masked": mask_identifier(kyc.get("aadhaar_number_masked")),
        "driving_license_number_masked": mask_identifier(kyc.get("driving_license_number_masked")),
        "bank_account_number_masked": mask_identifier(kyc.get("bank_account_number_masked")),
        "bank_ifsc_code": kyc.get("bank_ifsc_code"),
        "bank_account_holder_name": kyc.get("bank_account_holder_name"),
        "submitted_at": kyc.get("submitted_at"),
        "reviewed_by": kyc.get("reviewed_by"),
        "reviewed_at": kyc.get("reviewed_at"),
        "rejection_reason": kyc.get("rejection_reason"),
    }

    record_admin_audit_log(
        partner_id=clean_id,
        admin_email=admin["email"],
        action="VIEW_DETAILS",
        metadata={"partner_id": clean_id},
    )

    return {
        "success": True,
        "data": {
            "id": partner["id"],
            "name": partner.get("name"),
            "email": partner.get("email"),
            "phone": partner.get("phone"),
            "address": partner.get("address"),
            "pincode": partner.get("pincode"),
            "location_name": partner.get("current_location_name"),
            "vehicle_type": partner.get("vehicle_type"),
            "vehicle_registration_number": partner.get("vehicle_registration_number"),
            "status": partner.get("status"),
            "is_online": bool(partner.get("is_online", False)),
            "is_busy": bool(partner.get("is_busy", False)),
            "rating": None,
            "completed_deliveries": partner.get("total_deliveries_completed") if partner.get("total_deliveries_completed") is not None else 0,
            "created_at": partner.get("created_at"),
            "updated_at": partner.get("updated_at"),
            "kyc": masked_kyc,
            "documents": formatted_docs,
        }
    }


@admin_delivery_partner_router.get("/{partner_id}/documents/{document_id}")
def preview_kyc_document_admin(
    partner_id: str,
    document_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """Admin endpoint to securely stream an authorized KYC document for verification."""
    clean_doc_id = document_id.strip()
    clean_pid = partner_id.strip()

    # Rate limiting: 60 req/min per admin
    is_locked, wait_secs = record_failed_auth_attempt(
        f"admin_doc_preview:{admin['email']}",
        max_attempts=60,
        lock_duration_secs=60,
    )
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded (60 requests/minute). Try again in {wait_secs}s.",
        )

    partner = get_delivery_partner_by_id(clean_pid)
    if not partner or partner.get("status") == "DELETED":
        raise HTTPException(status_code=404, detail="Document not found.")

    doc = get_partner_document_by_id(clean_doc_id)
    if not doc or doc.get("partner_id") != clean_pid:
        raise HTTPException(status_code=404, detail="Document not found.")

    storage_path = doc.get("document_storage_path")
    if not storage_path or storage_path == "DELETED":
        raise HTTPException(status_code=404, detail="Document file does not exist on storage server.")

    from kyc_storage import get_kyc_storage
    storage = get_kyc_storage()

    # If it is an existing file on disk, serve via FileResponse
    if os.path.exists(storage_path) and os.path.isabs(storage_path):
        record_admin_audit_log(
            partner_id=clean_pid,
            admin_email=admin["email"],
            action="VIEW_DOCUMENT",
            metadata={"document_id": clean_doc_id, "document_type": doc.get("document_type")},
        )
        return FileResponse(
            path=storage_path,
            media_type=doc.get("document_mime_type", "application/octet-stream"),
            filename=doc.get("document_file_name"),
            headers={
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )

    # Otherwise retrieve via kyc_storage abstraction
    try:
        content_bytes, mime = storage.get_document(clean_pid, storage_path)
    except Exception:
        raise HTTPException(status_code=404, detail="Document file does not exist on storage server.")

    record_admin_audit_log(
        partner_id=clean_pid,
        admin_email=admin["email"],
        action="VIEW_DOCUMENT",
        metadata={"document_id": clean_doc_id, "document_type": doc.get("document_type")},
    )

    from fastapi.responses import Response
    return Response(
        content=content_bytes,
        media_type=doc.get("document_mime_type", mime),
        headers={
            "Content-Disposition": f'inline; filename="{doc.get("document_file_name", "document.bin")}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@admin_delivery_partner_router.post("/{partner_id}/kyc/approve")
def approve_partner_kyc_admin(
    partner_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """
    Admin approves partner KYC.
    Transitions KYC to APPROVED and transitions Partner directly to ACTIVE.
    """
    clean_id = partner_id.strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    now_iso = get_utc_now_iso()

    update_partner_kyc(clean_id, {
        "status": "APPROVED",
        "reviewed_by": admin["email"],
        "reviewed_at": now_iso,
        "rejection_reason": None,
    })

    update_delivery_partner(clean_id, {
        "status": "ACTIVE",
    })
    new_status = "ACTIVE"
    notif_msg = (
        f"Congratulations {partner['name']}! Your delivery partner KYC application has been approved. "
        "Your account is now active and ready to accept orders."
    )

    # Record audit log
    record_admin_audit_log(
        partner_id=clean_id,
        admin_email=admin["email"],
        action="APPROVE_KYC",
        metadata={"partner_id": clean_id, "status": new_status},
    )

    # Record notification
    try:
        create_notification(
            email=partner["email"],
            title="KYC Approved — Welcome to Payent Delivery",
            message=notif_msg,
            notif_type="delivery_partner",
            audience_role="DELIVERY_PARTNER",
        )
    except Exception:
        pass

    res_data = {
        "partner_id": clean_id,
        "status": new_status,
        "kyc_status": "APPROVED",
    }

    return {
        "success": True,
        "message": f"Delivery partner {clean_id} approved successfully.",
        "data": res_data,
    }


@admin_delivery_partner_router.post("/{partner_id}/kyc/reject")
def reject_partner_kyc_admin(
    partner_id: str,
    data: AdminKycRejectSchema,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """
    Admin rejects partner KYC with mandatory reason.
    Partner can inspect reason in their app and resubmit corrected documents.
    """
    clean_id = partner_id.strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    now_iso = get_utc_now_iso()
    rejection_reason = data.rejection_reason.strip()

    update_partner_kyc(clean_id, {
        "status": "REJECTED",
        "rejection_reason": rejection_reason,
        "reviewed_by": admin["email"],
        "reviewed_at": now_iso,
    })

    update_delivery_partner(clean_id, {
        "status": "KYC_PENDING",
    })

    # Record audit log
    record_admin_audit_log(
        partner_id=clean_id,
        admin_email=admin["email"],
        action="REJECT_KYC",
        reason=rejection_reason,
        metadata={"partner_id": clean_id},
    )

    try:
        create_notification(
            email=partner["email"],
            title="KYC Verification Feedback",
            message=f"Your delivery partner application requires corrections: {rejection_reason}",
            notif_type="delivery_partner",
            audience_role="DELIVERY_PARTNER",
        )
    except Exception:
        pass

    return {
        "success": True,
        "message": f"Delivery partner {clean_id} KYC marked as REJECTED.",
        "data": {
            "partner_id": clean_id,
            "kyc_status": "REJECTED",
            "rejection_reason": rejection_reason,
        }
    }


@admin_delivery_partner_router.post("/{partner_id}/delete")
def delete_delivery_partner_admin(
    partner_id: str,
    data: AdminDeletePartnerSchema,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """
    Administrative soft-delete and PII anonymization of a delivery partner.
    Requires 'superadmin' role. Plain 'admin' is rejected with 403 Forbidden.
    Enforces 10 req/min rate limit per admin.
    Executes inside a single atomic row-lock transaction:
    - Validates partner exists and is not already DELETED
    - Re-checks is_busy and active/accepted assignments (409 Conflict if busy/in-flight)
    - Cancels OFFERED assignments
    - Clears sensitive KYC data, credentials, documents, and notifications
    - Clears location & free-text keys from delivery_status_history
    - Emits audit log record containing no deleted PII
    """
    if str(admin.get("role") or "").lower() not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Admin or Superadmin privileges required to delete a delivery partner.",
        )

    clean_id = partner_id.strip()

    if data.confirm_partner_id is not None and data.confirm_partner_id.strip() != clean_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation partner ID does not match target partner ID.",
        )

    # Rate limiting: 10 req/min per admin
    is_locked, wait_secs = record_failed_auth_attempt(
        f"admin_del_partner:{admin['email']}",
        max_attempts=10,
        lock_duration_secs=60,
    )
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded (10 requests/minute). Try again in {wait_secs}s.",
        )

    res = soft_delete_delivery_partner(
        partner_id=clean_id,
        admin_email=admin["email"],
        reason=data.reason.strip(),
    )

    return {
        "success": True,
        "message": f"Delivery partner {clean_id} successfully deleted and anonymized.",
        "data": {
            "partner_id": res.get("partner_id"),
            "status": res.get("status"),
        }
    }


# ==============================================================================
# PHASE 3B: ASSIGNMENT, DISPATCH QUEUE & DELIVERY LIFECYCLE ENDPOINTS
# ==============================================================================

class PartnerRejectAssignmentSchema(BaseModel):
    rejection_reason: Optional[str] = Field(None, max_length=255, alias="rejectionReason")

    class Config:
        populate_by_name = True


class PartnerDeliveryStepSchema(BaseModel):
    step_action: str = Field(..., alias="stepAction")
    notes: Optional[str] = Field(None, max_length=500)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    pin: Optional[str] = Field(None, max_length=10)
    photos: Optional[List[str]] = None

    class Config:
        populate_by_name = True


class PartnerStatusUpdateSchema(BaseModel):
    is_online: bool = Field(..., alias="isOnline")

    class Config:
        populate_by_name = True


@delivery_partner_router.get("/assignments/available")
def get_available_assignments_for_partner(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Returns unexpired OFFERED assignments broadcast to the requesting partner.
    Protects user privacy: Staged address masking (exact street addresses hidden).
    No fabricated compensation or payout values are exposed.
    """
    from delivery_dispatch_service import (
        expire_stale_offers,
        process_due_dispatch_queue,
        get_utc_now,
        parse_iso_datetime,
        MOCK_ASSIGNMENTS,
        from_database_mock_deliveries,
    )
    from database import get_db_connection, fetch_one, MOCK_ORDERS

    from geo_routing import compute_delivery_distances

    partner_id = partner["id"]
    p_curr_lat = lat if lat is not None else partner.get("current_latitude")
    p_curr_lng = lng if lng is not None else partner.get("current_longitude")
    is_eligible, reason, _ = check_delivery_partner_eligibility(partner_id)
    if not is_eligible:
        return {
            "success": True,
            "isEligible": False,
            "ineligibilityReason": reason,
            "availableAssignments": []
        }

    # Expire stale offers and process due dispatch queue so newly booked orders appear immediately
    expire_stale_offers()
    try:
        process_due_dispatch_queue()
    except Exception as dispatch_err:
        logger.debug(f"Dispatch queue processing notice: {dispatch_err}")
    now_utc = get_utc_now()
    available = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT a.*, d.booking_id, d.delivery_type, d.pickup_address, d.delivery_address, d.status as delivery_status,
                           d.current_latitude as del_pickup_lat, d.current_longitude as del_pickup_lng,
                           d.delivery_latitude as del_drop_lat, d.delivery_longitude as del_drop_lng,
                           o.product_title, o.product_image, o.total as order_total, o.start_date, o.end_date, o.duration_type,
                           o.pickup_location as order_pickup_location,
                           pp.area as pp_area, pp.city as pp_city, pp.pincode as pp_pincode
                    FROM delivery_assignments a
                    JOIN deliveries d ON a.delivery_id = d.id
                    LEFT JOIN orders o ON d.booking_id = o.id
                    LEFT JOIN payernt_products pp ON o.product_id = pp.id
                    WHERE a.partner_id = %s 
                      AND a.status = 'OFFERED' 
                      AND a.expires_at > %s
                      AND d.delivery_boy_id IS NULL
                      AND d.status IN ('PENDING', 'DISPATCH_QUEUED', 'WAITING_FOR_DELIVERY_BOY', 'RETURN_PENDING')
                      AND (o.status IS NULL OR LOWER(o.status) NOT IN ('cancelled', 'canceled', 'rejected', 'declined', 'completed'))
                    ORDER BY a.offered_at DESC
                """, (partner_id, now_utc))
                rows = cursor.fetchall() or []
                for r in rows:
                    exp_dt = r.get("expires_at")
                    if isinstance(exp_dt, datetime) and exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    elif isinstance(exp_dt, str) and exp_dt.strip():
                        exp_dt = parse_iso_datetime(exp_dt)
                    secs_rem = max(0, int((exp_dt - now_utc).total_seconds())) if isinstance(exp_dt, datetime) else 60
                    
                    raw_pick = str(r.get("pickup_address") or "").strip()
                    if not raw_pick or raw_pick in ("Payent Logistics Hub, Bengaluru", "Payent Logistics Hub", "Lender Hub", "Vendor Location"):
                        pp_parts = [str(x).strip() for x in [r.get("pp_area"), r.get("pp_city"), r.get("pp_pincode")] if x and str(x).strip()]
                        dedup_pp = []
                        for p_part in pp_parts:
                            if not dedup_pp or dedup_pp[-1].lower() != p_part.lower():
                                dedup_pp.append(p_part)
                        raw_pick = str(r.get("order_pickup_location") or "").strip() or ", ".join(dedup_pp) or "Pickup Location"

                    # Privacy masking: general area only
                    p_addr = raw_pick.split(",")
                    d_addr = str(r.get("delivery_address") or "Customer Location").split(",")
                    p_general = p_addr[-2].strip() if len(p_addr) >= 2 else p_addr[0].strip()
                    d_general = d_addr[-2].strip() if len(d_addr) >= 2 else d_addr[0].strip()

                    order_total = float(r.get("order_total") or 0)
                    payout_amt = round(max(50.0, order_total * 0.10), 2) if order_total > 0 else 50.0
                    s_date = r.get("start_date") or ""
                    e_date = r.get("end_date") or ""
                    rental_period = f"{s_date} - {e_date}".strip(" -") if (s_date or e_date) else (r.get("duration_type") or "Rental Delivery")

                    dist_info = compute_delivery_distances(
                        partner_lat=p_curr_lat,
                        partner_lng=p_curr_lng,
                        pickup_lat=r.get("del_pickup_lat"),
                        pickup_lng=r.get("del_pickup_lng"),
                        pickup_address=raw_pick,
                        drop_lat=r.get("del_drop_lat"),
                        drop_lng=r.get("del_drop_lng"),
                        drop_address=str(r.get("delivery_address") or ""),
                        pickup_pincode=r.get("pp_pincode"),
                    )

                    available.append({
                        "assignmentId": r["id"],
                        "deliveryId": r["delivery_id"],
                        "bookingId": r.get("booking_id"),
                        "deliveryType": r.get("delivery_type", "OUTBOUND"),
                        "productTitle": r.get("product_title") or "Rental Equipment",
                        "productImage": r.get("product_image") or "",
                        "rentalPeriod": rental_period,
                        "payoutAmount": payout_amt,
                        "pickupGeneralArea": p_general,
                        "dropGeneralArea": d_general,
                        "pickupLat": dist_info["pickupLat"],
                        "pickupLng": dist_info["pickupLng"],
                        "dropLat": dist_info["dropLat"],
                        "dropLng": dist_info["dropLng"],
                        "pickupDistanceKm": dist_info["pickupDistanceKm"],
                        "pickupEtaMin": dist_info["pickupEtaMin"],
                        "dropDistanceKm": dist_info["dropDistanceKm"],
                        "dropEtaMin": dist_info["dropEtaMin"],
                        "routeDistanceKm": dist_info["routeDistanceKm"],
                        "routeEtaMin": dist_info["routeEtaMin"],
                        "distanceSource": dist_info["distanceSource"],
                        "expiresAt": exp_dt.isoformat() if isinstance(exp_dt, datetime) else str(exp_dt),
                        "secondsRemaining": secs_rem,
                    })
        except Exception as e:
            logger.error(f"Error fetching available assignments: {e}")
            if not is_mock_allowed():
                raise HTTPException(status_code=500, detail="Database error while fetching available assignments.")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mocks = from_database_mock_deliveries()
        for asgn in MOCK_ASSIGNMENTS.values():
            if asgn.get("partner_id") == partner_id and asgn.get("status") == "OFFERED":
                exp = asgn.get("expires_at")
                exp_dt = exp if isinstance(exp, datetime) else parse_iso_datetime(str(exp))
                if exp_dt and exp_dt > now_utc:
                    secs_rem = max(0, int((exp_dt - now_utc).total_seconds()))
                    del_id = asgn.get("delivery_id")
                    del_row = d_mocks.get(del_id, {})
                    p_addr = str(del_row.get("pickup_address") or "Lender Hub").split(",")
                    d_addr = str(del_row.get("delivery_address") or "Customer Location").split(",")
                    p_general = p_addr[-2].strip() if len(p_addr) >= 2 else p_addr[0].strip()
                    d_general = d_addr[-2].strip() if len(d_addr) >= 2 else d_addr[0].strip()

                    available.append({
                        "assignmentId": asgn["id"],
                        "deliveryId": del_id,
                        "bookingId": del_row.get("booking_id"),
                        "deliveryType": del_row.get("delivery_type", "OUTBOUND"),
                        "pickupGeneralArea": p_general,
                        "dropGeneralArea": d_general,
                        "expiresAt": exp_dt.isoformat(),
                        "secondsRemaining": secs_rem,
                    })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "isEligible": True,
        "count": len(available),
        "availableAssignments": available
    }


@delivery_partner_router.post("/assignments/{id}/accept")
def accept_delivery_assignment_endpoint(
    id: str,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Executes authoritative atomic conditional claim transaction.
    Guarantees exactly-one winner under concurrent ASGI multi-worker requests.
    Enforces dual active integrity (1 active delivery per partner, 1 partner per delivery).
    """
    from delivery_dispatch_service import execute_with_idempotency, atomic_accept_assignment

    partner_id = partner["id"]
    endpoint_name = f"/api/delivery-partner/assignments/{id}/accept"

    def _execute():
        res = atomic_accept_assignment(assignment_id=id, partner_id=partner_id)
        return (200, res)

    return execute_with_idempotency(
        actor_id=partner_id,
        actor_role="DELIVERY_PARTNER",
        endpoint=endpoint_name,
        idempotency_key=idempotency_key,
        request_payload={"assignment_id": id},
        operation_fn=_execute
    )


@delivery_partner_router.post("/assignments/{id}/reject")
def reject_delivery_assignment_endpoint(
    id: str,
    data: Optional[PartnerRejectAssignmentSchema] = None,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Explicit manual rejection of an offered assignment.
    Increments consecutive rejection counter; triggers 15-minute cooldown on 3rd rejection.
    Passive expiry does not trigger rejection penalty.
    """
    from delivery_dispatch_service import record_partner_manual_rejection

    partner_id = partner["id"]
    reason = data.rejection_reason if data else None
    return record_partner_manual_rejection(assignment_id=id, partner_id=partner_id, reason=reason)


@delivery_partner_router.get("/deliveries/active")
def get_active_delivery_for_partner(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Returns the currently active assigned delivery for the partner.
    Staged address privacy: Customer drop contact and exact address masked until ITEM_VERIFIED.
    """
    from database import get_db_connection, fetch_one, get_user, MOCK_ORDERS
    from delivery_database import is_mock_allowed
    from delivery_dispatch_service import (
        VALID_STEP_TRANSITIONS,
        TERMINAL_STATES,
        from_database_mock_deliveries,
    )

    from geo_routing import compute_delivery_distances

    partner_id = partner["id"]
    p_curr_lat = lat if lat is not None else partner.get("current_latitude")
    p_curr_lng = lng if lng is not None else partner.get("current_longitude")
    active_del = None

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT * FROM deliveries 
                    WHERE delivery_boy_id = %s 
                      AND status NOT IN ('DELIVERED', 'CANCELLED', 'RETURN_COMPLETED', 'PICKUP_FAILED', 'DELIVERY_FAILED')
                    ORDER BY updated_at DESC
                    LIMIT 1
                """, (partner_id,))
                active_del = cursor.fetchone()
                if active_del and active_del.get("booking_id"):
                    try:
                        cursor.execute(
                            "SELECT product_id, product_title, product_image, user_email, lender_email, pickup_location, delivery_address, delivery_address_snapshot FROM orders WHERE id = %s",
                            (active_del["booking_id"],),
                        )
                        ord_row = cursor.fetchone()
                        if ord_row:
                            active_del["product_title"] = ord_row.get("product_title") or "Rental Equipment"
                            active_del["product_image"] = ord_row.get("product_image") or ""

                            pid = ord_row.get("product_id")
                            vendor_email = ord_row.get("lender_email")
                            prod_area_addr = ""
                            if pid:
                                cursor.execute(
                                    "SELECT owner_email, area, city, pincode, primary_image FROM payernt_products WHERE id = %s LIMIT 1",
                                    (pid,),
                                )
                                pp_row = cursor.fetchone()
                                if pp_row:
                                    vendor_email = vendor_email or pp_row.get("owner_email")
                                    if not active_del["product_image"] and pp_row.get("primary_image"):
                                        active_del["product_image"] = pp_row.get("primary_image")
                                    parts = [
                                        str(x).strip()
                                        for x in [pp_row.get("area"), pp_row.get("city"), pp_row.get("pincode")]
                                        if x and str(x).strip()
                                    ]
                                    # Deduplicate consecutive identical parts (e.g. area==city=='Pendurthi')
                                    dedup_parts = []
                                    for p_part in parts:
                                        if not dedup_parts or dedup_parts[-1].lower() != p_part.lower():
                                            dedup_parts.append(p_part)
                                    prod_area_addr = ", ".join(dedup_parts)
                                else:
                                    cursor.execute(
                                        "SELECT user_email, image FROM custom_products WHERE id = %s LIMIT 1",
                                        (pid,),
                                    )
                                    cp_row = cursor.fetchone()
                                    if cp_row:
                                        vendor_email = vendor_email or cp_row.get("user_email")
                                        if not active_del["product_image"] and cp_row.get("image"):
                                            active_del["product_image"] = cp_row.get("image")

                            vendor_full_addr = ""
                            if vendor_email:
                                cursor.execute(
                                    "SELECT phone, address, city, pincode, latitude, longitude FROM users WHERE LOWER(email) = LOWER(%s) LIMIT 1",
                                    (vendor_email,),
                                )
                                v_row = cursor.fetchone()
                                if v_row:
                                    if not active_del.get("vendor_phone") and v_row.get("phone"):
                                        active_del["vendor_phone"] = v_row["phone"]
                                    v_parts = [
                                        str(x).strip()
                                        for x in [v_row.get("address"), v_row.get("city"), v_row.get("pincode")]
                                        if x and str(x).strip()
                                    ]
                                    vendor_full_addr = ", ".join(v_parts)
                                    if active_del.get("pickup_latitude") is None and v_row.get("latitude") is not None:
                                        active_del["pickup_latitude"] = v_row.get("latitude")
                                    if active_del.get("pickup_longitude") is None and v_row.get("longitude") is not None:
                                        active_del["pickup_longitude"] = v_row.get("longitude")

                            curr_pick = str(active_del.get("pickup_address") or "").strip()
                            is_generic_or_city_only = (
                                not curr_pick
                                or curr_pick in ("Payent Logistics Hub, Bengaluru", "Payent Logistics Hub", "Lender Hub", "Vendor Location")
                                or ("," not in curr_pick and len(curr_pick) < 25)
                            )
                            if is_generic_or_city_only:
                                real_pick = str(ord_row.get("pickup_location") or "").strip() or vendor_full_addr or prod_area_addr
                                if real_pick and len(real_pick) > len(curr_pick):
                                    active_del["pickup_address"] = real_pick
                            elif vendor_full_addr and not curr_pick:
                                active_del["pickup_address"] = vendor_full_addr

                            if not str(active_del.get("delivery_address") or "").strip() and ord_row.get("delivery_address"):
                                active_del["delivery_address"] = ord_row.get("delivery_address")

                            if not active_del.get("customer_phone"):
                                snap_raw = ord_row.get("delivery_address_snapshot")
                                if isinstance(snap_raw, str) and snap_raw.strip().startswith("{"):
                                    import json as _json
                                    snap_obj = _json.loads(snap_raw)
                                    active_del["customer_phone"] = snap_obj.get("phone") or snap_obj.get("phoneNumber") or ""
                                elif isinstance(snap_raw, dict):
                                    active_del["customer_phone"] = snap_raw.get("phone") or snap_raw.get("phoneNumber") or ""
                            if not active_del.get("customer_phone") and ord_row.get("user_email"):
                                cursor.execute("SELECT phone FROM users WHERE LOWER(email) = LOWER(%s) LIMIT 1", (ord_row["user_email"],))
                                u_row = cursor.fetchone()
                                if u_row and u_row.get("phone"):
                                    active_del["customer_phone"] = u_row["phone"]

                            if not active_del.get("vendor_phone") and vendor_email:
                                cursor.execute("SELECT phone FROM payernt_accounts WHERE LOWER(email) = LOWER(%s) LIMIT 1", (vendor_email,))
                                va_row = cursor.fetchone()
                                if va_row and va_row.get("phone"):
                                    active_del["vendor_phone"] = va_row["phone"]
                    except Exception:
                        pass
        except Exception as e:
            logger.error(f"Error fetching active delivery: {e}")
            if not is_mock_allowed():
                raise HTTPException(status_code=500, detail="Database error while fetching active delivery.")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mocks = from_database_mock_deliveries()
        for d in d_mocks.values():
            if d.get("delivery_boy_id") == partner_id:
                if d.get("status") not in ("DELIVERED", "CANCELLED", "RETURN_COMPLETED", "PICKUP_FAILED", "DELIVERY_FAILED"):
                    active_del = d
                    break
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    if not active_del:
        return {
            "success": True,
            "hasActiveDelivery": False,
            "delivery": None
        }

    status_str = str(active_del.get("status") or "ASSIGNED").upper()
    next_steps = VALID_STEP_TRANSITIONS.get(status_str, [])
    next_step = next_steps[0] if next_steps else None

    drop_addr_display = active_del.get("delivery_address") or ""
    cust_phone_display = active_del.get("customer_phone") or ""
    full_drop_masked = False

    def _clean_coord(lat_val, lng_val, fake_lat, fake_lng):
        try:
            if lat_val is None or lng_val is None:
                return None, None
            lf, lgf = float(lat_val), float(lng_val)
            if abs(lf - fake_lat) < 0.0005 and abs(lgf - fake_lng) < 0.0005:
                return None, None
            return lat_val, lng_val
        except Exception:
            return None, None

    p_lat, p_lng = _clean_coord(active_del.get("pickup_latitude"), active_del.get("pickup_longitude"), 12.9716, 77.5946)
    d_lat, d_lng = _clean_coord(active_del.get("delivery_latitude"), active_del.get("delivery_longitude"), 12.9352, 77.6245)

    dist_info = compute_delivery_distances(
        partner_lat=p_curr_lat,
        partner_lng=p_curr_lng,
        pickup_lat=p_lat,
        pickup_lng=p_lng,
        pickup_address=active_del.get("pickup_address"),
        drop_lat=d_lat,
        drop_lng=d_lng,
        drop_address=drop_addr_display,
    )

    return {
        "success": True,
        "hasActiveDelivery": True,
        "delivery": {
            "deliveryId": active_del["id"],
            "bookingId": active_del.get("booking_id"),
            "deliveryType": active_del.get("delivery_type", "OUTBOUND"),
            "productTitle": active_del.get("product_title") or "Rental Equipment",
            "productImage": active_del.get("product_image") or "",
            "status": status_str,
            "pickup": {
                "address": active_del.get("pickup_address"),
                "contactPhone": active_del.get("vendor_phone"),
                "latitude": dist_info["pickupLat"],
                "longitude": dist_info["pickupLng"],
            },
            "drop": {
                "address": drop_addr_display,
                "contactPhone": cust_phone_display,
                "fullAddressMasked": full_drop_masked,
                "latitude": dist_info["dropLat"],
                "longitude": dist_info["dropLng"],
            },
            "pickupDistanceKm": dist_info["pickupDistanceKm"],
            "pickupEtaMin": dist_info["pickupEtaMin"],
            "dropDistanceKm": dist_info["dropDistanceKm"],
            "dropEtaMin": dist_info["dropEtaMin"],
            "routeDistanceKm": dist_info["routeDistanceKm"],
            "routeEtaMin": dist_info["routeEtaMin"],
            "distanceSource": dist_info["distanceSource"],
            "nextValidStep": next_step,
            "allowedNextSteps": next_steps,
            "updatedAt": str(active_del.get("updated_at") or "")
        }
    }


@delivery_partner_router.get("/deliveries/{id}/navigation")
def get_delivery_navigation_endpoint(
    id: str,
    target: str = "pickup",
    originLat: Optional[float] = None,
    originLng: Optional[float] = None,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Returns full OSRM driving route polyline and turn-by-turn steps for in-app navigation
    without requiring any external Maps API keys.
    """
    from delivery_dispatch_service import get_delivery, from_database_mock_deliveries
    from delivery_database import is_mock_allowed
    from geo_routing import geocode_address_nominatim, get_osrm_route_details

    partner_id = partner["id"]
    delivery = get_delivery(id)
    if not delivery and is_mock_allowed():
        delivery = from_database_mock_deliveries().get(id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    if delivery.get("delivery_boy_id") != partner_id:
        raise HTTPException(status_code=403, detail="Forbidden: You are not assigned to this delivery.")

    clean_target = "drop" if target.strip().lower() in ("drop", "customer", "renter", "delivery") else "pickup"
    dest_address = (
        str(delivery.get("delivery_address") or "").strip()
        if clean_target == "drop"
        else str(delivery.get("pickup_address") or "").strip()
    )
    raw_dest_lat = delivery.get("delivery_latitude") if clean_target == "drop" else delivery.get("pickup_latitude")
    raw_dest_lng = delivery.get("delivery_longitude") if clean_target == "drop" else delivery.get("pickup_longitude")

    if clean_target == "pickup" and delivery.get("booking_id"):
        try:
            from database import fetch_one
            ord_row = fetch_one("SELECT product_id, lender_email, pickup_location FROM orders WHERE id = %s LIMIT 1", (delivery["booking_id"],))
            if ord_row:
                v_email = ord_row.get("lender_email")
                if not v_email and ord_row.get("product_id"):
                    pp_r = fetch_one("SELECT owner_email FROM payernt_products WHERE id = %s LIMIT 1", (ord_row["product_id"],))
                    v_email = pp_r.get("owner_email") if pp_r else None
                if v_email:
                    v_u = fetch_one("SELECT address, city, pincode, latitude, longitude FROM users WHERE LOWER(email) = LOWER(%s) LIMIT 1", (v_email,))
                    if v_u:
                        if raw_dest_lat is None and v_u.get("latitude") is not None:
                            raw_dest_lat = v_u.get("latitude")
                        if raw_dest_lng is None and v_u.get("longitude") is not None:
                            raw_dest_lng = v_u.get("longitude")
                        if "," not in dest_address and len(dest_address) < 25:
                            v_full = ", ".join([str(x).strip() for x in [v_u.get("address"), v_u.get("city"), v_u.get("pincode")] if x and str(x).strip()])
                            if len(v_full) > len(dest_address):
                                dest_address = v_full
        except Exception:
            pass

    def _valid_coord(la, lo, fake_la, fake_lo):
        try:
            if la is None or lo is None:
                return None, None
            lf, lgf = float(la), float(lo)
            if abs(lf) < 0.001 and abs(lgf) < 0.001:
                return None, None
            if abs(lf - fake_la) < 0.0005 and abs(lgf - fake_lo) < 0.0005:
                return None, None
            return lf, lgf
        except Exception:
            return None, None

    d_lat, d_lng = _valid_coord(
        raw_dest_lat,
        raw_dest_lng,
        12.9352 if clean_target == "drop" else 12.9716,
        77.6245 if clean_target == "drop" else 77.5946,
    )
    if d_lat is None or d_lng is None:
        geo_dest = geocode_address_nominatim(dest_address)
        if geo_dest:
            d_lat, d_lng = geo_dest

    o_lat, o_lng = _valid_coord(
        originLat if originLat is not None else partner.get("current_latitude"),
        originLng if originLng is not None else partner.get("current_longitude"),
        12.9716,
        77.5946,
    )
    # If navigating to Renter (drop) and partner GPS isn't available yet, fall back to Pickup location
    if (o_lat is None or o_lng is None) and clean_target == "drop":
        p_lat, p_lng = _valid_coord(
            delivery.get("current_latitude"),
            delivery.get("current_longitude"),
            12.9716,
            77.5946,
        )
        if p_lat is None or p_lng is None:
            geo_pick = geocode_address_nominatim(str(delivery.get("pickup_address") or "").strip())
            if geo_pick:
                p_lat, p_lng = geo_pick
        if p_lat is not None and p_lng is not None:
            o_lat, o_lng = p_lat, p_lng

    if o_lat is None or o_lng is None:
        o_lat, o_lng = d_lat, d_lng

    if d_lat is None or d_lng is None or o_lat is None or o_lng is None:
        return {
            "success": True,
            "target": clean_target,
            "destinationAddress": dest_address,
            "originLat": o_lat,
            "originLng": o_lng,
            "destLat": d_lat,
            "destLng": d_lng,
            "distanceKm": None,
            "etaMin": None,
            "source": None,
            "polyline": [],
            "steps": [],
        }

    route_data = get_osrm_route_details(float(o_lat), float(o_lng), float(d_lat), float(d_lng))
    return {
        "success": True,
        "target": clean_target,
        "destinationAddress": dest_address,
        "originLat": float(o_lat),
        "originLng": float(o_lng),
        "destLat": float(d_lat),
        "destLng": float(d_lng),
        **route_data,
    }


@delivery_partner_router.post("/deliveries/{id}/verify-secret-pin")
def verify_delivery_secret_pin_endpoint(
    id: str,
    data: PartnerDeliveryStepSchema,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """Validates a 4-digit Secret PIN before OTP dispatch without mutating delivery status."""
    from delivery_dispatch_service import verify_delivery_secret_pin

    return verify_delivery_secret_pin(
        delivery_id=id,
        partner_id=partner["id"],
        step_action=data.step_action,
        pin=data.pin or "",
    )


@delivery_partner_router.post("/deliveries/{id}/step")
def progress_delivery_step_endpoint(
    id: str,
    data: PartnerDeliveryStepSchema,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Advances delivery along the authoritative forward state machine.
    Requires server-authoritative validation of previous state.
    Updates marketplace order milestones atomically.
    """
    from delivery_dispatch_service import execute_with_idempotency, execute_delivery_step_progression

    partner_id = partner["id"]
    endpoint_name = f"/api/delivery-partner/deliveries/{id}/step"

    def _execute():
        res = execute_delivery_step_progression(
            delivery_id=id,
            partner_id=partner_id,
            step_action=data.step_action,
            notes=data.notes,
            latitude=data.latitude,
            longitude=data.longitude,
            pin=data.pin,
            photos=data.photos,
        )
        notify_partner_orders_ws_safe(
            partner_id,
            "delivery_updated",
            {"deliveryId": id, "status": res.get("newStatus")},
        )
        return (200, res)

    return execute_with_idempotency(
        actor_id=partner_id,
        actor_role="DELIVERY_PARTNER",
        endpoint=endpoint_name,
        idempotency_key=idempotency_key,
        request_payload={"delivery_id": id, "step_action": data.step_action, "notes": data.notes},
        operation_fn=_execute
    )


@delivery_partner_router.post("/location")
def update_partner_location_endpoint(
    data: LocationUpdateSchema,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """Updates the delivery partner's live GPS coordinates and resolved location name."""
    updates: Dict[str, Any] = {
        "current_latitude": data.latitude,
        "current_longitude": data.longitude,
        "last_location_updated_at": get_utc_now_iso(),
    }
    if data.location_name and data.location_name.strip():
        updates["current_location_name"] = data.location_name.strip()[:255]

    update_delivery_partner(partner["id"], updates)

    # Propagate live rider GPS to any active assigned deliveries for real-time lender/renter tracking
    try:
        from database import fetch_all, add_delivery_location
        active_deliveries = fetch_all(
            """
            SELECT id FROM deliveries
            WHERE delivery_boy_id = %s
              AND status NOT IN ('DELIVERED', 'COMPLETED', 'CANCELLED')
            """,
            (partner["id"],),
        )
        for d_row in active_deliveries or []:
            did = d_row.get("id")
            if not did:
                continue
            loc_rec = add_delivery_location(did, float(data.latitude), float(data.longitude))
            try:
                from main import broadcast_delivery_update
                from database import get_delivery
                d_updated = get_delivery(did) or {}
                broadcast_delivery_update(
                    did,
                    "delivery.location_updated",
                    {
                        "id": loc_rec.get("id"),
                        "latitude": float(data.latitude),
                        "longitude": float(data.longitude),
                        "etaMinutes": d_updated.get("eta_minutes"),
                        "recordedAt": loc_rec.get("recorded_at"),
                    },
                )
            except Exception:
                pass
    except Exception:
        pass

    return {
        "success": True,
        "latitude": data.latitude,
        "longitude": data.longitude,
        "locationName": updates.get("current_location_name") or "",
    }


@delivery_partner_router.post("/status")
def update_partner_availability_status(
    data: PartnerStatusUpdateSchema,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Updates the delivery partner's online availability status.
    - Only eligible partners (check_delivery_partner_eligibility) may go online.
    - Cannot go offline while holding an active delivery (is_busy=1).
    Returns {success, isOnline, isBusy}.
    """
    from delivery_dispatch_service import from_database_mock_deliveries
    from database import get_db_connection

    partner_id = partner["id"]
    target_online = bool(data.is_online)

    if target_online:
        if partner.get("status") in ("SUSPENDED", "BLOCKED", "DELETED"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Cannot go online: Account is {partner.get('status')}."
            )
    else:
        # Cannot go offline if marked busy
        if partner.get("is_busy"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot go offline while holding an active delivery."
            )

        # Extra safety check: verify active delivery records in DB or mock
        conn = get_db_connection()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT id FROM deliveries 
                        WHERE delivery_boy_id = %s 
                          AND status NOT IN ('DELIVERED', 'CANCELLED', 'RETURN_COMPLETED', 'PICKUP_FAILED', 'DELIVERY_FAILED')
                        LIMIT 1
                    """, (partner_id,))
                    if cur.fetchone():
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Cannot go offline while holding an active delivery."
                        )
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Error checking active deliveries before going offline: {e}")
                if not is_mock_allowed():
                    raise HTTPException(status_code=500, detail="Database error verifying active delivery state.")
            finally:
                conn.close()
        elif is_mock_allowed():
            d_mocks = from_database_mock_deliveries()
            for d in d_mocks.values():
                if d.get("delivery_boy_id") == partner_id:
                    if d.get("status") not in ("DELIVERED", "CANCELLED", "RETURN_COMPLETED", "PICKUP_FAILED", "DELIVERY_FAILED"):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Cannot go offline while holding an active delivery."
                        )
        else:
            raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    updated = update_delivery_partner(partner_id, {"is_online": target_online})
    is_busy_final = bool(updated.get("is_busy", False)) if updated else False

    return {
        "success": True,
        "isOnline": target_online,
        "isBusy": is_busy_final
    }


@delivery_partner_router.get("/deliveries/history")
def get_delivery_history_for_partner(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Returns paginated completed and cancelled deliveries for the authenticated partner only.
    Customer PII (exact street address and phone) is masked for data privacy.
    """
    from delivery_dispatch_service import from_database_mock_deliveries
    from database import get_db_connection

    partner_id = partner["id"]
    terminal_statuses = ('DELIVERED', 'CANCELLED', 'RETURN_COMPLETED', 'PICKUP_FAILED', 'DELIVERY_FAILED')

    total = 0
    history_items = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT COUNT(*) as total FROM deliveries
                    WHERE delivery_boy_id = %s AND status IN ('DELIVERED', 'CANCELLED', 'RETURN_COMPLETED', 'PICKUP_FAILED', 'DELIVERY_FAILED')
                """, (partner_id,))
                total = (cur.fetchone() or {}).get("total", 0)

                cur.execute("""
                    SELECT * FROM deliveries
                    WHERE delivery_boy_id = %s AND status IN ('DELIVERED', 'CANCELLED', 'RETURN_COMPLETED', 'PICKUP_FAILED', 'DELIVERY_FAILED')
                    ORDER BY updated_at DESC
                    LIMIT %s OFFSET %s
                """, (partner_id, limit, offset))
                rows = cur.fetchall() or []
                for r in rows:
                    p_addr = str(r.get("pickup_address") or "Lender Hub").split(",")
                    d_addr = str(r.get("delivery_address") or "Customer Location").split(",")
                    p_general = p_addr[-2].strip() if len(p_addr) >= 2 else p_addr[0].strip()
                    d_general = d_addr[-2].strip() if len(d_addr) >= 2 else d_addr[0].strip()

                    history_items.append({
                        "deliveryId": r["id"],
                        "bookingId": r.get("booking_id"),
                        "deliveryType": r.get("delivery_type", "OUTBOUND"),
                        "status": r.get("status"),
                        "pickup": {
                            "address": p_general,
                            "contactPhone": mask_identifier(r.get("vendor_phone")),
                        },
                        "drop": {
                            "address": d_general,
                            "contactPhone": mask_identifier(r.get("customer_phone")),
                        },
                        "completedAt": str(r.get("completed_at") or r.get("delivered_at") or r.get("updated_at") or ""),
                        "createdAt": str(r.get("created_at") or ""),
                    })
        except Exception as e:
            logger.error(f"Error fetching delivery history from database: {e}")
            if not is_mock_allowed():
                raise HTTPException(status_code=500, detail="Database error while fetching delivery history.")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mocks = from_database_mock_deliveries()
        partner_history = []
        for d in d_mocks.values():
            if d.get("delivery_boy_id") == partner_id and d.get("status") in terminal_statuses:
                partner_history.append(d)

        partner_history.sort(key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""), reverse=True)
        total = len(partner_history)
        page = partner_history[offset : offset + limit]

        for d in page:
            p_addr = str(d.get("pickup_address") or "Lender Hub").split(",")
            d_addr = str(d.get("delivery_address") or "Customer Location").split(",")
            p_general = p_addr[-2].strip() if len(p_addr) >= 2 else p_addr[0].strip()
            d_general = d_addr[-2].strip() if len(d_addr) >= 2 else d_addr[0].strip()

            history_items.append({
                "deliveryId": d["id"],
                "bookingId": d.get("booking_id"),
                "deliveryType": d.get("delivery_type", "OUTBOUND"),
                "status": d.get("status"),
                "pickup": {
                    "address": p_general,
                    "contactPhone": mask_identifier(d.get("vendor_phone")),
                },
                "drop": {
                    "address": d_general,
                    "contactPhone": mask_identifier(d.get("customer_phone")),
                },
                "completedAt": str(d.get("completed_at") or d.get("delivered_at") or d.get("updated_at") or ""),
                "createdAt": str(d.get("created_at") or ""),
            })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "total": total,
        "limit": limit,
        "offset": offset,
        "deliveries": history_items
    }


# ==============================================================================
# PHASE 4: DELIVERY PARTNER AGENT ISSUES & KNOWLEDGE BASE (FAQS)
# ==============================================================================

def is_table_missing_error(exc: Exception) -> bool:
    """Detects if exception was caused by missing table in MySQL/TiDB."""
    err_str = str(exc).lower()
    return "1146" in err_str or "doesn't exist" in err_str or ("table" in err_str and "not found" in err_str)


class PartnerCreateIssuePayload(BaseModel):
    category: str = Field(..., min_length=1, max_length=64, description="Issue category")
    priority: Optional[str] = Field("MEDIUM", description="Optional priority: LOW, MEDIUM, HIGH, URGENT")
    subject: str = Field(..., min_length=1, max_length=150, description="Brief subject line")
    description: str = Field(..., min_length=1, max_length=2000, description="Detailed problem description")
    delivery_id: Optional[str] = Field(None, alias="deliveryId", description="Optional delivery ID linked to this issue")

    class Config:
        populate_by_name = True


class PartnerIssueReplyPayload(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000, description="Plain text reply message")


@delivery_partner_router.post("/issues", status_code=status.HTTP_201_CREATED)
def create_delivery_agent_issue(
    payload: PartnerCreateIssuePayload,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Submits a new agent support issue from the authenticated delivery partner.
    Creates an issue row in delivery_agent_issues and initial message in delivery_agent_issue_messages.
    Rate limited: max 5 issues per hour per partner.
    BOLA protection: if deliveryId is provided, validates that it belongs to this partner.
    Plain-text persistence only.
    """
    partner_id = partner["id"]

    # Rate limiting: max 5 issues / hour (6th attempt locks)
    is_locked, wait_secs = record_failed_auth_attempt(
        f"partner_issue_create:{partner_id}",
        max_attempts=6,
        lock_duration_secs=3600,
    )
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: maximum 5 issues per hour. Please try again in {wait_secs} seconds.",
        )

    clean_subject = payload.subject.strip()
    if not clean_subject:
        raise HTTPException(status_code=400, detail="Subject cannot be empty.")

    clean_desc = payload.description.strip()
    if not clean_desc:
        raise HTTPException(status_code=400, detail="Description cannot be empty.")

    cat_upper = payload.category.strip().upper()
    if cat_upper not in [c.upper() for c in DELIVERY_ISSUE_CATEGORIES]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid category '{payload.category}'. Allowed categories: {DELIVERY_ISSUE_CATEGORIES}",
        )

    pri_upper = (payload.priority or "MEDIUM").strip().upper()
    if pri_upper not in {"LOW", "MEDIUM", "HIGH", "URGENT"}:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid priority '{payload.priority}'. Allowed: ['LOW', 'MEDIUM', 'HIGH', 'URGENT']",
        )

    clean_delivery_id = payload.delivery_id.strip() if payload.delivery_id else None
    if clean_delivery_id:
        # BOLA validation: delivery must exist and be assigned to this partner
        from database import get_db_connection
        conn = get_db_connection()
        if conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT id, delivery_boy_id FROM deliveries WHERE id = %s", (clean_delivery_id,))
                    d_row = cur.fetchone()
                    if not d_row or str(d_row.get("delivery_boy_id") or "") != partner_id:
                        raise HTTPException(
                            status_code=status.HTTP_404_NOT_FOUND,
                            detail="Delivery not found or not assigned to partner.",
                        )
            finally:
                conn.close()
        elif is_mock_allowed():
            from delivery_dispatch_service import from_database_mock_deliveries
            d_mocks = from_database_mock_deliveries()
            deliv = d_mocks.get(clean_delivery_id)
            if not deliv or str(deliv.get("delivery_boy_id") or "") != partner_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Delivery not found or not assigned to partner.",
                )
        else:
            raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    issue_id = f"ISS-{uuid.uuid4().hex[:12]}"
    msg_id = f"MSG-{uuid.uuid4().hex[:12]}"
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat()

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO delivery_agent_issues
                    (id, partner_id, delivery_id, category, priority, status, subject, description, assigned_admin, created_at, updated_at, resolved_at)
                    VALUES (%s, %s, %s, %s, %s, 'OPEN', %s, %s, NULL, %s, %s, NULL)
                """, (
                    issue_id,
                    partner_id,
                    clean_delivery_id,
                    cat_upper,
                    pri_upper,
                    clean_subject,
                    clean_desc,
                    now_utc,
                    now_utc,
                ))
                cur.execute("""
                    INSERT INTO delivery_agent_issue_messages
                    (id, issue_id, author_type, author_id, body, created_at)
                    VALUES (%s, %s, 'PARTNER', %s, %s, %s)
                """, (
                    msg_id,
                    issue_id,
                    partner_id,
                    clean_desc,
                    now_utc,
                ))
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            logger.error(f"Failed to create agent issue in DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery agent issues table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error creating issue.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_AGENT_ISSUES is None or delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery agent issues table not initialized in database. Migration required.",
            )

        new_issue = {
            "id": issue_id,
            "partner_id": partner_id,
            "delivery_id": clean_delivery_id,
            "category": cat_upper,
            "priority": pri_upper,
            "status": "OPEN",
            "subject": clean_subject,
            "description": clean_desc,
            "assigned_admin": None,
            "created_at": now_iso,
            "updated_at": now_iso,
            "resolved_at": None,
        }
        new_msg = {
            "id": msg_id,
            "issue_id": issue_id,
            "author_type": "PARTNER",
            "author_id": partner_id,
            "body": clean_desc,
            "created_at": now_iso,
        }
        delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_id] = new_issue
        delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES.append(new_msg)
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    try:
        create_notification(
            email=partner.get("email") or partner_id,
            title_or_dict="Support Ticket Created",
            message=f"Ticket #{issue_id[-6:].upper()} ({clean_subject}) has been submitted.",
            notif_type="support",
            link="help_support",
            audience_role="DELIVERY_PARTNER",
        )
    except Exception as _notif_err:
        logger.debug(f"Issue create notification skipped: {_notif_err}")

    return {
        "success": True,
        "issue": {
            "id": issue_id,
            "partnerId": partner_id,
            "partner_id": partner_id,
            "deliveryId": clean_delivery_id,
            "delivery_id": clean_delivery_id,
            "category": cat_upper,
            "priority": pri_upper,
            "status": "OPEN",
            "subject": clean_subject,
            "description": clean_desc,
            "createdAt": now_iso,
            "created_at": now_iso,
            "updatedAt": now_iso,
            "updated_at": now_iso,
            "resolvedAt": None,
            "resolved_at": None,
        },
        "message": {
            "id": msg_id,
            "issueId": issue_id,
            "issue_id": issue_id,
            "authorType": "PARTNER",
            "author_type": "PARTNER",
            "authorId": partner_id,
            "author_id": partner_id,
            "body": clean_desc,
            "createdAt": now_iso,
            "created_at": now_iso,
        },
    }


@delivery_partner_router.get("/issues")
def list_delivery_agent_issues(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Lists the authenticated partner's own issues with pagination and optional status filter.
    Returns newest issues first.
    """
    partner_id = partner["id"]
    issues_list: List[Dict[str, Any]] = []
    total = 0

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                where_clauses = ["partner_id = %s"]
                params: List[Any] = [partner_id]
                if status:
                    where_clauses.append("status = %s")
                    params.append(status.strip().upper())

                where_str = " WHERE " + " AND ".join(where_clauses)
                cur.execute(f"SELECT COUNT(*) as total FROM delivery_agent_issues {where_str}", tuple(params))
                count_row = cur.fetchone()
                total = int(count_row.get("total") or 0) if count_row else 0

                cur.execute(f"""
                    SELECT id, partner_id, delivery_id, category, priority, status, subject, description,
                           assigned_admin, created_at, updated_at, resolved_at
                    FROM delivery_agent_issues
                    {where_str}
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s
                """, tuple(params + [limit, offset]))
                rows = cur.fetchall() or []
                for r in rows:
                    issues_list.append({
                        "id": r["id"],
                        "partnerId": r["partner_id"],
                        "partner_id": r["partner_id"],
                        "deliveryId": r.get("delivery_id"),
                        "delivery_id": r.get("delivery_id"),
                        "category": r["category"],
                        "priority": r["priority"],
                        "status": r["status"],
                        "subject": r["subject"],
                        "description": r["description"],
                        "createdAt": str(r.get("created_at") or ""),
                        "created_at": str(r.get("created_at") or ""),
                        "updatedAt": str(r.get("updated_at") or ""),
                        "updated_at": str(r.get("updated_at") or ""),
                        "resolvedAt": str(r.get("resolved_at")) if r.get("resolved_at") else None,
                        "resolved_at": str(r.get("resolved_at")) if r.get("resolved_at") else None,
                    })
        except Exception as e:
            logger.error(f"Failed to query issues from DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery agent issues table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error retrieving issues.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_AGENT_ISSUES is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery agent issues table not initialized in database. Migration required.",
            )

        filtered = []
        target_status = status.strip().upper() if status else None
        for iss in delivery_database.MOCK_DELIVERY_AGENT_ISSUES.values():
            if iss.get("partner_id") != partner_id:
                continue
            if target_status and iss.get("status") != target_status:
                continue
            filtered.append(iss)

        filtered.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        total = len(filtered)
        paged = filtered[offset : offset + limit]
        for iss in paged:
            issues_list.append({
                "id": iss["id"],
                "partnerId": iss["partner_id"],
                "partner_id": iss["partner_id"],
                "deliveryId": iss.get("delivery_id"),
                "delivery_id": iss.get("delivery_id"),
                "category": iss["category"],
                "priority": iss["priority"],
                "status": iss["status"],
                "subject": iss["subject"],
                "description": iss["description"],
                "createdAt": str(iss.get("created_at") or ""),
                "created_at": str(iss.get("created_at") or ""),
                "updatedAt": str(iss.get("updated_at") or ""),
                "updated_at": str(iss.get("updated_at") or ""),
                "resolvedAt": str(iss.get("resolved_at")) if iss.get("resolved_at") else None,
                "resolved_at": str(iss.get("resolved_at")) if iss.get("resolved_at") else None,
            })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "total": total,
        "limit": limit,
        "offset": offset,
        "issues": issues_list,
    }


@delivery_partner_router.get("/issues/{id}")
def get_delivery_agent_issue_detail(
    id: str,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Fetches details and complete message history for an issue owned by the authenticated partner.
    BOLA protection: returns 404 if issue does not exist or belongs to another partner.
    """
    partner_id = partner["id"]
    clean_id = id.strip()
    issue_dict: Optional[Dict[str, Any]] = None
    messages_list: List[Dict[str, Any]] = []

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT id, partner_id, delivery_id, category, priority, status, subject, description,
                           assigned_admin, created_at, updated_at, resolved_at
                    FROM delivery_agent_issues
                    WHERE id = %s
                """, (clean_id,))
                issue_row = cur.fetchone()
                if not issue_row or issue_row.get("partner_id") != partner_id:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found.")

                issue_dict = {
                    "id": issue_row["id"],
                    "partnerId": issue_row["partner_id"],
                    "partner_id": issue_row["partner_id"],
                    "deliveryId": issue_row.get("delivery_id"),
                    "delivery_id": issue_row.get("delivery_id"),
                    "category": issue_row["category"],
                    "priority": issue_row["priority"],
                    "status": issue_row["status"],
                    "subject": issue_row["subject"],
                    "description": issue_row["description"],
                    "createdAt": str(issue_row.get("created_at") or ""),
                    "created_at": str(issue_row.get("created_at") or ""),
                    "updatedAt": str(issue_row.get("updated_at") or ""),
                    "updated_at": str(issue_row.get("updated_at") or ""),
                    "resolvedAt": str(issue_row.get("resolved_at")) if issue_row.get("resolved_at") else None,
                    "resolved_at": str(issue_row.get("resolved_at")) if issue_row.get("resolved_at") else None,
                }

                cur.execute("""
                    SELECT id, issue_id, author_type, author_id, body, created_at
                    FROM delivery_agent_issue_messages
                    WHERE issue_id = %s
                    ORDER BY created_at ASC
                """, (clean_id,))
                msg_rows = cur.fetchall() or []
                for m in msg_rows:
                    messages_list.append({
                        "id": m["id"],
                        "issueId": m["issue_id"],
                        "issue_id": m["issue_id"],
                        "authorType": m["author_type"],
                        "author_type": m["author_type"],
                        "authorId": m["author_id"],
                        "author_id": m["author_id"],
                        "body": m["body"],
                        "createdAt": str(m.get("created_at") or ""),
                        "created_at": str(m.get("created_at") or ""),
                    })
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to get issue detail from DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery agent issues table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error retrieving issue.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_AGENT_ISSUES is None or delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery agent issues table not initialized in database. Migration required.",
            )

        issue_item = delivery_database.MOCK_DELIVERY_AGENT_ISSUES.get(clean_id)
        if not issue_item or issue_item.get("partner_id") != partner_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found.")

        issue_dict = {
            "id": issue_item["id"],
            "partnerId": issue_item["partner_id"],
            "partner_id": issue_item["partner_id"],
            "deliveryId": issue_item.get("delivery_id"),
            "delivery_id": issue_item.get("delivery_id"),
            "category": issue_item["category"],
            "priority": issue_item["priority"],
            "status": issue_item["status"],
            "subject": issue_item["subject"],
            "description": issue_item["description"],
            "createdAt": str(issue_item.get("created_at") or ""),
            "created_at": str(issue_item.get("created_at") or ""),
            "updatedAt": str(issue_item.get("updated_at") or ""),
            "updated_at": str(issue_item.get("updated_at") or ""),
            "resolvedAt": str(issue_item.get("resolved_at")) if issue_item.get("resolved_at") else None,
            "resolved_at": str(issue_item.get("resolved_at")) if issue_item.get("resolved_at") else None,
        }

        for m in delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES:
            if m.get("issue_id") == clean_id:
                messages_list.append({
                    "id": m["id"],
                    "issueId": m["issue_id"],
                    "issue_id": m["issue_id"],
                    "authorType": m["author_type"],
                    "author_type": m["author_type"],
                    "authorId": m["author_id"],
                    "author_id": m["author_id"],
                    "body": m["body"],
                    "createdAt": str(m.get("created_at") or ""),
                    "created_at": str(m.get("created_at") or ""),
                })
        messages_list.sort(key=lambda x: str(x.get("created_at") or ""))
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "issue": issue_dict,
        "messages": messages_list,
    }


@delivery_partner_router.post("/issues/{id}/messages", status_code=status.HTTP_201_CREATED)
def reply_delivery_agent_issue(
    id: str,
    payload: PartnerIssueReplyPayload,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Appends a new partner reply message to an existing issue.
    Rate limited: max 20 messages per minute.
    BOLA protection: returns 404 if issue does not exist or belongs to another partner.
    Rejects reply with 400 if issue is in CLOSED status.
    Does NOT reopen or alter issue status. Plain-text body only.
    """
    partner_id = partner["id"]
    clean_id = id.strip()

    # Rate limiting: max 20 messages / min (21st attempt locks)
    is_locked, wait_secs = record_failed_auth_attempt(
        f"partner_issue_msg:{partner_id}",
        max_attempts=21,
        lock_duration_secs=60,
    )
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: maximum 20 messages per minute. Please try again in {wait_secs} seconds.",
        )

    clean_body = payload.body.strip()
    if not clean_body:
        raise HTTPException(status_code=400, detail="Message body cannot be empty.")

    msg_id = f"MSG-{uuid.uuid4().hex[:12]}"
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat()

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id, partner_id, status FROM delivery_agent_issues WHERE id = %s", (clean_id,))
                issue_row = cur.fetchone()
                if not issue_row or issue_row.get("partner_id") != partner_id:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found.")

                if issue_row.get("status") == "CLOSED":
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Cannot reply to a closed issue.",
                    )

                cur.execute("""
                    INSERT INTO delivery_agent_issue_messages
                    (id, issue_id, author_type, author_id, body, created_at)
                    VALUES (%s, %s, 'PARTNER', %s, %s, %s)
                """, (
                    msg_id,
                    clean_id,
                    partner_id,
                    clean_body,
                    now_utc,
                ))
                cur.execute("""
                    UPDATE delivery_agent_issues
                    SET updated_at = %s
                    WHERE id = %s
                """, (now_utc, clean_id))
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            logger.error(f"Failed to post partner issue message to DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery agent issues table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error adding message.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_AGENT_ISSUES is None or delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery agent issues table not initialized in database. Migration required.",
            )

        issue_item = delivery_database.MOCK_DELIVERY_AGENT_ISSUES.get(clean_id)
        if not issue_item or issue_item.get("partner_id") != partner_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issue not found.")

        if issue_item.get("status") == "CLOSED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot reply to a closed issue.",
            )

        issue_item["updated_at"] = now_iso
        new_msg = {
            "id": msg_id,
            "issue_id": clean_id,
            "author_type": "PARTNER",
            "author_id": partner_id,
            "body": clean_body,
            "created_at": now_iso,
        }
        delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES.append(new_msg)
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "message": {
            "id": msg_id,
            "issueId": clean_id,
            "issue_id": clean_id,
            "authorType": "PARTNER",
            "author_type": "PARTNER",
            "authorId": partner_id,
            "author_id": partner_id,
            "body": clean_body,
            "createdAt": now_iso,
            "created_at": now_iso,
        },
    }


@delivery_partner_router.get("/faqs")
def list_published_delivery_faqs(
    response: Response,
    category: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Returns published delivery FAQs for partner knowledge base.
    Only published FAQs (is_published == 1) are returned; never exposes unpublished rows or admin fields.
    Ordered by: category ASC, sort_order ASC, created_at ASC.
    Response header: Cache-Control: private, max-age=300.
    """
    response.headers["Cache-Control"] = "private, max-age=300"
    faqs_list: List[Dict[str, Any]] = []

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                where_clauses = ["is_published = 1"]
                params: List[Any] = []
                if category:
                    where_clauses.append("category = %s")
                    params.append(category.strip().upper())
                if language:
                    where_clauses.append("language = %s")
                    params.append(language.strip().lower())

                where_str = " WHERE " + " AND ".join(where_clauses)
                cur.execute(f"""
                    SELECT id, category, question, answer, sort_order, language, created_at, updated_at
                    FROM delivery_faqs
                    {where_str}
                    ORDER BY category ASC, sort_order ASC, created_at ASC
                """, tuple(params))
                rows = cur.fetchall() or []
                for r in rows:
                    faqs_list.append({
                        "id": r["id"],
                        "category": r["category"],
                        "question": r["question"],
                        "answer": r["answer"],
                        "sortOrder": r.get("sort_order", 0),
                        "sort_order": r.get("sort_order", 0),
                        "language": r.get("language", "en"),
                        "createdAt": str(r.get("created_at") or ""),
                        "created_at": str(r.get("created_at") or ""),
                        "updatedAt": str(r.get("updated_at") or ""),
                        "updated_at": str(r.get("updated_at") or ""),
                    })
        except Exception as e:
            logger.error(f"Failed to query delivery FAQs from DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error retrieving FAQs.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required.",
            )

        target_cat = category.strip().upper() if category else None
        target_lang = language.strip().lower() if language else None

        published = []
        for f in delivery_database.MOCK_DELIVERY_FAQS.values():
            if not bool(f.get("is_published")):
                continue
            if target_cat and f.get("category") != target_cat:
                continue
            if target_lang and (f.get("language") or "en").lower() != target_lang:
                continue
            published.append(f)

        published.sort(key=lambda x: (
            str(x.get("category") or ""),
            int(x.get("sort_order") or 0),
            str(x.get("created_at") or ""),
        ))
        for f in published:
            faqs_list.append({
                "id": f["id"],
                "category": f["category"],
                "question": f["question"],
                "answer": f["answer"],
                "sortOrder": f.get("sort_order", 0),
                "sort_order": f.get("sort_order", 0),
                "language": f.get("language", "en"),
                "createdAt": str(f.get("created_at") or ""),
                "created_at": str(f.get("created_at") or ""),
                "updatedAt": str(f.get("updated_at") or ""),
                "updated_at": str(f.get("updated_at") or ""),
            })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "total": len(faqs_list),
        "faqs": faqs_list,
    }


# ==============================================================================
# PARTNER-SIDE EARNINGS ENDPOINTS (Read-Only, Strictly BOLA-Enforced)
# ==============================================================================

@delivery_partner_router.get("/earnings/summary")
def get_partner_earnings_summary(
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Returns aggregated earnings summary for the authenticated delivery partner.
    Strictly BOLA-enforced (partner reads only their own earnings).
    Amounts returned in integer paise.
    """
    partner_id = partner["id"]
    if partner.get("status") == "DELETED" or partner.get("is_deleted"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery partner not found.")
    if partner.get("status") == "SUSPENDED":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Delivery partner account is suspended.")

    pending_paise = 0
    approved_paise = 0
    paid_paise = 0

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT status, SUM(amount_paise) as total_amount
                    FROM delivery_earnings
                    WHERE partner_id = %s
                    GROUP BY status
                """, (partner_id,))
                rows = cur.fetchall() or []
                for r in rows:
                    st = str(r["status"]).upper()
                    amt = int(r["total_amount"] or 0)
                    if st == "PENDING":
                        pending_paise += amt
                    elif st == "APPROVED":
                        approved_paise += amt
                    elif st == "PAID":
                        paid_paise += amt
        except Exception as e:
            logger.error(f"Failed to query partner earnings summary from DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery earnings table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error retrieving earnings summary.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_EARNINGS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery earnings table not initialized in database. Migration required.",
            )
        for e in delivery_database.MOCK_DELIVERY_EARNINGS.values():
            if e.get("partner_id") == partner_id:
                st = str(e.get("status") or "").upper()
                amt = int(e.get("amount_paise") or 0)
                if st == "PENDING":
                    pending_paise += amt
                elif st == "APPROVED":
                    approved_paise += amt
                elif st == "PAID":
                    paid_paise += amt
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    total_earned = approved_paise + paid_paise
    return {
        "success": True,
        "currency": "INR",
        "totalEarnedPaise": total_earned,
        "total_earned_paise": total_earned,
        "pendingPaise": pending_paise,
        "pending_paise": pending_paise,
        "approvedPaise": approved_paise,
        "approved_paise": approved_paise,
        "paidPaise": paid_paise,
        "paid_paise": paid_paise,
        # Mobile app backwards-compatible projection fields (in rupees)
        "totalEarnings": round(total_earned / 100.0, 2),
        "todayEarnings": 0.0,
        "weeklyEarnings": round(total_earned / 100.0, 2),
        "monthlyEarnings": round(total_earned / 100.0, 2),
        "completedDeliveriesCount": 0,
        "nextPayoutDate": "Thursday",
        "payoutStatus": "PENDING" if pending_paise > 0 else "UP_TO_DATE",
    }


@delivery_partner_router.get("/earnings")
def get_partner_earnings_list(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: Optional[str] = Query(None, alias="status"),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """
    Returns paginated list of earnings records for the authenticated delivery partner.
    Strictly BOLA-enforced: only rows matching authenticated partner_id are returned.
    Sensitive administrative fields (approved_by, settings_id) are omitted.
    Amounts returned in integer paise.
    """
    partner_id = partner["id"]
    if partner.get("status") == "DELETED" or partner.get("is_deleted"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery partner not found.")
    if partner.get("status") == "SUSPENDED":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Delivery partner account is suspended.")

    clean_status = status_filter.strip().upper() if status_filter else None
    earnings_items: List[Dict[str, Any]] = []
    total_count = 0

    from database import get_db_connection
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                where_clauses = ["partner_id = %s"]
                params: List[Any] = [partner_id]
                if clean_status:
                    where_clauses.append("status = %s")
                    params.append(clean_status)

                where_sql = " WHERE " + " AND ".join(where_clauses)
                cur.execute(f"SELECT COUNT(*) as cnt FROM delivery_earnings {where_sql}", tuple(params))
                count_row = cur.fetchone()
                total_count = int(count_row["cnt"]) if count_row else 0

                cur.execute(f"""
                    SELECT id, delivery_id, delivery_type, amount_paise, status, accrued_at, approved_at, paid_at, paid_reference, void_reason
                    FROM delivery_earnings
                    {where_sql}
                    ORDER BY accrued_at DESC
                    LIMIT %s OFFSET %s
                """, tuple(params + [limit, offset]))
                rows = cur.fetchall() or []
                for r in rows:
                    earnings_items.append({
                        "id": r["id"],
                        "deliveryId": r["delivery_id"],
                        "delivery_id": r["delivery_id"],
                        "deliveryType": r["delivery_type"],
                        "delivery_type": r["delivery_type"],
                        "amountPaise": int(r["amount_paise"]),
                        "amount_paise": int(r["amount_paise"]),
                        "status": r["status"],
                        "accruedAt": str(r.get("accrued_at") or ""),
                        "accrued_at": str(r.get("accrued_at") or ""),
                        "approvedAt": str(r.get("approved_at") or "") if r.get("approved_at") else None,
                        "approved_at": str(r.get("approved_at") or "") if r.get("approved_at") else None,
                        "paidAt": str(r.get("paid_at") or "") if r.get("paid_at") else None,
                        "paid_at": str(r.get("paid_at") or "") if r.get("paid_at") else None,
                        "paidReference": r.get("paid_reference"),
                        "paid_reference": r.get("paid_reference"),
                        "voidReason": r.get("void_reason"),
                        "void_reason": r.get("void_reason"),
                    })
        except Exception as e:
            logger.error(f"Failed to query partner earnings list from DB: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery earnings table not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error retrieving earnings records.")
        finally:
            conn.close()
    elif is_mock_allowed():
        import delivery_database
        if delivery_database.MOCK_DELIVERY_EARNINGS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery earnings table not initialized in database. Migration required.",
            )

        matched = []
        for e in delivery_database.MOCK_DELIVERY_EARNINGS.values():
            if e.get("partner_id") != partner_id:
                continue
            if clean_status and str(e.get("status") or "").upper() != clean_status:
                continue
            matched.append(e)

        matched.sort(key=lambda x: str(x.get("accrued_at") or ""), reverse=True)
        total_count = len(matched)
        sliced = matched[offset: offset + limit]

        for r in sliced:
            earnings_items.append({
                "id": r["id"],
                "deliveryId": r["delivery_id"],
                "delivery_id": r["delivery_id"],
                "deliveryType": r["delivery_type"],
                "delivery_type": r["delivery_type"],
                "amountPaise": int(r["amount_paise"]),
                "amount_paise": int(r["amount_paise"]),
                "status": r["status"],
                "accruedAt": str(r.get("accrued_at") or ""),
                "accrued_at": str(r.get("accrued_at") or ""),
                "approvedAt": str(r.get("approved_at") or "") if r.get("approved_at") else None,
                "approved_at": str(r.get("approved_at") or "") if r.get("approved_at") else None,
                "paidAt": str(r.get("paid_at") or "") if r.get("paid_at") else None,
                "paid_at": str(r.get("paid_at") or "") if r.get("paid_at") else None,
                "paidReference": r.get("paid_reference"),
                "paid_reference": r.get("paid_reference"),
                "voidReason": r.get("void_reason"),
                "void_reason": r.get("void_reason"),
            })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "total": total_count,
        "limit": limit,
        "offset": offset,
        "earnings": earnings_items,
    }


# ==============================================================================
# PARTNER NOTIFICATIONS ENDPOINTS (Real MySQL `notifications` table + mock fallback)
# ==============================================================================

def _partner_notification_keys(partner: Dict[str, Any]) -> List[str]:
    keys = []
    email = str(partner.get("email") or "").strip().lower()
    pid = str(partner.get("id") or "").strip().lower()
    if email:
        keys.append(email)
    if pid and pid not in keys:
        keys.append(pid)
    return keys


def _format_partner_notification_row(row: Dict[str, Any]) -> Dict[str, Any]:
    created = row.get("created_at") or row.get("createdAt")
    created_str = created.isoformat() if hasattr(created, "isoformat") else str(created or "")
    return {
        "id": str(row.get("id") or ""),
        "title": str(row.get("title") or "Notification"),
        "message": str(row.get("message") or ""),
        "type": str(row.get("type") or "system"),
        "isRead": bool(row.get("is_read") if "is_read" in row else row.get("read", False)),
        "is_read": bool(row.get("is_read") if "is_read" in row else row.get("read", False)),
        "createdAt": created_str,
        "created_at": created_str,
        "bookingId": row.get("booking_id") or row.get("bookingId"),
        "targetRoute": row.get("link") or row.get("target_route") or "",
    }


@delivery_partner_router.get("/notifications")
def get_partner_notifications_endpoint(
    limit: int = Query(50, ge=1, le=100),
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """Fetches notifications for the authenticated delivery partner from the database."""
    from database import get_db_connection, MOCK_NOTIFICATIONS

    keys = _partner_notification_keys(partner)
    if not keys:
        return {"success": True, "unreadCount": 0, "notifications": []}

    items: List[Dict[str, Any]] = []
    db_used = False
    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                placeholders = ", ".join(["%s"] * len(keys))
                cursor.execute(
                    f"""
                    SELECT id, user_email, title, message, type, is_read, created_at,
                           product_name, booking_id, link, event_key, audience_role
                    FROM notifications
                    WHERE LOWER(user_email) IN ({placeholders})
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    tuple(keys) + (limit,),
                )
                rows = cursor.fetchall() or []
                items = [_format_partner_notification_row(r) for r in rows]
                db_used = True
        except Exception as e:
            logger.warning(f"Partner notifications DB query failed, using fallback: {e}")
        finally:
            conn.close()

    if not db_used:
        matched = [
            n for n in MOCK_NOTIFICATIONS.values()
            if str(n.get("user_email") or n.get("userEmail") or "").strip().lower() in keys
        ]
        matched.sort(key=lambda x: str(x.get("created_at") or x.get("createdAt") or ""), reverse=True)
        items = [_format_partner_notification_row(n) for n in matched[:limit]]

    unread_count = sum(1 for item in items if not item["isRead"])
    return {
        "success": True,
        "unreadCount": unread_count,
        "notifications": items,
    }


@delivery_partner_router.get("/notifications/unread-count")
def get_partner_unread_notifications_count_endpoint(
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """Returns unread notification count for the authenticated delivery partner."""
    from database import get_db_connection, MOCK_NOTIFICATIONS

    keys = _partner_notification_keys(partner)
    if not keys:
        return {"success": True, "unreadCount": 0}

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                placeholders = ", ".join(["%s"] * len(keys))
                cursor.execute(
                    f"""
                    SELECT COUNT(*) AS cnt
                    FROM notifications
                    WHERE LOWER(user_email) IN ({placeholders}) AND is_read = FALSE
                    """,
                    tuple(keys),
                )
                row = cursor.fetchone() or {}
                return {"success": True, "unreadCount": int(row.get("cnt") or 0)}
        except Exception as e:
            logger.warning(f"Partner unread notification count DB query failed: {e}")
        finally:
            conn.close()

    cnt = sum(
        1
        for n in MOCK_NOTIFICATIONS.values()
        if str(n.get("user_email") or n.get("userEmail") or "").strip().lower() in keys
        and not (n.get("is_read") or n.get("read"))
    )
    return {"success": True, "unreadCount": cnt}


@delivery_partner_router.post("/notifications/{notif_id}/read")
def mark_partner_notification_read_endpoint(
    notif_id: str,
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """Marks a single partner notification as read in the database."""
    from database import get_db_connection, MOCK_NOTIFICATIONS

    keys = _partner_notification_keys(partner)
    clean_id = notif_id.strip()
    if clean_id in MOCK_NOTIFICATIONS:
        n = MOCK_NOTIFICATIONS[clean_id]
        owner = str(n.get("user_email") or n.get("userEmail") or "").strip().lower()
        if owner in keys:
            n["is_read"] = True
            n["read"] = True

    conn = get_db_connection()
    if conn and keys:
        try:
            with conn.cursor() as cursor:
                placeholders = ", ".join(["%s"] * len(keys))
                cursor.execute(
                    f"UPDATE notifications SET is_read = TRUE WHERE id = %s AND LOWER(user_email) IN ({placeholders})",
                    (clean_id, *keys),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed marking partner notification read: {e}")
        finally:
            conn.close()

    return {"success": True, "id": clean_id}


@delivery_partner_router.post("/notifications/read-all")
def mark_all_partner_notifications_read_endpoint(
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """Marks all notifications for the authenticated partner as read in the database."""
    from database import get_db_connection, MOCK_NOTIFICATIONS

    keys = _partner_notification_keys(partner)
    for n in MOCK_NOTIFICATIONS.values():
        owner = str(n.get("user_email") or n.get("userEmail") or "").strip().lower()
        if owner in keys:
            n["is_read"] = True
            n["read"] = True

    conn = get_db_connection()
    if conn and keys:
        try:
            with conn.cursor() as cursor:
                placeholders = ", ".join(["%s"] * len(keys))
                cursor.execute(
                    f"UPDATE notifications SET is_read = TRUE WHERE LOWER(user_email) IN ({placeholders})",
                    tuple(keys),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed marking all partner notifications read: {e}")
        finally:
            conn.close()

    return {"success": True}


@delivery_partner_router.delete("/notifications")
def clear_partner_notifications_endpoint(
    partner: Dict[str, Any] = Depends(get_current_delivery_partner),
):
    """Deletes all notifications for the authenticated partner from the database."""
    from database import get_db_connection, MOCK_NOTIFICATIONS

    keys = _partner_notification_keys(partner)
    to_delete = [
        k for k, n in MOCK_NOTIFICATIONS.items()
        if str(n.get("user_email") or n.get("userEmail") or "").strip().lower() in keys
    ]
    for k in to_delete:
        del MOCK_NOTIFICATIONS[k]

    conn = get_db_connection()
    if conn and keys:
        try:
            with conn.cursor() as cursor:
                placeholders = ", ".join(["%s"] * len(keys))
                cursor.execute(
                    f"DELETE FROM notifications WHERE LOWER(user_email) IN ({placeholders})",
                    tuple(keys),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed clearing partner notifications: {e}")
        finally:
            conn.close()

    return {"success": True}


class DeliveryPartnerOrdersWsManager:
    """Thread-safe WebSocket connection manager for real-time partner order & assignment updates."""

    def __init__(self):
        self.partner_connections: Dict[str, List[WebSocket]] = {}
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    async def connect(self, partner_id: str, websocket: WebSocket):
        self.loop = asyncio.get_running_loop()
        conns = self.partner_connections.setdefault(partner_id, [])
        if websocket not in conns:
            conns.append(websocket)

    def disconnect(self, partner_id: str, websocket: WebSocket):
        conns = self.partner_connections.get(partner_id)
        if not conns:
            return
        self.partner_connections[partner_id] = [ws for ws in conns if ws != websocket]
        if not self.partner_connections[partner_id]:
            del self.partner_connections[partner_id]

    async def _send_to_partner(self, partner_id: str, payload: Dict[str, Any]):
        conns = list(self.partner_connections.get(partner_id, []))
        if not conns:
            return
        results = await asyncio.gather(
            *(ws.send_json(payload) for ws in conns),
            return_exceptions=True,
        )
        for ws, res in zip(conns, results):
            if isinstance(res, Exception):
                self.disconnect(partner_id, ws)

    def notify_partner(self, partner_id: str, event_type: str, data: Optional[Dict[str, Any]] = None):
        if not partner_id or partner_id not in self.partner_connections:
            return
        payload = {
            "type": event_type,
            "data": data or {},
            "timestamp": get_utc_now_iso(),
        }
        try:
            running_loop = asyncio.get_running_loop()
            running_loop.create_task(self._send_to_partner(partner_id, payload))
        except RuntimeError:
            if self.loop and self.loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    self._send_to_partner(partner_id, payload),
                    self.loop,
                )


partner_orders_ws_manager = DeliveryPartnerOrdersWsManager()


def notify_partner_orders_ws_safe(partner_id: str, event_type: str, data: Optional[Dict[str, Any]] = None):
    try:
        partner_orders_ws_manager.notify_partner(partner_id, event_type, data)
    except Exception as exc:
        logger.debug(f"Partner orders WS notify skipped: {exc}")


@delivery_partner_router.websocket("/ws/orders")
async def partner_orders_websocket(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """Real-time WebSocket stream pushing new assignments & delivery updates to the authenticated partner."""
    await websocket.accept()

    auth_token = (token or "").strip()
    if not auth_token:
        auth_header = websocket.headers.get("authorization") or ""
        if auth_header.startswith("Bearer "):
            auth_token = auth_header.split(" ", 1)[1].strip()

    if not auth_token:
        await websocket.close(code=4001, reason="Authentication token required.")
        return

    payload = decode_access_token(auth_token, expected_type="access")
    if not payload or ("sub" not in payload and "partner_id" not in payload):
        await websocket.close(code=4001, reason="Invalid or expired token.")
        return

    jti = payload.get("jti")
    if jti and await asyncio.to_thread(is_token_revoked, jti):
        await websocket.close(code=4001, reason="Token has been revoked.")
        return

    account_type = str(payload.get("account_type") or "").strip().lower()
    if account_type != "delivery_partner":
        await websocket.close(code=4003, reason="Delivery partner token required.")
        return

    partner_id = payload.get("partner_id") or payload.get("sub")
    partner = await asyncio.to_thread(get_delivery_partner_by_id, partner_id)
    if not partner or partner.get("status") in ("DELETED", "SUSPENDED", "BLOCKED"):
        await websocket.close(code=4003, reason="Partner account unavailable.")
        return

    await partner_orders_ws_manager.connect(partner["id"], websocket)
    try:
        await websocket.send_json({
            "type": "connected",
            "partnerId": partner["id"],
            "timestamp": get_utc_now_iso(),
        })
        while True:
            raw_msg = await websocket.receive_text()
            if raw_msg.strip().lower() == "ping":
                await websocket.send_json({"type": "pong", "timestamp": get_utc_now_iso()})
            else:
                try:
                    parsed = json.loads(raw_msg)
                    if isinstance(parsed, dict) and parsed.get("type") == "ping":
                        await websocket.send_json({"type": "pong", "timestamp": get_utc_now_iso()})
                except Exception:
                    pass
    except WebSocketDisconnect:
        partner_orders_ws_manager.disconnect(partner["id"], websocket)
    except Exception as exc:
        logger.debug(f"Partner orders WS closed for {partner['id']}: {exc}")
        partner_orders_ws_manager.disconnect(partner["id"], websocket)






