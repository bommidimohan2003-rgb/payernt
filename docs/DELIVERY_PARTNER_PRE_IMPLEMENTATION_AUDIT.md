# PAYENT — DELIVERY PARTNER BACKEND AUDIT & PRE-IMPLEMENTATION COMPARISON REPORT
## Phase 2: Secure Backend Foundation & Implementation Audit

- **Date**: 2026-11-27
- **Target Module**: Delivery Partner Backend (`com.payent.delivery`)
- **Backend Host**: FastAPI on Railway (`backend/`)
- **Relational Datastore**: TiDB Cloud Serverless MySQL

---

## 1. Executive Comparison Summary

Before implementing Phase 2, a comprehensive audit was executed across the actual production codebase (`backend/`), checking database connection lifecycles, auth utilities, KYC pipelines, file storage directories, and admin routing.

| Capability / Structure | Phase 1 Proposed Architecture | Verified Codebase Reality | Status | Action in Phase 2 |
|---|---|---|---|---|
| **FastAPI Entry Point** | `backend/main.py` | `backend/main.py` (v1.0.0, lifespan tasks, CORS pinned) | `[Existing & Verified]` | Mount new `delivery_partner_router` in `backend/main.py` |
| **Relational Database** | TiDB Cloud Serverless MySQL | `pymysql` with `DictCursor`, connection pooling, SSL CA | `[Existing & Verified]` | Reused via `get_db_connection()`, `execute_query()` |
| **Delivery Partner Tables** | 12 tables proposed in Phase 1 | No delivery partner tables exist yet (only legacy `deliveries`) | `[Proposed]` | Implement only 4 Phase 2 tables: `delivery_partners`, `delivery_partner_credentials`, `delivery_partner_kyc`, `delivery_partner_documents` |
| **Legacy `deliveries` table** | Basic tracking table with `delivery_boy_id` | Exists at `database.py:1112`; currently tracks lender self-delivery | `[Existing & Verified]` | Retain completely untouched. Do NOT drop, alter, or break. |
| **Authentication & JWT** | PyJWT with `HS256`, explicit `jti`, `sid`, `token_blocklist` | PyJWT configured in `backend/auth.py` with 60min access / 7day refresh | `[Already Available & Reusable]` | Reused for `delivery_partner` tokens with `account_type="delivery_partner"` |
| **Password Hashing** | Bcrypt (12 rounds) + HIBP pwned check | Implemented in `backend/auth.py` (`hash_password`, `verify_password`) | `[Already Available & Reusable]` | Reused directly for partner credential storage |
| **KYC Document Storage** | Private non-public filesystem or private S3 | `backend/storage/secure_kyc_documents` directory exists on disk | `[Existing & Verified]` | Store partner KYC files in `backend/storage/secure_kyc_documents/` with randomized server-side UUID filenames |
| **Admin KYC Integration** | Admin endpoints for review | Existing `/api/admin/kyc/*` routes in `backend/main.py` handle customer/vendor KYC | `[Existing & Verified]` | Add dedicated `/api/admin/delivery-partners/kyc/*` routes to prevent breaking customer KYC schemas |
| **Delivery Orders & Dispatch**| 11-state machine | Scheduled for Phase 3 | `[Proposed]` | Deferred to Phase 3 per strict phase boundaries |
| **Earnings & Thursday Payouts**| Weekly batch engine | Scheduled for Phase 4 | `[Proposed]` | Deferred to Phase 4 per strict phase boundaries |

---

## 2. Detailed Verification Taxonomy

### 2.1 Existing and Verified
1. `backend/database.py`:
   - Connection management: `get_db_connection()`, `execute_query()`, `fetch_one()`, `fetch_all()`.
   - Schema helpers: `add_column_safely()`, `add_index_safely()`, `ensure_database_exists()`.
   - Fallback stores: `MOCK_USERS`, `MOCK_KYC_VERIFICATIONS`, `MOCK_DELIVERIES`.
   - Security tables: `token_blocklist`, `auth_rate_limits`, `sessions`.
2. `backend/auth.py`:
   - `hash_password(pwd)`, `verify_password(plain, hashed)`.
   - `validate_password_strength(pwd)`.
   - `create_access_token(data)`, `create_refresh_token(data)`, `decode_access_token(token)`.
3. `backend/storage/secure_kyc_documents`:
   - Directory verified on server filesystem with restricted file permissions.
4. `backend/main.py`:
   - Admin authentication dependency `get_current_user_email` and role validation (`role in ('admin', 'superadmin')`).
   - Lifespan startup sequence with non-blocking async startup tasks.

### 2.2 Proposed (To be Implemented in Phase 2)
1. `delivery_partners` table: Primary partner account profile (`id`, `name`, `email`, `phone`, `vehicle_type`, `vehicle_registration_number`, `status`, `is_online`, `is_busy`, timestamps).
2. `delivery_partner_credentials` table: Secure bcrypt password hashes, lockout counts, setup tokens.
3. `delivery_partner_kyc` table: Partner KYC details, masked identifiers, verification status, rejection reason.
4. `delivery_partner_documents` table: Uploaded file metadata, non-public storage paths, and SHA-256 integrity hashes.
5. `backend/delivery_database.py`: Data-access layer with parameterized SQL queries and in-memory mock fallback for offline resilience and tests.
6. `backend/delivery_partner_router.py`: Dedicated FastAPI router providing `/api/delivery-partner/*` endpoints.
7. Admin KYC approval and rejection endpoints under `/api/admin/delivery-partners/*`.
8. Versioned database migration script: `backend/scripts/migrate_phase2_delivery_partner.py`.

### 2.3 Missing & Requires Confirmation
- **Automated SMS Delivery Partner Gateway**: Production SMS OTP utilizes Twilio in `payernt_router.py`; for Delivery Partner credentials, backend will dispatch activation links via email and system notifications, falling back to secure API response during development/staging.
- **Push Notification Token Registration**: Firebase Cloud Messaging (FCM) credentials are not yet configured in the backend environment. In-app alerts and notifications will be persisted to the database.

---

## 3. Discrepancy & Conflict Resolution
- **Phase 1 Document Assumption**: Proposed creating all 12 tables at once.
  - **Resolution**: Strict Phase 2 boundaries require implementing **only the 4 foundational tables** (`delivery_partners`, `delivery_partner_credentials`, `delivery_partner_kyc`, `delivery_partner_documents`). Tables for assignments, live tracking telemetry, earnings, and payouts will be implemented in Phases 3 and 4 to maintain database cleanliness.
- **Admin KYC Endpoint Route Separation**:
  - Existing admin KYC endpoints (`/api/admin/kyc/*`) expect renter/vendor payload schemas (`document_type` as PAN/Aadhaar). To ensure zero regressions on the existing admin portal, Delivery Partner KYC review will use `/api/admin/delivery-partners/kyc/*` while leveraging the identical admin JWT auth dependency.
