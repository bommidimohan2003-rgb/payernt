# PAYENT DELIVERY PARTNER — PHASE 3B
# DATABASE MIGRATION GUIDE & TiDB SPECIFICATION

**Document Version:** 1.0.0  
**Migration ID:** `v3.0.0-phase3b`  
**Target Engine:** TiDB Cloud Serverless (MySQL 8.0 wire-compatible)  
**Script Location:** `backend/scripts/migrate_phase3_delivery_dispatch.py`  
**Status:** VALIDATED FOR DEPLOYMENT (Do NOT execute on production without persistent volume resolution)  

---

## 1. MIGRATION OVERVIEW

Phase 3B introduces the relational foundations for order dispatch queuing, atomic driver offers, tamper-evident state audit logs, and actor-scoped idempotency keys.

### Principles:
1. **Zero Downtime & Idempotent:** All table creations use `CREATE TABLE IF NOT EXISTS`; column additions use `add_column_safely`; index additions use `add_index_safely`.
2. **Non-Destructive:** No tables or columns are dropped or renamed.
3. **Data Integrity Gate:** Existing rows in `deliveries` are audited for duplicates before attempting `UNIQUE KEY uq_booking_delivery_type`.
4. **Sub-Second Precision:** Native `DATETIME(3)` microsecond precision for all operational queue and assignment timestamps.

---

## 2. DDL SPECIFICATION

### 2.1 Table: `delivery_dispatch_queue`
```sql
CREATE TABLE IF NOT EXISTS delivery_dispatch_queue (
    id VARCHAR(64) PRIMARY KEY,                         -- e.g. 'DQ-XXXXXXXXXXXX'
    delivery_id VARCHAR(255) NOT NULL,                  -- Foreign key to deliveries.id
    booking_id VARCHAR(255) NOT NULL,                   -- Foreign key to orders.id
    service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT',
    dispatch_mode VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',
    priority_score INT NOT NULL DEFAULT 100,            -- Higher = prioritized
    scheduled_dispatch_at DATETIME(3) NOT NULL,         -- max(now, start_datetime - 120m)
    status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',       -- 'QUEUED', 'SEARCHING', 'CLAIMED', 'EXHAUSTED', 'CANCELLED'
    current_round INT NOT NULL DEFAULT 1,
    max_rounds INT NOT NULL DEFAULT 3,
    broadcast_radius_km DECIMAL(6, 2) NOT NULL DEFAULT 10.0,
    dispatched_at DATETIME(3) NULL,
    claimed_at DATETIME(3) NULL,
    expires_at DATETIME(3) NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_dq_status_scheduled (status, scheduled_dispatch_at),
    INDEX idx_dq_delivery_id (delivery_id),
    INDEX idx_dq_booking_id (booking_id),
    INDEX idx_dq_service_area (service_area_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

### 2.2 Table: `delivery_assignments`
```sql
CREATE TABLE IF NOT EXISTS delivery_assignments (
    id VARCHAR(64) PRIMARY KEY,                         -- e.g. 'ASN-XXXXXXXXXXXX'
    delivery_id VARCHAR(255) NOT NULL,                  -- Foreign key to deliveries.id
    queue_entry_id VARCHAR(64) NOT NULL,                -- Foreign key to delivery_dispatch_queue.id
    round_number INT NOT NULL DEFAULT 1,
    partner_id VARCHAR(255) NOT NULL,                   -- Foreign key to delivery_partners.id
    offer_type VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',-- 'BROADCAST', 'DIRECT', 'REASSIGNMENT'
    status VARCHAR(32) NOT NULL DEFAULT 'OFFERED',      -- 'OFFERED', 'ACCEPTED', 'REJECTED', 'EXPIRED', 'CANCELLED'
    offered_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    expires_at DATETIME(3) NOT NULL,                    -- offered_at + 60.000s
    accepted_at DATETIME(3) NULL,
    rejected_at DATETIME(3) NULL,
    rejection_reason VARCHAR(255) NULL,
    is_active_delivery_claim TINYINT(1) NULL DEFAULT NULL,
    is_active_partner_claim TINYINT(1) NULL DEFAULT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_asgn_partner_status (partner_id, status),
    INDEX idx_asgn_delivery_status (delivery_id, status),
    INDEX idx_asgn_expires (status, expires_at),
    UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim),
    UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

### 2.3 Table: `delivery_status_history`
```sql
CREATE TABLE IF NOT EXISTS delivery_status_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    delivery_id VARCHAR(255) NOT NULL,
    from_status VARCHAR(50) NULL,
    to_status VARCHAR(50) NOT NULL,
    actor_type VARCHAR(32) NOT NULL,                    -- 'PARTNER', 'ADMIN', 'SYSTEM'
    actor_id VARCHAR(255) NOT NULL,
    reason VARCHAR(255) NULL,
    metadata JSON NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_dsh_delivery_id (delivery_id),
    INDEX idx_dsh_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

### 2.4 Table: `delivery_idempotency_keys`
```sql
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
    expires_at DATETIME(3) NOT NULL,
    UNIQUE KEY uq_actor_scoped_key (actor_id, actor_role, endpoint, idempotency_key),
    INDEX idx_idemp_expires (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

### 2.5 Additive Alterations to Existing Tables
```sql
-- Alter deliveries
ALTER TABLE deliveries
    ADD COLUMN delivery_type VARCHAR(32) NOT NULL DEFAULT 'OUTBOUND',
    ADD COLUMN parent_delivery_id VARCHAR(255) NULL,
    ADD COLUMN service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT',
    ADD COLUMN pickup_eta DATETIME(3) NULL,
    ADD COLUMN drop_eta DATETIME(3) NULL,
    ADD COLUMN pickup_latitude DECIMAL(10, 8) NULL,
    ADD COLUMN pickup_longitude DECIMAL(11, 8) NULL,
    ADD COLUMN drop_latitude DECIMAL(10, 8) NULL,
    ADD COLUMN drop_longitude DECIMAL(11, 8) NULL,
    ADD COLUMN cancellation_reason VARCHAR(255) NULL,
    ADD COLUMN failure_reason VARCHAR(255) NULL;

-- Alter delivery_partners
ALTER TABLE delivery_partners
    ADD COLUMN consecutive_rejections INT NOT NULL DEFAULT 0,
    ADD COLUMN cooldown_until DATETIME(3) NULL,
    ADD COLUMN service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT';
```

---

## 3. PRE-MIGRATION DUPLICATE AUDIT PROCEDURE

Before applying `uq_booking_delivery_type` on `deliveries`:
```sql
SELECT booking_id, delivery_type, COUNT(*) as cnt 
FROM deliveries 
GROUP BY booking_id, delivery_type 
HAVING cnt > 1;
```
If duplicates exist:
1. Identify the active record (record with non-null `delivery_boy_id` or latest `updated_at`).
2. Re-assign or soft-cancel orphaned duplicate rows.
3. Only apply the unique constraint after duplicate count reaches 0.
*(The migration script automatically executes this check and halts constraint creation if duplicates exist).*

---

## 4. POST-MIGRATION VERIFICATION QUERIES

```sql
-- 1. Check all 4 new tables exist
SHOW TABLES LIKE 'delivery_%';

-- 2. Verify unique constraints on delivery_assignments
SHOW INDEX FROM delivery_assignments WHERE Key_name IN ('uq_active_delivery_claim', 'uq_active_partner_claim');

-- 3. Verify columns on deliveries
SHOW COLUMNS FROM deliveries LIKE 'delivery_type';
SHOW COLUMNS FROM deliveries LIKE 'parent_delivery_id';

-- 4. Verify columns on delivery_partners
SHOW COLUMNS FROM delivery_partners LIKE 'consecutive_rejections';
SHOW COLUMNS FROM delivery_partners LIKE 'cooldown_until';
```

---

## 5. ROLLBACK PROCEDURE (EMERGENCY ONLY)

If a migration must be reverted:
```sql
-- Drop operational tables (safe: no legacy customer data)
DROP TABLE IF EXISTS delivery_idempotency_keys;
DROP TABLE IF EXISTS delivery_status_history;
DROP TABLE IF EXISTS delivery_assignments;
DROP TABLE IF EXISTS delivery_dispatch_queue;

-- Drop additive unique constraints
ALTER TABLE deliveries DROP INDEX uq_booking_delivery_type;
```
*(Additive columns on `deliveries` and `delivery_partners` can remain safely without impacting legacy operations).*
