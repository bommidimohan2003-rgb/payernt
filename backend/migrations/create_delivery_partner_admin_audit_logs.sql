-- Migration: Create delivery_partner_admin_audit_logs table
-- Guardrail: Do NOT execute this script against production or live database directly.
-- Handled on application startup via init_delivery_tables() in backend/delivery_database.py.

CREATE TABLE IF NOT EXISTS delivery_partner_admin_audit_logs (
    id VARCHAR(255) PRIMARY KEY,
    partner_id VARCHAR(255) NOT NULL,
    admin_email VARCHAR(255) NOT NULL,
    action VARCHAR(50) NOT NULL,
    reason TEXT NULL,
    metadata JSON NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_del_audit_partner_created (partner_id, created_at)
);
