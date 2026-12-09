"""
Payent Delivery Partner Database Module (Phase 2 Foundation)
Provides relational schema management, parameterized SQL operations, and
in-memory fallback state for Delivery Partner registration, credentials, KYC, and documents.
"""

import os
import json
import secrets
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple
from fastapi import HTTPException, status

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
MOCK_DELIVERY_PARTNER_AUDIT_LOGS: List[Dict[str, Any]] = []
MOCK_DELIVERY_AGENT_ISSUES: Dict[str, Dict[str, Any]] = {}
MOCK_DELIVERY_AGENT_ISSUE_MESSAGES: List[Dict[str, Any]] = []
MOCK_DELIVERY_FAQS: Dict[str, Dict[str, Any]] = {}
MOCK_DELIVERY_PAYOUT_SETTINGS: List[Dict[str, Any]] = []
MOCK_DELIVERY_EARNINGS: Dict[str, Dict[str, Any]] = {}

def get_utc_now_iso() -> str:
    """Returns current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


def is_mock_allowed() -> bool:
    """
    Determines if in-memory mock fallback is permitted.
    STRICT SECURITY RULE: Mock fallback is allowed ONLY under pytest or testing harnesses.
    In development, staging, or production, a database failure must fail safely (e.g. 500/503)
    and never fall back to mock data.
    """
    if os.environ.get("ALLOW_STAGING_DB_TESTS", "").strip().lower() in ("true", "1"):
        try:
            from database import is_staging_db_test_allowed
            if is_staging_db_test_allowed():
                return False
        except Exception:
            raise
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TESTING"):
        return True
    return False


# ==============================================================================
# SCHEMA INITIALIZATION (Phase 2 Tables)
# ==============================================================================

def init_delivery_tables():
    """
    Ensures Phase 2 delivery partner relational tables exist in TiDB Cloud.
    Safe, idempotent, and non-destructive.
    """
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TESTING"):
        try:
            from database import is_staging_db_test_allowed
            if not is_staging_db_test_allowed():
                return
        except Exception:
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
                address VARCHAR(500) NULL,
                pincode VARCHAR(20) NULL,
                status VARCHAR(50) NOT NULL DEFAULT 'REGISTERED',
                is_online BOOLEAN NOT NULL DEFAULT FALSE,
                is_busy BOOLEAN NOT NULL DEFAULT FALSE,
                current_latitude DECIMAL(10, 8) NULL,
                current_longitude DECIMAL(11, 8) NULL,
                current_location_name VARCHAR(255) NULL,
                last_location_updated_at VARCHAR(100) NULL,
                total_deliveries_completed INT NOT NULL DEFAULT 0,
                rating DECIMAL(3, 2) NOT NULL DEFAULT 5.00,
                created_at VARCHAR(100) NOT NULL,
                updated_at VARCHAR(100) NOT NULL
            )
        """)
        add_column_safely("delivery_partners", "address VARCHAR(500) NULL")
        add_column_safely("delivery_partners", "pincode VARCHAR(20) NULL")
        add_column_safely("delivery_partners", "current_location_name VARCHAR(255) NULL")
        add_column_safely("delivery_partners", "email_verified BOOLEAN NOT NULL DEFAULT FALSE")
        add_index_safely("delivery_partners", "idx_del_partners_email", "email")
        add_index_safely("delivery_partners", "idx_del_partners_phone", "phone")
        add_index_safely("delivery_partners", "idx_del_partners_status", "status")

        # 2. delivery_partner_credentials
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_partner_credentials (
                partner_id VARCHAR(255) PRIMARY KEY,
                password_hash VARCHAR(255) NULL,
                mpin_hash VARCHAR(255) NULL,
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
        add_column_safely("delivery_partner_credentials", "mpin_hash VARCHAR(255) NULL")
        add_column_safely("delivery_partner_credentials", "password_self_set BOOLEAN NOT NULL DEFAULT FALSE")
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

        # 5. delivery_partner_admin_audit_logs
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_partner_admin_audit_logs (
                id VARCHAR(255) PRIMARY KEY,
                partner_id VARCHAR(255) NOT NULL,
                admin_email VARCHAR(255) NOT NULL,
                action VARCHAR(50) NOT NULL,
                reason TEXT NULL,
                metadata JSON NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_partner_admin_audit_logs", "idx_del_audit_partner_created", "partner_id, created_at")

        # 6. delivery_agent_issues
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_agent_issues (
                id VARCHAR(64) PRIMARY KEY,
                partner_id VARCHAR(64) NOT NULL,
                delivery_id VARCHAR(64) NULL,
                category VARCHAR(64) NOT NULL,
                priority VARCHAR(32) NOT NULL DEFAULT 'MEDIUM',
                status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
                subject VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                assigned_admin VARCHAR(128) NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                resolved_at DATETIME(3) NULL
            )
        """)
        add_index_safely("delivery_agent_issues", "idx_del_issues_status_pri_dt", "status, priority, created_at")
        add_index_safely("delivery_agent_issues", "idx_del_issues_partner_dt", "partner_id, created_at")
        add_index_safely("delivery_agent_issues", "idx_del_issues_delivery_id", "delivery_id")

        # 7. delivery_agent_issue_messages
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_agent_issue_messages (
                id VARCHAR(64) PRIMARY KEY,
                issue_id VARCHAR(64) NOT NULL,
                author_type VARCHAR(32) NOT NULL,
                author_id VARCHAR(128) NOT NULL,
                body TEXT NOT NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_agent_issue_messages", "idx_del_issue_msgs_issue_dt", "issue_id, created_at")

        # 8. delivery_faqs
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_faqs (
                id VARCHAR(64) PRIMARY KEY,
                category VARCHAR(64) NOT NULL,
                question VARCHAR(255) NOT NULL,
                answer TEXT NOT NULL,
                sort_order INT NOT NULL DEFAULT 0,
                is_published TINYINT NOT NULL DEFAULT 1,
                language VARCHAR(10) NOT NULL DEFAULT 'en',
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_faqs", "idx_del_faqs_pub_cat_sort", "is_published, category, sort_order")

        # 9. delivery_payout_settings
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_payout_settings (
                id VARCHAR(64) PRIMARY KEY,
                outbound_fee_paise INT NOT NULL,
                return_fee_paise INT NOT NULL,
                currency VARCHAR(3) NOT NULL DEFAULT 'INR',
                is_active TINYINT NOT NULL DEFAULT 1,
                created_by VARCHAR(128) NOT NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_payout_settings", "idx_payout_settings_active", "is_active")

        # 10. delivery_earnings
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_earnings (
                id VARCHAR(64) PRIMARY KEY,
                partner_id VARCHAR(64) NOT NULL,
                delivery_id VARCHAR(64) NOT NULL,
                delivery_type VARCHAR(32) NOT NULL,
                amount_paise INT NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
                settings_id VARCHAR(64) NOT NULL,
                accrued_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                approved_by VARCHAR(128) NULL,
                approved_at DATETIME(3) NULL,
                paid_at DATETIME(3) NULL,
                paid_reference VARCHAR(100) NULL,
                void_reason VARCHAR(255) NULL,
                UNIQUE KEY uq_delivery_earnings_delivery_id (delivery_id)
            )
        """)
        add_index_safely("delivery_earnings", "idx_del_earn_partner_status", "partner_id, status")
        add_index_safely("delivery_earnings", "idx_del_earn_status_accrued", "status, accrued_at")

        # 11. delivery_dispatch_queue
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_dispatch_queue (
                id VARCHAR(64) PRIMARY KEY,
                delivery_id VARCHAR(255) NOT NULL,
                booking_id VARCHAR(255) NULL,
                service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT',
                dispatch_mode VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',
                priority_score INT NOT NULL DEFAULT 100,
                scheduled_dispatch_at DATETIME(3) NULL,
                status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
                current_round INT NOT NULL DEFAULT 1,
                max_rounds INT NOT NULL DEFAULT 3,
                broadcast_radius_km DOUBLE NOT NULL DEFAULT 10.0,
                dispatched_at DATETIME(3) NULL,
                claimed_at DATETIME(3) NULL,
                expires_at DATETIME(3) NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_dispatch_queue", "idx_ddq_status_sched", "status, scheduled_dispatch_at")
        add_index_safely("delivery_dispatch_queue", "idx_ddq_delivery", "delivery_id")
        add_index_safely("delivery_dispatch_queue", "idx_ddq_booking", "booking_id")

        # 12. delivery_assignments
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_assignments (
                id VARCHAR(64) PRIMARY KEY,
                delivery_id VARCHAR(255) NOT NULL,
                queue_entry_id VARCHAR(64) NULL,
                round_number INT NOT NULL DEFAULT 1,
                partner_id VARCHAR(64) NOT NULL,
                offer_type VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',
                status VARCHAR(32) NOT NULL DEFAULT 'OFFERED',
                offered_at DATETIME(3) NULL,
                expires_at DATETIME(3) NULL,
                accepted_at DATETIME(3) NULL,
                rejected_at DATETIME(3) NULL,
                rejection_reason VARCHAR(255) NULL,
                is_active_delivery_claim TINYINT(1) NULL,
                is_active_partner_claim TINYINT(1) NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_assignments", "idx_da_partner_status", "partner_id, status, expires_at")
        add_index_safely("delivery_assignments", "idx_da_delivery_status", "delivery_id, status")
        add_index_safely("delivery_assignments", "idx_da_queue_status", "queue_entry_id, status")

        # 13. delivery_status_history
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_status_history (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                delivery_id VARCHAR(255) NOT NULL,
                from_status VARCHAR(64) NULL,
                to_status VARCHAR(64) NOT NULL,
                actor_type VARCHAR(32) NOT NULL,
                actor_id VARCHAR(128) NULL,
                reason VARCHAR(500) NULL,
                metadata TEXT NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            )
        """)
        add_index_safely("delivery_status_history", "idx_dsh_delivery", "delivery_id, created_at")

        # Ensure delivery_partners table has dispatch cooldown columns
        add_column_safely("delivery_partners", "consecutive_rejections INT DEFAULT 0")
        add_column_safely("delivery_partners", "cooldown_until VARCHAR(100) NULL")

        # Ensure deliveries table has dispatch-required columns
        add_column_safely("deliveries", "delivery_type VARCHAR(50) NOT NULL DEFAULT 'OUTBOUND'")
        add_column_safely("deliveries", "service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT'")
        add_column_safely("deliveries", "assigned_at VARCHAR(100) NULL")
        add_column_safely("deliveries", "cancellation_reason VARCHAR(255) NULL")
        add_column_safely("deliveries", "pickup_pin VARCHAR(10) NULL")
        add_column_safely("deliveries", "dropoff_pin VARCHAR(10) NULL")
        add_column_safely("deliveries", "pickup_photos LONGTEXT NULL")
        add_column_safely("deliveries", "dropoff_photos LONGTEXT NULL")

        # 14. delivery_idempotency_keys
        execute_query("""
            CREATE TABLE IF NOT EXISTS delivery_idempotency_keys (
                id VARCHAR(64) PRIMARY KEY,
                idempotency_key VARCHAR(255) NOT NULL,
                actor_id VARCHAR(255) NOT NULL,
                actor_role VARCHAR(64) NOT NULL,
                endpoint VARCHAR(255) NOT NULL,
                request_hash VARCHAR(64) NOT NULL,
                processing_status VARCHAR(32) NOT NULL DEFAULT 'PROCESSING',
                response_code INT NULL,
                response_body LONGTEXT NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                expires_at DATETIME(3) NULL
            )
        """)
        add_index_safely(
            "delivery_idempotency_keys",
            "uniq_del_idemp_scope",
            "actor_id, actor_role, endpoint, idempotency_key",
            unique=True,
        )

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


def escape_like_clause(val: str) -> str:
    """Escapes SQL LIKE wildcard characters for parameterized queries."""
    return val.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def list_delivery_partners(
    limit: int = 20,
    offset: int = 0,
    q: Optional[str] = None,
    status: Optional[str] = None,
    kyc_status: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Lists delivery partners with server-side pagination, search, and filters.
    Hides 'DELETED' partners by default; shows them only when explicitly requested via status='DELETED'.
    All LIKE queries use escaped wildcards and strict query parameterization.
    """
    limit = max(1, min(int(limit), 100))
    offset = max(0, int(offset))

    # Build DB SQL
    where_clauses = []
    params: List[Any] = []

    # 1. DELETED visibility & Status filter
    if status and status.strip():
        st = status.strip().upper()
        where_clauses.append("p.status = %s")
        params.append(st)
    else:
        # Default: hide DELETED partners
        where_clauses.append("p.status != 'DELETED'")

    # 2. KYC status filter
    if kyc_status and kyc_status.strip():
        kst = kyc_status.strip().upper()
        if kst in ("SUBMITTED", "UNDER_REVIEW", "PENDING"):
            where_clauses.append("k.status IN ('SUBMITTED', 'UNDER_REVIEW')")
        else:
            where_clauses.append("k.status = %s")
            params.append(kst)

    # 3. Search query q (ID, name, phone, email) with escaped wildcards
    if q and q.strip():
        escaped_q = escape_like_clause(q.strip())
        pattern = f"%{escaped_q}%"
        where_clauses.append(
            "(p.id LIKE %s ESCAPE '\\\\' OR p.name LIKE %s ESCAPE '\\\\' OR p.phone LIKE %s ESCAPE '\\\\' OR p.email LIKE %s ESCAPE '\\\\')"
        )
        params.extend([pattern, pattern, pattern, pattern])

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    data_query = f"""
        SELECT p.id, p.name, p.email, p.phone, p.address, p.pincode,
               p.vehicle_type, p.vehicle_registration_number,
               p.status, p.is_online, p.is_busy, p.created_at, p.updated_at,
               COALESCE(k.status, 'NOT_STARTED') AS kyc_status
        FROM delivery_partners p
        LEFT JOIN delivery_partner_kyc k ON p.id = k.partner_id
        WHERE {where_sql}
        ORDER BY p.created_at DESC
        LIMIT %s OFFSET %s
    """
    count_query = f"""
        SELECT COUNT(*) as total
        FROM delivery_partners p
        LEFT JOIN delivery_partner_kyc k ON p.id = k.partner_id
        WHERE {where_sql}
    """

    try:
        total_row = fetch_one(count_query, tuple(params))
        total_count = total_row.get("total", 0) if total_row else 0

        data_params = list(params) + [limit, offset]
        rows = fetch_all(data_query, tuple(data_params)) or []
        if rows or not is_mock_allowed():
            return rows, total_count
    except Exception as e:
        logger.warning(f"Database list_delivery_partners error: {e}")
        if not is_mock_allowed():
            raise RuntimeError("DATABASE_UNAVAILABLE")

    # In-memory mock fallback (TESTING/PYTEST ONLY)
    if is_mock_allowed():
        matched = []
        for pid, p in MOCK_DELIVERY_PARTNERS.items():
            k = MOCK_DELIVERY_PARTNER_KYC.get(pid, {})
            p_status = (p.get("status") or "REGISTERED").upper()
            k_status = (k.get("status") or "NOT_STARTED").upper()

            # Status filter
            if status and status.strip():
                if p_status != status.strip().upper():
                    continue
            else:
                if p_status == "DELETED":
                    continue

            # KYC status filter
            if kyc_status and kyc_status.strip():
                kst = kyc_status.strip().upper()
                if kst in ("SUBMITTED", "UNDER_REVIEW", "PENDING"):
                    if k_status not in ("SUBMITTED", "UNDER_REVIEW"):
                        continue
                elif k_status != kst:
                    continue

            # Search query
            if q and q.strip():
                q_lower = q.strip().lower()
                id_match = q_lower in (p.get("id") or "").lower()
                name_match = q_lower in (p.get("name") or "").lower()
                phone_match = q_lower in (p.get("phone") or "").lower()
                email_match = q_lower in (p.get("email") or "").lower()
                if not (id_match or name_match or phone_match or email_match):
                    continue

            item = {
                "id": p.get("id"),
                "name": p.get("name"),
                "email": p.get("email"),
                "phone": p.get("phone"),
                "address": p.get("address"),
                "pincode": p.get("pincode"),
                "vehicle_type": p.get("vehicle_type"),
                "vehicle_registration_number": p.get("vehicle_registration_number"),
                "status": p_status,
                "is_online": bool(p.get("is_online", False)),
                "is_busy": bool(p.get("is_busy", False)),
                "created_at": p.get("created_at"),
                "updated_at": p.get("updated_at"),
                "kyc_status": k_status,
            }
            matched.append(item)

        matched.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        total = len(matched)
        return matched[offset : offset + limit], total

    return [], 0


# ==============================================================================
# CREDENTIALS & PASSWORD MANAGEMENT
# ==============================================================================

def create_or_update_partner_credentials(
    partner_id: str,
    password_hash: Optional[str] = None,
    must_change_password: bool = False,
    setup_token: Optional[str] = None,
    setup_token_expires_at: Optional[str] = None,
    password_self_set: Optional[bool] = None,
) -> Dict[str, Any]:
    """Stores or updates partner password hash or activation setup token."""
    clean_id = (partner_id or "").strip()
    now_iso = get_utc_now_iso()

    existing = get_partner_credentials(clean_id) or {}
    self_set_val = (
        bool(password_self_set)
        if password_self_set is not None
        else bool(existing.get("password_self_set", False))
    )
    record = {
        "partner_id": clean_id,
        "password_hash": password_hash if password_hash is not None else existing.get("password_hash"),
        "must_change_password": must_change_password,
        "setup_token": setup_token if setup_token is not None else existing.get("setup_token"),
        "setup_token_expires_at": setup_token_expires_at if setup_token_expires_at is not None else existing.get("setup_token_expires_at"),
        "password_self_set": self_set_val,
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
                setup_token_expires_at, password_self_set, credential_issued_at, failed_login_attempts, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                password_hash = VALUES(password_hash),
                must_change_password = VALUES(must_change_password),
                setup_token = VALUES(setup_token),
                setup_token_expires_at = VALUES(setup_token_expires_at),
                password_self_set = VALUES(password_self_set),
                updated_at = VALUES(updated_at)
        """, (
            clean_id, record["password_hash"], record["must_change_password"],
            record["setup_token"], record["setup_token_expires_at"],
            record["password_self_set"],
            record["credential_issued_at"], record["failed_login_attempts"], record["updated_at"]
        ))
    except Exception as e:
        logger.warning(f"Notice: Credential upsert in TiDB: {e}")
        if not is_mock_allowed():
            raise RuntimeError(f"DATABASE_WRITE_FAILED: {e}")

    return record


def find_partner_by_phone_flexible(phone: str) -> Optional[Dict[str, Any]]:
    """Matches partner by exact phone, +91-prefixed 10-digit, or raw 10-digit suffix."""
    clean = (phone or "").strip()
    digits = "".join(ch for ch in clean if ch.isdigit())
    last10 = digits[-10:] if len(digits) >= 10 else digits
    candidates = []
    for c in (clean, f"+91{last10}" if last10 else "", last10):
        if c and c not in candidates:
            candidates.append(c)

    for candidate in candidates:
        partner = get_delivery_partner_by_phone(candidate)
        if partner:
            return partner

    if last10:
        try:
            row = fetch_one(
                "SELECT * FROM delivery_partners WHERE RIGHT(REPLACE(REPLACE(phone, ' ', ''), '+', ''), 10) = %s LIMIT 1",
                (last10,),
            )
            if row:
                return row
        except Exception as e:
            logger.warning(f"Database flexible phone lookup error: {e}")
    return None


def save_partner_mpin(partner_id: str, mpin_hash: str) -> Dict[str, Any]:
    """Stores or updates a partner's 4-digit MPIN hash."""
    clean_id = (partner_id or "").strip()
    now_iso = get_utc_now_iso()
    existing = get_partner_credentials(clean_id) or {}
    record = {
        "partner_id": clean_id,
        "password_hash": existing.get("password_hash"),
        "mpin_hash": mpin_hash,
        "must_change_password": existing.get("must_change_password", False),
        "setup_token": existing.get("setup_token"),
        "setup_token_expires_at": existing.get("setup_token_expires_at"),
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
                partner_id, password_hash, mpin_hash, must_change_password, setup_token,
                setup_token_expires_at, credential_issued_at, failed_login_attempts, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                mpin_hash = VALUES(mpin_hash),
                updated_at = VALUES(updated_at)
        """, (
            clean_id, record["password_hash"], mpin_hash, record["must_change_password"],
            record["setup_token"], record["setup_token_expires_at"],
            record["credential_issued_at"], record["failed_login_attempts"], record["updated_at"]
        ))
    except Exception as e:
        logger.warning(f"Notice: MPIN upsert in TiDB: {e}")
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
# AUDIT LOGGING & SOFT DELETE OPERATIONS
# ==============================================================================

def record_admin_audit_log(
    partner_id: str,
    admin_email: str,
    action: str,
    reason: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Records an administrative audit log entry with DATETIME(3) precision.
    Gracefully handles absence of the audit table on database without breaking operations.
    """
    clean_pid = (partner_id or "").strip()
    clean_email = (admin_email or "").strip().lower()
    log_id = f"AUD-{secrets.token_hex(12)}"
    now = datetime.now(timezone.utc)

    if is_mock_allowed():
        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": log_id,
            "partner_id": clean_pid,
            "admin_email": clean_email,
            "action": action,
            "reason": reason,
            "metadata": metadata or {},
            "created_at": now.isoformat(),
        })
        return

    try:
        meta_json = json.dumps(metadata) if metadata else None
        execute_query(
            """
            INSERT INTO delivery_partner_admin_audit_logs
            (id, partner_id, admin_email, action, reason, metadata, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (log_id, clean_pid, clean_email, action, reason, meta_json, now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]),
        )
    except Exception as e:
        logger.error(f"Error inserting admin audit log for {action} on {clean_pid}: {e}", exc_info=True)


def soft_delete_delivery_partner(
    partner_id: str,
    admin_email: str,
    reason: str,
) -> Dict[str, Any]:
    """
    Executes an atomic soft delete and PII anonymization of a delivery partner:
    - Row-locked SELECT ... FOR UPDATE inside a single transaction.
    - Re-checks is_busy and ACCEPTED assignments on non-terminal deliveries (409 if any).
    - Automatically cancels any OFFERED broadcast assignments inside the transaction.
    - Anonymizes delivery_partners (name, email, phone, vehicle reg, location cleared, status=DELETED).
    - Clears credentials (password_hash, setup_token, lockout).
    - Clears KYC (bank_ifsc_code, bank_account_holder_name, masked numbers, rejection_reason).
    - Clears documents (files deleted from disk, DB fields set to DELETED).
    - Anonymizes deliveries denormalized fields (delivery_boy_name='Deleted Partner', delivery_boy_phone=NULL).
    - Anonymizes notifications (audience_role='DELIVERY_PARTNER' recipient anonymized, phone/email redacted from message).
    - Clears location/free-text keys (latitude, longitude, notes) from delivery_status_history metadata for actor_id=partner.
    - Records admin audit log with no deleted PII.
    """
    clean_id = (partner_id or "").strip()
    clean_admin = (admin_email or "").strip().lower()
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A mandatory deletion reason is required.")

    if is_mock_allowed():
        partner = MOCK_DELIVERY_PARTNERS.get(clean_id)
        if not partner:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery partner not found.")
        if partner.get("status") == "DELETED":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Delivery partner is already deleted.")

        # 1. Re-check is_busy
        if partner.get("is_busy"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete partner: active delivery currently in progress.")

        # 2. Re-check ACCEPTED assignments on non-terminal deliveries
        try:
            from delivery_dispatch_service import MOCK_ASSIGNMENTS
        except ImportError:
            MOCK_ASSIGNMENTS = {}
        try:
            from database import MOCK_DELIVERIES, MOCK_NOTIFICATIONS
        except ImportError:
            MOCK_DELIVERIES = {}
            MOCK_NOTIFICATIONS = {}

        for asgn in list(MOCK_ASSIGNMENTS.values()):
            if asgn.get("partner_id") == clean_id and asgn.get("status") == "ACCEPTED":
                del_id = asgn.get("delivery_id")
                deliv = MOCK_DELIVERIES.get(del_id) if del_id else None
                if deliv is None or deliv.get("status") not in ("DELIVERED", "CANCELLED", "RETURNED"):
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete partner: has accepted assignments on active deliveries.")

        for d in list(MOCK_DELIVERIES.values()):
            if d.get("delivery_boy_id") == clean_id and d.get("status") not in ("DELIVERED", "CANCELLED", "RETURNED"):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete partner: active deliveries exist.")

        # 3. Cancel any OFFERED broadcast assignments inside the transaction
        now_iso = get_utc_now_iso()
        for asgn in list(MOCK_ASSIGNMENTS.values()):
            if asgn.get("partner_id") == clean_id and asgn.get("status") == "OFFERED":
                asgn["status"] = "CANCELLED"
                asgn["updated_at"] = now_iso

        # 4. Anonymize partner record
        orig_name = partner.get("name") or ""
        orig_email = partner.get("email") or ""
        orig_phone = partner.get("phone") or ""
        anonymized_email = f"deleted_{clean_id}@anonymized.local"
        anonymized_phone = f"+00000000_{clean_id}"

        partner.update({
            "status": "DELETED",
            "name": "Deleted Partner",
            "email": anonymized_email,
            "phone": anonymized_phone,
            "vehicle_registration_number": None,
            "address": None,
            "pincode": None,
            "current_latitude": None,
            "current_longitude": None,
            "current_location_name": None,
            "last_location_updated_at": None,
            "is_online": False,
            "is_busy": False,
            "updated_at": now_iso,
        })

        # 5. Clear credentials
        if clean_id in MOCK_DELIVERY_PARTNER_CREDENTIALS:
            MOCK_DELIVERY_PARTNER_CREDENTIALS[clean_id].update({
                "password_hash": None,
                "setup_token": None,
                "setup_token_expires_at": None,
                "lockout_until": None,
                "updated_at": now_iso,
            })

        # 6. Clear KYC sensitive fields and rejection_reason, set status = DELETED
        if clean_id in MOCK_DELIVERY_PARTNER_KYC:
            MOCK_DELIVERY_PARTNER_KYC[clean_id].update({
                "status": "DELETED",
                "pan_number_masked": None,
                "aadhaar_number_masked": None,
                "driving_license_number_masked": None,
                "bank_account_number_masked": None,
                "bank_ifsc_code": None,
                "bank_account_holder_name": None,
                "rejection_reason": None,
                "updated_at": now_iso,
            })

        # 7. Clear documents & delete files on disk (log failures)
        try:
            from kyc_storage import get_kyc_storage
            get_kyc_storage().delete_partner_files(clean_id)
        except Exception as ke:
            logger.warning(f"Notice: kyc_storage file deletion error for {clean_id}: {ke}")

        for doc in list(MOCK_DELIVERY_PARTNER_DOCUMENTS.values()):
            if doc.get("partner_id") == clean_id:
                path = doc.get("document_storage_path")
                if path and os.path.exists(path):
                    try:
                        os.remove(path)
                    except Exception as fe:
                        logger.error(f"Failed to remove document file on disk ({path}): {fe}")
                doc.update({
                    "document_file_name": "DELETED",
                    "document_hash": "DELETED",
                    "document_storage_path": "DELETED",
                    "updated_at": now_iso,
                })

        # 8. Anonymize deliveries denormalized fields
        for d in list(MOCK_DELIVERIES.values()):
            if d.get("delivery_boy_id") == clean_id:
                d["delivery_boy_name"] = "Deleted Partner"
                d["delivery_boy_phone"] = None

        # 9. Anonymize notifications (scrub email, phone, and name)
        for n in list(MOCK_NOTIFICATIONS.values()):
            if n.get("audience_role") == "DELIVERY_PARTNER":
                if n.get("user_email") in (orig_email, clean_id):
                    n["user_email"] = f"deleted_partner_{clean_id}@anonymized.local"
                msg = n.get("message") or ""
                title = n.get("title") or ""
                if orig_phone:
                    msg = msg.replace(orig_phone, "[REDACTED]")
                    title = title.replace(orig_phone, "[REDACTED]")
                if orig_email:
                    msg = msg.replace(orig_email, "[REDACTED]")
                    title = title.replace(orig_email, "[REDACTED]")
                if orig_name and orig_name != "Deleted Partner":
                    msg = msg.replace(orig_name, "[REDACTED]")
                    title = title.replace(orig_name, "[REDACTED]")
                n["message"] = msg
                n["title"] = title

        # 10. Clear location/free-text keys from delivery_status_history metadata
        try:
            from delivery_dispatch_service import MOCK_STATUS_HISTORY
            for h in MOCK_STATUS_HISTORY:
                if h.get("actor_id") == clean_id and isinstance(h.get("metadata"), dict):
                    h["metadata"].pop("notes", None)
                    h["metadata"].pop("latitude", None)
                    h["metadata"].pop("longitude", None)
        except Exception:
            pass

        # 11. Revoke active tokens in token store
        try:
            from database import revoke_token
            revoke_token(f"partner_del_{clean_id}", clean_id, int(datetime.now(timezone.utc).timestamp()) + 86400)
        except Exception:
            pass

        # 12. Scrub delivery_agent_issues and delivery_agent_issue_messages for deleted partner
        for issue in MOCK_DELIVERY_AGENT_ISSUES.values():
            if issue.get("partner_id") == clean_id:
                issue["subject"] = "[Removed]"
                issue["description"] = "[Removed]"
                issue["updated_at"] = now_iso

        for msg in MOCK_DELIVERY_AGENT_ISSUE_MESSAGES:
            if msg.get("author_type") == "PARTNER" and msg.get("author_id") == clean_id:
                msg["body"] = "[Removed]"

        # 13. Record audit log (contains no deleted PII)
        record_admin_audit_log(
            partner_id=clean_id,
            admin_email=clean_admin,
            action="DELETE_PARTNER",
            reason=clean_reason,
            metadata={"partner_id": clean_id},
        )

        return {
            "partner_id": clean_id,
            "status": "DELETED",
        }

    # DB mode
    conn = get_db_connection()
    if not conn:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable.")

    try:
        conn.autocommit(False)
        with conn.cursor() as cursor:
            # 1. SELECT FOR UPDATE
            cursor.execute("SELECT * FROM delivery_partners WHERE id = %s FOR UPDATE", (clean_id,))
            partner = cursor.fetchone()
            if not partner:
                conn.rollback()
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery partner not found.")
            if partner.get("status") == "DELETED":
                conn.rollback()
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Delivery partner is already deleted.")

            # 2. Re-check is_busy
            if partner.get("is_busy"):
                conn.rollback()
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete partner: active delivery currently in progress.")

            # 3. Re-check ACCEPTED assignments on non-terminal deliveries
            cursor.execute("""
                SELECT da.id FROM delivery_assignments da
                LEFT JOIN deliveries d ON da.delivery_id = d.id
                WHERE da.partner_id = %s AND da.status = 'ACCEPTED'
                AND (d.status IS NULL OR d.status NOT IN ('DELIVERED', 'CANCELLED', 'RETURNED'))
            """, (clean_id,))
            if cursor.fetchone():
                conn.rollback()
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete partner: has accepted assignments on active deliveries.")

            # 4. Check deliveries for active jobs
            cursor.execute("""
                SELECT id FROM deliveries 
                WHERE delivery_boy_id = %s AND status NOT IN ('DELIVERED', 'CANCELLED', 'RETURNED')
            """, (clean_id,))
            if cursor.fetchone():
                conn.rollback()
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot delete partner: active deliveries exist.")

            # 5. Cancel any OFFERED assignments
            now_iso = get_utc_now_iso()
            cursor.execute("""
                UPDATE delivery_assignments 
                SET status = 'CANCELLED', updated_at = %s 
                WHERE partner_id = %s AND status = 'OFFERED'
            """, (now_iso, clean_id))

            # 6. Anonymize delivery_partners record
            orig_name = partner.get("name") or ""
            orig_email = partner.get("email") or ""
            orig_phone = partner.get("phone") or ""
            anonymized_email = f"deleted_{clean_id}@anonymized.local"
            anonymized_phone = f"+00000000_{clean_id}"

            cursor.execute("""
                UPDATE delivery_partners
                SET status = 'DELETED',
                    name = 'Deleted Partner',
                    email = %s,
                    phone = %s,
                    vehicle_registration_number = NULL,
                    address = NULL,
                    pincode = NULL,
                    current_latitude = NULL,
                    current_longitude = NULL,
                    current_location_name = NULL,
                    last_location_updated_at = NULL,
                    is_online = FALSE,
                    is_busy = FALSE,
                    updated_at = %s
                WHERE id = %s
            """, (anonymized_email, anonymized_phone, now_iso, clean_id))

            # 7. Clear credentials
            cursor.execute("""
                UPDATE delivery_partner_credentials
                SET password_hash = NULL,
                    setup_token = NULL,
                    setup_token_expires_at = NULL,
                    lockout_until = NULL,
                    updated_at = %s
                WHERE partner_id = %s
            """, (now_iso, clean_id))

            # 8. Clear KYC sensitive fields and rejection_reason, set status = DELETED
            cursor.execute("""
                UPDATE delivery_partner_kyc
                SET status = 'DELETED',
                    pan_number_masked = NULL,
                    aadhaar_number_masked = NULL,
                    driving_license_number_masked = NULL,
                    bank_account_number_masked = NULL,
                    bank_ifsc_code = NULL,
                    bank_account_holder_name = NULL,
                    rejection_reason = NULL,
                    updated_at = %s
                WHERE partner_id = %s
            """, (now_iso, clean_id))

            # 9. Clean documents on disk & in DB (log file removal failures)
            try:
                from kyc_storage import get_kyc_storage
                get_kyc_storage().delete_partner_files(clean_id)
            except Exception as ke:
                logger.warning(f"Notice: kyc_storage file deletion error for {clean_id}: {ke}")

            cursor.execute("SELECT id, document_storage_path FROM delivery_partner_documents WHERE partner_id = %s", (clean_id,))
            docs = cursor.fetchall() or []
            for doc in docs:
                path = doc.get("document_storage_path")
                if path and os.path.exists(path):
                    try:
                        os.remove(path)
                    except Exception as fe:
                        logger.error(f"Failed to remove document file on disk ({path}): {fe}")
            cursor.execute("""
                UPDATE delivery_partner_documents
                SET document_file_name = 'DELETED',
                    document_hash = 'DELETED',
                    document_storage_path = 'DELETED',
                    updated_at = %s
                WHERE partner_id = %s
            """, (now_iso, clean_id))

            # 10. Anonymize deliveries denormalized fields
            cursor.execute("""
                UPDATE deliveries
                SET delivery_boy_name = 'Deleted Partner',
                    delivery_boy_phone = NULL
                WHERE delivery_boy_id = %s
            """, (clean_id,))

            # 11. Anonymize notifications (scrub email, phone, and name from message and title)
            orig_name = partner.get("name") or ""
            try:
                cursor.execute("""
                    UPDATE notifications
                    SET user_email = %s
                    WHERE audience_role = 'DELIVERY_PARTNER' AND (user_email = %s OR user_email = %s)
                """, (f"deleted_partner_{clean_id}@anonymized.local", orig_email, clean_id))

                if orig_phone:
                    cursor.execute("""
                        UPDATE notifications
                        SET message = REPLACE(message, %s, '[REDACTED]'),
                            title = REPLACE(title, %s, '[REDACTED]')
                        WHERE audience_role = 'DELIVERY_PARTNER'
                    """, (orig_phone, orig_phone))
                if orig_email:
                    cursor.execute("""
                        UPDATE notifications
                        SET message = REPLACE(message, %s, '[REDACTED]'),
                            title = REPLACE(title, %s, '[REDACTED]')
                        WHERE audience_role = 'DELIVERY_PARTNER'
                    """, (orig_email, orig_email))
                if orig_name and orig_name != "Deleted Partner":
                    cursor.execute("""
                        UPDATE notifications
                        SET message = REPLACE(message, %s, '[REDACTED]'),
                            title = REPLACE(title, %s, '[REDACTED]')
                        WHERE audience_role = 'DELIVERY_PARTNER'
                    """, (orig_name, orig_name))
            except Exception as ne:
                logger.warning(f"Notice: scrubbing notifications on delete for {clean_id}: {ne}")

            # 12. Scrub location/free-text keys from delivery_status_history
            try:
                cursor.execute("""
                    UPDATE delivery_status_history
                    SET metadata = JSON_REMOVE(metadata, '$.notes', '$.latitude', '$.longitude')
                    WHERE actor_id = %s AND metadata IS NOT NULL
                """, (clean_id,))
            except Exception as je:
                logger.warning(f"Notice: JSON_REMOVE on delivery_status_history metadata: {je}")

            # 13. Scrub delivery_agent_issues and delivery_agent_issue_messages for deleted partner
            try:
                cursor.execute("""
                    UPDATE delivery_agent_issues
                    SET subject = '[Removed]', description = '[Removed]', updated_at = %s
                    WHERE partner_id = %s
                """, (now_iso, clean_id))

                cursor.execute("""
                    UPDATE delivery_agent_issue_messages
                    SET body = '[Removed]'
                    WHERE author_type = 'PARTNER' AND author_id = %s
                """, (clean_id,))
            except Exception as ie:
                logger.warning(f"Notice: scrubbing agent issues on delete: {ie}")

            # 14. Audit log written INSIDE the delete transaction (if insert fails, delete rolls back)
            audit_id = f"AUD-{secrets.token_hex(12)}"
            cursor.execute(
                """
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    audit_id,
                    clean_id,
                    clean_admin,
                    "DELETE_PARTNER",
                    clean_reason,
                    json.dumps({"partner_id": clean_id}),
                    datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                ),
            )

            conn.commit()

        return {
            "partner_id": clean_id,
            "status": "DELETED",
        }
    except HTTPException:
        raise
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        logger.error(f"Error during soft_delete_delivery_partner: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Database transaction failed during partner deletion.")
    finally:
        try:
            conn.close()
        except Exception:
            pass


# Auto-initialize tables on module import in normal running environments
try:
    init_delivery_tables()
except Exception as _e:
    logger.debug(f"Delivery tables auto-initialization skipped: {_e}")
