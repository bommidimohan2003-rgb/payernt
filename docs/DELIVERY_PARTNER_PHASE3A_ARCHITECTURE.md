# PAYENT DELIVERY PARTNER — PHASE 3A
# ORDER ASSIGNMENT, DISPATCH QUEUE & DELIVERY LIFECYCLE
## ENTERPRISE-GRADE ARCHITECTURE & DESIGN SPECIFICATION

**Document Version:** 2.0.0 (Post-Audit Validated Specification)  
**Phase:** 3A (Architecture, Design & Verification — Zero Code Modification)  
**Target Platform:** Payent Rental Marketplace Backend (FastAPI on Railway)  
**Target Database:** TiDB Cloud Serverless (MySQL 8.0 wire-compatible)  
**Target Client:** Payent Delivery Partner Android App (`com.payent.delivery`)  
**Status:** APPROVED ARCHITECTURAL SPECIFICATION FOR PHASE 3B IMPLEMENTATION  

---

## 1. EXECUTIVE SUMMARY & APPROVED BUSINESS POLICIES

This specification establishes the authoritative architectural blueprint for order assignment, dispatch queuing, and delivery lifecycle management within the existing Payent backend.

All six foundational business and operational policies have been formally reviewed, validated against repository constraints, and approved:

1. **Dispatch Model — Modified Broadcast Dispatch (`[APPROVED]`):**
   - Active, eligible, online delivery partners within the configurable service area receive simultaneous broadcast offers.
   - Service area boundaries are dynamically configurable per operational zone (not hardcoded to a fixed 10 km radius).
   - The first eligible delivery partner to execute a valid acceptance transaction wins the assignment.
   - All concurrent losing broadcast offers for that delivery are safely and atomically cancelled.

2. **Offer Expiry Window (`[APPROVED]`):**
   - Strictly **60 seconds** per partner offer.
   - Expired offers cannot be accepted under any circumstances. Attempted claims on expired offers return HTTP 409 Conflict.

3. **Advance Dispatch Scheduling Window (`[APPROVED]`):**
   - For scheduled future bookings:
     $$\text{dispatch\_time} = \max(\text{current\_time}, \text{rental\_start\_time} - 120\text{ minutes})$$
   - Orders remain in `QUEUED` status and are never broadcast to partners before their calculated `dispatch_time`.

4. **Maximum Concurrent Active Deliveries (`[APPROVED]`):**
   - Strictly **one active delivery per partner** (`is_busy = 1`).
   - No multi-order batching or stacked deliveries. A partner must reach a terminal state (`DELIVERED`, `CANCELLED`, or failed handover resolution) before becoming eligible for subsequent assignments.

5. **Return Trip Fulfillment Lifecycle Model (`[APPROVED]`):**
   - Separate, dedicated return delivery record (`DEL-RET-XXXX`).
   - Outbound and return deliveries maintain independent IDs, independent assignment histories, and can be fulfilled by different delivery partners.
   - The original outbound delivery record (`deliveries.id`) is never reopened for the return leg.
   - The return delivery explicitly references `booking_id` and `parent_delivery_id` (pointing to the original outbound delivery).

6. **Partner Rejection & Inactivity Penalty Policy (`[APPROVED]`):**
   - A **15-minute cooldown period** is automatically applied after **three consecutive manual offer rejections**.
   - Only explicit, manual partner rejections increment the counter.
   - Passive offer expiry (timeout) and client network failures **do not** count toward the rejection threshold.
   - Successful acceptance of an assignment immediately resets the consecutive rejection counter to zero.
   - The cooldown window is strictly enforced by the server: $\text{cooldown\_until} = T_{\text{rejection}} + 15\text{ minutes}$.

---

## 2. EXISTING ARCHITECTURE AUDIT & REPOSITORY EVIDENCE

### 2.1 Core Marketplace Entities & Schema Realities

Direct inspection of `backend/database.py` and `backend/main.py` confirms the following repository structures:

- **`orders` Table (`backend/database.py:599-650`) `[VERIFIED]`:**
  - Primary key: `id VARCHAR(255)` (used interchangeably with `booking_id` across the codebase).
  - Fulfillment flag: `delivery_method VARCHAR(50) DEFAULT 'delivery'` (values: `'delivery'`, `'pickup'`, `'lender_delivery'`).
  - Payment status: `payment_status VARCHAR(50) DEFAULT 'unpaid'` (values: `'unpaid'`, `'paid'`, `'pending'`).
  - Rental timeline: `start_datetime VARCHAR(100)` and `end_datetime VARCHAR(100)` (ISO-8601 UTC strings).
  - Addresses: `delivery_address TEXT NULL` (destination) and `pickup_location TEXT NULL` (origin).
  - Milestone timestamps: `ready_for_pickup_at`, `picked_up_at`, `return_initiated_at`, `handed_back_at`, `return_collected_at`, `completed_at`.

- **`deliveries` Table (`backend/database.py:1112-1150`) `[VERIFIED]`:**
  - Primary key: `id VARCHAR(255) PRIMARY KEY`.
  - Booking linkage: `booking_id VARCHAR(255) NOT NULL` (Note: linked via `booking_id`, NOT `order_id`).
  - Partner assignment: `delivery_boy_id VARCHAR(255) NULL`, `delivery_boy_name VARCHAR(255) NULL`, `delivery_boy_phone VARCHAR(50) NULL`.
  - Transit status: `status VARCHAR(50) NOT NULL DEFAULT 'PENDING'`.
  - Non-unique index: `idx_deliveries_booking_id (booking_id)`. **Critical Finding:** The existing table does NOT enforce a unique constraint on `booking_id`. Phase 3B must enforce unique active leg constraints at the database level.
  - Timestamps: All stored as `VARCHAR(100)` ISO strings (`created_at`, `updated_at`, `started_at`, `delivered_at`).

- **`delivery_partners` Table (`backend/delivery_database.py:79-101`) `[VERIFIED]`:**
  - Primary key: `id VARCHAR(255)` (format: `PAY-DEL-XXXXXX`).
  - Availability flags: `is_online BOOLEAN NOT NULL DEFAULT FALSE` and `is_busy BOOLEAN NOT NULL DEFAULT FALSE`.
  - Status: `status VARCHAR(50) NOT NULL DEFAULT 'REGISTERED'` (values: `REGISTERED`, `APPROVED_PENDING_CREDENTIALS`, `ACTIVE`, `SUSPENDED`, `BLOCKED`).
  - Indexes: `idx_del_partners_email`, `idx_del_partners_phone`, `idx_del_partners_status`.

- **Delivery Partner Authentication & Eligibility (`backend/delivery_partner_router.py:182-297`) `[VERIFIED]`:**
  - `get_current_delivery_partner()` validates JWT Bearer tokens, extracts `partner_id` from token claims, validates `account_type == "delivery_partner"`, checks server-side revocation list (`jti`), and rejects suspended/blocked accounts.
  - `check_delivery_partner_eligibility()` verifies:
    1. Account exists in `delivery_partners`.
    2. Account status is `ACTIVE`.
    3. KYC status is `APPROVED` in `delivery_partner_kyc`.
    4. Password credentials configured in `delivery_partner_credentials` (`must_change_password == False`).
    5. Account is not `SUSPENDED` or `BLOCKED`.

- **Admin Delivery Assignment (`backend/main.py:14043-14060`) `[VERIFIED]`:**
  - Existing `POST /api/admin/bookings/{id}/assign-delivery` executes a non-atomic `UPDATE deliveries SET delivery_boy_id = %s ... WHERE booking_id = %s` with random mock fallbacks (`f"db-{random.randint(1000,9999)}"`).
  - **Defect Identified:** Concurrency-unsafe and permits unverified mock driver assignments. Phase 3B will deprecate this endpoint in favor of atomic, validated admin assignment.

- **WebSocket Tracking (`backend/main.py:8890-8930`) `[VERIFIED]`:**
  - Endpoint `/api/deliveries/{delivery_id}/ws` strictly limits access to customer email, lender email, and platform admin.
  - **Defect Identified:** Authenticated delivery partners are systematically rejected with code `4003` or `4004`. Phase 3B will extend the handshake to validate partner JWT tokens matching `delivery_boy_id`.

---

## 3. BOOKING-TO-DELIVERY RELATIONSHIP & DISPATCH QUALIFICATION

```mermaid
flowchart TD
    OrderCreated["Marketplace Order Created<br/>(orders table)"]
    CheckMethod{"orders.delivery_method == 'delivery'?"}
    BypassMethod["Bypass Delivery Partner System<br/>(Self-Pickup or Lender Direct)"]
    CheckPayment{"orders.payment_status == 'paid'?"}
    WaitPayment["Hold in Pending Payment"]
    CheckVendor{"Vendor Accepted Booking?<br/>(status in 'confirmed', 'ready_for_pickup')"}
    WaitVendor["Awaiting Vendor Confirmation"]
    CalcDispatch["Calculate Dispatch Time:<br/>max(now, start_datetime - 120m)"]
    QueueJob["Create Outbound delivery Record &<br/>Insert into delivery_dispatch_queue (status='QUEUED')"]

    OrderCreated --> CheckMethod
    CheckMethod -- No --> BypassMethod
    CheckMethod -- Yes --> CheckPayment
    CheckPayment -- No --> WaitPayment
    CheckPayment -- Yes --> CheckVendor
    CheckVendor -- No --> WaitVendor
    CheckVendor -- Yes --> CalcDispatch
    CalcDispatch --> QueueJob
```

### 3.1 Outbound Delivery Qualification Gate

A marketplace booking enters the delivery partner dispatch pipeline if and only if all of the following conditions are met:
1. `orders.delivery_method == 'delivery'` (bypasses `'pickup'` and `'lender_delivery'`).
2. `orders.payment_status == 'paid'` (guarantees escrow funds are locked before dispatching physical riders).
3. `orders.status IN ('confirmed', 'ready_for_pickup')` (guarantees the lender has agreed to fulfill the equipment rental).
4. No existing outbound delivery record exists for `booking_id` (`UNIQUE KEY (booking_id, delivery_type)` enforcement).

### 3.2 Return Delivery Qualification Gate

A return delivery job is triggered when:
1. Rental return milestone is initiated (`orders.status IN ('return_initiated', 'handed_back')` or current time reaches `orders.end_datetime - 120 minutes`).
2. Outbound delivery reached terminal status `DELIVERED`.
3. No existing return delivery record exists for `booking_id` with `delivery_type = 'RETURN'`.

---

## 4. PROPOSED SYSTEM ARCHITECTURE & DISPATCH PIPELINE

```mermaid
sequenceDiagram
    autonumber
    participant Engine as Dispatch Scheduler
    participant Queue as delivery_dispatch_queue
    participant Asgn as delivery_assignments
    participant PartnerApp as Delivery Partner App
    participant DB as TiDB Cloud
    participant WS as WebSocket Hub

    Engine->>Queue: Poll due jobs (status='QUEUED' AND scheduled_dispatch_at <= NOW())
    Queue-->>Engine: Return qualifying delivery jobs
    Engine->>DB: Query eligible partners (online=1, busy=0, cooldown<=NOW, service_area)
    Engine->>Asgn: Insert broadcast offers (status='OFFERED', expires_at = NOW() + 60s)
    Engine->>Queue: UPDATE status = 'SEARCHING', round = 1
    Engine->>WS: Broadcast new_assignment_available event
    
    par Partner 1 (Fast Winner)
        PartnerApp->>DB: POST /assignments/{id}/accept
        DB->>DB: ATOMIC CONDITIONAL TRANSACTION
        Note over DB: 1. UPDATE partner is_busy=1<br/>2. UPDATE assignment ACCEPTED<br/>3. UPDATE deliveries delivery_boy_id<br/>4. UPDATE queue CLAIMED<br/>5. UPDATE losing offers CANCELLED
        DB-->>PartnerApp: HTTP 200 OK (Job Assigned)
    and Partner 2 (Slow Loser)
        PartnerApp->>DB: POST /assignments/{id}/accept
        DB-->>PartnerApp: HTTP 409 Conflict (ASSIGNMENT_ALREADY_CLAIMED)
    end
```

---

## 5. DATABASE ARCHITECTURE SPECIFICATION (TiDB-COMPATIBLE)

All new operational tables use standard TiDB-compatible data types with microsecond-precision UTC timestamps (`DATETIME(3)`), parameterized queries, and rigorous index optimization.

### 5.1 `delivery_dispatch_queue` (New Table)

Manages operational dispatch rounds, scheduling windows, and retry lifecycle:

```sql
CREATE TABLE IF NOT EXISTS delivery_dispatch_queue (
    id VARCHAR(64) PRIMARY KEY,                         -- Format: 'DQ-XXXXXXXX'
    delivery_id VARCHAR(255) NOT NULL,                  -- Foreign key to deliveries.id
    booking_id VARCHAR(255) NOT NULL,                   -- Foreign key to orders.id
    service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT', -- Configurable operational zone
    dispatch_mode VARCHAR(32) NOT NULL DEFAULT 'BROADCAST', -- 'BROADCAST', 'DIRECT', 'ADMIN_MANUAL'
    priority_score INT NOT NULL DEFAULT 100,            -- Higher = dispatched first
    scheduled_dispatch_at DATETIME(3) NOT NULL,         -- max(now, rental_start - 120m)
    status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',       -- 'QUEUED', 'SEARCHING', 'CLAIMED', 'EXHAUSTED', 'CANCELLED'
    current_round INT NOT NULL DEFAULT 1,               -- Current dispatch attempt round
    max_rounds INT NOT NULL DEFAULT 3,                  -- Maximum retry rounds before admin escalation
    broadcast_radius_km DECIMAL(6, 2) NOT NULL DEFAULT 10.0, -- Configurable service radius
    dispatched_at DATETIME(3) NULL,
    claimed_at DATETIME(3) NULL,
    expires_at DATETIME(3) NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    INDEX idx_dq_status_scheduled (status, scheduled_dispatch_at),
    INDEX idx_dq_delivery_id (delivery_id),
    INDEX idx_dq_booking_id (booking_id),
    INDEX idx_dq_service_area (service_area_id, status)
);
```

### 5.2 `delivery_assignments` (New Table)

Tracks individual driver offers, acceptances, rejections, and enforces atomic concurrency:

```sql
CREATE TABLE IF NOT EXISTS delivery_assignments (
    id VARCHAR(64) PRIMARY KEY,                         -- Format: 'ASN-XXXXXXXX'
    delivery_id VARCHAR(255) NOT NULL,                  -- Foreign key to deliveries.id
    queue_entry_id VARCHAR(64) NOT NULL,                -- Foreign key to delivery_dispatch_queue.id
    round_number INT NOT NULL DEFAULT 1,                -- Round during which offer was emitted
    partner_id VARCHAR(255) NOT NULL,                   -- Foreign key to delivery_partners.id
    offer_type VARCHAR(32) NOT NULL DEFAULT 'BROADCAST',-- 'BROADCAST', 'DIRECT', 'REASSIGNMENT'
    status VARCHAR(32) NOT NULL DEFAULT 'OFFERED',      -- 'OFFERED', 'ACCEPTED', 'REJECTED', 'EXPIRED', 'CANCELLED'
    offered_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    expires_at DATETIME(3) NOT NULL,                    -- offered_at + 60.000s
    accepted_at DATETIME(3) NULL,
    rejected_at DATETIME(3) NULL,
    rejection_reason VARCHAR(255) NULL,
    
    -- Dual Active Integrity Columns (1 when active, NULL otherwise)
    is_active_delivery_claim TINYINT(1) NULL DEFAULT NULL,
    is_active_partner_claim TINYINT(1) NULL DEFAULT NULL,
    
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    
    INDEX idx_asgn_partner_status (partner_id, status),
    INDEX idx_asgn_delivery_status (delivery_id, status),
    INDEX idx_asgn_expires (status, expires_at),
    
    -- TiDB Unique Constraints (Allows multiple NULLs, at most one '1')
    UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim),
    UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim)
);
```

### 5.3 `delivery_status_history` (New Table — Immutable Audit Log)

Provides a tamper-evident audit trail for every operational state transition:

```sql
CREATE TABLE IF NOT EXISTS delivery_status_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    delivery_id VARCHAR(255) NOT NULL,
    from_status VARCHAR(50) NULL,
    to_status VARCHAR(50) NOT NULL,
    actor_type VARCHAR(32) NOT NULL,                    -- 'PARTNER', 'ADMIN', 'SYSTEM', 'CUSTOMER'
    actor_id VARCHAR(255) NOT NULL,                     -- Partner ID, Admin email, or 'SYSTEM'
    reason VARCHAR(255) NULL,
    metadata JSON NULL,                                 -- Lat/lng, battery level, network info
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    INDEX idx_dsh_delivery_id (delivery_id),
    INDEX idx_dsh_created_at (created_at)
);
```

### 5.4 `delivery_idempotency_keys` (New Table)

Guarantees exactly-once processing for all mutating mobile operations:

```sql
CREATE TABLE IF NOT EXISTS delivery_idempotency_keys (
    id VARCHAR(64) PRIMARY KEY,                         -- UUID
    idempotency_key VARCHAR(128) NOT NULL,
    actor_id VARCHAR(255) NOT NULL,                     -- partner_id or admin email
    actor_role VARCHAR(32) NOT NULL,                    -- 'DELIVERY_PARTNER', 'ADMIN'
    endpoint VARCHAR(128) NOT NULL,                     -- e.g. '/assignments/accept'
    request_hash VARCHAR(64) NOT NULL,                  -- SHA-256 of request payload
    processing_status VARCHAR(32) NOT NULL DEFAULT 'PROCESSING', -- 'PROCESSING', 'COMPLETED', 'FAILED'
    response_code INT NULL,
    response_body JSON NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    expires_at DATETIME(3) NOT NULL,                    -- created_at + 24 hours
    UNIQUE KEY uq_actor_scoped_key (actor_id, actor_role, endpoint, idempotency_key),
    INDEX idx_idemp_expires (expires_at)
);
```

### 5.5 Additive Schema Extensions for Existing Tables

All additions to existing tables are strictly non-breaking and additive:

```sql
-- 1. Additive columns for deliveries table
ALTER TABLE deliveries
    ADD COLUMN delivery_type VARCHAR(32) NOT NULL DEFAULT 'OUTBOUND', -- 'OUTBOUND', 'RETURN'
    ADD COLUMN parent_delivery_id VARCHAR(255) NULL,                  -- Links return leg to outbound
    ADD COLUMN service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT',
    ADD COLUMN pickup_eta DATETIME(3) NULL,
    ADD COLUMN drop_eta DATETIME(3) NULL,
    ADD COLUMN pickup_latitude DECIMAL(10, 8) NULL,
    ADD COLUMN pickup_longitude DECIMAL(11, 8) NULL,
    ADD COLUMN drop_latitude DECIMAL(10, 8) NULL,
    ADD COLUMN drop_longitude DECIMAL(11, 8) NULL,
    ADD COLUMN cancellation_reason VARCHAR(255) NULL,
    ADD COLUMN failure_reason VARCHAR(255) NULL;

-- 2. Additive unique constraint preventing duplicate active legs per booking
ALTER TABLE deliveries
    ADD UNIQUE KEY uq_booking_delivery_type (booking_id, delivery_type);

-- 3. Additive columns for delivery_partners table (cooldown & rejection tracking)
ALTER TABLE delivery_partners
    ADD COLUMN consecutive_rejections INT NOT NULL DEFAULT 0,
    ADD COLUMN cooldown_until DATETIME(3) NULL,
    ADD COLUMN service_area_id VARCHAR(64) NOT NULL DEFAULT 'DEFAULT',
    ADD INDEX idx_del_partners_cooldown (cooldown_until);
```

---

## 6. ACTIVE ASSIGNMENT INTEGRITY & CONCURRENCY RESOLUTION

### 6.1 The Distributed Concurrency Vulnerability

When multiple Uvicorn worker processes run on Railway, Python-level synchronization constructs (`threading.Lock`, `asyncio.Lock`) **cannot prevent race conditions across separate processes or server instances**.

If two partners tap "Accept" on the same broadcast offer simultaneously:
- A non-atomic read-then-write approach allows both workers to read `status = 'OFFERED'`.
- Both workers execute an update and return HTTP 200.
- Two physical riders arrive at the lender's facility for the same equipment booking.

### 6.2 Dual Active Integrity Enforcement

Phase 3A resolves this at both the **transactional update layer** and the **database constraint layer**:

1. **At most one active partner per delivery:**
   Enforced by `UNIQUE KEY uq_active_delivery_claim (delivery_id, is_active_delivery_claim)`.
   When an assignment is accepted, `is_active_delivery_claim = 1`. Any concurrent claim for the same `delivery_id` attempting to write `1` triggers database duplicate key violation `1062`.

2. **At most one active delivery per partner:**
   Enforced by `UNIQUE KEY uq_active_partner_claim (partner_id, is_active_partner_claim)`.
   When an assignment is accepted, `is_active_partner_claim = 1`. A partner attempting to accept a second delivery while their active claim is `1` triggers database duplicate key violation `1062`.

When a delivery reaches a terminal state (`DELIVERED`, `CANCELLED`, `PICKUP_FAILED`), both claim flags are updated to `NULL`. Because TiDB/MySQL permits multiple `NULL` values in a unique index, past historical assignments are preserved without conflict.

### 6.3 Authoritative Atomic Acceptance Transaction

The following atomic SQL execution pattern must be executed within a single ACID transaction with `cursor.rowcount` validation:

```python
# Atomic Execution Pattern (Documented Only — Not Executed):
now_utc = datetime.now(timezone.utc)
expires_cutoff = now_utc

with get_db_connection() as conn:
    cursor = conn.cursor()
    
    # Step 1: Lock and verify partner availability & cooldown
    cursor.execute("""
        UPDATE delivery_partners
        SET is_busy = 1, consecutive_rejections = 0, cooldown_until = NULL, updated_at = %s
        WHERE id = %s 
          AND status = 'ACTIVE' 
          AND is_online = 1 
          AND is_busy = 0
          AND (cooldown_until IS NULL OR cooldown_until <= %s)
    """, (now_utc, partner_id, now_utc))
    if cursor.rowcount == 0:
        conn.rollback()
        raise HTTPException(status_code=409, detail="PARTNER_NOT_ELIGIBLE_BUSY_OR_COOLING_DOWN")

    # Step 2: Atomic conditional claim on delivery assignment
    cursor.execute("""
        UPDATE delivery_assignments
        SET status = 'ACCEPTED', accepted_at = %s,
            is_active_delivery_claim = 1, is_active_partner_claim = 1,
            updated_at = %s
        WHERE id = %s 
          AND partner_id = %s 
          AND status = 'OFFERED' 
          AND expires_at > %s
    """, (now_utc, now_utc, assignment_id, partner_id, expires_cutoff))
    if cursor.rowcount == 0:
        conn.rollback()
        raise HTTPException(status_code=409, detail="ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED")

    # Step 3: Bind master deliveries tracking record
    cursor.execute("""
        UPDATE deliveries
        SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s,
            status = 'ASSIGNED', assigned_at = %s, updated_at = %s
        WHERE id = %s AND (delivery_boy_id IS NULL OR status IN ('PENDING', 'DISPATCH_QUEUED'))
    """, (partner_id, partner_name, partner_phone, now_utc, now_utc, delivery_id))
    if cursor.rowcount == 0:
        conn.rollback()
        raise HTTPException(status_code=409, detail="DELIVERY_MASTER_ALREADY_CLAIMED")

    # Step 4: Resolve dispatch queue entry
    cursor.execute("""
        UPDATE delivery_dispatch_queue
        SET status = 'CLAIMED', claimed_at = %s, updated_at = %s
        WHERE id = %s AND status IN ('QUEUED', 'SEARCHING')
    """, (now_utc, now_utc, queue_entry_id))

    # Step 5: Safely invalidate all concurrent losing broadcast offers
    cursor.execute("""
        UPDATE delivery_assignments
        SET status = 'CANCELLED', updated_at = %s
        WHERE delivery_id = %s AND id != %s AND status = 'OFFERED'
    """, (now_utc, delivery_id, assignment_id))

    # Step 6: Insert immutable audit log event
    cursor.execute("""
        INSERT INTO delivery_status_history
        (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
        VALUES (%s, 'DISPATCH_QUEUED', 'ASSIGNED', 'PARTNER', %s, 'Broadcast offer accepted', %s)
    """, (delivery_id, partner_id, now_utc))

    conn.commit()
```

If any update affects zero rows, `conn.rollback()` restores all rows to their prior state: `is_busy` is not left as `1`, no partial assignment is marked `ACCEPTED`, and other partners remain eligible.

---

## 7. DISPATCH ENGINE ARCHITECTURAL CONCEPTS

The dispatch system clearly separates eleven distinct operational lifecycle concepts:

| # | Concept | Formal Definition & Behavioral Scope |
|:---|:---|:---|
| 1 | **Dispatch Queue Entry** | The master queue record (`DQ-XXXX`) tracking whether a specific delivery job is `QUEUED`, `SEARCHING`, `CLAIMED`, or `EXHAUSTED`. |
| 2 | **Dispatch Round** | A distinct broadcast iteration (e.g. Round 1, Round 2, Round 3). Each round has an expanding radius or refreshed candidate pool. |
| 3 | **Individual Partner Offer** | A discrete offer record (`ASN-XXXX`) emitted to one specific delivery partner during a specific round with its own 60-second expiry clock. |
| 4 | **Offer Expiry** | The moment an individual offer's 60-second timer elapses ($T_{\text{now}} > \text{expires\_at}$) without partner response. Automatically transitions offer to `EXPIRED`. Does not penalize partner. |
| 5 | **Manual Rejection** | Explicit user action where partner taps "Decline" in the mobile app. Transitions offer to `REJECTED`, increments `consecutive_rejections`, and triggers cooldown if threshold (3) is reached. |
| 6 | **Automatic Timeout** | Background engine event triggered when all emitted offers for a round expire without acceptance. Promotes queue to next round or marks `EXHAUSTED`. |
| 7 | **Network Failure** | Mobile connection drop during offer display. Offer expires naturally without partner action. Treated as passive expiry; does not penalize rejection count. |
| 8 | **Winning Acceptance** | The first valid partner execution of the atomic conditional claim transaction. Sets assignment to `ACCEPTED` and queue to `CLAIMED`. |
| 9 | **Losing Offers** | All concurrent offers emitted to other partners for the same delivery that are cancelled atomically upon the winner's acceptance. |
| 10 | **Dispatch Exhaustion** | When `current_round > max_rounds` without any partner accepting. Queue status becomes `EXHAUSTED`. Triggers high-priority admin alert for manual assignment. |
| 11 | **Reassignment** | Administrative action where an existing assignment is revoked (resetting previous partner `is_busy = 0`) and assigned directly to another partner or returned to queue. |

---

## 8. DELIVERY LIFECYCLE & MULTI-LAYER STATE MACHINE

### 8.1 State Layer Separation

```
[Dispatch Queue Status]     QUEUED  ────────►  SEARCHING  ────────►  CLAIMED  ──────►  EXHAUSTED / CANCELLED
                                                      │
[Assignment Offer Status]                             ▼
                                                   OFFERED  ──────►  ACCEPTED  ─────►  CANCELLED / REJECTED / EXPIRED
                                                      │
[Physical Transit Status]                             ▼
PENDING ──► DISPATCH_QUEUED ──► ASSIGNED ──► LENDER_REACHED ──► ITEM_VERIFIED ──► OUT_FOR_DELIVERY ──► CUSTOMER_REACHED ──► DELIVERED
                                                                                                                      │
[Partner Busy Flag]                              is_busy = 1 ─────────────────────────────────────────────────────────► is_busy = 0
```

### 8.2 Physical Delivery State Machine Transitions

| Current State | Allowed Next State | Authorized Actor | Required Preconditions | Database Changes | Audit Event |
|:---|:---|:---:|:---|:---|:---:|
| `PENDING` | `DISPATCH_QUEUED` | System / Admin | Order paid, vendor accepted, delivery method is delivery | `deliveries.status = 'DISPATCH_QUEUED'`, insert queue entry | `DISPATCH_QUEUED` |
| `DISPATCH_QUEUED` | `ASSIGNED` | Partner (via Accept) | Offer valid, not expired, partner online & not busy | `deliveries.delivery_boy_id = partner_id`, `is_busy = 1`, `status = 'ASSIGNED'` | `ASSIGNED` |
| `ASSIGNED` | `LENDER_REACHED` | Assigned Partner | Partner GPS within pickup radius (Phase 3C) | `deliveries.status = 'LENDER_REACHED'`, update `arrived_at_pickup_at` | `LENDER_REACHED` |
| `LENDER_REACHED` | `ITEM_VERIFIED` | Assigned Partner | Equipment checklist verified | `deliveries.status = 'ITEM_VERIFIED'`, update `picked_up_at` | `ITEM_VERIFIED` |
| `ITEM_VERIFIED` | `OUT_FOR_DELIVERY` | Assigned Partner | Item securely loaded, in transit to renter | `deliveries.status = 'OUT_FOR_DELIVERY'`, update `started_at` | `OUT_FOR_DELIVERY` |
| `OUT_FOR_DELIVERY`| `CUSTOMER_REACHED` | Assigned Partner | Partner GPS within drop radius (Phase 3C) | `deliveries.status = 'CUSTOMER_REACHED'`, update `arrived_at_renter_at` | `CUSTOMER_REACHED` |
| `CUSTOMER_REACHED`| `DELIVERED` | Assigned Partner | Renter confirmation complete | `deliveries.status = 'DELIVERED'`, `is_busy = 0`, update `delivered_at` | `DELIVERED` |
| Any Transit State | `PICKUP_FAILED` | Partner / Admin | Vendor unavailable or item damaged at pickup | `status = 'PICKUP_FAILED'`, `is_busy = 0`, record reason | `PICKUP_FAILED` |
| Any Transit State | `DELIVERY_FAILED` | Partner / Admin | Renter unavailable or address unreachable | `status = 'DELIVERY_FAILED'`, retain item for return handover | `DELIVERY_FAILED` |
| Any Pre-Pickup | `CANCELLED` | Admin / System | Booking cancelled prior to equipment collection | `status = 'CANCELLED'`, `is_busy = 0`, record reason | `CANCELLED` |

### 8.3 Return Delivery Lifecycle

1. Triggered upon rental completion milestone (`orders.status IN ('return_initiated', 'handed_back')`).
2. Generates distinct return delivery record:
   - `id`: `DEL-RET-XXXX`
   - `delivery_type`: `'RETURN'`
   - `parent_delivery_id`: `DEL-OUT-XXXX`
   - Pickup Address: Renter's delivery address
   - Drop Address: Lender's equipment facility
3. Progresses through independent return state machine:
   `RETURN_DISPATCH_QUEUED` $\rightarrow$ `RETURN_ASSIGNED` $\rightarrow$ `RETURN_PICKUP_REACHED` $\rightarrow$ `RETURN_ITEM_VERIFIED` $\rightarrow$ `RETURN_IN_TRANSIT` $\rightarrow$ `RETURN_LENDER_REACHED` $\rightarrow$ `RETURN_COMPLETED`.

---

## 9. IDEMPOTENCY & NETWORK RETRY ARCHITECTURE

### 9.1 Multi-Tenant Actor Scoping

To prevent cross-partner cache collisions or key reuse exploits, all idempotency keys are strictly scoped at the database constraint level:
$$\text{Scope} = (\text{actor\_id}, \text{actor\_role}, \text{endpoint}, \text{idempotency\_key})$$

### 9.2 Request Lifecycle & State Resolution

```mermaid
flowchart TD
    Req["Incoming Mutation Request with 'Idempotency-Key' Header"]
    Hash["Calculate SHA-256 Request Hash"]
    CheckKey{"Query delivery_idempotency_keys for matching (actor_id, actor_role, endpoint, key)"}
    
    Req --> Hash --> CheckKey
    
    CheckKey -- "Not Found" --> InsertProc["Insert key with status='PROCESSING'"]
    InsertProc --> ExecBiz["Execute Business Transaction"]
    ExecBiz -- Success --> UpdateComp["Update key with status='COMPLETED', response_code, response_body"]
    UpdateComp --> RetNew["Return Fresh HTTP Response"]
    ExecBiz -- Failure --> DelKey["Delete or update key with status='FAILED'"]
    DelKey --> RetErr["Return Error Response"]
    
    CheckKey -- "Found: status == 'COMPLETED'" --> VerifyHash{"Request hash matches stored hash?"}
    VerifyHash -- Yes --> RetCached["Return Cached response_code & response_body (Exact Replay)"]
    VerifyHash -- No --> Conflict409["Return HTTP 409 Conflict (Key reused with different payload)"]
    
    CheckKey -- "Found: status == 'PROCESSING'" --> InFlight409["Return HTTP 409 Conflict (Request currently processing)"]
```

---

## 10. API CONTRACTS & SECURITY SPECIFICATIONS

### 10.1 Delivery Partner Endpoints (`delivery_partner_router.py`)

#### 1. `GET /api/delivery-partner/assignments/available`
- **Security:** `Depends(get_current_delivery_partner)`, `check_delivery_partner_eligibility`.
- **Behavior:** Queries `delivery_assignments` for records where `partner_id = current_partner_id`, `status = 'OFFERED'`, and `expires_at > NOW()`.
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "availableAssignments": [
      {
        "assignmentId": "ASN-2026-9812",
        "deliveryId": "DEL-OUT-5012",
        "bookingId": "ORD-2026-1044",
        "deliveryType": "OUTBOUND",
        "pickupGeneralArea": "Indiranagar Stage 2, Bengaluru",
        "dropGeneralArea": "Koramangala 4th Block, Bengaluru",
        "equipmentCategory": "Cameras & Cinema Gear",
        "estimatedDistanceKm": 6.4,
        "estimatedEarnings": 250.00,
        "expiresAt": "2026-11-28T08:35:00.000Z",
        "secondsRemaining": 48
      }
    ]
  }
  ```
- **Privacy Enforcement:** Exact street addresses and contact phone numbers are **redacted** in available broadcast listings.

#### 2. `POST /api/delivery-partner/assignments/{id}/accept`
- **Security:** `Depends(get_current_delivery_partner)`. Requires header `Idempotency-Key`.
- **Behavior:** Executes authoritative atomic conditional transaction (Section 6.3).
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "message": "Assignment successfully accepted.",
    "deliveryId": "DEL-OUT-5012",
    "status": "ASSIGNED",
    "assignedAt": "2026-11-28T08:34:15.000Z"
  }
  ```
- **Response `409 Conflict`:** Returned if offer expired, already claimed by another partner, or partner currently busy.

#### 3. `POST /api/delivery-partner/assignments/{id}/reject`
- **Security:** `Depends(get_current_delivery_partner)`.
- **Payload:** `{"rejectionReason": "Too far from current location"}`
- **Behavior:** Updates assignment `status = 'REJECTED'`. Increments partner `consecutive_rejections`. If count reaches 3, sets `cooldown_until = NOW() + 15 minutes`.
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "message": "Offer rejected.",
    "consecutiveRejections": 2,
    "inCooldown": false
  }
  ```

#### 4. `GET /api/delivery-partner/deliveries/active`
- **Security:** `Depends(get_current_delivery_partner)`.
- **Behavior:** Returns current active delivery for partner (`is_active_partner_claim = 1`).
- **Response `200 OK`:**
  ```json
  {
    "success": true,
    "hasActiveDelivery": true,
    "delivery": {
      "deliveryId": "DEL-OUT-5012",
      "bookingId": "ORD-2026-1044",
      "deliveryType": "OUTBOUND",
      "status": "ASSIGNED",
      "pickup": {
        "facilityName": "Apex Camera Rentals",
        "address": "104, 100ft Road, Indiranagar, Bengaluru",
        "contactPhone": "+919876543210",
        "latitude": 12.9783,
        "longitude": 77.6408
      },
      "drop": {
        "recipientName": "Renter Mohan",
        "generalArea": "Koramangala 4th Block",
        "fullAddressMasked": true
      },
      "nextValidStep": "LENDER_REACHED"
    }
  }
  ```

#### 5. `POST /api/delivery-partner/deliveries/{id}/step`
- **Security:** `Depends(get_current_delivery_partner)`. Requires `Idempotency-Key`.
- **Payload:**
  ```json
  {
    "stepAction": "LENDER_REACHED",
    "latitude": 12.9782,
    "longitude": 77.6409,
    "notes": "Arrived at lender gate"
  }
  ```
- **Behavior:** Validates state machine transition. Updates `deliveries.status`, records history in `delivery_status_history`, updates order milestones, broadcasts WebSocket event.
- **Privacy Unlocking:** Once `stepAction == 'ITEM_VERIFIED'` is reached, subsequent queries unlock full renter drop address and contact phone.

### 10.2 Administrator Dispatch Endpoints (`backend/main.py`)

1. `GET /api/admin/delivery/dispatch-queue` — Lists all jobs in `QUEUED`, `SEARCHING`, and `EXHAUSTED` status with SLA timers.
2. `POST /api/admin/delivery/jobs/{id}/assign` — Administrative direct assignment to a verified, eligible, unbusy partner.
3. `POST /api/admin/delivery/jobs/{id}/reassign` — Revokes active assignment (resets previous partner `is_busy = 0`) and assigns to a new partner.
4. `POST /api/admin/delivery/jobs/{id}/cancel` — Cancels delivery, resets partner `is_busy = 0`, updates order milestone.

---

## 11. STRICT PHASE BOUNDARIES

### Phase 3B Boundary (Immediate Implementation Scope)
- Database schema migration for `delivery_dispatch_queue`, `delivery_assignments`, `delivery_status_history`, and `delivery_idempotency_keys`.
- Non-breaking additive columns on `deliveries` and `delivery_partners`.
- Dispatch queue processing engine and candidate partner broadcast selection.
- Atomic conditional acceptance transaction with zero-rowcount rollback.
- Rejection tracking, consecutive counter, and 15-minute cooldown enforcement.
- Partner available, accept, reject, active, and step progression APIs.
- Admin dispatch queue and assignment APIs.
- Comprehensive automated test suite simulating ASGI multi-worker concurrency and race conditions.
- Delivery partner authentication integration for WebSocket channels.

### Phase 3C Boundary (Explicitly Excluded from Phase 3B)
- **Vendor Pickup OTP & Vendor Secret PIN verification.**
- **Renter Delivery OTP & Renter Secret PIN verification.**
- **Camera-based product inspection uploads and tamper-evident seal photos.**
- **Strict GPS geofencing perimeter enforcement.**
- **Partner earnings ledger, tip calculations, and automated Razorpay payout transfers.**

*(Note: Under no circumstances should Secret PINs be exposed to the Delivery Partner mobile application or partner API responses in Phase 3B or Phase 3C).*

---

## 12. PRODUCTION DEPLOYMENT BLOCKER `[BLOCKED]`

**Persistent Private Storage Requirement on Railway:**
Direct inspection of `backend/delivery_partner_router.py:76, 772` confirms that partner KYC documents are stored on the local container filesystem under `backend/storage/secure_kyc_documents`.

Because Railway deployment containers possess ephemeral filesystems, all uploaded KYC documents will be lost across application restarts, container scaling, or routine redeployments.

**Release Condition:**
Production release of the Delivery Partner module is **BLOCKED** until persistent Railway Volume storage or private S3/GCS object storage is provisioned and verified in production configuration. This blocker does not prevent local test execution or Phase 3B code implementation.
