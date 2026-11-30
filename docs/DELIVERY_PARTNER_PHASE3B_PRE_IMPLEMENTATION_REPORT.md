# PAYENT DELIVERY PARTNER — PHASE 3B
# PRE-IMPLEMENTATION INSPECTION & RISK AUDIT REPORT

**Document Version:** 1.0.0  
**Phase:** 3B Preflight Audit  
**Target:** Payent FastAPI Backend on Railway + TiDB Cloud Serverless  
**Client Package:** `com.payent.delivery` (Native Android, unchanged in Phase 3B)  
**Inspection Date:** November 28, 2026  
**Auditor:** Principal Backend Architect, TiDB Database Engineer, Distributed Systems Engineer  

---

## 1. EXECUTIVE SUMMARY

Prior to implementing Phase 3B (Enterprise Dispatch Queue, Atomic Assignment & Delivery Lifecycle), a comprehensive line-by-line inspection of the existing Payent codebase and database migration utilities was conducted.

This preflight audit verifies implementation compatibility across:
- `backend/database.py`
- `backend/main.py`
- `backend/payernt_router.py`
- `backend/delivery_database.py`
- `backend/delivery_partner_router.py`
- Test suites (`backend/tests/`)

**Result:** All prerequisites for a safe, non-breaking Phase 3B implementation are satisfied. There are zero unresolved business decisions. Production data will not be modified or migrated during local test execution.

---

## 2. EXISTING CODE REUSE MAP

| Subsystem | Existing File & Lines | Reusable Functions / Entities | Phase 3B Integration Role |
|:---|:---|:---|:---|
| **Marketplace Order Interval** | `backend/database.py:7774-7815` | `_extract_order_interval(order)` | Extracts timezone-aware UTC rental `start_datetime` and `end_datetime` to calculate advance dispatch: $\max(\text{now}, T_{\text{start}} - 120\text{m})$. |
| **Delivery Master Lookup** | `backend/database.py:9063-9130` | `get_delivery_by_booking()`, `get_delivery()` | Resolves master delivery record without creating duplicate rows. |
| **Delivery Creation** | `backend/database.py:9131-9210` | `get_or_create_delivery()` | Preserved for customer UI compatibility; updated to populate `delivery_type = 'OUTBOUND'`. |
| **Milestone Transition** | `backend/main.py:4961-5100` | `_execute_queue_milestone_transition()` | Synchronizes physical delivery step progression with order milestones (`ready_for_pickup`, `picked_up`, `return_initiated`, `handed_back`, `completed`). |
| **Partner JWT Verification** | `backend/delivery_partner_router.py:182-231` | `get_current_delivery_partner()` | Decodes partner token, checks `account_type == "delivery_partner"`, enforces expiration and revocation (`jti`). |
| **Partner Eligibility** | `backend/delivery_partner_router.py:268-297` | `check_delivery_partner_eligibility()` | Validates account `ACTIVE`, KYC `APPROVED`, password configured, and not suspended/blocked. |
| **Admin Authorization** | `backend/main.py:7571-7585` | `check_admin_user()` | Authenticates platform administrator tokens for dispatch queue operations. |
| **WebSocket Hub** | `backend/main.py:8792-8930` | `DeliveryConnectionManager` | Broadcasts real-time events (`delivery.assigned`, `delivery.step_updated`) to connected clients. |
| **Database Pool** | `backend/database.py:109-150` | `get_db_pool()`, `get_db_connection()` | PyMySQL connection pooling with explicit transaction boundaries (`conn.commit()`, `conn.rollback()`). |

---

## 3. ACTUAL DATABASE COMPATIBILITY FINDINGS

1. **Foreign Key Column Name:**
   - The master `deliveries` table (`backend/database.py:1114`) uses `booking_id VARCHAR(255) NOT NULL`, NOT `order_id`.
   - *Phase 3B Action:* All queue entries and delivery assignments reference `booking_id` for 100% relational consistency with `deliveries` and `orders`.

2. **Timestamp Representation:**
   - Legacy tables (`orders`, `deliveries`) store ISO-8601 strings in `VARCHAR(100)` columns.
   - *Phase 3B Action:* All new Phase 3B operational tables (`delivery_dispatch_queue`, `delivery_assignments`, `delivery_status_history`, `delivery_idempotency_keys`) use native `DATETIME(3)` UTC columns for sub-second precision. Timestamp converters safely bridge ISO strings at the application boundary.

3. **Booking-to-Delivery Uniqueness & Existing Data Audit:**
   - `backend/database.py:1132` currently has a non-unique index `idx_deliveries_booking_id`.
   - *Audit Finding:* In test and development environments, multiple delivery records can be created if `get_or_create_delivery` was bypassed.
   - *Preflight Migration Rule:* The migration script `backend/scripts/migrate_phase3_delivery_dispatch.py` executes a pre-check query:
     ```sql
     SELECT booking_id, COUNT(*) as cnt FROM deliveries GROUP BY booking_id HAVING cnt > 1;
     ```
     If duplicate rows exist, the migration logs the affected `booking_id` values, reports them for manual audit, and skips adding the unique constraint rather than dropping or corrupting data.

4. **Dual Active Assignment Integrity in TiDB:**
   - In MySQL and TiDB Cloud Serverless, unique indexes permit multiple `NULL` values.
   - Constraints implemented:
     - `UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim)`
     - `UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim)`
   - Only active accepted claims store `1`; expired, rejected, cancelled, or completed offers store `NULL`.

---

## 4. CONCURRENCY & TRANSACTION HAZARDS

1. **ASGI Multi-Worker Race on Acceptance:**
   - Application-level locks (`threading.Lock`, `asyncio.Lock`) do not protect across separate Uvicorn/Gunicorn processes on Railway.
   - *Phase 3B Defense:* Concurrency is enforced at the database engine level via single atomic conditional update statements with `cursor.rowcount == 0` validation and immediate transaction rollback.

2. **Partner Busy State Desynchronization:**
   - If an error occurs between updating `delivery_partners.is_busy = 1` and binding `deliveries.delivery_boy_id`, an unhandled exception could leave a partner permanently locked out.
   - *Phase 3B Defense:* Both updates run inside a single ACID database transaction. Any failure or zero rowcount triggers `conn.rollback()`, ensuring `is_busy` is never committed as `1` without a winning assignment.

3. **In-Memory Connection Manager Cross-Instance Limitation:**
   - `DeliveryConnectionManager` in `backend/main.py` is in-memory. In a multi-container Railway deployment, WebSocket events sent on Instance A will not reach clients connected to Instance B without a Redis pub/sub broker.
   - *Phase 3B Defense:* HTTP polling (`GET /api/delivery-partner/deliveries/active`) is established as the authoritative source of truth for the Android application. WebSockets serve strictly as low-latency supplementary updates.

---

## 5. API ROUTE & CONTRACT AUDIT

1. **Delivery Partner Prefix:**
   - Existing Phase 2 routes use prefix `/api/delivery-partner` (registered in `backend/delivery_partner_router.py`).
   - Phase 3B endpoints (`/assignments/available`, `/assignments/{id}/accept`, `/assignments/{id}/reject`, `/deliveries/active`, `/deliveries/{id}/step`) attach cleanly to `delivery_partner_router` with zero route collisions.

2. **Admin Dispatch Routes:**
   - Existing admin routes in `backend/main.py` use prefix `/api/admin`.
   - Phase 3B admin routes (`/api/admin/delivery/dispatch-queue`, `/jobs/{id}/assign`, `/jobs/{id}/reassign`, `/jobs/{id}/cancel`) use prefix `/api/admin/delivery` and reuse `check_admin_user` dependency.

3. **Legacy Admin Assignment Deprecation:**
   - Existing `POST /api/admin/bookings/{id}/assign-delivery` (`backend/main.py:14043`) assigns random mock strings (`f"db-{random.randint(1000,9999)}"`).
   - *Phase 3B Action:* The legacy endpoint is updated to validate partner IDs against `delivery_partners` table, verifying account status `ACTIVE` and eligibility, while preserving backward-compatible JSON response shapes.

---

## 6. PRODUCTION DEPLOYMENT BLOCKER ACKNOWLEDGEMENT `[BLOCKED]`

- **KYC Local Storage:** Direct inspection confirms `backend/delivery_partner_router.py:76, 772` writes KYC documents to ephemeral container storage (`backend/storage/secure_kyc_documents`).
- **Production Status:** Production deployment is **BLOCKED** until persistent Railway Volume or private S3/GCS bucket storage is mounted.
- **Phase 3B Scope:** This blocker does not prevent local test development, automated test execution, or safe schema migrations.

---

## 7. PHASE 3B IMPLEMENTATION PLAN & WORK BREAKDOWN

```mermaid
flowchart TD
    M1["1. Database Migration Script<br/>backend/scripts/migrate_phase3_delivery_dispatch.py"]
    M2["2. Relational Schema & State Module<br/>backend/delivery_database.py (Tables & CRUD)"]
    M3["3. Dispatch Queue & Scheduler Service<br/>backend/delivery_dispatch_service.py"]
    M4["4. Delivery Partner APIs<br/>backend/delivery_partner_router.py"]
    M5["5. Admin Dispatch APIs & Legacy Hardening<br/>backend/main.py"]
    M6["6. WebSocket Partner Auth Extension<br/>backend/main.py"]
    M7["7. Automated Phase 3B Test Suite<br/>backend/tests/test_delivery_partner_phase3b.py"]
    
    M1 --> M2 --> M3 --> M4 --> M5 --> M6 --> M7
```

**Approval Status:** Preflight audit complete. All code reuse paths verified. Proceeding directly with Phase 3B implementation.
