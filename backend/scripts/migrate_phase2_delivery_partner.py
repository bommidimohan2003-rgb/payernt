"""
Standalone Migration Script: Phase 2 Delivery Partner Foundation
Creates delivery_partners, delivery_partner_credentials, delivery_partner_kyc,
and delivery_partner_documents in TiDB Cloud Serverless MySQL.
Safe, idempotent, and non-destructive.
"""

import sys
import os
import logging

# Ensure backend root is on sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_connection, execute_query, add_index_safely, add_column_safely

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("migrate_phase2_delivery_partner")

def run_phase2_migration():
    logger.info("=== Starting Phase 2 Delivery Partner Database Migration ===")

    conn = get_db_connection()
    if not conn:
        logger.error("Failed to connect to TiDB Cloud Serverless database. Migration aborted.")
        return False

    try:
        # 1. Create delivery_partners
        logger.info("1/4: Ensuring delivery_partners table exists...")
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

        # 2. Create delivery_partner_credentials
        logger.info("2/4: Ensuring delivery_partner_credentials table exists...")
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

        # 3. Create delivery_partner_kyc
        logger.info("3/4: Ensuring delivery_partner_kyc table exists...")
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

        # 4. Create delivery_partner_documents
        logger.info("4/4: Ensuring delivery_partner_documents table exists...")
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

        logger.info("=== Phase 2 Delivery Partner Migration completed successfully! ===")
        return True
    except Exception as e:
        logger.error(f"Migration error: {e}")
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass

if __name__ == "__main__":
    success = run_phase2_migration()
    sys.exit(0 if success else 1)
