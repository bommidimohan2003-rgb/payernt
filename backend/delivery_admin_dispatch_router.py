"""
Payent Delivery Admin Dispatch Router (Slice 2)
Provides administrative oversight, job inspection, direct assignment,
superadmin reassignment, and superadmin cancellation for the delivery fleet.

Prefix: /api/admin/delivery
Endpoints:
- GET  /dispatch-queue (filters, pagination, stuck flag, backward-compatible defaults)
- GET  /jobs/{delivery_id} (job detail, leg correlation, status history, customer masking)
- POST /jobs/{id}/assign (direct admin assignment, eligibility check, row locking)
- POST /jobs/{id}/reassign (superadmin only, release old, atomic lock new)
- POST /jobs/{id}/cancel (superadmin only, release partner, cancel queue entry)
"""

import json
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from config import STUCK_THRESHOLD_MINUTES
from database import get_db_connection, fetch_all, fetch_one
from delivery_database import (
    check_delivery_partner_eligibility,
    get_delivery_partner_by_id,
    is_mock_allowed,
)
from delivery_dispatch_service import (
    get_utc_now,
    from_database_mock_deliveries,
    MOCK_DISPATCH_QUEUE,
    MOCK_STATUS_HISTORY,
    MOCK_ASSIGNMENTS,
)
from delivery_partner_router import get_current_admin_user

logger = logging.getLogger("payent.admin_dispatch")

delivery_admin_dispatch_router = APIRouter(
    prefix="/api/admin/delivery",
    tags=["Admin Delivery Dispatch"],
)

UNMASKED_DELIVERY_STATUSES = {
    # Outbound post-verification steps (from VALID_STEP_TRANSITIONS)
    "ITEM_VERIFIED",
    "OUT_FOR_DELIVERY",
    "CUSTOMER_REACHED",
    "DELIVERED",
    "COMPLETED",
    # Return post-verification steps (from VALID_STEP_TRANSITIONS)
    "RETURN_ITEM_VERIFIED",
    "RETURN_IN_TRANSIT",
    "RETURN_LENDER_REACHED",
    "RETURN_COMPLETED",
}


# ==============================================================================
# SCHEMAS
# ==============================================================================

class AdminDirectAssignJobPayload(BaseModel):
    partner_id: str = Field(..., alias="partnerId")
    notes: Optional[str] = None

    class Config:
        populate_by_name = True


class AdminReassignJobPayload(BaseModel):
    new_partner_id: str = Field(..., alias="newPartnerId")
    reason: Optional[str] = None

    class Config:
        populate_by_name = True


class AdminCancelDeliveryJobPayload(BaseModel):
    reason: Optional[str] = None

    class Config:
        populate_by_name = True


# ==============================================================================
# HELPERS
# ==============================================================================

def escape_sql_like(term: str) -> str:
    """Escapes SQL LIKE wildcards % and _ and backslash."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def mask_phone_number(phone: Optional[str]) -> str:
    if not phone or not str(phone).strip():
        return "-"
    clean = str(phone).strip()
    digits = [c for c in clean if c.isdigit()]
    if len(digits) < 4:
        return clean
    last4 = "".join(digits[-4:])
    prefix = "+91" if "+91" in clean else ("+" if clean.startswith("+") else "")
    return f"{prefix} ***** {last4}".strip()


def mask_delivery_address(addr: Optional[str]) -> str:
    if not addr or not str(addr).strip():
        return "-"
    clean = str(addr).strip()
    parts = [p.strip() for p in clean.split(",") if p.strip()]
    if not parts:
        return "-"
    first_part = parts[0]
    words = first_part.split()
    if len(words) > 1:
        masked_first = f"{words[0]} *******"
    else:
        masked_first = f"{first_part[:3]} *******" if len(first_part) > 3 else f"{first_part} *******"
    last_part = parts[-1] if len(parts) > 1 else ""
    if last_part:
        return f"{masked_first}, {last_part}"
    return masked_first


# ==============================================================================
# 1. DISPATCH QUEUE
# ==============================================================================

@delivery_admin_dispatch_router.get("/dispatch-queue")
def get_admin_dispatch_queue(
    status: Optional[str] = Query(None, description="Optional status filter"),
    q: Optional[str] = Query(None, description="Booking ID prefix or exact search"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    stuck: bool = Query(False, description="Filter for stuck/exhausted jobs"),
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Returns active or filtered delivery dispatch queue jobs with pagination.
    Accessible to all administrators.
    """
    now_utc = get_utc_now()
    stuck_cutoff = now_utc - timedelta(minutes=STUCK_THRESHOLD_MINUTES)
    jobs = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                where_clauses = []
                params = []

                if stuck:
                    where_clauses.append("(q.status = 'EXHAUSTED' OR (q.status = 'SEARCHING' AND q.created_at <= %s))")
                    params.append(stuck_cutoff)
                elif status:
                    where_clauses.append("q.status = %s")
                    params.append(status.upper().strip())
                else:
                    where_clauses.append("q.status IN ('QUEUED', 'SEARCHING', 'EXHAUSTED')")

                if q and q.strip():
                    escaped_term = escape_sql_like(q.strip())
                    where_clauses.append("(q.booking_id LIKE %s OR q.delivery_id LIKE %s)")
                    params.extend([f"{escaped_term}%", f"{escaped_term}%"])

                where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
                sql = f"""
                    SELECT q.*, d.delivery_type, d.pickup_address, d.delivery_address, d.status as delivery_status
                    FROM delivery_dispatch_queue q
                    JOIN deliveries d ON q.delivery_id = d.id
                    {where_sql}
                    ORDER BY q.priority_score DESC, q.created_at ASC
                    LIMIT %s OFFSET %s
                """
                params.extend([limit, offset])
                cursor.execute(sql, tuple(params))
                jobs = cursor.fetchall() or []
        except Exception as e:
            logger.error(f"Error fetching admin dispatch queue from database: {e}")
            raise HTTPException(status_code=500, detail="Failed to fetch dispatch queue from database.")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mocks = from_database_mock_deliveries()
        filtered_entries = []

        for item in MOCK_DISPATCH_QUEUE.values():
            entry_status = str(item.get("status") or "").upper()

            # 1. Stuck filter
            if stuck:
                is_exhausted = entry_status == "EXHAUSTED"
                created_raw = item.get("created_at")
                is_stuck_searching = False
                if entry_status == "SEARCHING":
                    if isinstance(created_raw, datetime):
                        is_stuck_searching = created_raw <= stuck_cutoff
                    elif isinstance(created_raw, str):
                        try:
                            parsed_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
                            is_stuck_searching = parsed_dt <= stuck_cutoff
                        except Exception:
                            is_stuck_searching = False
                if not (is_exhausted or is_stuck_searching):
                    continue

            # 2. Status filter
            elif status:
                if entry_status != status.upper().strip():
                    continue
            else:
                if entry_status not in ("QUEUED", "SEARCHING", "EXHAUSTED"):
                    continue

            # 3. Search query
            if q and q.strip():
                clean_q = q.strip().lower()
                b_id = str(item.get("booking_id") or "").lower()
                d_id = str(item.get("delivery_id") or "").lower()
                if not (b_id.startswith(clean_q) or d_id.startswith(clean_q)):
                    continue

            del_row = d_mocks.get(item.get("delivery_id"), {})
            filtered_entries.append({
                **item,
                "delivery_type": del_row.get("delivery_type", "OUTBOUND"),
                "pickup_address": del_row.get("pickup_address"),
                "delivery_address": del_row.get("delivery_address"),
                "delivery_status": del_row.get("status"),
            })

        # Sort priority DESC, created_at ASC
        filtered_entries.sort(
            key=lambda x: (
                -int(x.get("priority_score", 100)),
                str(x.get("created_at") or "")
            )
        )
        jobs = filtered_entries[offset : offset + limit]

    else:
        raise HTTPException(status_code=503, detail="Database connection unavailable.")

    return {
        "success": True,
        "count": len(jobs),
        "queue": jobs,
    }


# ==============================================================================
# 2. JOB DETAILS & LEG CORRELATION
# ==============================================================================

@delivery_admin_dispatch_router.get("/jobs/{delivery_id}")
def get_admin_delivery_job_detail(
    delivery_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Returns complete details of a delivery job:
    - Outbound and return legs for the same booking
    - Status history timeline
    - Offer history from delivery_assignments
    - Customer address and phone (masked until ITEM_VERIFIED or later)
    - Assigned partner ID and name
    """
    clean_id = (delivery_id or "").strip()
    if not clean_id:
        raise HTTPException(status_code=404, detail="Delivery job not found.")

    del_row = None
    legs = []
    timeline = []
    offers = []
    customer_info = {"name": "-", "phone": None}

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # 1. Fetch delivery row
                cursor.execute("SELECT * FROM deliveries WHERE id = %s", (clean_id,))
                del_row = cursor.fetchone()
                if not del_row:
                    raise HTTPException(status_code=404, detail="Delivery job not found.")

                booking_id = del_row.get("booking_id")

                # 2. Fetch legs for the same booking
                if booking_id:
                    cursor.execute("""
                        SELECT id, booking_id, delivery_type, status, delivery_boy_id, delivery_boy_name, created_at, updated_at
                        FROM deliveries
                        WHERE booking_id = %s
                        ORDER BY created_at ASC
                    """, (booking_id,))
                    legs = cursor.fetchall() or []

                # 3. Fetch status history timeline
                cursor.execute("""
                    SELECT id, delivery_id, from_status, to_status, actor_type, actor_id, reason, metadata, created_at
                    FROM delivery_status_history
                    WHERE delivery_id = %s
                    ORDER BY created_at ASC
                """, (clean_id,))
                timeline = cursor.fetchall() or []

                # 4. Fetch assignments / offers
                cursor.execute("""
                    SELECT id, delivery_id, round_number, partner_id, offer_type, status, offered_at, expires_at, accepted_at, rejected_at, rejection_reason, created_at
                    FROM delivery_assignments
                    WHERE delivery_id = %s
                    ORDER BY round_number ASC, created_at ASC
                """, (clean_id,))
                offers = cursor.fetchall() or []

                # 5. Fetch customer contact info from orders / users (using actual schema columns)
                order_row = None
                if booking_id:
                    cursor.execute(
                        "SELECT user_email, delivery_address, delivery_address_snapshot FROM orders WHERE id = %s",
                        (booking_id,),
                    )
                    order_row = cursor.fetchone()
                    if order_row:
                        raw_snap = order_row.get("delivery_address_snapshot")
                        snap = {}
                        if isinstance(raw_snap, dict):
                            snap = raw_snap
                        elif isinstance(raw_snap, str) and raw_snap.strip().startswith("{"):
                            try:
                                snap = json.loads(raw_snap)
                            except Exception:
                                snap = {}
                        snap_name = snap.get("fullName") or snap.get("full_name") or snap.get("name") or snap.get("recipientName")
                        snap_phone = snap.get("phone") or snap.get("phoneNumber") or snap.get("mobile")
                        if snap_name:
                            customer_info["name"] = str(snap_name).strip()
                        if snap_phone:
                            customer_info["phone"] = str(snap_phone).strip()
                        if not del_row.get("delivery_address") and order_row.get("delivery_address"):
                            del_row["delivery_address"] = order_row.get("delivery_address")

                customer_email = (
                    (order_row.get("user_email") if order_row else None)
                    or del_row.get("renter_id")
                )
                if customer_email and (customer_info["name"] == "-" or not customer_info["phone"]):
                    cursor.execute(
                        "SELECT full_name, phone, email FROM users WHERE LOWER(email) = LOWER(%s)",
                        (str(customer_email).strip(),),
                    )
                    user_row = cursor.fetchone()
                    if user_row:
                        if customer_info["name"] == "-":
                            customer_info["name"] = user_row.get("full_name") or user_row.get("email") or "-"
                        if not customer_info["phone"]:
                            customer_info["phone"] = user_row.get("phone")
                    elif customer_info["name"] == "-":
                        customer_info["name"] = str(customer_email).strip()

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error fetching delivery job {clean_id} from database: {e}")
            raise HTTPException(status_code=500, detail="Failed to fetch delivery job details.")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mocks = from_database_mock_deliveries()
        del_row = d_mocks.get(clean_id)
        if not del_row:
            for item in d_mocks.values():
                if item.get("id") == clean_id or item.get("booking_id") == clean_id:
                    del_row = item
                    break

        if not del_row:
            raise HTTPException(status_code=404, detail="Delivery job not found.")

        booking_id = del_row.get("booking_id")
        for item in d_mocks.values():
            if item.get("booking_id") == booking_id:
                legs.append({
                    "id": item.get("id"),
                    "booking_id": item.get("booking_id"),
                    "delivery_type": item.get("delivery_type", "OUTBOUND"),
                    "status": item.get("status"),
                    "delivery_boy_id": item.get("delivery_boy_id"),
                    "delivery_boy_name": item.get("delivery_boy_name"),
                    "created_at": item.get("created_at"),
                    "updated_at": item.get("updated_at"),
                })

        for h in MOCK_STATUS_HISTORY:
            if h.get("delivery_id") == clean_id:
                timeline.append(h)

        for a in MOCK_ASSIGNMENTS.values():
            if a.get("delivery_id") == clean_id:
                offers.append(a)

        customer_info["name"] = del_row.get("customer_name") or "Express Customer"
        customer_info["phone"] = del_row.get("customer_phone") or "+919876543210"

    else:
        raise HTTPException(status_code=503, detail="Database connection unavailable.")

    # Apply Customer PII Masking Rule
    curr_status = str(del_row.get("status") or "").upper()
    is_unmasked = curr_status in UNMASKED_DELIVERY_STATUSES

    raw_phone = customer_info.get("phone") or del_row.get("customer_phone") or ""
    raw_addr = del_row.get("delivery_address") or ""

    disp_phone = raw_phone if is_unmasked else mask_phone_number(raw_phone)
    disp_addr = raw_addr if is_unmasked else mask_delivery_address(raw_addr)

    assigned_partner = None
    if del_row.get("delivery_boy_id"):
        assigned_partner = {
            "id": del_row.get("delivery_boy_id"),
            "name": del_row.get("delivery_boy_name") or "Express Rider",
        }

    return {
        "success": True,
        "job": {
            "id": del_row.get("id"),
            "booking_id": del_row.get("booking_id"),
            "delivery_type": del_row.get("delivery_type", "OUTBOUND"),
            "status": del_row.get("status"),
            "pickup_address": del_row.get("pickup_address"),
            "delivery_address": disp_addr,
            "customer_name": customer_info.get("name") or "-",
            "customer_phone": disp_phone,
            "is_customer_masked": not is_unmasked,
            "assigned_partner": assigned_partner,
            "legs": legs,
            "timeline": timeline,
            "offers": offers,
            "created_at": del_row.get("created_at"),
            "updated_at": del_row.get("updated_at"),
        }
    }


# ==============================================================================
# 3. DIRECT ASSIGN (ANY ADMIN)
# ==============================================================================

@delivery_admin_dispatch_router.post("/jobs/{id}/assign")
def admin_direct_assign_job(
    id: str,
    payload: AdminDirectAssignJobPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Direct administrative assignment of a delivery job to a specific active partner.
    Requires non-empty notes/reason.
    Validates partner eligibility and sets is_busy = 1 atomically.
    """
    notes = (payload.notes or "").strip()
    if not notes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assignment notes/reason are required and cannot be empty.",
        )

    partner_id = payload.partner_id.strip()
    is_eligible, reason, partner_rec = check_delivery_partner_eligibility(partner_id)
    if not is_eligible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot assign delivery to partner {partner_id}: {reason}",
        )

    now_utc = get_utc_now()
    partner_name = partner_rec.get("name") or "Express Rider"
    partner_phone = partner_rec.get("phone") or ""

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()

            # 1. Partner must not be busy and must be ACTIVE
            cursor.execute("""
                UPDATE delivery_partners
                SET is_busy = 1, updated_at = %s
                WHERE id = %s AND is_busy = 0 AND status = 'ACTIVE'
            """, (now_utc.isoformat(), partner_id))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(status_code=409, detail="Partner is currently busy or inactive.")

            # 2. Update delivery
            cursor.execute("""
                UPDATE deliveries
                SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s,
                    status = 'ASSIGNED', assigned_at = %s, updated_at = %s
                WHERE id = %s
            """, (partner_id, partner_name, partner_phone, now_utc.isoformat(), now_utc.isoformat(), id))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(status_code=404, detail="Delivery job not found.")

            # 3. Update queue entry
            cursor.execute("""
                UPDATE delivery_dispatch_queue
                SET status = 'CLAIMED', claimed_at = %s, updated_at = %s
                WHERE delivery_id = %s AND status IN ('QUEUED', 'SEARCHING', 'EXHAUSTED')
            """, (now_utc, now_utc, id))

            # 4. Insert audit log inside same transaction
            cursor.execute("""
                INSERT INTO delivery_status_history
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, 'ADMIN_DISPATCH', 'ASSIGNED', 'ADMIN', %s, %s, %s)
            """, (id, admin["email"], notes, now_utc))

            conn.commit()
            try:
                from delivery_partner_router import notify_partner_orders_ws_safe
                notify_partner_orders_ws_safe(
                    partner_id,
                    "delivery_assigned",
                    {"deliveryId": id, "partnerId": partner_id},
                )
            except Exception:
                pass
            return {"success": True, "deliveryId": id, "partnerId": partner_id, "status": "ASSIGNED"}
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during admin assignment: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        partner = get_delivery_partner_by_id(partner_id)
        if partner.get("is_busy"):
            raise HTTPException(status_code=409, detail="Partner is currently busy.")
        partner["is_busy"] = True

        d_mock = from_database_mock_deliveries()
        if id not in d_mock:
            raise HTTPException(status_code=404, detail="Delivery job not found.")
        d_mock[id]["delivery_boy_id"] = partner_id
        d_mock[id]["delivery_boy_name"] = partner_name
        d_mock[id]["delivery_boy_phone"] = partner_phone
        d_mock[id]["status"] = "ASSIGNED"
        d_mock[id]["assigned_at"] = now_utc.isoformat()

        for q in MOCK_DISPATCH_QUEUE.values():
            if q.get("delivery_id") == id:
                q["status"] = "CLAIMED"
                q["claimed_at"] = now_utc

        MOCK_STATUS_HISTORY.append({
            "delivery_id": id,
            "from_status": "ADMIN_DISPATCH",
            "to_status": "ASSIGNED",
            "actor_type": "ADMIN",
            "actor_id": admin["email"],
            "reason": notes,
            "created_at": now_utc,
        })
        return {"success": True, "deliveryId": id, "partnerId": partner_id, "status": "ASSIGNED"}

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 4. REASSIGN JOB (SUPERADMIN ONLY)
# ==============================================================================

@delivery_admin_dispatch_router.post("/jobs/{id}/reassign")
def admin_reassign_job(
    id: str,
    payload: AdminReassignJobPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Administrative reassignment of an active delivery job.
    SUPERADMIN ONLY. Requires non-empty reason.
    Releases previous partner (is_busy = 0) and assigns to new_partner_id atomically.
    """
    admin_role = str(admin.get("role") or "").strip().lower()
    if admin_role != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Superadmin access required for job reassignment.",
        )

    reason = (payload.reason or "").strip()
    if not reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reassignment reason is required and cannot be empty.",
        )

    new_pid = payload.new_partner_id.strip()
    is_eligible, el_reason, new_partner_rec = check_delivery_partner_eligibility(new_pid)
    if not is_eligible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reassign to partner {new_pid}: {el_reason}",
        )

    now_utc = get_utc_now()
    new_p_name = new_partner_rec.get("name") or "Express Rider"
    new_p_phone = new_partner_rec.get("phone") or ""

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM deliveries WHERE id = %s FOR UPDATE", (id,))
            del_row = cursor.fetchone()
            if not del_row:
                raise HTTPException(status_code=404, detail="Delivery job not found.")
            old_pid = del_row.get("delivery_boy_id")

            # 1. Release old partner if assigned
            if old_pid:
                cursor.execute(
                    "UPDATE delivery_partners SET is_busy = 0, updated_at = %s WHERE id = %s",
                    (now_utc.isoformat(), old_pid),
                )

            # 2. Lock new partner
            cursor.execute("""
                UPDATE delivery_partners
                SET is_busy = 1, updated_at = %s
                WHERE id = %s AND is_busy = 0 AND status = 'ACTIVE'
            """, (now_utc.isoformat(), new_pid))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(status_code=409, detail="New partner is currently busy or inactive.")

            # 3. Update delivery
            cursor.execute("""
                UPDATE deliveries
                SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s,
                    status = 'ASSIGNED', assigned_at = %s, updated_at = %s
                WHERE id = %s
            """, (new_pid, new_p_name, new_p_phone, now_utc.isoformat(), now_utc.isoformat(), id))

            # 4. Clear old active claims and record new assignment
            cursor.execute(
                "UPDATE delivery_assignments SET is_active_delivery_claim = NULL, is_active_partner_claim = NULL WHERE delivery_id = %s",
                (id,),
            )
            asgn_id = f"ASN-{uuid.uuid4().hex[:12]}"
            cursor.execute("""
                INSERT INTO delivery_assignments
                (id, delivery_id, queue_entry_id, partner_id, offer_type, status, offered_at, expires_at, accepted_at, is_active_delivery_claim, is_active_partner_claim, created_at, updated_at)
                VALUES (%s, %s, 'ADMIN_REASSIGN', %s, 'REASSIGNMENT', 'ACCEPTED', %s, %s, %s, 1, 1, %s, %s)
            """, (asgn_id, id, new_pid, now_utc, now_utc + timedelta(days=1), now_utc, now_utc, now_utc))

            # 5. Insert audit log inside same transaction
            cursor.execute("""
                INSERT INTO delivery_status_history
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, %s, 'ASSIGNED', 'ADMIN', %s, %s, %s)
            """, (id, del_row.get("status"), admin["email"], reason, now_utc))

            conn.commit()
            return {
                "success": True,
                "deliveryId": id,
                "previousPartnerId": old_pid,
                "newPartnerId": new_pid,
                "status": "ASSIGNED",
            }
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during admin reassignment: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mock = from_database_mock_deliveries()
        if id not in d_mock:
            raise HTTPException(status_code=404, detail="Delivery job not found.")
        del_row = d_mock[id]
        old_pid = del_row.get("delivery_boy_id")

        if old_pid:
            partner_old = get_delivery_partner_by_id(old_pid)
            if partner_old:
                partner_old["is_busy"] = False

        partner_new = get_delivery_partner_by_id(new_pid)
        if partner_new.get("is_busy"):
            raise HTTPException(status_code=409, detail="New partner is currently busy.")
        partner_new["is_busy"] = True

        from_st = del_row.get("status")
        del_row["delivery_boy_id"] = new_pid
        del_row["delivery_boy_name"] = new_p_name
        del_row["delivery_boy_phone"] = new_p_phone
        del_row["status"] = "ASSIGNED"
        del_row["assigned_at"] = now_utc.isoformat()

        MOCK_STATUS_HISTORY.append({
            "delivery_id": id,
            "from_status": from_st,
            "to_status": "ASSIGNED",
            "actor_type": "ADMIN",
            "actor_id": admin["email"],
            "reason": reason,
            "created_at": now_utc,
        })
        return {
            "success": True,
            "deliveryId": id,
            "previousPartnerId": old_pid,
            "newPartnerId": new_pid,
            "status": "ASSIGNED",
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 5. CANCEL JOB (SUPERADMIN ONLY)
# ==============================================================================

@delivery_admin_dispatch_router.post("/jobs/{id}/cancel")
def admin_cancel_job(
    id: str,
    payload: Optional[AdminCancelDeliveryJobPayload] = None,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Administrative cancellation of a delivery job.
    SUPERADMIN ONLY. Requires non-empty reason.
    Releases assigned partner (is_busy = 0) and cancels queue entry atomically.
    """
    admin_role = str(admin.get("role") or "").strip().lower()
    if admin_role != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Superadmin access required for job cancellation.",
        )

    reason = (payload.reason if payload else "").strip() if payload and payload.reason else ""
    if not reason:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancellation reason is required and cannot be empty.",
        )

    now_utc = get_utc_now()

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM deliveries WHERE id = %s FOR UPDATE", (id,))
            del_row = cursor.fetchone()
            if not del_row:
                raise HTTPException(status_code=404, detail="Delivery job not found.")

            curr_status = str(del_row.get("status") or "").upper()
            if curr_status in ("DELIVERED", "COMPLETED", "RETURN_COMPLETED"):
                raise HTTPException(status_code=400, detail="Cannot cancel an already completed delivery.")

            assigned_pid = del_row.get("delivery_boy_id")

            # 1. Update delivery status
            cursor.execute("""
                UPDATE deliveries
                SET status = 'CANCELLED', cancellation_reason = %s, updated_at = %s
                WHERE id = %s
            """, (reason, now_utc.isoformat(), id))

            # 2. Release partner if assigned
            if assigned_pid:
                cursor.execute(
                    "UPDATE delivery_partners SET is_busy = 0, updated_at = %s WHERE id = %s",
                    (now_utc.isoformat(), assigned_pid),
                )
                cursor.execute(
                    "UPDATE delivery_assignments SET is_active_delivery_claim = NULL, is_active_partner_claim = NULL WHERE delivery_id = %s",
                    (id,),
                )

            # 3. Cancel queue entry
            cursor.execute(
                "UPDATE delivery_dispatch_queue SET status = 'CANCELLED', updated_at = %s WHERE delivery_id = %s",
                (now_utc, id),
            )

            # 4. Insert audit log inside same transaction
            cursor.execute("""
                INSERT INTO delivery_status_history
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, %s, 'CANCELLED', 'ADMIN', %s, %s, %s)
            """, (id, curr_status, admin["email"], reason, now_utc))

            conn.commit()
            return {"success": True, "deliveryId": id, "status": "CANCELLED", "reason": reason}
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during admin cancellation: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        d_mock = from_database_mock_deliveries()
        if id not in d_mock:
            raise HTTPException(status_code=404, detail="Delivery job not found.")
        del_row = d_mock[id]
        curr_status = str(del_row.get("status") or "").upper()
        if curr_status in ("DELIVERED", "COMPLETED", "RETURN_COMPLETED"):
            raise HTTPException(status_code=400, detail="Cannot cancel an already completed delivery.")

        assigned_pid = del_row.get("delivery_boy_id")
        if assigned_pid:
            partner = get_delivery_partner_by_id(assigned_pid)
            if partner:
                partner["is_busy"] = False

        del_row["status"] = "CANCELLED"
        del_row["cancellation_reason"] = reason
        del_row["updated_at"] = now_utc.isoformat()

        for q in MOCK_DISPATCH_QUEUE.values():
            if q.get("delivery_id") == id:
                q["status"] = "CANCELLED"

        MOCK_STATUS_HISTORY.append({
            "delivery_id": id,
            "from_status": curr_status,
            "to_status": "CANCELLED",
            "actor_type": "ADMIN",
            "actor_id": admin["email"],
            "reason": reason,
            "created_at": now_utc,
        })
        return {"success": True, "deliveryId": id, "status": "CANCELLED", "reason": reason}

    raise HTTPException(status_code=503, detail="Database connection unavailable.")
