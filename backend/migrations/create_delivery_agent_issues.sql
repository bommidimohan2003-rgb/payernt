-- Migration: Create delivery_agent_issues and delivery_agent_issue_messages tables
-- Guardrail: Do NOT execute this script against production or live database directly.
-- Handled on application startup via init_delivery_tables() in backend/delivery_database.py.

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
    resolved_at DATETIME(3) NULL,
    INDEX idx_del_issues_status_pri_dt (status, priority, created_at),
    INDEX idx_del_issues_partner_dt (partner_id, created_at),
    INDEX idx_del_issues_delivery_id (delivery_id)
);

CREATE TABLE IF NOT EXISTS delivery_agent_issue_messages (
    id VARCHAR(64) PRIMARY KEY,
    issue_id VARCHAR(64) NOT NULL,
    author_type VARCHAR(32) NOT NULL,
    author_id VARCHAR(128) NOT NULL,
    body TEXT NOT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_del_issue_msgs_issue_dt (issue_id, created_at)
);
