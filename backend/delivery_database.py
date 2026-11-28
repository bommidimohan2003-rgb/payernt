"""
Payent Delivery Partner Database Module (Phase 2 Foundation)
Provides relational schema management, parameterized SQL operations, and
in-memory fallback state for Delivery Partner registration, credentials, KYC, and documents.
"""

import os
import secrets
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

from database import (
    get_db_connection,
    execute_query,
    fetch_one,
    fetch_all,
    add_column_safely,
    add_index_safely,
)

logger = logging.getLogger("payent.delivery_database")

# In-memory mock storage for local testing and degraded connectivity mode
MOCK_DELIVERY_PARTNERS: Dict[str, Dict[str, Any]] = {}
MOCK_DELIVERY_PARTNER_CREDENTIALS: Dict[str, Dict[str, Any]] = {}
MOCK_DELIVERY_PARTNER_KYC: Dict[str, Dict[str, Any]] = {}
MOCK_DELIVERY_PARTNER_DOCUMENTS: Dict[str, Dict[str, Any]] = {}

def get_utc_now_iso() -> str:
    """Returns current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


def is_mock_allowed() -> bool:
    """
    Determines if in-memory mock fallback is permitted.
    STRICT SECURITY RULE: In production mode, mock fallback is completely disabled
    unless explicit testing flags are configured. Production database failures must
    fail safely with controlled errors rather than falling back to unverified in-memory state.
    """
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TESTING"):
        return True
    try:
        from config import IS_PRODUCTION
        if IS_PRODUCTION:
            from config import settings
            return getattr(settings, "allow_production_testing", False)
    except Exception:
        pass
    return True


# ==============================================================================
# SCHEMA INITIALIZATION (Phase 2 Tables)
# ==============================================================================

def init_delivery_tables():
    """
    Ensures Phase 2 delivery partner relational tables exist in TiDB Cloud.
    Safe, idempotent, and non-destructive.
    """
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TESTING"):
        return

    # Probe connectivity
    probe_conn = get_db_connection()
    if not probe_conn:
        logger.warning("Database unavailable; delivery module operating in in-memory fallback mode.")
        return
    try:
        probe_conn.close()
    except Exception:
        pass

    try:
        # 1. delivery_partners
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_partners (
                id VARCHAR(255) PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                email VARCHAR(255) NOT NULL UNIQUE,
                phone VARCHAR(50) NOT NULL UNIQUE,
                vehicle_type VARCHAR(50) NOT NULL,
                vehicle_registration_number VARCHAR(100) NULL,
                status VARCHAR(50) NOT NULL DEFAULT 'REGISTERED',
                is_online BOOLEAN NOT NULL DEFAULT FALSE,
                is_busy BOOLEAN NOT NULL DEFAULT FALSE,
                current_latitude DECIMAL(10, 8) NULL,
                current_longitude DECIMAL(11, 8) NULL,
                last_location_updated_at VARCHAR(100) NULL,
                total_deliveries_completed INT NOT NULL DEFAULT 0,
                rating DECIMAL(3, 2) NOT NULL DEFAULT 5.00,
                created_at VARCHAR(100) NOT NULL,
                updated_at VARCHAR(100) NOT NULL
            )
        """)
        add_index_safely("delivery_partners", "idx_del_partners_email", "email")
        add_index_safely("delivery_partners", "idx_del_partners_phone", "phone")
        add_index_safely("delivery_partners", "idx_del_partners_status", "status")

        # 2. delivery_partner_credentials
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_partner_credentials (
                partner_id VARCHAR(255) PRIMARY KEY,
                password_hash VARCHAR(255) NULL,
                must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
                setup_token VARCHAR(255) NULL,
                setup_token_expires_at VARCHAR(100) NULL,
                credential_issued_at VARCHAR(100) NOT NULL,
                last_login_at VARCHAR(100) NULL,
                failed_login_attempts INT NOT NULL DEFAULT 0,
                lockout_until VARCHAR(100) NULL,
                updated_at VARCHAR(100) NOT NULL
            )
        """)
        add_column_safely("delivery_partner_credentials", "setup_token VARCHAR(255) NULL")
        add_column_safely("delivery_partner_credentials", "setup_token_expires_at VARCHAR(100) NULL")
        add_index_safely("delivery_partner_credentials", "idx_del_cred_setup_token", "setup_token")

        # 3. delivery_partner_kyc
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_partner_kyc (
                partner_id VARCHAR(255) PRIMARY KEY,
                pan_number_masked VARCHAR(50) NULL,
                aadhaar_number_masked VARCHAR(50) NULL,
                driving_license_number_masked VARCHAR(100) NULL,
                bank_account_number_masked VARCHAR(50) NULL,
                bank_ifsc_code VARCHAR(50) NULL,
                bank_account_holder_name VARCHAR(255) NULL,
                status VARCHAR(50) NOT NULL DEFAULT 'NOT_STARTED',
                rejection_reason TEXT NULL,
                submitted_at VARCHAR(100) NULL,
                reviewed_by VARCHAR(255) NULL,
                reviewed_at VARCHAR(100) NULL,
                created_at VARCHAR(100) NOT NULL,
                updated_at VARCHAR(100) NOT NULL
            )
        """)
        add_index_safely("delivery_partner_kyc", "idx_del_kyc_status", "status")

        # 4. delivery_partner_documents
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_partner_documents (
                id VARCHAR(255) PRIMARY KEY,
                partner_id VARCHAR(255) NOT NULL,
                document_type VARCHAR(50) NOT NULL,
                document_file_name VARCHAR(255) NOT NULL,
                document_mime_type VARCHAR(100) NOT NULL,
                document_file_size INT NOT NULL,
                document_storage_path VARCHAR(500) NOT NULL,
                document_hash VARCHAR(255) NOT NULL,
                is_verified BOOLEAN NOT NULL DEFAULT FALSE,
                created_at VARCHAR(100) NOT NULL,
                updated_at VARCHAR(100) NOT NULL
            )
        """)
        add_index_safely("delivery_partner_documents", "idx_del_docs_partner", "partner_id")
        add_index_safely("delivery_partner_documents", "idx_del_docs_type", "partner_id, document_type")

        logger.info("Delivery Partner relational tables successfully verified in TiDB.")
    except Exception as e:
        logger.warning(f"Notice: Failed to initialize delivery partner tables: {e}")


# ==============================================================================
# PARTNER ID GENERATOR (Collision-Resistant & Non-Sequential)
# ==============================================================================

def generate_unique_partner_id() -> str:
    """
    Generates a unique, non-sequential Partner ID: PAY-DEL-XXXXXX (6 alphanumeric).
    Validates against database and in-memory fallback with collision retries.
    """
    for _ in range(10):
        random_suffix = secrets.token_hex(3).upper()  # 6 chars
        candidate_id = f"PAY-DEL-{random_suffix}"

        # Check DB
        existing = None
        try:
            existing = fetch_one("SELECT id FROM delivery_partners WHERE id = %s", (candidate_id,))
        except Exception:
            pass
        if not existing and candidate_id not in MOCK_DELIVERY_PARTNERS:
            return candidate_id

    # Fallback with timestamp salt if multiple collisions occur
    epoch_suffix = f"{int(datetime.now().timestamp()) % 1000000:06d}"
    return f"PAY-DEL-{epoch_suffix}"


# ==============================================================================
# DELIVERY PARTNER CRUD & QUERIES
# ==============================================================================

def create_delivery_partner(data: Dict[str, Any]) -> Dict[str, Any]:
    """Persists a new delivery partner in REGISTERED status."""
    partner_id = data.get("id") or generate_unique_partner_id()
    now_iso = get_utc_now_iso()

    record = {
        "id": partner_id,
        "name": data["name"].strip(),
        "email": data["email"].strip().lower(),
        "phone": data["phone"].strip(),
        "vehicle_type": data.get("vehicle_type", "MOTORCYCLE").upper(),
        "vehicle_registration_number": (data.get("vehicle_registration_number") or "").strip().upper() or None,
        "status": data.get("status", "REGISTERED"),
        "is_online": False,
        "is_busy": False,
        "current_latitude": None,
        "current_longitude": None,
        "last_location_updated_at": None,
        "total_deliveries_completed": 0,
        "rating": 5.00,
        "created_at": data.get("created_at") or now_iso,
        "updated_at": now_iso,
    }

    # In-memory storage for testability & local fallback
    if is_mock_allowed():
        MOCK_DELIVERY_PARTNERS[partner_id] = dict(record)

    # Persist to TiDB
    try:
        execute_query("""
            INSERT INTO delivery_partners (
                id, name, email, phone, vehicle_type, vehicle_registration_number,
                status, is_online, is_busy, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            record["id"], record["name"], record["email"], record["phone"],
            record["vehicle_type"], record["vehicle_registration_number"],
            record["status"], record["is_online"], record["is_busy"],
            record["created_at"], record["updated_at"]
        ))
    except Exception as e:
        logger.warning(f"Notice: Insert delivery_partners into TiDB: {e}")
        if not is_mock_allowed():
            raise RuntimeError(f"DATABASE_WRITE_FAILED: {e}")

    # Initialize associated KYC record in NOT_STARTED state
    init_partner_kyc_record(partner_id)

    return record


def get_delivery_partner_by_id(partner_id: str) -> Optional[Dict[str, Any]]:
    """Fetches delivery partner by unique ID."""
    clean_id = (partner_id or "").strip()
    try:
        row = fetch_one("SELECT * FROM delivery_partners WHERE id = %s", (clean_id,))
        if row:
            return row
    except Exception as e:
        logger.warning(f"Database fetch delivery_partners error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        return MOCK_DELIVERY_PARTNERS.get(clean_id)
    return None


def get_delivery_partner_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Fetches delivery partner by normalized email."""
    clean_email = (email or "").strip().lower()
    try:
        row = fetch_one("SELECT * FROM delivery_partners WHERE email = %s", (clean_email,))
        if row:
            return row
    except Exception as e:
        logger.warning(f"Database fetch email error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        for p in MOCK_DELIVERY_PARTNERS.values():
            if p.get("email") == clean_email:
                return p
    return None


def get_delivery_partner_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    """Fetches delivery partner by normalized phone number."""
    clean_phone = (phone or "").strip()
    try:
        row = fetch_one("SELECT * FROM delivery_partners WHERE phone = %s", (clean_phone,))
        if row:
            return row
    except Exception as e:
        logger.warning(f"Database fetch phone error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        for p in MOCK_DELIVERY_PARTNERS.values():
            if p.get("phone") == clean_phone:
                return p
    return None


def update_delivery_partner(partner_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Updates delivery partner profile fields."""
    clean_id = (partner_id or "").strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        return None

    now_iso = get_utc_now_iso()
    updates["updated_at"] = now_iso

    # Update in-memory record
    if is_mock_allowed() and clean_id in MOCK_DELIVERY_PARTNERS:
        MOCK_DELIVERY_PARTNERS[clean_id].update(updates)

    # Update database
    set_clauses = []
    params = []
    for k, v in updates.items():
        set_clauses.append(f"{k} = %s")
        params.append(v)
    params.append(clean_id)

    sql = f"UPDATE delivery_partners SET {', '.join(set_clauses)} WHERE id = %s"
    try:
        execute_query(sql, tuple(params))
    except Exception as e:
        logger.warning(f"Notice: Update delivery_partners in TiDB: {e}")
        if not is_mock_allowed():
            raise RuntimeError(f"DATABASE_WRITE_FAILED: {e}")

    return get_delivery_partner_by_id(clean_id)


# ==============================================================================
# CREDENTIALS & PASSWORD MANAGEMENT
# ==============================================================================

def create_or_update_partner_credentials(
    partner_id: str,
    password_hash: Optional[str] = None,
    must_change_password: bool = False,
    setup_token: Optional[str] = None,
    setup_token_expires_at: Optional[str] = None
) -> Dict[str, Any]:
    """Stores or updates partner password hash or activation setup token."""
    clean_id = (partner_id or "").strip()
    now_iso = get_utc_now_iso()

    existing = get_partner_credentials(clean_id) or {}
    record = {
        "partner_id": clean_id,
        "password_hash": password_hash if password_hash is not None else existing.get("password_hash"),
        "must_change_password": must_change_password,
        "setup_token": setup_token if setup_token is not None else existing.get("setup_token"),
        "setup_token_expires_at": setup_token_expires_at if setup_token_expires_at is not None else existing.get("setup_token_expires_at"),
        "credential_issued_at": existing.get("credential_issued_at") or now_iso,
        "last_login_at": existing.get("last_login_at"),
        "failed_login_attempts": existing.get("failed_login_attempts", 0),
        "lockout_until": existing.get("lockout_until"),
        "updated_at": now_iso,
    }

    if is_mock_allowed():
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id] = dict(record)

    try:
        execute_query("""
            INSERT INTO delivery_partner_credentials (
                partner_id, password_hash, must_change_password, setup_token,
                setup_token_expires_at, credential_issued_at, failed_login_attempts, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                password_hash = VALUES(password_hash),
                must_change_password = VALUES(must_change_password),
                setup_token = VALUES(setup_token),
                setup_token_expires_at = VALUES(setup_token_expires_at),
                updated_at = VALUES(updated_at)
        """, (
            clean_id, record["password_hash"], record["must_change_password"],
            record["setup_token"], record["setup_token_expires_at"],
            record["credential_issued_at"], record["failed_login_attempts"], record["updated_at"]
        ))
    except Exception as e:
        logger.warning(f"Notice: Credential upsert in TiDB: {e}")
        if not is_mock_allowed():
            raise RuntimeError(f"DATABASE_WRITE_FAILED: {e}")

    return record


def get_partner_credentials(partner_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves partner authentication credentials."""
    clean_id = (partner_id or "").strip()
    try:
        row = fetch_one("SELECT * FROM delivery_partner_credentials WHERE partner_id = %s", (clean_id,))
        if row:
            return row
    except Exception as e:
        logger.warning(f"Database fetch credentials error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        return MOCK_DELIVERY_PARTNER_CREDENTIALS.get(clean_id)
    return None


def record_partner_failed_login(partner_id: str) -> Tuple[int, Optional[str]]:
    """
    Increments failed login attempts. Locks out account for 15 minutes if attempts >= 5.
    Returns (current_attempts, lockout_until_iso).
    """
    clean_id = (partner_id or "").strip()
    creds = get_partner_credentials(clean_id)
    if not creds:
        return 0, None

    attempts = creds.get("failed_login_attempts", 0) + 1
    lockout_until = None
    if attempts >= 5:
        lockout_time = datetime.now(timezone.utc).timestamp() + (15 * 60)
        lockout_until = datetime.fromtimestamp(lockout_time, timezone.utc).isoformat()

    updates = {
        "failed_login_attempts": attempts,
        "lockout_until": lockout_until,
        "updated_at": get_utc_now_iso(),
    }
    if clean_id in MOCK_DELIVERY_PARTNER_CREDENTIALS:
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id].update(updates)

    try:
        execute_query("""
            UPDATE delivery_partner_credentials
            SET failed_login_attempts = %s, lockout_until = %s, updated_at = %s
            WHERE partner_id = %s
        """, (attempts, lockout_until, updates["updated_at"], clean_id))
    except Exception:
        pass

    return attempts, lockout_until


def reset_partner_failed_login(partner_id: str):
    """Resets failed attempts and records last_login_at timestamp."""
    clean_id = (partner_id or "").strip()
    now_iso = get_utc_now_iso()
    updates = {
        "failed_login_attempts": 0,
        "lockout_until": None,
        "last_login_at": now_iso,
        "updated_at": now_iso,
    }
    if clean_id in MOCK_DELIVERY_PARTNER_CREDENTIALS:
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id].update(updates)

    try:
        execute_query("""
            UPDATE delivery_partner_credentials
            SET failed_login_attempts = 0, lockout_until = NULL, last_login_at = %s, updated_at = %s
            WHERE partner_id = %s
        """, (now_iso, now_iso, clean_id))
    except Exception:
        pass


def get_partner_by_setup_token(token: str) -> Optional[Dict[str, Any]]:
    """Locates partner credential record by activation/setup token."""
    clean_token = (token or "").strip()
    if not clean_token:
        return None

    try:
        row = fetch_one("SELECT * FROM delivery_partner_credentials WHERE setup_token = %s", (clean_token,))
        if row:
            return row
    except Exception:
        pass

    for cred in MOCK_DELIVERY_PARTNER_CREDENTIALS.values():
        if cred.get("setup_token") == clean_token:
            return cred
    return None


def clear_partner_setup_token(partner_id: str):
    """Invalidates activation setup token after successful password initialization."""
    clean_id = (partner_id or "").strip()
    now_iso = get_utc_now_iso()
    if clean_id in MOCK_DELIVERY_PARTNER_CREDENTIALS:
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id]["setup_token"] = None
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id]["setup_token_expires_at"] = None
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id]["must_change_password"] = False
        MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id]["updated_at"] = now_iso

    try:
        execute_query("""
            UPDATE delivery_partner_credentials
            SET setup_token = NULL, setup_token_expires_at = NULL, must_change_password = FALSE, updated_at = %s
            WHERE partner_id = %s
        """, (now_iso, clean_id))
    except Exception:
        pass


# ==============================================================================
# KYC VERIFICATION CRUD
# ==============================================================================

def init_partner_kyc_record(partner_id: str) -> Dict[str, Any]:
    """Initializes KYC state for a freshly registered partner."""
    clean_id = (partner_id or "").strip()
    now_iso = get_utc_now_iso()
    record = {
        "partner_id": clean_id,
        "pan_number_masked": None,
        "aadhaar_number_masked": None,
        "driving_license_number_masked": None,
        "bank_account_number_masked": None,
        "bank_ifsc_code": None,
        "bank_account_holder_name": None,
        "status": "NOT_STARTED",
        "rejection_reason": None,
        "submitted_at": None,
        "reviewed_by": None,
        "reviewed_at": None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    MOCK_DELIVERY_PARTNER_KYC[clean_id] = dict(record)

    try:
        execute_query("""
            INSERT IGNORE INTO delivery_partner_kyc (
                partner_id, status, created_at, updated_at
            ) VALUES (%s, %s, %s, %s)
        """, (clean_id, record["status"], now_iso, now_iso))
    except Exception:
        pass

    return record


def get_partner_kyc(partner_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves KYC submission for a partner."""
    clean_id = (partner_id or "").strip()
    try:
        row = fetch_one("SELECT * FROM delivery_partner_kyc WHERE partner_id = %s", (clean_id,))
        if row:
            return row
    except Exception as e:
        logger.warning(f"Database fetch KYC error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        return MOCK_DELIVERY_PARTNER_KYC.get(clean_id)
    return None


def update_partner_kyc(partner_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    """Updates KYC fields (documents, status, bank accounts)."""
    clean_id = (partner_id or "").strip()
    kyc = get_partner_kyc(clean_id) or init_partner_kyc_record(clean_id)

    now_iso = get_utc_now_iso()
    updates["updated_at"] = now_iso

    if is_mock_allowed() and clean_id in MOCK_DELIVERY_PARTNER_KYC:
        MOCK_DELIVERY_PARTNER_KYC[clean_id].update(updates)

    set_clauses = []
    params = []
    for k, v in updates.items():
        set_clauses.append(f"{k} = %s")
        params.append(v)
    params.append(clean_id)

    sql = f"UPDATE delivery_partner_kyc SET {', '.join(set_clauses)} WHERE partner_id = %s"
    try:
        execute_query(sql, tuple(params))
    except Exception as e:
        logger.warning(f"Notice: Update delivery_partner_kyc in TiDB: {e}")
        if not is_mock_allowed():
            raise RuntimeError(f"DATABASE_WRITE_FAILED: {e}")

    return get_partner_kyc(clean_id) or {}


def list_pending_partner_kyc() -> List[Dict[str, Any]]:
    """Lists all delivery partners currently awaiting administrative KYC review."""
    pending = []
    try:
        rows = fetch_all("""
            SELECT p.id, p.name, p.email, p.phone, p.vehicle_type, p.vehicle_registration_number,
                   k.status as kyc_status, k.driving_license_number_masked, k.aadhaar_number_masked,
                   k.bank_account_number_masked, k.bank_ifsc_code, k.bank_account_holder_name,
                   k.submitted_at, k.created_at
            FROM delivery_partners p
            JOIN delivery_partner_kyc k ON p.id = k.partner_id
            WHERE k.status IN ('SUBMITTED', 'UNDER_REVIEW')
            ORDER BY k.submitted_at ASC
        """)
        if rows:
            return rows
    except Exception as e:
        logger.warning(f"Database list pending KYC error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    # In-memory fallback
    if is_mock_allowed():
        for pid, k in MOCK_DELIVERY_PARTNER_KYC.items():
            if k.get("status") in ("SUBMITTED", "UNDER_REVIEW"):
                p = MOCK_DELIVERY_PARTNERS.get(pid, {})
                merged = dict(p)
                merged.update({
                    "kyc_status": k.get("status"),
                    "driving_license_number_masked": k.get("driving_license_number_masked"),
                    "aadhaar_number_masked": k.get("aadhaar_number_masked"),
                    "bank_account_number_masked": k.get("bank_account_number_masked"),
                    "bank_ifsc_code": k.get("bank_ifsc_code"),
                    "bank_account_holder_name": k.get("bank_account_holder_name"),
                    "submitted_at": k.get("submitted_at"),
                })
                pending.append(merged)
    return pending


# ==============================================================================
# DOCUMENT METADATA CRUD
# ==============================================================================

def add_partner_document(data: Dict[str, Any]) -> Dict[str, Any]:
    """Records uploaded KYC document metadata."""
    doc_id = data.get("id") or f"DOC-{secrets.token_hex(6).upper()}"
    now_iso = get_utc_now_iso()

    record = {
        "id": doc_id,
        "partner_id": data["partner_id"],
        "document_type": data["document_type"].upper(),
        "document_file_name": data["document_file_name"],
        "document_mime_type": data["document_mime_type"],
        "document_file_size": data["document_file_size"],
        "document_storage_path": data["document_storage_path"],
        "document_hash": data["document_hash"],
        "is_verified": False,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    if is_mock_allowed():
        MOCK_DELIVERY_PARTNER_DOCUMENTS[doc_id] = dict(record)

    try:
        execute_query("""
            INSERT INTO delivery_partner_documents (
                id, partner_id, document_type, document_file_name, document_mime_type,
                document_file_size, document_storage_path, document_hash, is_verified,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            record["id"], record["partner_id"], record["document_type"],
            record["document_file_name"], record["document_mime_type"],
            record["document_file_size"], record["document_storage_path"],
            record["document_hash"], record["is_verified"],
            record["created_at"], record["updated_at"]
        ))
    except Exception as e:
        logger.warning(f"Notice: Insert delivery_partner_documents in TiDB: {e}")
        if not is_mock_allowed():
            raise RuntimeError(f"DATABASE_WRITE_FAILED: {e}")

    return record


def get_partner_documents(partner_id: str) -> List[Dict[str, Any]]:
    """Fetches all document metadata belonging to a partner."""
    clean_id = (partner_id or "").strip()
    try:
        rows = fetch_all("SELECT * FROM delivery_partner_documents WHERE partner_id = %s", (clean_id,))
        if rows:
            return rows
    except Exception as e:
        logger.warning(f"Database fetch documents error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        return [d for d in MOCK_DELIVERY_PARTNER_DOCUMENTS.values() if d.get("partner_id") == clean_id]
    return []


def get_partner_document_by_id(doc_id: str) -> Optional[Dict[str, Any]]:
    """Fetches single document metadata by ID."""
    clean_id = (doc_id or "").strip()
    try:
        row = fetch_one("SELECT * FROM delivery_partner_documents WHERE id = %s", (clean_id,))
        if row:
            return row
    except Exception as e:
        logger.warning(f"Database fetch document by id error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    if is_mock_allowed():
        return MOCK_DELIVERY_PARTNER_DOCUMENTS.get(clean_id)
    return None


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


# Auto-initialize tables on module import in normal running environments
try:
    init_delivery_tables()
except Exception as _e:
    logger.debug(f"Delivery tables auto-initialization skipped: {_e}")
