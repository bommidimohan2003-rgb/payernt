# PAYENT DELIVERY PARTNER — PHASE 3B STAGING SETUP & MIGRATION SAFETY GUIDE

**Module:** Delivery Partner Dispatch Queue & Delivery Lifecycle (Phase 3B)  
**Target Environment:** TiDB Cloud Serverless (Staging Cluster)  
**Security Classification:** Confidential / Internal Engineering Procedure  
**Safety Status:** Hardened Fail-Closed (Zero Production Risk)

---

## 1. Executive Summary & Production Isolation Mandate

This guide establishes the mandatory operational procedure for provisioning, configuring, and verifying the dedicated **TiDB Cloud Serverless Staging Environment** for Payent Delivery Partner Phase 3B.

> [!CAUTION]
> **ABSOLUTE PROHIBITION OF PRODUCTION MIGRATION**  
> Under no circumstances may the Phase 3B migration script (`backend/scripts/migrate_phase3_delivery_dispatch.py`) be executed against the production database (`payent_marketplace_db`) or any production TiDB endpoint.  
> 
> The migration script is equipped with hardcoded, fail-closed target guards. If any environment variable indicates `production`, if the database target matches denylisted production identifiers, or if explicit CLI arguments (`--target staging --confirm`) are omitted, the script **immediately terminates with exit code 2 before establishing any network connection**.

---

## 2. Architecture & Environment Separation Model

The staging architecture strictly mirrors the production schema without sharing database instances, credentials, or state:

```
+-----------------------------------------------------------------------------------+
|                              ISOLATION BOUNDARY                                   |
+---------------------------------------------------+-------------------------------+
|             PRODUCTION (LIVE MARKETPLACE)         |     STAGING (PHASE 3B VALIDATION) |
+---------------------------------------------------+-------------------------------+
| Database:   payent_marketplace_db                 | Database: payent_staging_db   |
| Endpoint:   gateway01.<region>.prod.aws...        | Endpoint: gateway01.<region>...   |
| Config:     Railway Environment Variables / .env  | Config:   .env.staging (Local/CI) |
| Mode:       Active Live Rentals & Payments        | Mode:     Isolated Test Scenarios |
| Safety:     MIGRATION STRICTLY BLOCKED            | Safety:   Fail-Closed Staging Guard|
+---------------------------------------------------+-------------------------------+
```

---

## 3. Dedicated TiDB Staging Cluster Provisioning

Follow these steps to create an isolated staging database on TiDB Cloud Serverless:

1. **Log in to TiDB Cloud Console**: Navigate to [https://tidbcloud.com](https://tidbcloud.com).
2. **Create New Serverless Cluster**:
   - Cluster Name: `payent-staging`
   - Cloud Provider: AWS (match production region, e.g., `ap-southeast-1` or `ap-south-1`)
   - Cluster Type: Serverless (0 RU baseline / auto-scaling)
3. **Create Dedicated Staging Database**:
   - Open SQL Editor in TiDB Cloud Console.
   - Execute:
     ```sql
     CREATE DATABASE IF NOT EXISTS payent_staging_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
     ```
4. **Provision Isolated Staging User**:
   - Generate dedicated credentials with privileges restricted *strictly* to `payent_staging_db`:
     ```sql
     CREATE USER 'payent_staging_user'@'%' IDENTIFIED BY '<STRONG_STAGING_PASSWORD>';
     GRANT ALL PRIVILEGES ON payent_staging_db.* TO 'payent_staging_user'@'%';
     FLUSH PRIVILEGES;
     ```
5. **Download / Verify CA Certificate**:
   - TiDB Cloud Serverless requires TLS/SSL connection. Ensure system CA store or TiDB root cert is accessible.

---

## 4. Staging Configuration Template (`.env.staging`)

Staging configuration must be defined strictly in `.env.staging` (or `backend/.env.staging`). These files are ignored by git and must never be committed.

### Step 1: Copy Template
```bash
cp .env.staging.example .env.staging
# or in backend directory
cp backend/.env.staging.example backend/.env.staging
```

### Step 2: Populate Staging Variables
Fill in the parameters obtained from TiDB Cloud:

```ini
# ==============================================================================
# PAYENT DELIVERY PARTNER — STAGING ENVIRONMENT CONFIGURATION
# ==============================================================================

# Target Environment MUST be 'staging'
ENVIRONMENT=staging
ALLOW_STAGING_MIGRATION=true

# TiDB Cloud Serverless Staging Cluster
TIDB_HOST=gateway01.<region>.prod.aws.tidbcloud.com
TIDB_PORT=4000
TIDB_USER=xxxxxx.payent_staging_user
TIDB_PASSWORD=your_secure_staging_password_here
TIDB_DATABASE=payent_staging_db

# TLS/SSL Security
TIDB_ENABLE_SSL=true

# Service Security Keys (Staging Only)
JWT_SECRET_KEY=staging_insecure_jwt_secret_for_validation_only_min_32_bytes!
DELIVERY_JWT_SECRET=staging_insecure_delivery_jwt_secret_min_32_bytes!
```

---

## 5. Fail-Closed Verification & Dry-Run Preflight

Before applying any schema changes, verify that the fail-closed safety guards are functioning as designed.

### Test 1: Verify Production Rejection (Expected: ABORT & EXIT CODE 2)
Attempting to run against production must immediately fail:
```bash
python backend/scripts/migrate_phase3_delivery_dispatch.py --target production
```
*Expected Console Output:*
```
[CRITICAL] Migration target rejected: 'production' is strictly forbidden.
FATAL: Migration safety guard aborted execution: [FATAL_SAFETY_VIOLATION] Cannot run migration on production environment.
```

### Test 2: Verify Missing Confirmation Rejection (Expected: ABORT & EXIT CODE 2)
Attempting to run without `--confirm` must immediately fail:
```bash
python backend/scripts/migrate_phase3_delivery_dispatch.py --target staging
```
*Expected Console Output:*
```
FATAL: Migration safety guard aborted execution: [CONFIRMATION_REQUIRED] Must specify --confirm to execute migration on staging.
```

### Test 3: Execute Dry-Run Validation (Expected: SUCCESS & EXIT CODE 0)
Verify configuration, target safety, and masked logging without executing DDL:
```bash
python backend/scripts/migrate_phase3_delivery_dispatch.py --target staging --confirm --dry-run
```
*Expected Console Output:*
```
[INFO] === Phase 3B Dispatch & Lifecycle Migration Target Validation ===
[INFO] Validating migration target environment: 'staging'
[INFO] Staging target verified: Host='gate***.com', Database='pay***_db'
[INFO] [DRY RUN] Target validation passed successfully. Zero DDL executed.
```

---

## 6. Base Tables Requirement on Staging

The Phase 3B migration is additive. Before running Phase 3B on a fresh staging database, ensure the base Phase 1 & Phase 2 schema exists on staging:
1. `users`
2. `bookings`
3. `deliveries` (base columns: id, booking_id, status, renter_id, etc.)
4. `delivery_partners` (base columns: id, user_id, phone, status, is_online, is_busy, etc.)

*Note: Phase 2 migration script `backend/scripts/migrate_phase2_delivery_partner.py` can be applied to staging to create Phase 2 tables.*

---

## 7. Staging Migration Execution Procedure

Once dry-run validation passes and base tables are present:

```bash
python backend/scripts/migrate_phase3_delivery_dispatch.py --target staging --confirm
```

### Schema Changes Applied by Phase 3B:
1. **New Tables**:
   - `delivery_dispatch_queue`: Stores 120-minute advance and on-demand dispatch entries with round progression.
   - `delivery_assignments`: Tracks broadcast/direct offers, partner responses, dual unique claim indexes.
   - `delivery_status_history`: Immutable append-only audit trail with actor roles, GPS tags, and step metadata.
   - `delivery_idempotency_keys`: Strict actor-scoped, endpoint-scoped idempotency store with TTL expiration.
2. **Additive Columns on `deliveries`**:
   - `delivery_type`, `parent_delivery_id`, `service_area_id`, `pickup_eta`, `drop_eta`, `pickup_latitude`, `pickup_longitude`, `drop_latitude`, `drop_longitude`, `cancellation_reason`, `failure_reason`.
3. **Additive Columns on `delivery_partners`**:
   - `consecutive_rejections`, `cooldown_until`, `service_area_id`.
4. **Indexes**:
   - `idx_dq_status_scheduled`, `idx_dq_delivery_id`, `idx_asgn_partner_status`, `idx_idemp_expires`, `idx_del_partners_online_busy`, etc.

---

## 8. Post-Migration Verification Steps

Connect to the staging TiDB cluster and run the following verification queries:

```sql
-- 1. Check all Phase 3B tables exist
SHOW TABLES LIKE 'delivery_%';
-- Expected: delivery_dispatch_queue, delivery_assignments, delivery_status_history, delivery_idempotency_keys, delivery_partners, deliveries

-- 2. Verify additive columns on deliveries
SHOW COLUMNS FROM deliveries LIKE 'delivery_type';
SHOW COLUMNS FROM deliveries LIKE 'parent_delivery_id';

-- 3. Verify additive columns on delivery_partners
SHOW COLUMNS FROM delivery_partners LIKE 'consecutive_rejections';
SHOW COLUMNS FROM delivery_partners LIKE 'cooldown_until';

-- 4. Verify unique constraints
SHOW INDEX FROM delivery_assignments WHERE Key_name = 'uq_active_delivery_claim';
SHOW INDEX FROM delivery_idempotency_keys WHERE Key_name = 'uq_actor_scoped_key';
```

---

## 9. Staging Integration Test Suite Execution

Run the complete backend test suite configured for staging:

```bash
# 1. Run migration safety tests
pytest backend/tests/test_migration_safety.py -v

# 2. Run Phase 3B dispatch and lifecycle test suite
pytest backend/tests/test_delivery_partner_phase3b.py -v

# 3. Run security hardening test suite
pytest backend/tests/test_delivery_partner_security_hardening.py -v
```

---

## 10. Staging Disaster Recovery & Rollback Procedure

If the staging migration fails or needs to be reset during testing:

### Option A: Clean Schema Reset (Staging Only)
Because staging contains no real customer or payment data, the cleanest rollback is dropping the Phase 3B tables:
```sql
USE payent_staging_db;
DROP TABLE IF EXISTS delivery_assignments;
DROP TABLE IF EXISTS delivery_dispatch_queue;
DROP TABLE IF EXISTS delivery_status_history;
DROP TABLE IF EXISTS delivery_idempotency_keys;
```

### Option B: Column Reversal (If base tables need restoration)
```sql
ALTER TABLE deliveries
  DROP COLUMN IF EXISTS delivery_type,
  DROP COLUMN IF EXISTS parent_delivery_id,
  DROP COLUMN IF EXISTS service_area_id,
  DROP COLUMN IF EXISTS pickup_eta,
  DROP COLUMN IF EXISTS drop_eta,
  DROP COLUMN IF EXISTS pickup_latitude,
  DROP COLUMN IF EXISTS pickup_longitude,
  DROP COLUMN IF EXISTS drop_latitude,
  DROP COLUMN IF EXISTS drop_longitude,
  DROP COLUMN IF EXISTS cancellation_reason,
  DROP COLUMN IF EXISTS failure_reason;

ALTER TABLE delivery_partners
  DROP COLUMN IF EXISTS consecutive_rejections,
  DROP COLUMN IF EXISTS cooldown_until,
  DROP COLUMN IF EXISTS service_area_id;
```
