"""
Standalone Migration Script: Phase 3B Enterprise Dispatch Queue & Delivery Lifecycle
Version: v3.0.0-phase3b
Creates delivery_dispatch_queue, delivery_assignments, delivery_status_history,
and delivery_idempotency_keys in TiDB Cloud Serverless MySQL.
Safely adds additive columns and indexes to deliveries and delivery_partners.
Safe, idempotent, and non-destructive.
"""

import sys
import os
import logging
from typing import Dict, Any, List, Optional

# Ensure backend root is on sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_connection, execute_query, add_index_safely, add_column_safely

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migrate_phase3_delivery_dispatch")

MIGRATION_VERSION = "v3.0.0-phase3b"

def run_phase3b_migration() -> bool:
    logger.info(f"=== Starting Phase 3B Dispatch & Lifecycle Migration ({MIGRATION_VERSION}) ===")

    conn = get_db_connection()
    if not conn:
        logger.warning("Database unavailable (offline/testing mode). In-memory schema state will be maintained.")
        return False

    try:
        # 1. Create delivery_dispatch_queue
        logger.info("1/6: Ensuring delivery_dispatch_queue table exists...")
        execute_query("""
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
        add_index_safely("delivery_dispatch_queue", "idx_dq_status_scheduled", "status, scheduled_dispatch_at")
        add_index_safely("delivery_dispatch_queue", "idx_dq_delivery_id", "delivery_id")
        add_index_safely("delivery_dispatch_queue", "idx_dq_booking_id", "booking_id")
        add_index_safely("delivery_dispatch_queue", "idx_dq_service_area", "service_area_id, status")

        # 2. Create delivery_assignments
        logger.info("2/6: Ensuring delivery_assignments table exists...")
        execute_query("""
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
        add_index_safely("delivery_assignments", "idx_asgn_partner_status", "partner_id, status")
        add_index_safely("delivery_assignments", "idx_asgn_delivery_status", "delivery_id, status")
        add_index_safely("delivery_assignments", "idx_asgn_expires", "status, expires_at")
        
        # Dual Active Integrity Unique Constraints (allows multiple NULLs, exactly one '1')
        try:
            execute_query("ALTER TABLE delivery_assignments ADD UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim);")
        except Exception as e:
            if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                logger.info(f"Notice: uq_active_delivery_claim constraint note: {e}")
                
        try:
            execute_query("ALTER TABLE delivery_assignments ADD UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim);")
        except Exception as e:
            if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                logger.info(f"Notice: uq_active_partner_claim constraint note: {e}")

        # 3. Create delivery_status_history
        logger.info("3/6: Ensuring delivery_status_history table exists...")
        execute_query("""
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
        add_index_safely("delivery_status_history", "idx_dsh_delivery_id", "delivery_id")
        add_index_safely("delivery_status_history", "idx_dsh_created_at", "created_at")

        # 4. Create delivery_idempotency_keys
        logger.info("4/6: Ensuring delivery_idempotency_keys table exists...")
        execute_query("""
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
            execute_query("ALTER TABLE delivery_idempotency_keys ADD UNIQUE KEY uq_actor_scoped_key (actor_id, actor_role, endpoint, idempotency_key);")
        except Exception as e:
            if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                logger.info(f"Notice: uq_actor_scoped_key constraint note: {e}")
        add_index_safely("delivery_idempotency_keys", "idx_idemp_expires", "expires_at")

        # 5. Add additive columns to deliveries table
        logger.info("5/6: Applying additive schema extensions to deliveries table...")
        add_column_safely("deliveries", "delivery_type VARCHAR(32) NOT NULL DEFAULT 'OUTBOUND'")
        add_column_safely("deliveries", "parent_delivery_id VARCHAR(255) NULL")
        add_column_safely("deliveries", "service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT'")
        add_column_safely("deliveries", "pickup_eta DATETIME(3) NULL")
        add_column_safely("deliveries", "drop_eta DATETIME(3) NULL")
        add_column_safely("deliveries", "pickup_latitude DECIMAL(10, 8) NULL")
        add_column_safely("deliveries", "pickup_longitude DECIMAL(11, 8) NULL")
        add_column_safely("deliveries", "drop_latitude DECIMAL(10, 8) NULL")
        add_column_safely("deliveries", "drop_longitude DECIMAL(11, 8) NULL")
        add_column_safely("deliveries", "cancellation_reason VARCHAR(255) NULL")
        add_column_safely("deliveries", "failure_reason VARCHAR(255) NULL")
        add_index_safely("deliveries", "idx_del_parent", "parent_delivery_id")
        add_index_safely("deliveries", "idx_del_type", "delivery_type")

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
                        execute_query("ALTER TABLE deliveries ADD UNIQUE KEY uq_booking_delivery_type (booking_id, delivery_type);")
                        logger.info("Successfully added UNIQUE constraint uq_booking_delivery_type to deliveries.")
                    except Exception as e:
                        if "Duplicate key name" not in str(e) and "already exists" not in str(e):
                            logger.info(f"Notice: uq_booking_delivery_type constraint note: {e}")
        except Exception as e:
            logger.warning(f"Duplicate audit query skipped: {e}")

        # 6. Add additive columns to delivery_partners table
        logger.info("6/6: Applying additive columns to delivery_partners table...")
        add_column_safely("delivery_partners", "consecutive_rejections INT NOT NULL DEFAULT 0")
        add_column_safely("delivery_partners", "cooldown_until DATETIME(3) NULL")
        add_column_safely("delivery_partners", "service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT'")
        add_index_safely("delivery_partners", "idx_del_partners_online_busy", "is_online, is_busy")
        add_index_safely("delivery_partners", "idx_del_partners_cooldown", "cooldown_until")

        logger.info(f"=== Phase 3B Database Migration ({MIGRATION_VERSION}) Successfully Applied ===")
        return True

    except Exception as e:
        logger.error(f"Migration failed with error: {e}")
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass

if __name__ == "__main__":
    success = run_phase3b_migration()
    sys.exit(0 if success else 1)
