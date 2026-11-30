# PAYENT DELIVERY ADMIN — OPERATIONAL RUNBOOK

**Document Version:** 1.0.0  
**Target:** Operations Desk, DevOps, & QA Engineering  
**Scope:** Admin Delivery Group (`src/admin/*`, `backend/delivery_admin_*.py`, `backend/delivery_database.py`)

---

## 1. ARCHITECTURE & OVERVIEW

The Delivery Management Group provides back-office administrative tooling for the Payent tech-gear delivery ecosystem. It consists of:
1. **Frontend**: React 19 + TanStack Router admin interface located in `frontend/src/admin/pages/` and routed via `frontend/src/routes/admin/`.
2. **Backend**: FastAPI modular routers with role-based access control (`get_current_admin_user`), strict BOLA enforcement, integer-paise financial accounting, and transactional audit logging.
3. **Datastore**: MySQL / TiDB relational schema with raw parameterized queries (zero ORM overhead) and migration safety guards.
4. **KYC Storage**: Persistent multi-backend document storage (`backend/kyc_storage.py`) supporting local filesystem with path-traversal prevention and S3/MinIO cloud object storage.

---

## 2. LOCAL STAGING DATABASE SETUP

To spin up an isolated local database container for testing migrations and live SQL operations without touching production:

### 2.1 Launch Staging MySQL Container
```bash
docker run -d \
  --name payent-staging-mysql \
  -e MYSQL_ROOT_PASSWORD=staging_secret_pw \
  -e MYSQL_DATABASE=payent_staging_db \
  -p 3307:3306 \
  mysql:8.0 --default-authentication-plugin=mysql_native_password
```

### 2.2 Configure Local Staging Environment
Create or edit `.env.staging`:
```env
ENVIRONMENT=staging
ENV=staging
TIDB_HOST=127.0.0.1
TIDB_PORT=3307
TIDB_USER=root
TIDB_PASSWORD=staging_secret_pw
TIDB_DATABASE=payent_staging_db
MYSQL_SSL=false
ALLOW_STAGING_DB_TESTS=true
KYC_STORAGE_BACKEND=local
KYC_STORAGE_DIR=storage/kyc
```

### 2.3 Execute Staging Migrations
Apply the additive migration scripts in numerical sequence:
```bash
# Verify environment safety guard
python backend/migrations/migrate_staging.py --dry-run

# Run migrations
python backend/migrations/migrate_staging.py --apply
```

---

## 3. BROWSER VERIFICATION CHECKLIST (6 ADMIN PAGES)

Before signing off on any release or staging deployment, verify each of the six admin routes in a modern browser:

### 3.1 Dispatch Queue (`/admin/delivery-dispatch`)
- [ ] Queue overview cards show count and status breakdown (`UNASSIGNED`, `OFFERED`, `IN_PROGRESS`, `STUCK`).
- [ ] "Refresh" button updates queue items without full page reload.
- [ ] Emergency assignment: clicking "Direct Assign" opens modal, displays eligible active partners, and dispatches job.
- [ ] Reassign: clicking "Reassign" on an in-progress delivery transitions state and notifies previous partner.
- [ ] Cancel: cancels assignment and safely restores booking to unassigned pool.

### 3.2 Earnings Management (`/admin/delivery-earnings`)
- [ ] Active payout settings banner displays current outbound and return fees in INR.
- [ ] "Update Rates" modal validates rupee inputs (up to 2 decimals) and submits integer paise to backend.
- [ ] Accrue: "Accrue Completed Deliveries" triggers idempotent accrual (`INSERT IGNORE`). Duplicate runs do not produce duplicate rows or 500 errors.
- [ ] Approval: clicking "Approve" transitions pending earnings to `APPROVED`. If `REQUIRE_SECOND_ADMIN_FOR_PAYOUT=true`, verifies that approving admin differs from accrual creator.
- [ ] Payout: Superadmin entering transaction reference marks approved records as `PAID`.
- [ ] Soft-deleted partners display cleanly as `"Deleted Partner"` via relational joins without PII leakage.

### 3.3 FAQ Management (`/admin/delivery-faq`)
- [ ] Category tabs filter FAQs (`ORDERS`, `EARNINGS_PAYMENTS`, `ACCOUNT`, `KYC`, `PICKUP`, `DELIVERY`).
- [ ] "Create FAQ" opens form, validates question and answer lengths, and creates item with default sort order.
- [ ] Inline publish toggle updates `is_published` flag immediately and invalidates partner cache.
- [ ] Batch reorder: dragging or reordering cards submits atomic order update.
- [ ] Delete FAQ displays confirmation dialog before removal.

### 3.4 Agent Issues Desk (`/admin/delivery-issues`)
- [ ] Left column displays incoming support tickets with priority pills (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) and category tags.
- [ ] Selecting an issue loads thread message history and associated delivery context.
- [ ] Admin Reply: sending reply adds message to thread with `author_type='ADMIN'`.
- [ ] Replying to a `CLOSED` issue is disabled/rejected with 400 (admin must reopen first).
- [ ] Status dropdown allows transitioning between `OPEN`, `IN_PROGRESS`, and `CLOSED`.
- [ ] Assignee dropdown validates against active admin accounts.

### 3.5 KYC Verification (`/admin/delivery-kyc`)
- [ ] Table lists applications awaiting review with `status` filter (`KYC_PENDING`, `APPROVED`, `REJECTED`).
- [ ] Clicking a partner row opens KYC Detail view with masked Aadhaar, Driving Licence, and Bank Account numbers.
- [ ] Document preview: clicking document link securely streams document via `/api/admin/delivery-partners/{id}/documents/{doc_id}` with `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`.
- [ ] Approve button transitions partner to `APPROVED` / `ACTIVE` and logs admin audit record.
- [ ] Reject button opens modal requiring a preset reason code and mandatory review notes. Warns that reason is visible to partner and prohibits entering PII.

### 3.6 Delivery Partners Directory (`/admin/delivery-partners`)
- [ ] Server-side search by partner name, phone, or email.
- [ ] Filter by status (`ACTIVE`, `INACTIVE`, `SUSPENDED`, `DELETED`).
- [ ] "Review KYC" link on partner row routes typesafely to `/admin/delivery-kyc?partnerId=<id>`.
- [ ] Superadmin soft-delete action prompts for mandatory deletion reason. Anonymizes PII, deletes credentials, shreds KYC documents, and records audit trail.

---

## 4. PRE-PRODUCTION HARDENING CHECKLIST

1. **Environment Secrets**: Ensure `JWT_SECRET_KEY`, `PIN_HASH_SECRET`, and `ADMIN_SETUP_CODE` are set to high-entropy strings in production environment variables (never committed to repository).
2. **KYC Storage**: In production, set `KYC_STORAGE_BACKEND=s3`, configure `KYC_S3_BUCKET`, and ensure IAM permissions grant `PutObject`, `GetObject`, `DeleteObject`.
3. **Database Guards**: The backend automatically halts at startup if database credentials point to unencrypted or unconfigured hosts when `ENV=production`.
4. **Dual-Admin Safeguard**: Ensure `REQUIRE_SECOND_ADMIN_FOR_PAYOUT=true` is enabled in production to prevent single-operator financial approvals.
5. **No Dangling Artifacts**: Run complete test suite and TypeScript verification prior to production build.
