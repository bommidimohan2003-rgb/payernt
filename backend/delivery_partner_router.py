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
import secrets
import hashlib
import logging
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
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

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
)
from delivery_database import (
    create_delivery_partner,
    get_delivery_partner_by_id,
    get_delivery_partner_by_email,
    get_delivery_partner_by_phone,
    update_delivery_partner,
    create_or_update_partner_credentials,
    get_partner_credentials,
    record_partner_failed_login,
    reset_partner_failed_login,
    get_partner_by_setup_token,
    clear_partner_setup_token,
    get_partner_kyc,
    update_partner_kyc,
    list_pending_partner_kyc,
    add_partner_document,
    get_partner_documents,
    get_partner_document_by_id,
    check_delivery_partner_eligibility,
    get_utc_now_iso,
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


class ForgotPasswordRequestSchema(BaseModel):
    identifier: str = Field(..., min_length=3, description="Partner ID or registered email")


class ResetPasswordSchema(BaseModel):
    reset_token: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=128)


class UpdateProfileSchema(BaseModel):
    phone: Optional[str] = None
    vehicle_registration_number: Optional[str] = None
    is_online: Optional[bool] = None


class SubmitKycDetailsSchema(BaseModel):
    driving_license_number: str = Field(..., min_length=5, max_length=50)
    aadhaar_number: str = Field(..., min_length=12, max_length=16)
    bank_account_number: str = Field(..., min_length=8, max_length=30)
    bank_ifsc_code: str = Field(..., min_length=4, max_length=15)
    bank_account_holder_name: str = Field(..., min_length=2, max_length=150)
    pan_number: Optional[str] = Field(None, max_length=20)


class AdminKycRejectSchema(BaseModel):
    rejection_reason: str = Field(..., min_length=5, max_length=1000)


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

    if partner.get("status") in ("SUSPENDED", "BLOCKED"):
        return False, f"Account is {partner.get('status').lower()}. Access restricted.", partner

    kyc = get_partner_kyc(partner_id)
    if not kyc or kyc.get("status") != "APPROVED":
        return False, "Partner KYC verification is pending administrative approval.", partner

    creds = get_partner_credentials(partner_id)
    if not creds or not creds.get("password_hash") or creds.get("must_change_password"):
        return False, "Partner credentials setup is incomplete. Password must be configured before activating account.", partner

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

    return {
        "success": True,
        "message": "Delivery partner registered successfully. Please submit your KYC documents.",
        "data": {
            "partner_id": partner["id"],
            "name": partner["name"],
            "email": partner["email"],
            "phone": partner["phone"],
            "vehicle_type": partner["vehicle_type"],
            "status": partner["status"],
            "kyc_status": "NOT_STARTED",
            "created_at": partner["created_at"],
        }
    }


@delivery_partner_router.post("/auth/login")
def login_delivery_partner_endpoint(data: PartnerLoginSchema, request: Request = None):
    """
    Authenticates a delivery partner using Partner ID and Password.
    Enforces brute-force lockout and returns signed JWT access & refresh tokens.
    """
    clean_id = data.partner_id.strip()

    # Rate limiting on partner login endpoint (max 15 attempts / 60s per ID)
    is_locked, lock_secs = record_failed_auth_attempt(f"del_login:{clean_id}", max_attempts=15, lock_duration_secs=60)
    if is_locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Please try again in {lock_secs}s.",
        )

    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Partner ID or password.",
        )

    creds = get_partner_credentials(clean_id)
    if not creds or not creds.get("password_hash"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account credentials have not been configured yet. Please complete KYC and setup password.",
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
        attempts, _ = record_partner_failed_login(clean_id)
        remaining = max(0, 5 - attempts)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Partner ID or password. ({remaining} attempts remaining before temporary lockout)",
        )

    # Reset attempts on success
    reset_partner_failed_login(clean_id)

    # Check status
    if partner.get("status") in ("SUSPENDED", "BLOCKED"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your delivery partner account has been suspended. Please contact support.",
        )

    kyc = get_partner_kyc(clean_id) or {}
    kyc_status = kyc.get("status", "NOT_STARTED")

    # Mint JWT tokens
    token_claims = {
        "sub": clean_id,
        "partner_id": clean_id,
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
            "must_change_password": creds.get("must_change_password", False),
            "partner": {
                "id": partner["id"],
                "name": partner["name"],
                "email": partner["email"],
                "phone": partner["phone"],
                "vehicle_type": partner["vehicle_type"],
                "vehicle_registration_number": partner.get("vehicle_registration_number"),
                "status": partner["status"],
                "kyc_status": kyc_status,
                "is_online": partner.get("is_online", False),
                "rating": float(partner.get("rating", 5.0)),
                "total_deliveries": partner.get("total_deliveries_completed", 0),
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
    if not partner or partner.get("status") in ("SUSPENDED", "BLOCKED"):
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


# ==============================================================================
# PROFILE MANAGEMENT
# ==============================================================================

@delivery_partner_router.get("/profile")
def get_partner_profile_endpoint(partner: Dict[str, Any] = Depends(get_current_delivery_partner)):
    """Returns the authenticated delivery partner's profile and KYC state."""
    kyc = get_partner_kyc(partner["id"]) or {}
    return {
        "success": True,
        "data": {
            "id": partner["id"],
            "name": partner["name"],
            "email": partner["email"],
            "phone": partner["phone"],
            "vehicle_type": partner["vehicle_type"],
            "vehicle_registration_number": partner.get("vehicle_registration_number"),
            "status": partner["status"],
            "is_online": partner.get("is_online", False),
            "is_busy": partner.get("is_busy", False),
            "rating": float(partner.get("rating", 5.0)),
            "total_deliveries": partner.get("total_deliveries_completed", 0),
            "kyc_status": kyc.get("status", "NOT_STARTED"),
            "created_at": partner["created_at"],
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
    if data.phone is not None:
        clean_phone = data.phone.strip()
        if len(clean_phone) < 8:
            raise HTTPException(status_code=400, detail="Invalid phone number.")
        updates["phone"] = clean_phone

    if data.vehicle_registration_number is not None:
        updates["vehicle_registration_number"] = data.vehicle_registration_number.strip().upper()

    if data.is_online is not None:
        if data.is_online is True:
            # Enforce eligibility!
            is_eligible, reason, _ = check_delivery_partner_eligibility(partner["id"])
            if not is_eligible:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Cannot go online: {reason}",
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

    # Generate safe server filename
    ext = os.path.splitext(file.filename or "")[1].lower() or ".bin"
    safe_filename = f"{partner['id']}_{clean_type}_{secrets.token_hex(8)}{ext}"
    storage_path = os.path.join(SECURE_KYC_DIR, safe_filename)

    # Path traversal defense
    real_storage_dir = os.path.realpath(SECURE_KYC_DIR)
    real_file_path = os.path.realpath(storage_path)
    if not real_file_path.startswith(real_storage_dir):
        raise HTTPException(status_code=400, detail="Invalid storage path.")

    # Write file securely
    try:
        with open(storage_path, "wb") as f:
            f.write(content)
    except Exception as e:
        logger.error(f"Failed to persist KYC document: {e}")
        raise HTTPException(status_code=500, detail="Failed to store document securely.")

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
            "is_verified": d.get("is_verified", False),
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
# ADMIN KYC REVIEW ENDPOINTS
# ==============================================================================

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
    docs = get_partner_documents(clean_id)

    formatted_docs = [
        {
            "id": d["id"],
            "document_type": d["document_type"],
            "file_name": d["document_file_name"],
            "mime_type": d["document_mime_type"],
            "file_size": d["document_file_size"],
            "is_verified": d.get("is_verified", False),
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


@admin_delivery_partner_router.get("/{partner_id}/documents/{document_id}")
def preview_kyc_document_admin(
    partner_id: str,
    document_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """Admin endpoint to securely stream an authorized KYC document for verification."""
    clean_doc_id = document_id.strip()
    clean_pid = partner_id.strip()

    doc = get_partner_document_by_id(clean_doc_id)
    if not doc or doc.get("partner_id") != clean_pid:
        raise HTTPException(status_code=404, detail="Document not found.")

    storage_path = doc.get("document_storage_path")
    if not storage_path or not os.path.exists(storage_path):
        raise HTTPException(status_code=404, detail="Document file does not exist on storage server.")

    # Path traversal protection
    real_storage_dir = os.path.realpath(SECURE_KYC_DIR)
    real_file_path = os.path.realpath(storage_path)
    if not real_file_path.startswith(real_storage_dir):
        raise HTTPException(status_code=403, detail="Forbidden: Unauthorized file path.")

    return FileResponse(
        path=storage_path,
        media_type=doc.get("document_mime_type", "application/octet-stream"),
        filename=doc.get("document_file_name"),
    )


@admin_delivery_partner_router.post("/{partner_id}/kyc/approve")
def approve_partner_kyc_admin(
    partner_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user)
):
    """
    Admin approves partner KYC.
    Transitions KYC to APPROVED.
    Transitions Partner to APPROVED_PENDING_CREDENTIALS (partner is not active until password is configured).
    Mints a single-use credential setup token and dispatches activation invitation.
    """
    clean_id = partner_id.strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    now_iso = get_utc_now_iso()

    # Generate single-use password setup token valid for 48 hours
    setup_token = secrets.token_urlsafe(32)
    exp_iso = (datetime.now(timezone.utc) + timedelta(hours=48)).isoformat()

    create_or_update_partner_credentials(
        partner_id=clean_id,
        setup_token=setup_token,
        setup_token_expires_at=exp_iso,
        must_change_password=True,
    )

    update_partner_kyc(clean_id, {
        "status": "APPROVED",
        "reviewed_by": admin["email"],
        "reviewed_at": now_iso,
        "rejection_reason": None,
    })

    # Partner is marked APPROVED_PENDING_CREDENTIALS; only transitions to ACTIVE after password is set
    update_delivery_partner(clean_id, {
        "status": "APPROVED_PENDING_CREDENTIALS",
    })

    # Record notification
    try:
        create_notification(
            email=partner["email"],
            title="KYC Approved — Welcome to Payent Delivery",
            message=f"Congratulations {partner['name']}! Your delivery partner KYC application has been approved. Use your setup token to configure your password.",
            notif_type="delivery_partner",
            audience_role="DELIVERY_PARTNER",
        )
    except Exception:
        pass

    return {
        "success": True,
        "message": f"Delivery partner {clean_id} approved successfully.",
        "data": {
            "partner_id": clean_id,
            "status": "APPROVED_PENDING_CREDENTIALS",
            "kyc_status": "APPROVED",
            "setup_token": setup_token,
            "setup_token_expires_at": exp_iso,
        }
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

    class Config:
        populate_by_name = True


@delivery_partner_router.get("/assignments/available")
def get_available_assignments_for_partner(
    partner: Dict[str, Any] = Depends(get_current_delivery_partner)
):
    """
    Returns unexpired OFFERED assignments broadcast to the requesting partner.
    Protects user privacy: Staged address masking (exact street addresses hidden).
    No fabricated compensation or payout values are exposed.
    """
    from delivery_dispatch_service import (
        expire_stale_offers,
        get_utc_now,
        parse_iso_datetime,
        MOCK_ASSIGNMENTS,
        from_database_mock_deliveries,
    )
    from database import get_db_connection, fetch_one, MOCK_ORDERS

    partner_id = partner["id"]
    is_eligible, reason, _ = check_delivery_partner_eligibility(partner_id)
    if not is_eligible:
        return {
            "success": True,
            "isEligible": False,
            "ineligibilityReason": reason,
            "availableAssignments": []
        }

    # Expire stale offers first
    expire_stale_offers()
    now_utc = get_utc_now()
    available = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT a.*, d.booking_id, d.delivery_type, d.pickup_address, d.delivery_address, d.status as delivery_status
                    FROM delivery_assignments a
                    JOIN deliveries d ON a.delivery_id = d.id
                    WHERE a.partner_id = %s 
                      AND a.status = 'OFFERED' 
                      AND a.expires_at > %s
                    ORDER BY a.offered_at DESC
                """, (partner_id, now_utc))
                rows = cursor.fetchall() or []
                for r in rows:
                    exp_dt = r.get("expires_at")
                    secs_rem = max(0, int((exp_dt - now_utc).total_seconds())) if isinstance(exp_dt, datetime) else 60
                    
                    # Privacy masking: general area only
                    p_addr = str(r.get("pickup_address") or "Lender Hub").split(",")
                    d_addr = str(r.get("delivery_address") or "Customer Location").split(",")
                    p_general = p_addr[-2].strip() if len(p_addr) >= 2 else p_addr[0].strip()
                    d_general = d_addr[-2].strip() if len(d_addr) >= 2 else d_addr[0].strip()

                    available.append({
                        "assignmentId": r["id"],
                        "deliveryId": r["delivery_id"],
                        "bookingId": r.get("booking_id"),
                        "deliveryType": r.get("delivery_type", "OUTBOUND"),
                        "pickupGeneralArea": p_general,
                        "dropGeneralArea": d_general,
                        "expiresAt": exp_dt.isoformat() if isinstance(exp_dt, datetime) else str(exp_dt),
                        "secondsRemaining": secs_rem,
                    })
        except Exception as e:
            logger.error(f"Error fetching available assignments: {e}")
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

    partner_id = partner["id"]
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
        except Exception as e:
            logger.error(f"Error fetching active delivery: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mocks = from_database_mock_deliveries()
        for d in d_mocks.values():
            if d.get("delivery_boy_id") == partner_id:
                if d.get("status") not in ("DELIVERED", "CANCELLED", "RETURN_COMPLETED", "PICKUP_FAILED", "DELIVERY_FAILED"):
                    active_del = d
                    break

    if not active_del:
        return {
            "success": True,
            "hasActiveDelivery": False,
            "delivery": None
        }

    status_str = str(active_del.get("status") or "ASSIGNED").upper()
    next_steps = VALID_STEP_TRANSITIONS.get(status_str, [])
    next_step = next_steps[0] if next_steps else None

    # Staged privacy logic:
    # If in pre-pickup states ('ASSIGNED', 'LENDER_REACHED'), mask customer contact details
    is_pre_pickup = status_str in ("ASSIGNED", "LENDER_REACHED")
    drop_addr = active_del.get("delivery_address") or ""
    cust_phone = active_del.get("customer_phone") or ""

    if is_pre_pickup:
        drop_addr_display = "Address masked until equipment pickup verification"
        cust_phone_display = "Phone masked until pickup"
        full_drop_masked = True
    else:
        drop_addr_display = drop_addr
        cust_phone_display = cust_phone
        full_drop_masked = False

    return {
        "success": True,
        "hasActiveDelivery": True,
        "delivery": {
            "deliveryId": active_del["id"],
            "bookingId": active_del.get("booking_id"),
            "deliveryType": active_del.get("delivery_type", "OUTBOUND"),
            "status": status_str,
            "pickup": {
                "address": active_del.get("pickup_address"),
                "contactPhone": active_del.get("vendor_phone"),
                "latitude": active_del.get("current_latitude"),
                "longitude": active_del.get("current_longitude"),
            },
            "drop": {
                "address": drop_addr_display,
                "contactPhone": cust_phone_display,
                "fullAddressMasked": full_drop_masked,
                "latitude": active_del.get("delivery_latitude"),
                "longitude": active_del.get("delivery_longitude"),
            },
            "nextValidStep": next_step,
            "allowedNextSteps": next_steps,
            "updatedAt": str(active_del.get("updated_at") or "")
        }
    }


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
            longitude=data.longitude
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

