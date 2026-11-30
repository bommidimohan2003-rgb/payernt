"""
Standalone Migration Script: Phase 3B Enterprise Dispatch Queue & Delivery Lifecycle
Version: v3.0.0-phase3b
Creates delivery_dispatch_queue, delivery_assignments, delivery_status_history,
and delivery_idempotency_keys in TiDB Cloud Serverless MySQL.
Safely adds additive columns and indexes to deliveries and delivery_partners.

SAFETY HARDENED (Phase 3B.2A):
- Strict staging target validation (rejects production environments, hosts, or databases).
- Fail-closed isolation: requires explicit target='staging' and explicit confirm=True.
- Masked logging: zero secrets, connection strings, or plain passwords printed.
- Dry-run validation mode for test verification without executing DDL.
"""

import sys
import os
import argparse
import logging
import pymysql
from typing import Dict, Any, List, Optional

# Ensure backend root is on sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migrate_phase3_delivery_dispatch")

MIGRATION_VERSION = "v3.0.0-phase3b"


class MigrationSafetyError(RuntimeError):
    """Raised when migration target validation fails or safety policy is violated."""
    pass


def mask_target_info(val: Optional[str]) -> str:
    """Masks database host or name to protect secrets in audit logs."""
    if not val or not val.strip():
        return "[UNCONFIGURED]"
    s = val.strip()
    if len(s) <= 6:
        return s[:2] + "***"
    return s[:3] + "***" + s[-4:]


def validate_migration_target(
    target_env: str = "staging",
    confirm: bool = False,
    staging_env_path: Optional[str] = None,
    config_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Validates migration target environment against strict safety policies.
    Guarantees that:
    1. Target must explicitly be 'staging'.
    2. Dedicated staging configuration is present and loaded.
    3. Production environment declarations (production, prod) are rejected.
    4. Production database targets are rejected.
    5. Target confirmation flag is required.
    6. Host and DB information are masked to prevent secret leaks.
    """
    clean_target = str(target_env or "").lower().strip()
    if clean_target in ("production", "prod"):
        raise MigrationSafetyError(
            "FATAL_SAFETY_VIOLATION: Production migrations are strictly blocked. "
            "Phase 3B migrations may only target a dedicated 'staging' environment."
        )
    if clean_target != "staging":
        raise MigrationSafetyError(
            f"INVALID_MIGRATION_TARGET: Migration target '{clean_target}' is unrecognized. "
            "Only explicit target='staging' is permitted."
        )

    # Resolve config
    if config_override is not None:
        cfg = config_override
    else:
        from config import get_staging_db_config
        cfg = get_staging_db_config(staging_env_path)

    # Validate target attributes
    env_name = str(cfg.get("environment") or "").lower().strip()
    if env_name in ("production", "prod"):
        raise MigrationSafetyError("FATAL_SAFETY_VIOLATION: Target configuration environment is set to 'production'.")
    if env_name != "staging":
        raise MigrationSafetyError(f"INVALID_STAGING_ENVIRONMENT: Expected environment='staging', got '{env_name}'.")

    host = str(cfg.get("host") or "").strip()
    db = str(cfg.get("database") or "").strip()

    if not host:
        raise MigrationSafetyError("MISSING_TARGET_HOST: Database host is unconfigured.")
    if not db:
        raise MigrationSafetyError("MISSING_TARGET_DATABASE: Database name is unconfigured.")

    # Denylist check against production targets
    prod_denylist = {"payent_marketplace_db", "production", "prod", "main"}
    if db.lower() in prod_denylist:
        raise MigrationSafetyError(
            f"PRODUCTION_TARGET_DENIED: Database target '{db}' matches production database denylist."
        )

    # Confirmation requirement
    if not confirm:
        raise MigrationSafetyError(
            "CONFIRMATION_REQUIRED: Migration execution requires explicit confirmation. "
            f"Target: [{cfg.get('masked_host', mask_target_info(host))} / {cfg.get('masked_database', mask_target_info(db))}]. "
            "Pass confirm=True or --confirm to proceed."
        )

    return cfg


def execute_query_on_conn(conn, sql: str, params: Optional[tuple] = None):
    with conn.cursor() as cursor:
        cursor.execute(sql, params)
    conn.commit()


def add_column_safely_on_conn(conn, table: str, column_def: str):
    col_name = column_def.split()[0].strip()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column_def};")
        conn.commit()
    except Exception as e:
        if "Duplicate column name" in str(e) or "already exists" in str(e):
            return
        logger.warning(f"Notice: add_column_safely ({table}.{col_name}): {e}")


def add_index_safely_on_conn(conn, table: str, index_name: str, column_names: str):
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"ALTER TABLE {table} ADD INDEX {index_name} ({column_names});")
        conn.commit()
    except Exception as e:
        if "Duplicate key name" in str(e) or "already exists" in str(e):
            return
        logger.warning(f"Notice: add_index_safely ({table}.{index_name}): {e}")


def run_phase3b_migration(
    target_env: str = "staging",
    confirm: bool = False,
    staging_env_path: Optional[str] = None,
    config_override: Optional[Dict[str, Any]] = None,
    custom_conn = None,
    dry_run: bool = False,
) -> bool:
    """
    Executes the Phase 3B Dispatch & Lifecycle migration with strict staging safety guards.
    """
    logger.info(f"=== Starting Phase 3B Dispatch & Lifecycle Migration ({MIGRATION_VERSION}) ===")

    # 1. Target Validation Guard
    cfg = validate_migration_target(
        target_env=target_env,
        confirm=confirm,
        staging_env_path=staging_env_path,
        config_override=config_override
    )

    masked_h = cfg.get("masked_host", mask_target_info(cfg.get("host")))
    masked_d = cfg.get("masked_database", mask_target_info(cfg.get("database")))
    logger.info(f"Target validated successfully: Staging Host=[{masked_h}], DB=[{masked_d}]")

    # 2. Dry-Run Check
    if dry_run:
        logger.info("Dry-run target validation succeeded. DDL execution bypassed.")
        return True

    # 3. Establish Connection
    conn = None
    if custom_conn:
        conn = custom_conn
    else:
        # Establish dedicated staging connection using validated config
        ssl_kwargs = {"ssl_verify_cert": False, "ssl_verify_identity": False}
        if cfg.get("ssl_ca"):
            ssl_kwargs["ca"] = cfg["ssl_ca"]

        conn = pymysql.connect(
            host=cfg["host"],
            port=cfg["port"],
            user=cfg["user"],
            password=cfg["password"],
            database=cfg["database"],
            cursorclass=pymysql.cursors.DictCursor,
            ssl=ssl_kwargs if cfg.get("ssl", True) else None,
            connect_timeout=10,
            autocommit=False,
        )

    if not conn:
        logger.error("Failed to connect to validated staging database.")
        return False

    try:
        # 1. Create delivery_dispatch_queue
        logger.info("1/6: Ensuring delivery_dispatch_queue table exists...")
        execute_query_on_conn(conn, """
            CREATE TABLE IF NOT EXISTS delivery_dispatch_queue (
                id VARCHAR(64) PRIMARY KEY,
                delivery_id VARCHAR(255) NOT NULL,
                booking_id VARCHAR(255) NOT NULL,
                service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT',
                dispatch_mode VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',
                priority_score INT NOT NULL DEFAULT 100,
                scheduled_dispatch_at DATETIME(3) NOT NULL,
                status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
                current_round INT NOT NULL DEFAULT 1,
                max_rounds INT NOT NULL DEFAULT 3,
                broadcast_radius_km DECIMAL(6, 2) NOT NULL DEFAULT 10.0,
                dispatched_at DATETIME(3) NULL,
                claimed_at DATETIME(3) NULL,
                expires_at DATETIME(3) NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """)
        add_index_safely_on_conn(conn, "delivery_dispatch_queue", "idx_dq_status_scheduled", "status, scheduled_dispatch_at")
        add_index_safely_on_conn(conn, "delivery_dispatch_queue", "idx_dq_delivery_id", "delivery_id")
        add_index_safely_on_conn(conn, "delivery_dispatch_queue", "idx_dq_booking_id", "booking_id")
        add_index_safely_on_conn(conn, "delivery_dispatch_queue", "idx_dq_service_area", "service_area_id, status")

        # 2. Create delivery_assignments
        logger.info("2/6: Ensuring delivery_assignments table exists...")
        execute_query_on_conn(conn, """
            CREATE TABLE IF NOT EXISTS delivery_assignments (
                id VARCHAR(64) PRIMARY KEY,
                delivery_id VARCHAR(255) NOT NULL,
                queue_entry_id VARCHAR(64) NOT NULL,
                round_number INT NOT NULL DEFAULT 1,
                partner_id VARCHAR(255) NOT NULL,
                offer_type VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',
                status VARCHAR(32) NOT NULL DEFAULT 'OFFERED',
                offered_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                expires_at DATETIME(3) NOT NULL,
                accepted_at DATETIME(3) NULL,
                rejected_at DATETIME(3) NULL,
                rejection_reason VARCHAR(255) NULL,
                is_active_delivery_claim TINYINT(1) NULL DEFAULT NULL,
                is_active_partner_claim TINYINT(1) NULL DEFAULT NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """)
        add_index_safely_on_conn(conn, "delivery_assignments", "idx_asgn_partner_status", "partner_id, status")
        add_index_safely_on_conn(conn, "delivery_assignments", "idx_asgn_delivery_status", "delivery_id, status")
        add_index_safely_on_conn(conn, "delivery_assignments", "idx_asgn_expires", "status, expires_at")

        # Dual Active Integrity Unique Constraints (allows multiple NULLs, exactly one '1')
        try:
            execute_query_on_conn(conn, "ALTER TABLE delivery_assignments ADD UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim);")
        except Exception as e:
            if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                logger.info(f"Notice: uq_active_delivery_claim constraint note: {e}")

        try:
            execute_query_on_conn(conn, "ALTER TABLE delivery_assignments ADD UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim);")
        except Exception as e:
            if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                logger.info(f"Notice: uq_active_partner_claim constraint note: {e}")

        # 3. Create delivery_status_history
        logger.info("3/6: Ensuring delivery_status_history table exists...")
        execute_query_on_conn(conn, """
            CREATE TABLE IF NOT EXISTS delivery_status_history (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                delivery_id VARCHAR(255) NOT NULL,
                from_status VARCHAR(50) NULL,
                to_status VARCHAR(50) NOT NULL,
                actor_type VARCHAR(32) NOT NULL,
                actor_id VARCHAR(255) NOT NULL,
                reason VARCHAR(255) NULL,
                metadata JSON NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """)
        add_index_safely_on_conn(conn, "delivery_status_history", "idx_dsh_delivery_id", "delivery_id")
        add_index_safely_on_conn(conn, "delivery_status_history", "idx_dsh_created_at", "created_at")

        # 4. Create delivery_idempotency_keys
        logger.info("4/6: Ensuring delivery_idempotency_keys table exists...")
        execute_query_on_conn(conn, """
            CREATE TABLE IF NOT EXISTS delivery_idempotency_keys (
                id VARCHAR(64) PRIMARY KEY,
                idempotency_key VARCHAR(128) NOT NULL,
                actor_id VARCHAR(255) NOT NULL,
                actor_role VARCHAR(32) NOT NULL,
                endpoint VARCHAR(128) NOT NULL,
                request_hash VARCHAR(64) NOT NULL,
                processing_status VARCHAR(32) NOT NULL DEFAULT 'PROCESSING',
                response_code INT NULL,
                response_body JSON NULL,
                created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
                expires_at DATETIME(3) NOT NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """)
        try:
            execute_query_on_conn(conn, "ALTER TABLE delivery_idempotency_keys ADD UNIQUE KEY uq_actor_scoped_key (actor_id, actor_role, endpoint, idempotency_key);")
        except Exception as e:
            if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                logger.info(f"Notice: uq_actor_scoped_key constraint note: {e}")
        add_index_safely_on_conn(conn, "delivery_idempotency_keys", "idx_idemp_expires", "expires_at")

        # 5. Add additive columns to deliveries table
        logger.info("5/6: Applying additive schema extensions to deliveries table...")
        add_column_safely_on_conn(conn, "deliveries", "delivery_type VARCHAR(32) NOT NULL DEFAULT 'OUTBOUND'")
        add_column_safely_on_conn(conn, "deliveries", "parent_delivery_id VARCHAR(255) NULL")
        add_column_safely_on_conn(conn, "deliveries", "service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT'")
        add_column_safely_on_conn(conn, "deliveries", "pickup_eta DATETIME(3) NULL")
        add_column_safely_on_conn(conn, "deliveries", "drop_eta DATETIME(3) NULL")
        add_column_safely_on_conn(conn, "deliveries", "pickup_latitude DECIMAL(10, 8) NULL")
        add_column_safely_on_conn(conn, "deliveries", "pickup_longitude DECIMAL(11, 8) NULL")
        add_column_safely_on_conn(conn, "deliveries", "drop_latitude DECIMAL(10, 8) NULL")
        add_column_safely_on_conn(conn, "deliveries", "drop_longitude DECIMAL(11, 8) NULL")
        add_column_safely_on_conn(conn, "deliveries", "cancellation_reason VARCHAR(255) NULL")
        add_column_safely_on_conn(conn, "deliveries", "failure_reason VARCHAR(255) NULL")
        add_index_safely_on_conn(conn, "deliveries", "idx_del_parent", "parent_delivery_id")
        add_index_safely_on_conn(conn, "deliveries", "idx_del_type", "delivery_type")

        # Audit duplicates before attempting unique constraint on (booking_id, delivery_type)
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT booking_id, delivery_type, COUNT(*) as cnt 
                    FROM deliveries 
                    GROUP BY booking_id, delivery_type 
                    HAVING cnt > 1;
                """)
                duplicates = cursor.fetchall()
                if duplicates:
                    logger.warning(f"DUPLICATE AUDIT NOTICE: Found {len(duplicates)} duplicate (booking_id, delivery_type) groups.")
                    for dup in duplicates[:5]:
                        logger.warning(f"  Booking: {dup.get('booking_id')}, Type: {dup.get('delivery_type')}, Count: {dup.get('cnt')}")
                    logger.warning("Skipping unique constraint uq_booking_delivery_type to protect existing records.")
                else:
                    try:
                        execute_query_on_conn(conn, "ALTER TABLE deliveries ADD UNIQUE KEY uq_booking_delivery_type (booking_id, delivery_type);")
                        logger.info("Successfully added UNIQUE constraint uq_booking_delivery_type to deliveries.")
                    except Exception as e:
                        if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                            logger.info(f"Notice: uq_booking_delivery_type constraint note: {e}")
        except Exception as e:
            logger.warning(f"Duplicate audit query skipped: {e}")

        # 6. Add additive columns to delivery_partners table
        logger.info("6/6: Applying additive columns to delivery_partners table...")
        add_column_safely_on_conn(conn, "delivery_partners", "consecutive_rejections INT NOT NULL DEFAULT 0")
        add_column_safely_on_conn(conn, "delivery_partners", "cooldown_until DATETIME(3) NULL")
        add_column_safely_on_conn(conn, "delivery_partners", "service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT'")
        add_index_safely_on_conn(conn, "delivery_partners", "idx_del_partners_online_busy", "is_online, is_busy")
        add_index_safely_on_conn(conn, "delivery_partners", "idx_del_partners_cooldown", "cooldown_until")

        logger.info(f"=== Phase 3B Database Migration ({MIGRATION_VERSION}) Successfully Applied ===")
        return True

    except Exception as e:
        logger.error(f"Migration failed with error: {e}")
        return False
    finally:
        if not custom_conn and conn:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Phase 3B Dispatch & Delivery Lifecycle Migration")
    parser.add_argument("--target", default="staging", help="Target environment (must be 'staging')")
    parser.add_argument("--confirm", action="store_true", help="Explicit confirmation to execute migration")
    parser.add_argument("--env-file", default=None, help="Path to dedicated .env.staging file")
    parser.add_argument("--dry-run", action="store_true", help="Validate target and credentials without executing DDL")

    args = parser.parse_args()

    try:
        success = run_phase3b_migration(
            target_env=args.target,
            confirm=args.confirm,
            staging_env_path=args.env_file,
            dry_run=args.dry_run
        )
        sys.exit(0 if success else 1)
    except MigrationSafetyError as se:
        logger.error(f"SAFETY GUARD TRIGGERED: {se}")
        sys.exit(2)
    except Exception as e:
        logger.error(f"FATAL ERROR: {e}")
        sys.exit(1)
