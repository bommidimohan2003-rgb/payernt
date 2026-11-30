"""
Payent Delivery Admin Earnings Router (Task B)
Provides admin-side ledger management for delivery partner earnings.
No real money movement — payouts are RECORDED only by superadmin.

Design decisions (recorded per spec):
- Amounts are integer paise, never floats. Currency: INR only.
- Fees come only from admin-entered payout settings. No hardcoded amounts.
  If no active settings exist, accrue endpoint returns a clear error.
- Earnings accrue for completed legs: OUTBOUND/DELIVERED and RETURN/RETURN_COMPLETED.
- UNIQUE KEY on delivery_id prevents double-credit (idempotent accrue).
- Accrual is triggered by admin POST, not by editing partner step code.
- Payouts are RECORDED (with a reference) by superadmin; no Razorpay or real transfer.
- Partner soft delete: earnings rows kept, partner_id preserved, name shown as
  "Deleted Partner" via JOIN (never a stored copy of the name).

Prefix: /api/admin/delivery/earnings
Endpoints:
- GET  /settings               — current active settings (admin)
- PUT  /settings               — create new active settings row (superadmin)
- POST /accrue                 — create PENDING rows for unaccrued completed deliveries (superadmin, idempotent)
- GET  /                       — list earnings (filters: partner_id, status, delivery_type, date range; q; limit, offset)
- GET  /summary                — totals per status, count, per-partner totals
- GET  /partner/{partner_id}   — that partner's ledger
- POST /approve                — batch PENDING→APPROVED (admin)
- POST /mark-paid              — batch APPROVED→PAID (superadmin, requires paid_reference)
- POST /void                   — batch PENDING|APPROVED→VOID (superadmin, requires reason)
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from config import MAX_DELIVERY_FEE_PAISE, settings
from database import get_db_connection
from delivery_database import (
    get_delivery_partner_by_id,
    is_mock_allowed,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
from delivery_partner_router import get_current_admin_user

logger = logging.getLogger("payent.admin_earnings")

delivery_admin_earnings_router = APIRouter(
    prefix="/api/admin/delivery/earnings",
    tags=["Admin Delivery Earnings"],
)

# Valid status transitions
VALID_EARNING_TRANSITIONS = {
    "approve": {"from": {"PENDING"}, "to": "APPROVED"},
    "mark-paid": {"from": {"APPROVED"}, "to": "PAID"},
    "void": {"from": {"PENDING", "APPROVED"}, "to": "VOID"},
}

# Delivery type → required delivery status for accrual
ACCRUAL_ELIGIBLE = {
    "OUTBOUND": "DELIVERED",
    "RETURN": "RETURN_COMPLETED",
}


# ==============================================================================
# HELPERS
# ==============================================================================

def get_utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_table_missing_error(exc: Exception) -> bool:
    err_str = str(exc).lower()
    return "1146" in err_str or "doesn't exist" in err_str or ("table" in err_str and "not found" in err_str)


def escape_like_wildcards(val: str) -> str:
    return val.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _require_superadmin(admin: Dict[str, Any]) -> None:
    role = str(admin.get("role") or "").lower()
    if role not in ("superadmin",):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires superadmin privileges.",
        )


def _get_active_settings_db(cursor) -> Optional[Dict[str, Any]]:
    cursor.execute("""
        SELECT id, outbound_fee_paise, return_fee_paise, currency, is_active, created_by, created_at
        FROM delivery_payout_settings
        WHERE is_active = 1
        ORDER BY created_at DESC
        LIMIT 1
    """)
    return cursor.fetchone()


def _check_mock_tables() -> None:
    import delivery_database
    if delivery_database.MOCK_DELIVERY_EARNINGS is None or delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS is None:
        raise HTTPException(
            status_code=503,
            detail="Delivery earnings tables not initialized in database. Migration required.",
        )


def _get_active_settings_mock() -> Optional[Dict[str, Any]]:
    _check_mock_tables()
    import delivery_database
    if not delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS:
        return None
    active = [s for s in delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS if s.get("is_active")]
    return active[-1] if active else None


# ==============================================================================
# SCHEMAS
# ==============================================================================

class PayoutSettingsPayload(BaseModel):
    outbound_fee_paise: int = Field(..., gt=0, description="Fee per OUTBOUND delivery in integer paise")
    return_fee_paise: int = Field(..., gt=0, description="Fee per RETURN delivery in integer paise")
    currency: str = Field("INR", max_length=3, description="Currency code, must be INR")


class ApproveEarningsPayload(BaseModel):
    ids: List[str] = Field(..., min_length=1, description="List of earning IDs to approve (must all be PENDING)")


class MarkPaidPayload(BaseModel):
    ids: List[str] = Field(..., min_length=1, description="List of earning IDs to mark paid (must all be APPROVED)")
    paid_reference: str = Field(..., min_length=1, max_length=100, description="Payment reference text")


class VoidEarningsPayload(BaseModel):
    ids: List[str] = Field(..., min_length=1, description="List of earning IDs to void (must be PENDING or APPROVED)")
    void_reason: str = Field(..., min_length=1, max_length=255, description="Reason for voiding")


# ==============================================================================
# SETTINGS ENDPOINTS
# ==============================================================================

@delivery_admin_earnings_router.get("/settings")
def get_payout_settings(
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Returns the current active payout settings and historical settings rows."""
    settings_rows: List[Dict[str, Any]] = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT id, outbound_fee_paise, return_fee_paise, currency, is_active, created_by, created_at
                    FROM delivery_payout_settings
                    ORDER BY created_at DESC
                """)
                rows = cur.fetchall() or []
                for r in rows:
                    settings_rows.append({
                        "id": r["id"],
                        "outboundFeePaise": int(r["outbound_fee_paise"]),
                        "returnFeePaise": int(r["return_fee_paise"]),
                        "currency": r.get("currency", "INR"),
                        "isActive": bool(r.get("is_active")),
                        "createdBy": r.get("created_by"),
                        "createdAt": str(r.get("created_at") or ""),
                    })
        except Exception as e:
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery earnings tables not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error fetching payout settings.")
        finally:
            conn.close()
    elif is_mock_allowed():
        _check_mock_tables()
        import delivery_database
        for s in reversed(delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS):
            settings_rows.append({
                "id": s["id"],
                "outboundFeePaise": int(s["outbound_fee_paise"]),
                "returnFeePaise": int(s["return_fee_paise"]),
                "currency": s.get("currency", "INR"),
                "isActive": bool(s.get("is_active")),
                "createdBy": s.get("created_by"),
                "createdAt": str(s.get("created_at") or ""),
            })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    active = next((s for s in settings_rows if s["isActive"]), None)
    return {
        "success": True,
        "configured": active is not None,
        "active": active,
        "history": settings_rows,
    }


@delivery_admin_earnings_router.put("/settings")
def update_payout_settings(
    payload: PayoutSettingsPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Superadmin only. Creates a new active settings row and deactivates the old one.
    Old earnings keep their original settings_id.
    Fees must be positive integers up to MAX_DELIVERY_FEE_PAISE.
    Currency must be INR.
    """
    _require_superadmin(admin)

    if str(payload.currency).upper() != "INR":
        raise HTTPException(status_code=400, detail="Currency must be INR.")
    if payload.outbound_fee_paise > MAX_DELIVERY_FEE_PAISE:
        raise HTTPException(
            status_code=400,
            detail=f"outbound_fee_paise exceeds maximum allowed value of {MAX_DELIVERY_FEE_PAISE} paise.",
        )
    if payload.return_fee_paise > MAX_DELIVERY_FEE_PAISE:
        raise HTTPException(
            status_code=400,
            detail=f"return_fee_paise exceeds maximum allowed value of {MAX_DELIVERY_FEE_PAISE} paise.",
        )

    new_id = f"PS-{uuid.uuid4().hex[:12]}"
    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    admin_email = admin["email"]

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                # Deactivate old active settings
                cur.execute("UPDATE delivery_payout_settings SET is_active = 0 WHERE is_active = 1")
                # Insert new settings
                cur.execute("""
                    INSERT INTO delivery_payout_settings
                    (id, outbound_fee_paise, return_fee_paise, currency, is_active, created_by, created_at)
                    VALUES (%s, %s, %s, 'INR', 1, %s, %s)
                """, (new_id, payload.outbound_fee_paise, payload.return_fee_paise, admin_email, now_utc))
                # Audit
                audit_id = f"AUD-{uuid.uuid4().hex[:12]}"
                cur.execute("""
                    INSERT INTO delivery_partner_admin_audit_logs
                    (id, partner_id, admin_email, action, reason, metadata, created_at)
                    VALUES (%s, 'SYSTEM', %s, 'UPDATE_PAYOUT_SETTINGS', 'Payout rates updated', %s, %s)
                """, (
                    audit_id,
                    admin_email,
                    json.dumps({"settings_id": new_id, "outbound_fee_paise": payload.outbound_fee_paise, "return_fee_paise": payload.return_fee_paise}),
                    now_utc,
                ))
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error updating payout settings.")
        finally:
            conn.close()
    elif is_mock_allowed():
        _check_mock_tables()
        import delivery_database
        for s in delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS:
            s["is_active"] = False
        delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS.append({
            "id": new_id,
            "outbound_fee_paise": payload.outbound_fee_paise,
            "return_fee_paise": payload.return_fee_paise,
            "currency": "INR",
            "is_active": True,
            "created_by": admin_email,
            "created_at": now_iso,
        })
        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": f"AUD-{uuid.uuid4().hex[:12]}",
            "partner_id": "SYSTEM",
            "admin_email": admin_email,
            "action": "UPDATE_PAYOUT_SETTINGS",
            "reason": "Payout rates updated",
            "metadata": {"settings_id": new_id, "outbound_fee_paise": payload.outbound_fee_paise, "return_fee_paise": payload.return_fee_paise},
            "created_at": now_iso,
        })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "settings": {
            "id": new_id,
            "outboundFeePaise": payload.outbound_fee_paise,
            "returnFeePaise": payload.return_fee_paise,
            "currency": "INR",
            "isActive": True,
            "createdBy": admin_email,
            "createdAt": now_iso,
        },
    }


# ==============================================================================
# ACCRUE ENDPOINT
# ==============================================================================

@delivery_admin_earnings_router.post("/accrue")
def accrue_delivery_earnings(
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Superadmin only. Creates PENDING earning rows for completed deliveries that have none.
    Idempotent: UNIQUE KEY on delivery_id prevents duplicates.
    Returns the number of new rows created.
    Rejects if no active payout settings exist.
    """
    _require_superadmin(admin)

    admin_email = admin["email"]
    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    created_count = 0

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                # Get active settings
                active_settings = _get_active_settings_db(cur)
                if not active_settings:
                    raise HTTPException(
                        status_code=400,
                        detail="Payout rates not configured. Set payout settings before accruing earnings.",
                    )

                settings_id = active_settings["id"]
                outbound_fee = int(active_settings["outbound_fee_paise"])
                return_fee = int(active_settings["return_fee_paise"])

                # Find eligible OUTBOUND/DELIVERED deliveries with no earning row
                cur.execute("""
                    SELECT d.id, d.delivery_boy_id, d.delivery_type, d.status
                    FROM deliveries d
                    LEFT JOIN delivery_earnings e ON d.id = e.delivery_id
                    WHERE e.delivery_id IS NULL
                      AND (
                           (d.delivery_type = 'OUTBOUND' AND d.status = 'DELIVERED')
                        OR (d.delivery_type = 'RETURN'   AND d.status = 'RETURN_COMPLETED')
                      )
                      AND d.delivery_boy_id IS NOT NULL
                """)
                eligible = cur.fetchall() or []

                for d in eligible:
                    delivery_type = str(d.get("delivery_type") or "OUTBOUND").upper()
                    amount = outbound_fee if delivery_type == "OUTBOUND" else return_fee
                    earn_id = f"ERN-{uuid.uuid4().hex[:12]}"
                    try:
                        cur.execute("""
                            INSERT IGNORE INTO delivery_earnings
                            (id, partner_id, delivery_id, delivery_type, amount_paise, status, settings_id, accrued_at)
                            VALUES (%s, %s, %s, %s, %s, 'PENDING', %s, %s)
                        """, (
                            earn_id,
                            str(d.get("delivery_boy_id")),
                            str(d["id"]),
                            delivery_type,
                            amount,
                            settings_id,
                            now_utc,
                        ))
                        if cur.rowcount > 0:
                            created_count += 1
                    except Exception as insert_err:
                        err_str = str(insert_err).lower()
                        if "1062" in err_str or "duplicate" in err_str:
                            logger.info(f"Duplicate delivery_id '{d['id']}' skipped under concurrency: {insert_err}")
                        else:
                            raise

                # Audit
                audit_id = f"AUD-{uuid.uuid4().hex[:12]}"
                cur.execute("""
                    INSERT INTO delivery_partner_admin_audit_logs
                    (id, partner_id, admin_email, action, reason, metadata, created_at)
                    VALUES (%s, 'SYSTEM', %s, 'ACCRUE_EARNINGS', 'Admin triggered earnings accrual', %s, %s)
                """, (
                    audit_id,
                    admin_email,
                    json.dumps({"created_count": created_count, "settings_id": settings_id}),
                    now_utc,
                ))
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error during earnings accrual.")
        finally:
            conn.close()
    elif is_mock_allowed():
        _check_mock_tables()
        import delivery_database
        from database import MOCK_DELIVERIES
        active_settings = _get_active_settings_mock()
        if not active_settings:
            raise HTTPException(
                status_code=400,
                detail="Payout rates not configured. Set payout settings before accruing earnings.",
            )
        settings_id = active_settings["id"]
        outbound_fee = int(active_settings["outbound_fee_paise"])
        return_fee = int(active_settings["return_fee_paise"])

        for d_id, d in list(MOCK_DELIVERIES.items()):
            if any(e.get("delivery_id") == d_id for e in delivery_database.MOCK_DELIVERY_EARNINGS.values()):
                continue
            d_type = str(d.get("delivery_type") or "OUTBOUND").upper()
            d_status = str(d.get("status") or "").upper()
            eligible_status = ACCRUAL_ELIGIBLE.get(d_type)
            if d_status != eligible_status:
                continue
            if not d.get("delivery_boy_id"):
                continue
            earn_id = f"ERN-{uuid.uuid4().hex[:12]}"
            amount = outbound_fee if d_type == "OUTBOUND" else return_fee
            delivery_database.MOCK_DELIVERY_EARNINGS[earn_id] = {
                "id": earn_id,
                "partner_id": str(d["delivery_boy_id"]),
                "delivery_id": d_id,
                "delivery_type": d_type,
                "amount_paise": amount,
                "status": "PENDING",
                "settings_id": settings_id,
                "accrued_at": now_iso,
                "approved_by": None,
                "approved_at": None,
                "paid_at": None,
                "paid_reference": None,
                "void_reason": None,
            }
            created_count += 1
        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": f"AUD-{uuid.uuid4().hex[:12]}",
            "partner_id": "SYSTEM",
            "admin_email": admin_email,
            "action": "ACCRUE_EARNINGS",
            "reason": "Admin triggered earnings accrual",
            "metadata": {"created_count": created_count, "settings_id": settings_id},
            "created_at": now_iso,
        })
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {
        "success": True,
        "created_count": created_count,
        "message": f"{created_count} new earning row(s) created.",
    }


# ==============================================================================
# LIST / SUMMARY ENDPOINTS
# ==============================================================================

@delivery_admin_earnings_router.get("/summary")
def get_earnings_summary(
    partner_id: Optional[str] = Query(None),
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Returns totals per status (count, sum_paise) and per-partner totals (top 50)."""
    totals_by_status: Dict[str, Dict[str, int]] = {}
    per_partner: List[Dict[str, Any]] = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                # Totals by status
                params_status = []
                where_pid = ""
                if partner_id:
                    where_pid = "WHERE e.partner_id = %s"
                    params_status.append(partner_id.strip())
                cur.execute(f"""
                    SELECT e.status, COUNT(*) as cnt, COALESCE(SUM(e.amount_paise), 0) as total_paise
                    FROM delivery_earnings e
                    {where_pid}
                    GROUP BY e.status
                """, tuple(params_status))
                rows = cur.fetchall() or []
                for r in rows:
                    s = str(r.get("status") or "PENDING")
                    totals_by_status[s] = {"count": int(r.get("cnt") or 0), "total_paise": int(r.get("total_paise") or 0)}

                # Per-partner totals (top 50 by total)
                cur.execute("""
                    SELECT e.partner_id,
                           COALESCE(p.name, 'Deleted Partner') as partner_name,
                           COUNT(*) as cnt,
                           COALESCE(SUM(CASE WHEN e.status='PENDING' THEN e.amount_paise ELSE 0 END), 0) as pending_paise,
                           COALESCE(SUM(CASE WHEN e.status='APPROVED' THEN e.amount_paise ELSE 0 END), 0) as approved_paise,
                           COALESCE(SUM(CASE WHEN e.status='PAID' THEN e.amount_paise ELSE 0 END), 0) as paid_paise
                    FROM delivery_earnings e
                    LEFT JOIN delivery_partners p ON e.partner_id = p.id AND p.status != 'DELETED'
                    GROUP BY e.partner_id
                    ORDER BY (pending_paise + approved_paise) DESC
                    LIMIT 50
                """)
                pp_rows = cur.fetchall() or []
                for r in pp_rows:
                    per_partner.append({
                        "partnerId": r["partner_id"],
                        "partnerName": r.get("partner_name") or "Deleted Partner",
                        "count": int(r.get("cnt") or 0),
                        "pendingPaise": int(r.get("pending_paise") or 0),
                        "approvedPaise": int(r.get("approved_paise") or 0),
                        "paidPaise": int(r.get("paid_paise") or 0),
                    })
        except Exception as e:
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error fetching earnings summary.")
        finally:
            conn.close()
    elif is_mock_allowed():
        _check_mock_tables()
        import delivery_database
        from delivery_database import MOCK_DELIVERY_PARTNERS
        pid_filter = partner_id.strip() if partner_id else None
        for e in delivery_database.MOCK_DELIVERY_EARNINGS.values():
            if pid_filter and e.get("partner_id") != pid_filter:
                continue
            s = str(e.get("status") or "PENDING")
            if s not in totals_by_status:
                totals_by_status[s] = {"count": 0, "total_paise": 0}
            totals_by_status[s]["count"] += 1
            totals_by_status[s]["total_paise"] += int(e.get("amount_paise") or 0)

        # Per-partner
        pp_map: Dict[str, Dict[str, Any]] = {}
        for e in delivery_database.MOCK_DELIVERY_EARNINGS.values():
            pid = e.get("partner_id", "")
            if pid not in pp_map:
                p = MOCK_DELIVERY_PARTNERS.get(pid, {})
                is_del = p.get("status") == "DELETED"
                pp_map[pid] = {
                    "partnerId": pid,
                    "partnerName": "Deleted Partner" if is_del else (p.get("name") or "Unknown"),
                    "count": 0, "pendingPaise": 0, "approvedPaise": 0, "paidPaise": 0,
                }
            pp_map[pid]["count"] += 1
            if e.get("status") == "PENDING":
                pp_map[pid]["pendingPaise"] += int(e.get("amount_paise") or 0)
            elif e.get("status") == "APPROVED":
                pp_map[pid]["approvedPaise"] += int(e.get("amount_paise") or 0)
            elif e.get("status") == "PAID":
                pp_map[pid]["paidPaise"] += int(e.get("amount_paise") or 0)
        per_partner = sorted(pp_map.values(), key=lambda x: -(x["pendingPaise"] + x["approvedPaise"]))[:50]
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {"success": True, "totals_by_status": totals_by_status, "per_partner": per_partner}


@delivery_admin_earnings_router.get("/partner/{partner_id}")
def get_partner_earnings_ledger(
    partner_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Returns a specific partner's earnings ledger."""
    clean_pid = partner_id.strip()
    earnings_list: List[Dict[str, Any]] = []
    total = 0

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) as cnt FROM delivery_earnings WHERE partner_id = %s", (clean_pid,))
                row = cur.fetchone()
                total = int(row.get("cnt") or 0) if row else 0
                cur.execute("""
                    SELECT e.id, e.partner_id, e.delivery_id, e.delivery_type, e.amount_paise, e.status,
                           e.settings_id, e.accrued_at, e.approved_by, e.approved_at, e.paid_at,
                           e.paid_reference, e.void_reason
                    FROM delivery_earnings e
                    WHERE e.partner_id = %s
                    ORDER BY e.accrued_at DESC
                    LIMIT %s OFFSET %s
                """, (clean_pid, limit, offset))
                rows = cur.fetchall() or []
                for r in rows:
                    earnings_list.append(_row_to_earning(r))
        except Exception as e:
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error.")
        finally:
            conn.close()
    elif is_mock_allowed():
        _check_mock_tables()
        import delivery_database
        all_e = [e for e in delivery_database.MOCK_DELIVERY_EARNINGS.values() if e.get("partner_id") == clean_pid]
        all_e.sort(key=lambda x: str(x.get("accrued_at") or ""), reverse=True)
        total = len(all_e)
        for e in all_e[offset: offset + limit]:
            earnings_list.append(_row_to_earning(e))
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {"success": True, "total": total, "limit": limit, "offset": offset, "earnings": earnings_list}


@delivery_admin_earnings_router.get("")
def list_earnings(
    partner_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    delivery_type: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Lists earnings with optional filters and pagination."""
    earnings_list: List[Dict[str, Any]] = []
    total = 0

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                where_clauses = []
                params: List[Any] = []
                if partner_id:
                    where_clauses.append("e.partner_id = %s")
                    params.append(partner_id.strip())
                if status:
                    where_clauses.append("e.status = %s")
                    params.append(status.strip().upper())
                if delivery_type:
                    where_clauses.append("e.delivery_type = %s")
                    params.append(delivery_type.strip().upper())
                if date_from:
                    where_clauses.append("e.accrued_at >= %s")
                    params.append(date_from.strip())
                if date_to:
                    where_clauses.append("e.accrued_at <= %s")
                    params.append(date_to.strip())
                if q:
                    esc = escape_like_wildcards(q.strip())
                    where_clauses.append("(e.partner_id LIKE %s OR e.delivery_id LIKE %s)")
                    params.extend([f"%{esc}%", f"%{esc}%"])

                where_str = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
                cur.execute(f"SELECT COUNT(*) as cnt FROM delivery_earnings e {where_str}", tuple(params))
                row = cur.fetchone()
                total = int(row.get("cnt") or 0) if row else 0
                cur.execute(f"""
                    SELECT e.id, e.partner_id, e.delivery_id, e.delivery_type, e.amount_paise, e.status,
                           e.settings_id, e.accrued_at, e.approved_by, e.approved_at, e.paid_at,
                           e.paid_reference, e.void_reason,
                           COALESCE(p.name, 'Deleted Partner') as partner_name
                    FROM delivery_earnings e
                    LEFT JOIN delivery_partners p ON e.partner_id = p.id AND p.status != 'DELETED'
                    {where_str}
                    ORDER BY e.accrued_at DESC
                    LIMIT %s OFFSET %s
                """, tuple(params + [limit, offset]))
                rows = cur.fetchall() or []
                for r in rows:
                    item = _row_to_earning(r)
                    item["partnerName"] = r.get("partner_name") or "Deleted Partner"
                    earnings_list.append(item)
        except Exception as e:
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error.")
        finally:
            conn.close()
    elif is_mock_allowed():
        _check_mock_tables()
        import delivery_database
        from delivery_database import MOCK_DELIVERY_PARTNERS
        all_e = list(delivery_database.MOCK_DELIVERY_EARNINGS.values())
        pid_f = partner_id.strip() if partner_id else None
        status_f = status.strip().upper() if status else None
        type_f = delivery_type.strip().upper() if delivery_type else None
        q_f = q.strip().lower() if q else None
        filtered = []
        for e in all_e:
            if pid_f and e.get("partner_id") != pid_f:
                continue
            if status_f and e.get("status") != status_f:
                continue
            if type_f and e.get("delivery_type") != type_f:
                continue
            if q_f and q_f not in (e.get("partner_id") or "").lower() and q_f not in (e.get("delivery_id") or "").lower():
                continue
            filtered.append(e)
        filtered.sort(key=lambda x: str(x.get("accrued_at") or ""), reverse=True)
        total = len(filtered)
        for e in filtered[offset: offset + limit]:
            pid = e.get("partner_id", "")
            p = MOCK_DELIVERY_PARTNERS.get(pid, {})
            is_del = p.get("status") == "DELETED"
            item = _row_to_earning(e)
            item["partnerName"] = "Deleted Partner" if is_del else (p.get("name") or "Unknown")
            earnings_list.append(item)
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {"success": True, "total": total, "limit": limit, "offset": offset, "earnings": earnings_list}


def _row_to_earning(r: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": r["id"],
        "partnerId": r.get("partner_id"),
        "deliveryId": r.get("delivery_id"),
        "deliveryType": r.get("delivery_type"),
        "amountPaise": int(r.get("amount_paise") or 0),
        "status": r.get("status"),
        "settingsId": r.get("settings_id"),
        "accruedAt": str(r.get("accrued_at") or ""),
        "approvedBy": r.get("approved_by"),
        "approvedAt": str(r.get("approved_at") or "") if r.get("approved_at") else None,
        "paidAt": str(r.get("paid_at") or "") if r.get("paid_at") else None,
        "paidReference": r.get("paid_reference"),
        "voidReason": r.get("void_reason"),
    }


# ==============================================================================
# TRANSITION ENDPOINTS (approve / mark-paid / void)
# ==============================================================================

def _do_batch_transition(
    action: str,
    ids: List[str],
    admin_email: str,
    admin_role: str,
    extra_fields: Dict[str, Any],
    conn,
) -> int:
    """Performs a batch status transition atomically, audit logged in same transaction."""
    transition = VALID_EARNING_TRANSITIONS[action]
    valid_from = transition["from"]
    target_status = transition["to"]
    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    updated = 0

    require_second_admin = getattr(settings, "require_second_admin_for_payout", False)

    with conn.cursor() as cur:
        for earn_id in ids:
            cur.execute(
                "SELECT id, partner_id, status, amount_paise, delivery_id, approved_by FROM delivery_earnings WHERE id = %s FOR UPDATE",
                (earn_id,)
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"Earning row '{earn_id}' not found.")
            current_status = str(row.get("status") or "")
            if current_status not in valid_from:
                raise HTTPException(
                    status_code=400,
                    detail=f"Earning '{earn_id}' has status '{current_status}', expected one of {sorted(valid_from)} for action '{action}'.",
                )
            if action == "mark-paid" and require_second_admin:
                approver = str(row.get("approved_by") or "").strip().lower()
                if approver and approver == admin_email.strip().lower():
                    raise HTTPException(
                        status_code=400,
                        detail=f"Earning '{earn_id}' was approved by '{row.get('approved_by')}'. Payout must be marked by a different admin when require_second_admin_for_payout is enabled.",
                    )

        # All validated — now update
        for earn_id in ids:
            cur.execute("SELECT id, partner_id, status, amount_paise, delivery_id FROM delivery_earnings WHERE id = %s", (earn_id,))
            row = cur.fetchone()
            set_parts = ["status = %s"]
            set_vals: List[Any] = [target_status]
            if action == "approve":
                set_parts += ["approved_by = %s", "approved_at = %s"]
                set_vals += [admin_email, now_utc]
            elif action == "mark-paid":
                set_parts += ["paid_at = %s", "paid_reference = %s"]
                set_vals += [now_utc, extra_fields.get("paid_reference")]
            elif action == "void":
                set_parts += ["void_reason = %s"]
                set_vals += [extra_fields.get("void_reason")]
            set_vals.append(earn_id)
            cur.execute(f"UPDATE delivery_earnings SET {', '.join(set_parts)} WHERE id = %s", tuple(set_vals))
            updated += cur.rowcount

            # Audit (no PII — only ids and amounts)
            audit_id = f"AUD-{uuid.uuid4().hex[:12]}"
            meta = {"earning_id": earn_id, "amount_paise": int(row.get("amount_paise") or 0), "delivery_id": row.get("delivery_id")}
            if action == "mark-paid":
                meta["paid_reference"] = extra_fields.get("paid_reference")
            cur.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                audit_id,
                row.get("partner_id"),
                admin_email,
                f"EARNING_{action.upper().replace('-', '_')}",
                extra_fields.get("void_reason") or extra_fields.get("paid_reference") or f"Status set to {target_status}",
                json.dumps(meta),
                now_utc,
            ))
    return updated


def _do_batch_transition_mock(
    action: str,
    ids: List[str],
    admin_email: str,
    extra_fields: Dict[str, Any],
) -> int:
    _check_mock_tables()
    import delivery_database
    transition = VALID_EARNING_TRANSITIONS[action]
    valid_from = transition["from"]
    target_status = transition["to"]
    now_iso = get_utc_now().isoformat()

    # Validate first
    require_second_admin = getattr(settings, "require_second_admin_for_payout", False)
    for earn_id in ids:
        e = delivery_database.MOCK_DELIVERY_EARNINGS.get(earn_id)
        if not e:
            raise HTTPException(status_code=404, detail=f"Earning row '{earn_id}' not found.")
        if e.get("status") not in valid_from:
            raise HTTPException(
                status_code=400,
                detail=f"Earning '{earn_id}' has status '{e.get('status')}', expected {sorted(valid_from)}.",
            )
        if action == "mark-paid" and require_second_admin:
            approver = str(e.get("approved_by") or "").strip().lower()
            if approver and approver == admin_email.strip().lower():
                raise HTTPException(
                    status_code=400,
                    detail=f"Earning '{earn_id}' was approved by '{e.get('approved_by')}'. Payout must be marked by a different admin when require_second_admin_for_payout is enabled.",
                )

    # Apply
    updated = 0
    for earn_id in ids:
        e = delivery_database.MOCK_DELIVERY_EARNINGS[earn_id]
        e["status"] = target_status
        if action == "approve":
            e["approved_by"] = admin_email
            e["approved_at"] = now_iso
        elif action == "mark-paid":
            e["paid_at"] = now_iso
            e["paid_reference"] = extra_fields.get("paid_reference")
        elif action == "void":
            e["void_reason"] = extra_fields.get("void_reason")
        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": f"AUD-{uuid.uuid4().hex[:12]}",
            "partner_id": e.get("partner_id"),
            "admin_email": admin_email,
            "action": f"EARNING_{action.upper().replace('-', '_')}",
            "reason": extra_fields.get("void_reason") or extra_fields.get("paid_reference") or f"Status set to {target_status}",
            "metadata": {"earning_id": earn_id, "amount_paise": int(e.get("amount_paise") or 0)},
            "created_at": now_iso,
        })
        updated += 1
    return updated


@delivery_admin_earnings_router.post("/approve")
def approve_earnings(
    payload: ApproveEarningsPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Admin only. Batch transition PENDING → APPROVED. Atomic."""
    admin_email = admin["email"]
    updated = 0

    conn = get_db_connection()
    if conn:
        try:
            updated = _do_batch_transition("approve", payload.ids, admin_email, admin.get("role","admin"), {}, conn)
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error during approve.")
        finally:
            conn.close()
    elif is_mock_allowed():
        updated = _do_batch_transition_mock("approve", payload.ids, admin_email, {})
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {"success": True, "updated": updated}


@delivery_admin_earnings_router.post("/mark-paid")
def mark_earnings_paid(
    payload: MarkPaidPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Superadmin only. Batch transition APPROVED → PAID. Requires paid_reference."""
    _require_superadmin(admin)
    admin_email = admin["email"]
    clean_ref = payload.paid_reference.strip()
    if not clean_ref:
        raise HTTPException(status_code=400, detail="paid_reference cannot be empty.")
    updated = 0

    conn = get_db_connection()
    if conn:
        try:
            updated = _do_batch_transition("mark-paid", payload.ids, admin_email, admin.get("role","admin"), {"paid_reference": clean_ref}, conn)
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error during mark-paid.")
        finally:
            conn.close()
    elif is_mock_allowed():
        updated = _do_batch_transition_mock("mark-paid", payload.ids, admin_email, {"paid_reference": clean_ref})
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {"success": True, "updated": updated}


@delivery_admin_earnings_router.post("/void")
def void_earnings(
    payload: VoidEarningsPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Superadmin only. Batch PENDING|APPROVED → VOID. Requires void_reason."""
    _require_superadmin(admin)
    admin_email = admin["email"]
    clean_reason = payload.void_reason.strip()
    if not clean_reason:
        raise HTTPException(status_code=400, detail="void_reason cannot be empty.")
    updated = 0

    conn = get_db_connection()
    if conn:
        try:
            updated = _do_batch_transition("void", payload.ids, admin_email, admin.get("role","admin"), {"void_reason": clean_reason}, conn)
            conn.commit()
        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                raise HTTPException(status_code=503, detail="Delivery earnings tables not initialized in database. Migration required.")
            raise HTTPException(status_code=500, detail="Database error during void.")
        finally:
            conn.close()
    elif is_mock_allowed():
        updated = _do_batch_transition_mock("void", payload.ids, admin_email, {"void_reason": clean_reason})
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    return {"success": True, "updated": updated}
