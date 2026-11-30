# PAYENT DELIVERY PARTNER — PHASE 3B
# DEPLOYMENT READINESS & RELEASE PROTOCOL

**Document Version:** 1.0.0  
**Phase:** Phase 3B Backend Completion  
**Target Environment:** Railway Production Staging  
**Current Readiness Status:** **STAGED / BLOCKED ON PRE-DEPLOYMENT PREREQUISITES**

---

## 1. STRICT STOP CONDITION STATEMENT

> [!IMPORTANT]
> **No Production Migration or Deployment Executed**  
> In strict accordance with the master project guardrails:
> - **NO** production database migrations have been executed against TiDB Cloud Serverless.
> - **NO** production deployment commands (`railway up`, `git push origin main`) have been issued.
> - **NO** Android source files (`com.payent.delivery`) have been modified or committed.
>
> All testing and verification were completed in a sandboxed, isolated test harness (`backend/tests/test_delivery_partner_phase3b.py`) with zero impact on production data.

---

## 2. PRE-DEPLOYMENT PREREQUISITES CHECKLIST

Before deploying Phase 3B to Railway production, the engineering team must satisfy the following checklist:

| Prerequisite | Responsible Team | Status | Description |
|:---|:---:|:---:|:---|
| **Persistent KYC Storage** | DevOps / Infrastructure | **BLOCKED** | Mount Railway Persistent Volume at `/app/backend/storage/secure_kyc_documents` to prevent data loss on container restart. |
| **TiDB Migration Execution** | Database Admin | **PENDING REVIEW** | Run `python backend/scripts/migrate_phase3_delivery_dispatch.py` using controlled production credentials. |
| **Environment Variable Verification** | Security / DevOps | **READY** | Verify `JWT_SECRET_KEY`, `TIDB_HOST`, `TIDB_PORT`, `TIDB_USER`, `TIDB_PASSWORD` are loaded from Railway dashboard secrets. |
| **Client Android Contract Sync** | Mobile Android Team | **READY** | Share `docs/DELIVERY_PARTNER_PHASE3B_API_CONTRACT.md` with Android developers for ViewModel retrofit integration. |

---

## 3. PRODUCTION RELEASE PROCEDURE (STEP-BY-STEP)

When authorized by the lead architect:

### Step 1: Database Migration
```bash
# Execute idempotent migration script
python backend/scripts/migrate_phase3_delivery_dispatch.py
```
*Verify output confirms 4 tables created and 2 columns added.*

### Step 2: Deploy Backend to Railway
```bash
git add backend/ docs/
git commit -m "feat(delivery): integrate Phase 3B dispatch queue and delivery lifecycle"
git push origin main
```
*Monitor Railway deployment logs for clean startup and successful route registration.*

### Step 3: Smoke Test Partner Flow
1. Verify `/api/delivery/partner/health` returns `200 OK`.
2. Authenticate test delivery partner and check `GET /api/delivery/partner/assignments/available`.
3. Check `GET /api/admin/delivery/dispatch-queue` with admin token.

---

## 4. ROLLBACK & DISASTER RECOVERY PLAN

If unforeseen anomalies arise during migration or deployment:

1. **Service Reversion:**
   - Revert Railway commit to previous release tag.
   - Existing Phase 2 registration and marketplace orders continue uninterrupted because all Phase 3B columns are non-breaking and nullable.
2. **Database Rollback:**
   - Refer to `docs/DELIVERY_PARTNER_PHASE3B_DATABASE_MIGRATION_GUIDE.md` Section 5 for idempotent table dropping commands.

---

## 5. NEXT PHASE ROADMAP

Upon satisfactory completion of Phase 3B production rollout and KYC storage volume mounting:

- **Phase 3C — Proof of Delivery & Secure Handoff:**
  - Customer OTP & Secret PIN verification modal.
  - Mandatory camera photo upload (pickup condition & drop-off proof).
  - Geofence proximity enforcement (partner must be within 100m of destination).
  - Return delivery lifecycle completion.
- **Phase 4 — Earnings, Wallet & Razorpay Payouts:**
  - Automated partner payout calculation per delivery leg.
  - Razorpay X payout ledger integration.
