-- Migration: Create delivery_payout_settings and delivery_earnings tables
-- DO NOT RUN IN PRODUCTION WITHOUT REVIEW. Run against staging only.

CREATE TABLE IF NOT EXISTS delivery_payout_settings (
    id VARCHAR(64) PRIMARY KEY,
    outbound_fee_paise INT NOT NULL,
    return_fee_paise INT NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    is_active TINYINT NOT NULL DEFAULT 1,
    created_by VARCHAR(128) NOT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
);

CREATE INDEX IF NOT EXISTS idx_payout_settings_active ON delivery_payout_settings (is_active);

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
);

CREATE INDEX IF NOT EXISTS idx_del_earn_partner_status ON delivery_earnings (partner_id, status);
CREATE INDEX IF NOT EXISTS idx_del_earn_status_accrued ON delivery_earnings (status, accrued_at);
