# PAYENT DELIVERY PARTNER — PHASE 3A
# ORDER ASSIGNMENT, DISPATCH QUEUE & DELIVERY LIFECYCLE
## COMPREHENSIVE BACKEND AUDIT REPORT

**Document Version:** 2.0.0 (Post-Audit Validated Specification)  
**Phase:** 3A (Audit & Architecture Only — Zero Code Modification)  
**Target Application:** Payent Delivery Partner Android App (`com.payent.delivery`)  
**Backend:** FastAPI (Python) on Railway  
**Database:** TiDB Cloud Serverless (MySQL 8.0 wire-compatible)  
**Audit Status:** COMPLETE & VALIDATED  
**Execution Guardrail:** READ-ONLY AUDIT. No database migrations executed. No application code modified. No deployment triggered.

---

## 1. AUDIT CLASSIFICATION LEGEND

Every finding, schema structure, endpoint, and architectural assumption in this report is strictly classified under one of the following authoritative status tags:

- **`[VERIFIED]`**: Confirmed by direct line-by-line source code inspection and database schema inspection in the repository today.
- **`[PROPOSED]`**: Formally designed in Phase 3A architecture specification. Documented with full technical detail for future Phase 3B implementation. Not yet written to application source code or executed against TiDB.
- **`[UNVERIFIED]`**: Observed in legacy comments or partial prototypes, but lacking authoritative backend backing or database constraints.
- **`[BLOCKED]`**: Requires explicit infrastructure provisioning, persistent volume configuration, or external credential setup before production release.

---

## 2. FILES INSPECTED LINE-BY-LINE

The following authoritative files were directly inspected line-by-line during this audit:

| File Path | Lines Inspected | Role in Architecture | Status |
|:---|:---:|:---|:---:|
| `backend/database.py` | 599–650 | `orders` table schema, payment columns, milestones, fulfillment fields | `[VERIFIED]` |
| `backend/database.py` | 1112–1150 | `deliveries` table schema, indexes, legacy driver fields, timestamps | `[VERIFIED]` |
| `backend/database.py` | 174–210 | `get_db_connection()` pooling, PyMySQL configuration, SSL settings | `[VERIFIED]` |
| `backend/delivery_database.py` | 75–165 | `delivery_partners`, `delivery_partner_credentials`, `delivery_partner_kyc`, `delivery_partner_documents` | `[VERIFIED]` |
| `backend/delivery_partner_router.py` | 72–77 | Router prefixes, `SECURE_KYC_DIR` storage path definition | `[VERIFIED]` |
| `backend/delivery_partner_router.py` | 182–231 | `get_current_delivery_partner()` JWT authentication & revocation checks | `[VERIFIED]` |
| `backend/delivery_partner_router.py` | 268–297 | `check_delivery_partner_eligibility()` operational checks | `[VERIFIED]` |
| `backend/delivery_partner_router.py` | 718–780 | KYC document upload handler & filesystem storage write | `[VERIFIED]` |
| `backend/main.py` | 4961–5100 | `_execute_queue_milestone_transition()` order milestone transitions | `[VERIFIED]` |
| `backend/main.py` | 8792–8930 | `DeliveryConnectionManager` & `@app.websocket("/api/deliveries/{delivery_id}/ws")` | `[VERIFIED]` |
| `backend/main.py` | 14043–14060 | `@app.post("/api/admin/bookings/{id}/assign-delivery")` legacy mock driver assignment | `[VERIFIED]` |
| `docs/DELIVERY_PARTNER_PHASE3A_ARCHITECTURE.md` | All | Master technical architecture specification | `[VERIFIED]` |

---

## 3. APPROVED BUSINESS POLICIES INCORPORATED `[VERIFIED]`

The 6 business and operational policies are formally approved and incorporated into the Phase 3A architecture:

1. **Modified Broadcast Dispatch:** Offers are broadcast to all online, eligible partners in the configured service area. Service area is configurable per zone (not locked to 10 km). First valid acceptance wins; losing offers are cancelled.
2. **60-Second Offer Expiry:** Offers expire after 60 seconds. Expired claims return HTTP 409 Conflict.
3. **Advance Dispatch Window:** Scheduled orders dispatch at $\max(\text{now}, \text{rental\_start} - 120\text{ minutes})$.
4. **Strictly 1 Active Delivery:** No multi-order batching (`is_busy = 1` enforced at DB level).
5. **Dedicated Return Delivery Record:** Separate `DEL-RET-XXXX` record linked to booking and parent delivery; outbound record is never reopened.
6. **15-Minute Rejection Cooldown:** Applied after 3 consecutive manual rejections; expiry and network drops do not count; successful acceptance resets count.

---

## 4. CODEBASE FINDINGS & DEFECT ANALYSIS

### 4.1 Schema Mismatch: `booking_id` vs `order_id` in `deliveries` `[VERIFIED]`
- **Code Reality:** `backend/database.py:1114` defines `booking_id VARCHAR(255) NOT NULL`, NOT `order_id`.
- **Architectural Impact:** The Phase 3A specification has been corrected to explicitly use `booking_id` when referencing `deliveries` foreign keys, ensuring 100% compatibility with existing marketplace queries.

### 4.2 Lack of Unique Constraint on `deliveries.booking_id` `[VERIFIED]`
- **Code Reality:** `backend/database.py:1132` executes `add_index_safely("deliveries", "idx_deliveries_booking_id", "booking_id")`. This is a standard non-unique index.
- **Architectural Impact:** The database allows duplicate delivery records for a single booking. Phase 3B must introduce `UNIQUE KEY uq_booking_delivery_type (booking_id, delivery_type)` to physically prevent duplicate outbound or return legs.

### 4.3 Missing Composite Index on Partner Availability `[VERIFIED]`
- **Code Reality:** `backend/delivery_database.py:98-100` adds indexes on `email`, `phone`, and `status`, but DOES NOT create an index on `(is_online, is_busy)`.
- **Architectural Impact:** Polling queries for available candidates would perform a full table scan without an index. Phase 3B migration will add `INDEX idx_del_partners_online_busy (is_online, is_busy)` and `INDEX idx_del_partners_cooldown (cooldown_until)`.

### 4.4 Insecure Mock Driver Admin Assignment `[VERIFIED]`
- **Code Reality:** `backend/main.py:14048-14052` assigns deliveries using random strings:
  ```python
  payload.deliveryBoyId or f"db-{random.randint(1000,9999)}"
  payload.deliveryBoyName or "Express Courier"
  ```
- **Architectural Impact:** No eligibility checks or database foreign key validations are performed. Phase 3B will deprecate this endpoint and route administrative assignments through validated atomic endpoints that enforce partner eligibility (`ACTIVE`, `APPROVED`, `is_online`, `!is_busy`).

### 4.5 WebSocket Partner Lockout `[VERIFIED]`
- **Code Reality:** `backend/main.py:8903, 8918-8930` checks `user_email` against customer and lender emails. Delivery partners authenticate via partner JWT (carrying `partner_id`, not user email) and are rejected with `4003/4004`.
- **Architectural Impact:** Phase 3B must update `backend/main.py:8890` to decode delivery partner JWTs and permit connections where `partner_id == delivery.delivery_boy_id`.

---

## 5. DATABASE ARCHITECTURE VALIDATION `[PROPOSED]`

All Phase 3B proposed schemas have been validated against TiDB Cloud Serverless (MySQL 8.0 wire-compatible) specifications:

### 5.1 Dual Active Claim Integrity Constraints
To enforce both **one active partner per delivery** and **one active delivery per partner** under high ASGI concurrency:
- `UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim)`
- `UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim)`

In TiDB/MySQL, unique indexes treat `NULL` as distinct, permitting multiple historical rows with `NULL`, but strictly enforcing at most one row with value `1` for any `delivery_id` or `partner_id`.

### 5.2 Microsecond Timestamp Precision
New operational tables (`delivery_dispatch_queue`, `delivery_assignments`, `delivery_status_history`, `delivery_idempotency_keys`) use `DATETIME(3)` UTC columns for accurate sub-second expiry validation.

### 5.3 Idempotency Key Multi-Tenant Scoping
Scoped to `(actor_id, actor_role, endpoint, idempotency_key)` to eliminate any possibility of cached response leakage between different delivery partners.

---

## 6. PRODUCTION DEPLOYMENT BLOCKER `[BLOCKED]`

**Ephemeral Container Filesystem on Railway:**
- **Code Inspection:** `backend/delivery_partner_router.py:76` sets `SECURE_KYC_DIR = os.path.join(..., "storage", "secure_kyc_documents")` and writes document files directly to the local disk at line 772.
- **Production Hazard:** Railway deployment instances do not retain local filesystem writes across restarts, crashes, or automated redeployments. Uploaded Aadhaar, Driving License, and Bank Proof documents will be permanently lost upon restart.
- **Status:** **`[BLOCKED]` for production release.**
- **Remediation Required:** Mount a persistent Railway Volume at `/app/backend/storage` or configure an S3/GCS private bucket prior to production deployment.
- **Scope Boundary:** This blocker does NOT prevent local test development or Phase 3B code implementation.

---

## 7. AUDIT SUMMARY & CONCLUSION

The Phase 3A audit has conclusively verified existing codebase structures, eliminated discrepancies between design documents and actual code, incorporated all 6 approved business policies, and established an enterprise-grade concurrency and lifecycle specification.

- Application source code modified: **0 files**
- Database migrations executed: **0**
- Architectural readiness for Phase 3B: **COMPLETE**
