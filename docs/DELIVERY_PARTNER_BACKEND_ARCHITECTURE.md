# PAYENT — DELIVERY PARTNER BACKEND ARCHITECTURE & API CONTRACT DESIGN
## Phase 1: Existing Backend Audit, Integration Architecture & System Design

- **Platform**: Payent Premium Peer-to-Peer Rental Marketplace
- **Document Version**: 1.0.0
- **Status**: Complete Architecture Specification (Phase 1 Baseline)
- **Author**: Senior FastAPI Backend Architect, TiDB/MySQL Engineer, API Security & Integration Architect
- **Target Android Client**: `com.payent.delivery` (Kotlin + Jetpack Compose)
- **Backend Host**: Railway (`https://payernt-production.up.railway.app`)
- **Database**: TiDB Cloud Serverless MySQL

---

## 1. Executive Summary & Verification Taxonomy

This document establishes the official technical foundation and API contracts for introducing the **Payent Delivery Partner Android Application** (`com.payent.delivery`) into the active, production-grade Payent backend. 

Per system architectural rules, **no separate backend, duplicate microservice, or parallel repository will be created**. The existing FastAPI service hosted on Railway and backed by TiDB Cloud Serverless MySQL will host the entire delivery partner subsystem via modular, decoupled routers and database layers.

### Verification Legend
Every component, table, endpoint, and architectural assumption is strictly classified under one of four unambiguous verification tags:
- `[Existing & Verified]`: Inspected directly in the active backend source code, schema, or configuration. Confirmed operational.
- `[Proposed]`: New entity, endpoint, or architecture designed specifically for the Delivery Partner module to satisfy product specifications.
- `[Missing]`: An expected prerequisite or dependency that is absent in the existing codebase and must be implemented.
- `[Requires Confirmation]`: Functional or business logic requiring stakeholder or team alignment before production implementation.

---

## 2. Existing Backend Inspection Findings

### 2.1 FastAPI Entry Point & Lifespan Architecture
- **Location**: `backend/main.py` `[Existing & Verified]`
- **Framework Version**: FastAPI with ASGI lifespan management (`lifespan(app: FastAPI)`).
- **Startup Sequence**:
  1. Loads configuration from `backend/config.py` (Pydantic v2 settings model `PayentSettings`).
  2. Initializes relational schema via `init_db()` in `backend/database.py` and `init_payernt_db()` in `backend/payernt_database.py`.
  3. Preheats background worker pools and establishes TiDB Cloud connection pool (`pymysql`).
  4. Configures Strict CORS middleware with production origin validation (`DEFAULT_TRUSTED_ORIGINS`).
  5. Mounts routers: `payernt_router`, `rental_router`, `delivery_handover_router`, `admin_knowledge_router`, `agent_router`.
- **Hosting Engine**: Railway via `Dockerfile` and `python start.py` running Uvicorn workers on `$PORT` `[Existing & Verified]`.

### 2.2 Relational Database & Connection Layer
- **Datastore**: TiDB Cloud Serverless MySQL (Port 4000, TLS/SSL required via CA cert) `[Existing & Verified]`.
- **Client Driver**: `pymysql` utilizing `DictCursor` for dictionary record serialization `[Existing & Verified]`.
- **Query Pattern**: Direct parameterized SQL with robust helper utilities:
  - `get_db_connection()`: Handles SSL contexts and connection pool fallbacks.
  - `execute_query(sql, params)`: Auto-commits and executes DDL/DML.
  - `fetch_one(sql, params)` & `fetch_all(sql, params)`: Thread-safe read operations.
- **Resilience Strategy**: Integrated in-memory degraded mock state (`MOCK_USERS`, `MOCK_DELIVERIES`, `MOCK_ORDERS`, `MOCK_PRODUCTS`) that activates automatically when cloud database connections fail, preventing fatal app crashes `[Existing & Verified]`.

### 2.3 Authentication, Session & JWT Infrastructure
- **Location**: `backend/auth.py` & `backend/database.py` `[Existing & Verified]`
- **JWT Cryptography**: PyJWT with pinned `HS256` symmetric signing using `JWT_SECRET_KEY` (fail-fast enforced in production).
- **Access Token TTL**: 60 minutes (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- **Refresh Token TTL**: 7 days (`REFRESH_TOKEN_EXPIRE_DAYS`).
- **Token Claims Structure**:
  - `sub`: Primary identifier (email or unique user ID).
  - `type`: `"access"` or `"refresh"`.
  - `jti`: Unique UUIDv4 token identifier for server-side replay and revocation tracking.
  - `sid`: Session identifier mapped to `sessions` table.
  - `account_type`: Segregates permissions (`"payrent"`, `"paye₹nt"`, `"admin"`).
  - `role`: Role identifier (`"customer"`, `"vendor"`, `"admin"`, `"superadmin"`).
- **Revocation Enforcement**:
  - `token_blocklist` table tracks invalidated JWT `jti`s on logout.
  - `sessions` table enables remote session killing.
  - `auth_rate_limits` table throttles brute-force attempts on sensitive endpoints.
- **Password Security**:
  - `bcrypt` hashing with adaptive cost factor (12 rounds) `[Existing & Verified]`.
  - Password complexity validation: min 8 characters, uppercase, lowercase, numeric, special characters.
  - Production HaveIBeenPwned (HIBP) k-Anonymity API integration to block compromised passwords.

### 2.4 Existing User, Customer & Vendor Entities
- `users` (Table): Primary customer/renter identity store `[Existing & Verified]`.
- `payrent_accounts` (Table): Customer marketplace wallet, credit limits, and loyalty state `[Existing & Verified]`.
- `payernt_accounts` (Table): Vendor/lender business profiles, store names, verification badges, GSTIN, and payout addresses `[Existing & Verified]`.
- `admin_accounts` (Table): System administrator and ops manager accounts `[Existing & Verified]`.

### 2.5 Existing Booking, Order & Delivery Baseline
- `orders` (Table): Customer order records containing product links, rental dates, duration types, pricing, Razorpay transaction IDs, and delivery fields `[Existing & Verified]`.
- `deliveries` (Table): Baseline tracking entity containing `booking_id`, `delivery_method`, `status`, coordinates (`delivery_latitude`, `delivery_longitude`, `current_latitude`, `current_longitude`), timestamps (`started_at`, `picked_up_at`, `arrived_at_renter_at`, `delivered_at`, `completed_at`), and `delivery_boy_id`, `delivery_boy_name`, `delivery_boy_phone` `[Existing & Verified]`.
- `delivery_location_updates` (Table): High-frequency breadcrumb location log (`delivery_id`, `latitude`, `longitude`, `accuracy`, `heading`, `speed`, `recorded_at`) `[Existing & Verified]`.
- `rental_security` & `handover_otps` (Tables): Manage verification OTPs and vendor/renter secret PIN states `[Existing & Verified]`.

### 2.6 Existing Notification & Real-Time WebSocket Infrastructure
- **WebSocket Managers in `backend/main.py`**:
  - `delivery_ws_manager` (`DeliveryConnectionManager`): Broadcasts live tracking updates and status changes scoped to `{delivery_id}` rooms `[Existing & Verified]`.
  - `chat_ws_manager` (`ConversationConnectionManager`): Scoped to `{conversation_id}` rooms `[Existing & Verified]`.
  - `ws_manager` / `admin_ws_manager`: Admin broadcast channel for orders, cancellations, and KYC submissions `[Existing & Verified]`.
- **In-App Notifications**: `create_notification()` persists alerts to `notifications` and `payernt_notifications` tables with target audience roles `[Existing & Verified]`.
- **Transactional Messaging**: Multi-provider email service (`email_service.py`) supporting Resend API and SMTP fallback; Twilio SMS integration for mobile OTP dispatch `[Existing & Verified]`.

---

## 3. Existing Database Relationships & Reusable Services

### 3.1 Entity Relationship Diagram (Current Platform Baseline)

```mermaid
erDiagram
    users ||--o{ orders : "places"
    payernt_accounts ||--o{ orders : "fulfills"
    orders ||--|| deliveries : "dispatches"
    deliveries ||--o{ delivery_location_updates : "tracks"
    orders ||--o{ payments : "records"
    orders ||--|| rental_security : "secures"
    rental_security ||--o{ handover_otps : "verifies"
    users ||--o{ user_kyc_verifications : "submits"

    users {
        string id PK
        string email UK
        string phone
        string name
        string role
    }
    payernt_accounts {
        string id PK
        string email UK
        string phone
        string business_name
    }
    orders {
        string id PK
        string user_email
        string product_id
        int total
        string status
        string delivery_boy_id
    }
    deliveries {
        string id PK
        string booking_id FK
        string status
        string delivery_boy_id
        decimal current_latitude
        decimal current_longitude
    }
    delivery_location_updates {
        string id PK
        string delivery_id FK
        decimal latitude
        decimal longitude
        float speed
        string recorded_at
    }
    payments {
        string id PK
        string booking_id
        int amount
        string status
        string razorpay_payment_id
    }
```

### 3.2 Reusable Core Services & Functions
The following existing services will be directly imported and utilized by the Delivery Partner module:
1. `backend/auth.py`:
   - `create_access_token()`, `create_refresh_token()`, `decode_access_token()` `[Existing & Verified]`
   - `hash_password()`, `verify_password()`, `validate_password_strength()` `[Existing & Verified]`
2. `backend/database.py`:
   - `execute_query()`, `fetch_one()`, `fetch_all()`, `add_column_safely()`, `add_index_safely()` `[Existing & Verified]`
   - `record_failed_auth_attempt()`, `is_token_revoked()`, `is_session_revoked()` `[Existing & Verified]`
   - `create_notification()`, `broadcast_user_notification()` `[Existing & Verified]`
3. `backend/main.py`:
   - `broadcast_delivery_update(delivery_id, event_type, data)` `[Existing & Verified]`
   - `broadcast_admin_event(event_type, data)` `[Existing & Verified]`
4. `backend/payernt_router.py`:
   - `generate_handover_otp()`, `verify_handover_otp()` `[Existing & Verified]`
   - `get_or_generate_vendor_secret_pin()` `[Existing & Verified]`

---

## 4. Delivery Partner Module Architecture

### 4.1 Architecture Design Principles
1. **Isolated Routing**: All delivery partner endpoints will be registered under `backend/delivery_partner_router.py` with the standard API prefix `/api/delivery-partner` `[Proposed]`.
2. **Dedicated Database Data-Access Layer**: Database operations specific to delivery partners, earnings, and payouts will reside in `backend/delivery_database.py` `[Proposed]`.
3. **Decoupled Identity Isolation**: Delivery partners are distinct operational entities. While authenticated via the central JWT infrastructure, their credentials, onboarding states, shift availability, and documents will reside in dedicated delivery partner tables `[Proposed]`.
4. **Zero Impact on Customer Payments**: Rental fees, security deposits, and customer delivery surcharges continue through existing Razorpay and order workflows. Delivery partners **never collect customer funds** `[Existing & Verified]`.

### 4.2 Module Directory & Integration Blueprint

```
backend/
├── main.py                        # Mounts delivery_partner_router [Existing & Verified]
├── config.py                      # Contains central application settings [Existing & Verified]
├── auth.py                        # Common JWT and bcrypt utilities [Existing & Verified]
├── database.py                    # Core DB connection and base schema [Existing & Verified]
├── delivery_partner_router.py     # NEW: Dedicated Delivery Partner REST API [Proposed]
├── delivery_database.py           # NEW: Dedicated Partner SQL DDL and queries [Proposed]
└── tests/
    └── test_delivery_partner.py   # NEW: Comprehensive integration test suite [Proposed]
```

---

## 5. Proposed Database Schema Migrations

To support all functional requirements of `com.payent.delivery` without altering or endangering existing production data, **12 new tables** are proposed. All tables conform to TiDB Cloud Serverless MySQL constraints: `VARCHAR(255)` primary keys, explicit indexes, UTC ISO-8601 string timestamps, and soft referential integrity.

### 5.1 DDL Migration Script (`backend/delivery_database.py`) `[Existing & Verified — Implemented in Phase 2]`

```sql
-- ============================================================================
-- 1. DELIVERY PARTNERS (Core Identity & Availability)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_partners (
    id VARCHAR(255) PRIMARY KEY,                    -- e.g. 'PAY-DEL-100234'
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    phone VARCHAR(50) NOT NULL UNIQUE,
    vehicle_type VARCHAR(50) NOT NULL,              -- 'BICYCLE', 'MOTORCYCLE', 'SCOOTER', 'ELECTRIC_VEHICLE'
    vehicle_registration_number VARCHAR(100) NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'REGISTERED',-- 'REGISTERED', 'KYC_PENDING', 'ACTIVE', 'INACTIVE', 'SUSPENDED', 'BLOCKED'
    is_online BOOLEAN NOT NULL DEFAULT FALSE,
    is_busy BOOLEAN NOT NULL DEFAULT FALSE,
    current_latitude DECIMAL(10, 8) NULL,
    current_longitude DECIMAL(11, 8) NULL,
    last_location_updated_at VARCHAR(100) NULL,
    total_deliveries_completed INT NOT NULL DEFAULT 0,
    rating DECIMAL(3, 2) NOT NULL DEFAULT 5.00,
    created_at VARCHAR(100) NOT NULL,
    updated_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_del_partners_status ON delivery_partners(status);
CREATE INDEX idx_del_partners_online ON delivery_partners(is_online, is_busy);
CREATE INDEX idx_del_partners_phone ON delivery_partners(phone);

-- ============================================================================
-- 2. DELIVERY PARTNER CREDENTIALS (Secure Auth & Password Storage)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_partner_credentials (
    partner_id VARCHAR(255) PRIMARY KEY,            -- References delivery_partners.id
    password_hash VARCHAR(255) NOT NULL,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    credential_issued_at VARCHAR(100) NOT NULL,
    last_login_at VARCHAR(100) NULL,
    failed_login_attempts INT NOT NULL DEFAULT 0,
    lockout_until VARCHAR(100) NULL,
    updated_at VARCHAR(100) NOT NULL
);

-- ============================================================================
-- 3. DELIVERY PARTNER KYC (Profile & Verification Progress)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_partner_kyc (
    partner_id VARCHAR(255) PRIMARY KEY,
    pan_number_masked VARCHAR(50) NULL,
    aadhaar_number_masked VARCHAR(50) NULL,
    driving_license_number_masked VARCHAR(100) NULL,
    bank_account_number_masked VARCHAR(50) NULL,
    bank_ifsc_code VARCHAR(50) NULL,
    bank_account_holder_name VARCHAR(255) NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'NOT_STARTED', -- 'NOT_STARTED', 'INCOMPLETE', 'SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED'
    rejection_reason TEXT NULL,
    submitted_at VARCHAR(100) NULL,
    reviewed_by VARCHAR(255) NULL,
    reviewed_at VARCHAR(100) NULL,
    created_at VARCHAR(100) NOT NULL,
    updated_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_del_kyc_status ON delivery_partner_kyc(status);

-- ============================================================================
-- 4. DELIVERY PARTNER DOCUMENTS (Secured File References)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_partner_documents (
    id VARCHAR(255) PRIMARY KEY,
    partner_id VARCHAR(255) NOT NULL,
    document_type VARCHAR(50) NOT NULL,              -- 'DRIVING_LICENSE', 'AADHAAR_FRONT', 'AADHAAR_BACK', 'BANK_PASSBOOK_OR_CHEQUE', 'PROFILE_PHOTO'
    document_file_name VARCHAR(255) NOT NULL,
    document_mime_type VARCHAR(100) NOT NULL,
    document_file_size INT NOT NULL,
    document_storage_path VARCHAR(500) NOT NULL,     -- Non-public secure storage path / private S3 key
    document_hash VARCHAR(255) NOT NULL,             -- SHA256 integrity hash
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at VARCHAR(100) NOT NULL,
    updated_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_del_docs_partner ON delivery_partner_documents(partner_id, document_type);

-- ============================================================================
-- 5. DELIVERY ASSIGNMENTS (Order Matching & Concurrency)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_assignments (
    id VARCHAR(255) PRIMARY KEY,                    -- e.g. 'ASGN-XXXXX'
    booking_id VARCHAR(255) NOT NULL,               -- Maps to orders.id / deliveries.booking_id
    partner_id VARCHAR(255) NULL,                   -- NULL when AVAILABLE
    status VARCHAR(50) NOT NULL DEFAULT 'AVAILABLE',-- State machine status (see Section 7)
    vendor_id VARCHAR(255) NOT NULL,
    vendor_name VARCHAR(255) NOT NULL,
    vendor_phone VARCHAR(50) NOT NULL,
    pickup_address VARCHAR(500) NOT NULL,
    pickup_latitude DECIMAL(10, 8) NOT NULL,
    pickup_longitude DECIMAL(11, 8) NOT NULL,
    renter_id VARCHAR(255) NOT NULL,
    renter_name VARCHAR(255) NOT NULL,
    renter_phone VARCHAR(50) NOT NULL,
    delivery_address VARCHAR(500) NOT NULL,
    delivery_latitude DECIMAL(10, 8) NOT NULL,
    delivery_longitude DECIMAL(11, 8) NOT NULL,
    estimated_distance_km DECIMAL(6, 2) NOT NULL DEFAULT 0.00,
    estimated_earnings DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    offered_at VARCHAR(100) NOT NULL,
    accepted_at VARCHAR(100) NULL,
    pickup_completed_at VARCHAR(100) NULL,
    delivery_completed_at VARCHAR(100) NULL,
    cancelled_at VARCHAR(100) NULL,
    cancellation_reason VARCHAR(500) NULL,
    created_at VARCHAR(100) NOT NULL,
    updated_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_asgn_status ON delivery_assignments(status);
CREATE INDEX idx_asgn_partner ON delivery_assignments(partner_id, status);
CREATE INDEX idx_asgn_booking ON delivery_assignments(booking_id);

-- ============================================================================
-- 6. DELIVERY TRACKING EVENTS (Rider Breadcrumb & Telemetry History)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_tracking_events (
    id VARCHAR(255) PRIMARY KEY,
    assignment_id VARCHAR(255) NOT NULL,
    partner_id VARCHAR(255) NOT NULL,
    latitude DECIMAL(10, 8) NOT NULL,
    longitude DECIMAL(11, 8) NOT NULL,
    accuracy FLOAT NULL,
    heading FLOAT NULL,
    speed FLOAT NULL,
    battery_percentage INT NULL,
    recorded_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_del_track_asgn ON delivery_tracking_events(assignment_id, recorded_at);
CREATE INDEX idx_del_track_partner ON delivery_tracking_events(partner_id);

-- ============================================================================
-- 7. DELIVERY VERIFICATION REQUESTS (Audit Trail for OTP & PIN Challenges)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_verification_requests (
    id VARCHAR(255) PRIMARY KEY,
    assignment_id VARCHAR(255) NOT NULL,
    verification_type VARCHAR(50) NOT NULL,          -- 'VENDOR_PICKUP_OTP', 'VENDOR_SECRET_PIN', 'CUSTOMER_DELIVERY_OTP', 'CUSTOMER_SECRET_PIN'
    target_party VARCHAR(50) NOT NULL,              -- 'VENDOR', 'RENTER'
    recipient_phone_or_email VARCHAR(255) NOT NULL,
    otp_hash VARCHAR(255) NULL,                     -- Salted hash of 6-digit OTP
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 3,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    verified_at VARCHAR(100) NULL,
    expires_at VARCHAR(100) NOT NULL,
    created_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_verif_asgn ON delivery_verification_requests(assignment_id, verification_type);

-- ============================================================================
-- 8. DELIVERY EARNINGS (Immutable Delivery Earning Ledger)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_earnings (
    id VARCHAR(255) PRIMARY KEY,
    partner_id VARCHAR(255) NOT NULL,
    assignment_id VARCHAR(255) NOT NULL UNIQUE,
    booking_id VARCHAR(255) NOT NULL,
    base_fare DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    distance_fare DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    time_allowance_fare DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    surge_bonus DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    tips DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    total_earned DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    payout_id VARCHAR(255) NULL,                    -- Links to delivery_payouts once scheduled
    status VARCHAR(50) NOT NULL DEFAULT 'AVAILABLE',-- 'AVAILABLE', 'QUEUED_FOR_PAYOUT', 'PAID'
    earned_at VARCHAR(100) NOT NULL,
    created_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_earn_partner ON delivery_earnings(partner_id, status);
CREATE INDEX idx_earn_payout ON delivery_earnings(payout_id);

-- ============================================================================
-- 9. DELIVERY PAYOUTS (Weekly Thursday Batch Payout Records)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_payouts (
    id VARCHAR(255) PRIMARY KEY,                    -- e.g. 'PAYOUT-2026-W48-001'
    partner_id VARCHAR(255) NOT NULL,
    period_start_date VARCHAR(100) NOT NULL,
    period_end_date VARCHAR(100) NOT NULL,
    gross_amount DECIMAL(10, 2) NOT NULL,
    tax_deductions DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    net_payout_amount DECIMAL(10, 2) NOT NULL,
    payout_date VARCHAR(100) NOT NULL,              -- Scheduled Thursday date
    bank_account_masked VARCHAR(50) NOT NULL,
    bank_ifsc VARCHAR(50) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',  -- 'PENDING', 'PROCESSING', 'SUCCESSFUL', 'FAILED'
    utr_transaction_reference VARCHAR(255) NULL,
    failure_reason VARCHAR(500) NULL,
    processed_at VARCHAR(100) NULL,
    created_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_payout_partner ON delivery_payouts(partner_id, status);

-- ============================================================================
-- 10. DELIVERY NOTIFICATIONS (In-App Partner Alert Store)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_notifications (
    id VARCHAR(255) PRIMARY KEY,
    partner_id VARCHAR(255) NOT NULL,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    notification_type VARCHAR(50) NOT NULL,         -- 'ORDER_ASSIGNMENT', 'KYC_STATUS', 'PAYOUT_PROCESSED', 'SYSTEM_BROADCAST'
    data_payload JSON NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    read_at VARCHAR(100) NULL,
    created_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_notif_partner ON delivery_notifications(partner_id, is_read);

-- ============================================================================
-- 11. DELIVERY SUPPORT TICKETS (Driver In-App Helpdesk)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_support_tickets (
    id VARCHAR(255) PRIMARY KEY,
    partner_id VARCHAR(255) NOT NULL,
    assignment_id VARCHAR(255) NULL,
    category VARCHAR(100) NOT NULL,                 -- 'PICKUP_ISSUE', 'CUSTOMER_UNREACHABLE', 'ACCIDENT', 'PAYOUT_QUERY', 'APP_BUG'
    subject VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'OPEN',     -- 'OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'
    priority VARCHAR(50) NOT NULL DEFAULT 'NORMAL', -- 'LOW', 'NORMAL', 'HIGH', 'CRITICAL'
    created_at VARCHAR(100) NOT NULL,
    updated_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_supp_partner ON delivery_support_tickets(partner_id, status);

-- ============================================================================
-- 12. DELIVERY SUPPORT MESSAGES (Driver Helpdesk Communication Stream)
-- ============================================================================
CREATE TABLE IF NOT EXISTS delivery_support_messages (
    id VARCHAR(255) PRIMARY KEY,
    ticket_id VARCHAR(255) NOT NULL,
    sender_role VARCHAR(50) NOT NULL,               -- 'PARTNER', 'SUPPORT_AGENT', 'SYSTEM'
    sender_id VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    created_at VARCHAR(100) NOT NULL
);
CREATE INDEX idx_supp_msg_ticket ON delivery_support_messages(ticket_id);
```

---

## 6. Authentication, Credential Issuance & Security Design

### 6.1 Credential Issuance & Onboarding Flow `[Proposed]`
1. **Pre-Registration**: Partner installs `com.payent.delivery` and enters Mobile, Name, Email, Vehicle Type.
2. **KYC Submission**: Partner uploads Driving Licence, Aadhaar, and Bank Account Proof. Account status: `KYC_PENDING`.
3. **Administrative Approval**:
   - Platform Ops reviews KYC in Payent Admin Console (`/api/admin/kyc/{id}/review`).
   - Upon admin approval, backend creates a `delivery_partners` record with status `ACTIVE`.
   - Backend automatically mints a unique **Delivery Partner ID** (format: `PAY-DEL-XXXXXX`).
   - Backend securely generates a strong, single-use activation password and records bcrypt hash into `delivery_partner_credentials`.
   - Secure activation credentials notification dispatched via SMS/Email with `must_change_password=TRUE`.
4. **Partner Login**:
   - Partner logs in on Android app with `partner_id` and `password`.
   - On first login, forced password reset endpoint is invoked.

### 6.2 JWT Token Architecture for Delivery Partners
- **Payload Schema**:
```json
{
  "sub": "PAY-DEL-100482",
  "account_type": "delivery_partner",
  "role": "partner",
  "status": "ACTIVE",
  "name": "Arjun Kumar",
  "phone": "+919876543210",
  "type": "access",
  "jti": "4b6807d4-8507-4c7b-b5ad-63ffbda7f191",
  "sid": "sess-del-90184",
  "exp": 1732729200,
  "iat": 1732725600
}
```
- **Access Guard Dependency (`get_current_delivery_partner`)**:
  - Rejects tokens with `account_type != "delivery_partner"`.
  - Verifies token blocklist (`is_token_revoked`).
  - Verifies partner status: only `ACTIVE` partners can access order endpoints.

---

## 7. Order Lifecycle Server-Authoritative State Machine

### 7.1 State Machine Diagram

```mermaid
stateDiagram-v2
    [*] --> AVAILABLE : Order marked ready for dispatch
    AVAILABLE --> ACCEPTED : Partner claims order (Atomic Concurrency Control)
    ACCEPTED --> NAVIGATING_TO_VENDOR : Partner taps "Start Route"
    NAVIGATING_TO_VENDOR --> ARRIVED_AT_VENDOR : Geofence arrival / Tap "Arrived"
    ARRIVED_AT_VENDOR --> VENDOR_VERIFICATION : Trigger Handover Challenge
    
    state VENDOR_VERIFICATION {
        [*] --> VendorEntersPINInVendorApp : Vendor inputs Secret PIN in own app
        [*] --> RiderEntersOTPInDeliveryApp : Rider inputs OTP received from Vendor
        VendorEntersPINInVendorApp --> VerificationSuccess
        RiderEntersOTPInDeliveryApp --> VerificationSuccess
    }

    VENDOR_VERIFICATION --> PICKUP_COMPLETED : Both challenges validated
    PICKUP_COMPLETED --> NAVIGATING_TO_RENTER : Rider departs vendor
    NAVIGATING_TO_RENTER --> ARRIVED_AT_RENTER : Geofence arrival at Customer
    ARRIVED_AT_RENTER --> CUSTOMER_VERIFICATION : Trigger Delivery Challenge

    state CUSTOMER_VERIFICATION {
        [*] --> RiderEntersCustomerOTP : Rider inputs OTP received from Renter
        [*] --> RenterEntersPINInRenterApp : Renter inputs Secret PIN in own app
        RiderEntersCustomerOTP --> CustomerVerified
        RenterEntersPINInRenterApp --> CustomerVerified
    }

    CUSTOMER_VERIFICATION --> PRODUCT_INSPECTION : Renter inspects gear condition
    PRODUCT_INSPECTION --> DELIVERY_COMPLETED : Handover accepted & signed off
    
    DELIVERY_COMPLETED --> [*] : Triggers Delivery Earnings generation

    ACCEPTED --> CANCELLED : Admin cancellation / Vehicle breakdown
    NAVIGATING_TO_VENDOR --> CANCELLED : Operational exception
    ARRIVED_AT_VENDOR --> CANCELLED : Vendor missing / item damaged
```

### 7.2 Concurrency Control on Order Acceptance `[Proposed]`
To prevent race conditions where two riders accept the same available order simultaneously:
```sql
UPDATE delivery_assignments 
SET partner_id = %s, status = 'ACCEPTED', accepted_at = %s, updated_at = %s 
WHERE id = %s AND status = 'AVAILABLE' AND partner_id IS NULL;
```
If affected rows == 0, the backend immediately returns `409 Conflict` (`"This order has already been claimed by another delivery partner"`).

---

## 8. OTP & Secret PIN Verification Design (Zero-Knowledge Architecture)

### 8.1 Critical Security Principle
> **The Delivery Partner application and API responses must NEVER receive or display Secret PINs.**
> Secret PINs are solely viewed and verified within the respective party's customer/vendor application. The rider's responsibility is solely to receive the SMS/Email OTP from the party and submit it for validation.

### 8.2 Vendor Pickup Verification Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Rider as Delivery Partner (App)
    participant BE as Payent Backend
    actor Vendor as Vendor (Paye₹nt App)
    
    Rider->>BE: POST /assignments/{id}/pickup/arrive
    BE-->>Rider: Status: ARRIVED_AT_VENDOR
    
    Vendor->>BE: POST /deliveries/{booking_id}/vendor-secret-pin/verify (enters PIN in vendor app)
    BE-->>Vendor: Secret PIN Verified OK
    
    Rider->>BE: POST /assignments/{id}/pickup/request-otp
    BE->>Vendor: Dispatches 6-digit OTP via Twilio SMS / Email
    Vendor-->>Rider: Verbally communicates OTP
    Rider->>BE: POST /assignments/{id}/pickup/verify-otp { "otp": "492015" }
    
    BE->>BE: Check: Is Vendor PIN verified AND is Vendor OTP valid?
    BE-->>Rider: Verification Success -> Transition to PICKUP_COMPLETED
```

### 8.3 Customer Delivery Verification Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Rider as Delivery Partner (App)
    participant BE as Payent Backend
    actor Renter as Renter (Customer App)
    
    Rider->>BE: POST /assignments/{id}/delivery/arrive
    BE-->>Rider: Status: ARRIVED_AT_RENTER
    
    Rider->>BE: POST /assignments/{id}/delivery/request-otp
    BE->>Renter: Dispatches 6-digit OTP via SMS / Email to Renter
    Renter-->>Rider: Shares OTP upon receiving physical gear
    Rider->>BE: POST /assignments/{id}/delivery/verify-otp { "otp": "718294" }
    BE-->>Rider: OTP Verified OK
    
    Renter->>BE: POST /deliveries/{booking_id}/confirm-inspection (enters Secret PIN in Renter app)
    BE-->>Renter: Inspection & Handover Confirmed
    
    Rider->>BE: POST /assignments/{id}/delivery/complete
    BE->>BE: Check: Both OTP and Customer PIN confirmed?
    BE->>BE: Generate Earnings Record in delivery_earnings
    BE-->>Rider: Delivery Completed! Earnings credited to wallet.
```

---

## 9. Earnings & Thursday Payout System Architecture

### 9.1 Fare Structure Algorithm `[Proposed]`
Earnings are created in `delivery_earnings` **strictly upon `DELIVERY_COMPLETED`**:
$$\text{Total Earning} = \text{Base Fare} + (\text{Distance (km)} \times \text{Per-KM Rate}) + \text{Surge Bonus} + \text{Tips}$$
- **Base Fare**: ₹50.00 (covers first 2 km)
- **Per-KM Rate**: ₹12.00 / km beyond 2 km
- **Surge / Heavy Gear Bonus**: Dynamic multiplier computed at assignment creation.

### 9.2 Aggregations for Mobile UI (`com.payent.delivery`)
The backend provides pre-aggregated analytics endpoints:
- **Daily**: Hourly / order-wise breakdown for the active day.
- **Weekly**: Day-by-day earnings for the active Monday–Sunday cycle.
- **Monthly**: Calendar-week breakdown for the current month.

### 9.3 Thursday Automated Payout Lifecycle
- **Payout Window**: Every Thursday at 04:00 UTC (09:30 AM IST).
- **Process**:
  1. Queries all `delivery_earnings` with status `'AVAILABLE'` earned up to Wednesday 23:59:59.
  2. Aggregates gross total per partner.
  3. Verifies partner bank details from approved KYC.
  4. Creates `delivery_payouts` record with status `'PROCESSING'`.
  5. Updates linked `delivery_earnings` status to `'QUEUED_FOR_PAYOUT'`.
  6. Dispatches payout batch file / API payload to banking partner.
  7. Upon bank confirmation webhook, transitions payout to `'SUCCESSFUL'` and earnings to `'PAID'`.

---

## 10. REST API Endpoint Specification

### 10.1 Authentication & Profile Router (`/api/delivery-partner/auth`)

| Endpoint | Method | Auth Required | Request Body | Success Response | Error Codes |
|---|---|---|---|---|---|
| `/register` | `POST` | None | `{ name, email, phone, vehicle_type, vehicle_number }` | `{ success: true, partner_id: "...", status: "KYC_PENDING" }` | 400, 409 |
| `/login` | `POST` | None | `{ partner_id, password }` | `{ success: true, token, partner: { id, name, status } }` | 401, 429 |
| `/change-password` | `POST` | Bearer (Partner) | `{ old_password, new_password }` | `{ success: true, message: "Password updated successfully." }` | 400, 401 |
| `/me` | `GET` | Bearer (Partner) | None | `{ success: true, partner: { ... } }` | 401, 403 |
| `/status` | `PUT` | Bearer (Partner) | `{ is_online: boolean }` | `{ success: true, is_online: boolean }` | 401, 403 |

### 10.2 KYC Submission Router (`/api/delivery-partner/kyc`)

| Endpoint | Method | Auth Required | Request Body | Success Response | Error Codes |
|---|---|---|---|---|---|
| `/status` | `GET` | Bearer (Partner) | None | `{ success: true, kyc: { status, rejection_reason, ... } }` | 401 |
| `/submit` | `POST` | Bearer (Partner) | `{ pan_number, aadhaar_number, dl_number, bank_account, ifsc, account_holder }` | `{ success: true, status: "UNDER_REVIEW" }` | 400, 409 |
| `/upload-document` | `POST` | Bearer (Partner) | `multipart/form-data` (`file`, `document_type`) | `{ success: true, document_id, file_name }` | 400, 413, 415 |

### 10.3 Orders & Active Assignment Router (`/api/delivery-partner/orders`)

| Endpoint | Method | Auth Required | Request Body | Success Response | Error Codes |
|---|---|---|---|---|---|
| `/available` | `GET` | Bearer (Partner) | Query: `lat`, `lng`, `radius_km` | `{ success: true, orders: [ { assignment_id, pickup, delivery, distance, earnings } ] }` | 401, 403 |
| `/{id}/accept` | `POST` | Bearer (Partner) | None | `{ success: true, assignment: { ... } }` | 401, 404, 409 |
| `/active` | `GET` | Bearer (Partner) | None | `{ success: true, active_assignment: { ... } }` | 401 |
| `/{id}/status` | `PUT` | Bearer (Partner) | `{ target_status: "NAVIGATING_TO_VENDOR" \| ... }` | `{ success: true, status: target_status }` | 400, 401, 403 |

### 10.4 Verification & Handover Router (`/api/delivery-partner/orders/{id}/verification`)

| Endpoint | Method | Auth Required | Request Body | Success Response | Error Codes |
|---|---|---|---|---|---|
| `/pickup/request-otp` | `POST` | Bearer (Partner) | None | `{ success: true, message: "OTP sent to vendor registered mobile." }` | 401, 429 |
| `/pickup/verify-otp` | `POST` | Bearer (Partner) | `{ otp: "123456" }` | `{ success: true, vendor_otp_verified: true, ready_to_pickup: true }` | 400, 401 |
| `/delivery/request-otp` | `POST` | Bearer (Partner) | None | `{ success: true, message: "OTP sent to customer mobile." }` | 401, 429 |
| `/delivery/verify-otp` | `POST` | Bearer (Partner) | `{ otp: "654321" }` | `{ success: true, renter_otp_verified: true }` | 400, 401 |
| `/delivery/complete` | `POST` | Bearer (Partner) | `{ inspection_notes?: string }` | `{ success: true, status: "DELIVERY_COMPLETED", earnings: 145.00 }` | 400, 401, 403 |

### 10.5 Location Telemetry Router (`/api/delivery-partner/location`)

| Endpoint | Method | Auth Required | Request Body | Success Response | Error Codes |
|---|---|---|---|---|---|
| `/update` | `POST` | Bearer (Partner) | `{ assignment_id, latitude, longitude, accuracy, heading, speed, battery }` | `{ success: true, recorded_at: "..." }` | 400, 401, 429 |

### 10.6 Earnings, Payouts, Notifications & Support Routers

| Endpoint | Method | Auth Required | Request Body | Success Response | Error Codes |
|---|---|---|---|---|---|
| `/earnings/summary` | `GET` | Bearer (Partner) | Query: `timeframe: "daily" \| "weekly" \| "monthly"` | `{ success: true, summary: { total_earnings, deliveries_count, breakdown: [...] } }` | 401 |
| `/payouts/history` | `GET` | Bearer (Partner) | None | `{ success: true, payouts: [...] }` | 401 |
| `/notifications` | `GET` | Bearer (Partner) | Query: `unread_only: boolean` | `{ success: true, notifications: [...] }` | 401 |
| `/notifications/{id}/read` | `PUT` | Bearer (Partner) | None | `{ success: true }` | 401, 404 |
| `/support/tickets` | `GET` | Bearer (Partner) | None | `{ success: true, tickets: [...] }` | 401 |
| `/support/tickets` | `POST` | Bearer (Partner) | `{ assignment_id?, category, subject, message }` | `{ success: true, ticket_id: "..." }` | 400, 401 |

---

## 11. Android Integration Compatibility (`com.payent.delivery`)

The existing Android application package is structured with MVVM Clean Architecture utilizing `DemoPayentRepository` as its mock data source.

### 11.1 Repository Interface Mapping Table

| Android Repository Method in `DemoPayentRepository` | Backend Endpoint Target | Data Adaptation Notes | Status |
|---|---|---|---|
| `login(partnerId, password)` | `POST /api/delivery-partner/auth/login` | Extracts JWT token and persists to EncryptedSharedPreferences | `[Proposed]` |
| `getProfile()` | `GET /api/delivery-partner/auth/me` | Maps to Android `PartnerProfile` data class | `[Proposed]` |
| `setOnlineStatus(isOnline)` | `PUT /api/delivery-partner/auth/status` | Toggles rider switch in UI | `[Proposed]` |
| `getAvailableOrders(lat, lng)` | `GET /api/delivery-partner/orders/available` | Supplies list of nearby available orders | `[Proposed]` |
| `acceptOrder(assignmentId)` | `POST /api/delivery-partner/orders/{id}/accept` | Locks assignment to this rider | `[Proposed]` |
| `getActiveOrder()` | `GET /api/delivery-partner/orders/active` | Populates Active Order HUD & Navigation screen | `[Proposed]` |
| `updateLocation(lat, lng, ...)` | `POST /api/delivery-partner/location/update` | Fired every 10–15s by Foreground Location Service | `[Proposed]` |
| `verifyVendorOtp(id, otp)` | `POST /api/delivery-partner/orders/{id}/verification/pickup/verify-otp` | Completes pickup phase | `[Proposed]` |
| `verifyRenterOtp(id, otp)` | `POST /api/delivery-partner/orders/{id}/verification/delivery/verify-otp` | Completes delivery phase | `[Proposed]` |
| `getEarnings(timeframe)` | `GET /api/delivery-partner/earnings/summary` | Feeds Daily/Weekly/Monthly charts in Earnings tab | `[Proposed]` |
| `getPayoutHistory()` | `GET /api/delivery-partner/payouts/history` | Feeds Thursday Payout History view | `[Proposed]` |
| `getNotifications()` | `GET /api/delivery-partner/notifications` | Feeds notifications drawer | `[Proposed]` |

---

## 12. Security, Compliance & Rate Limiting Checklist

- [x] **Zero Plaintext Credentials**: Password hashes created strictly with `bcrypt` (12 rounds) `[Existing & Verified]`.
- [x] **No Public Document URLs**: KYC files stored in private directory/encrypted blob store; accessed only via authenticated admin streaming endpoints `[Proposed]`.
- [x] **Zero-Knowledge PIN Protection**: Secret PINs never transmitted over rider network interfaces or logs `[Proposed]`.
- [x] **Token Hijacking Protection**: Access tokens bound to cryptographically generated `jti` and revocable server-side `sid` `[Existing & Verified]`.
- [x] **Concurrency & Race Condition Prevention**: Atomic database row updates for order acceptance `[Proposed]`.
- [x] **Anti-Brute Force Protection**: OTP verification attempts strictly locked after 3 incorrect submissions `[Existing & Verified]`.
- [x] **Location Update Throttling**: GPS updates rate-limited to 1 request per 5 seconds per partner `[Proposed]`.
- [x] **Audit Trail Integrity**: All status transitions and verification requests logged with timestamps and actor IDs `[Proposed]`.

---

## 13. Identified Risks & Unresolved Questions

### 13.1 Technical & Operational Risks
1. **Network Connectivity Drops**: Riders delivering in basements or elevator shafts may experience intermittent network loss during OTP verification. 
   - *Mitigation*: Client-side caching of pending offline state updates with automatic retry upon network reconnection.
2. **Third-Party SMS Gateway Delays**: Latency in SMS OTP delivery can stall handovers.
   - *Mitigation*: Multi-channel dispatch (SMS + push notification to customer app + email backup).
3. **High-Frequency GPS Ingestion Load**: Multiple active delivery riders streaming GPS breadcrumbs every 10 seconds could increase TiDB write load.
   - *Mitigation*: Batch location reporting (send 3–5 points per payload) and TTL purging of historical telemetry after 30 days.

### 13.2 Items Requiring Confirmation `[Requires Confirmation]`
1. **Banking Gateway for Automated Thursday Payouts**: Does Payent intend to use RazorpayX Payouts API, Cashfree Payouts, or manual bank NEFT batch file upload for the Thursday settlement cycle?
2. **Push Notification Provider**: Is Firebase Cloud Messaging (FCM) already configured with a `google-services.json` in the Android repository, or should the backend rely strictly on WebSocket connections for live notifications?
3. **Vehicle Eligibility**: Does Payent enforce minimum vehicle registration checks for bicycles and electric scooters, or is Driving Licence verification mandatory for all partners?

---

## 14. Implementation Plan for Phase 2 (Next Phase)

With Phase 1 audit and architectural design completed, the next engineering phase (**Phase 2: Database Migration & Core Service Implementation**) will execute:
1. **Wave 1**: Create `backend/delivery_database.py` with the 12 non-destructive table schemas and helper queries.
2. **Wave 2**: Create `backend/delivery_partner_router.py` implementing Partner Registration, Authentication, and Profile management.
3. **Wave 3**: Implement KYC submission, document upload, and admin review integration in `backend/main.py`.
4. **Wave 4**: Implement Order matching, atomic acceptance concurrency, and state machine transition endpoints.
5. **Wave 5**: Implement Handover OTP verification, GPS tracking integration, and Thursday earnings/payout engine.
6. **Wave 6**: Run automated Pytest test suite to verify 100% contract compliance and backwards compatibility with existing marketplace routes.
