-- Migration: Create delivery_faqs table
-- Guardrail: Do NOT execute this script against production or live database directly.
-- Handled on application startup via init_delivery_tables() in backend/delivery_database.py.

CREATE TABLE IF NOT EXISTS delivery_faqs (
    id VARCHAR(64) PRIMARY KEY,
    category VARCHAR(64) NOT NULL,
    question VARCHAR(255) NOT NULL,
    answer TEXT NOT NULL,
    sort_order INT NOT NULL DEFAULT 0,
    is_published TINYINT NOT NULL DEFAULT 1,
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_del_faqs_pub_cat_sort (is_published, category, sort_order)
);
