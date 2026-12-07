"""
Payent Delivery Partner — Phase 3B Dispatch Queue & Lifecycle Service
Authoritative business logic for:
- Dispatch queue scheduling (120-minute advance window)
- Candidate partner broadcast selection
- Atomic conditional assignment acceptance (race-condition proof)
- Rejection tracking & 15-minute cooldown enforcement
- Multi-layer delivery state machine & step progression
- Return delivery creation & independent leg management
- Multi-tenant idempotency protection
"""

import os
import uuid
import json
import secrets
import hashlib
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple, Callable

from fastapi import HTTPException, status

from database import (
    get_db_connection,
    execute_query,
    fetch_one,
    fetch_all,
    _extract_order_interval,
    get_delivery,
    get_delivery_by_booking,
    IS_PRODUCTION,
)
from delivery_database import (
    get_delivery_partner_by_id,
    get_partner_kyc,
    get_partner_credentials,
    check_delivery_partner_eligibility,
    is_mock_allowed,
    MOCK_DELIVERY_PARTNERS,
)

logger = logging.getLogger("payent.delivery_dispatch")

# In-memory mock storage for testing & degraded connectivity
MOCK_DISPATCH_QUEUE: Dict[str, Dict[str, Any]] = {}
MOCK_ASSIGNMENTS: Dict[str, Dict[str, Any]] = {}
MOCK_STATUS_HISTORY: List[Dict[str, Any]] = []
MOCK_IDEMPOTENCY_KEYS: Dict[str, Dict[str, Any]] = {}

def get_utc_now() -> datetime:
    """Returns timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)

def get_utc_now_iso() -> str:
    """Returns ISO-8601 UTC formatted string with Z suffix."""
    return get_utc_now().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

def parse_iso_datetime(dt_str: Optional[str]) -> Optional[datetime]:
    """Safely parses ISO datetime string into timezone-aware UTC datetime."""
    if not dt_str:
        return None
    try:
        clean = dt_str.replace("Z", "+00:00")
        dt_val = datetime.fromisoformat(clean)
        if dt_val.tzinfo is None:
            dt_val = dt_val.replace(tzinfo=timezone.utc)
        return dt_val.astimezone(timezone.utc)
    except Exception:
        return None


# ==============================================================================
# 1. IDEMPOTENCY ENGINE
# ==============================================================================

def execute_with_idempotency(
    actor_id: str,
    actor_role: str,
    endpoint: str,
    idempotency_key: Optional[str],
    request_payload: Dict[str, Any],
    operation_fn: Callable[[], Tuple[int, Dict[str, Any]]]
) -> Dict[str, Any]:
    """
    Enforces actor-scoped idempotency for mutating operations.
    Scope: (actor_id, actor_role, endpoint, idempotency_key).
    Returns cached response on replay or executes operation safely.
    """
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Header 'Idempotency-Key' is required for this operation."
        )

    clean_key = idempotency_key.strip()
    norm_payload_str = json.dumps(request_payload or {}, sort_keys=True, default=str)
    req_hash = hashlib.sha256(norm_payload_str.encode("utf-8")).hexdigest()
    now_utc = get_utc_now()
    expires_at = now_utc + timedelta(hours=24)

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # 1. Check existing key
                cursor.execute("""
                    SELECT * FROM delivery_idempotency_keys 
                    WHERE actor_id = %s AND actor_role = %s AND endpoint = %s AND idempotency_key = %s
                """, (actor_id, actor_role, endpoint, clean_key))
                existing = cursor.fetchone()

                if existing:
                    status_val = existing.get("processing_status")
                    stored_hash = existing.get("request_hash")

                    if status_val == "COMPLETED":
                        if stored_hash != req_hash:
                            raise HTTPException(
                                status_code=status.HTTP_409_CONFLICT,
                                detail="Idempotency key reused with a different request payload."
                            )
                        raw_body = existing.get("response_body")
                        body = json.loads(raw_body) if isinstance(raw_body, str) else (raw_body or {})
                        return body

                    if status_val == "PROCESSING":
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="A request with this idempotency key is currently processing. Please retry shortly."
                        )

                # 2. Insert key in PROCESSING state
                record_id = f"idemp-{uuid.uuid4().hex[:16]}"
                cursor.execute("""
                    INSERT INTO delivery_idempotency_keys 
                    (id, idempotency_key, actor_id, actor_role, endpoint, request_hash, processing_status, created_at, expires_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'PROCESSING', %s, %s)
                """, (record_id, clean_key, actor_id, actor_role, endpoint, req_hash, now_utc, expires_at))
                conn.commit()

        except HTTPException:
            raise
        except Exception as e:
            err_str = str(e)
            if "1146" in err_str or "doesn't exist" in err_str.lower():
                try:
                    from delivery_database import init_delivery_tables
                    init_delivery_tables()
                    with conn.cursor() as cursor:
                        record_id = f"idemp-{uuid.uuid4().hex[:16]}"
                        cursor.execute("""
                            INSERT INTO delivery_idempotency_keys 
                            (id, idempotency_key, actor_id, actor_role, endpoint, request_hash, processing_status, created_at, expires_at)
                            VALUES (%s, %s, %s, %s, %s, %s, 'PROCESSING', %s, %s)
                        """, (record_id, clean_key, actor_id, actor_role, endpoint, req_hash, now_utc, expires_at))
                        conn.commit()
                except Exception as retry_err:
                    logger.warning(f"Idempotency store retry failed: {retry_err}")
                    if not is_mock_allowed():
                        raise HTTPException(status_code=500, detail="IDEMPOTENCY_STORAGE_ERROR")
            else:
                logger.warning(f"Idempotency store check failed: {e}")
                if not is_mock_allowed():
                    raise HTTPException(status_code=500, detail="IDEMPOTENCY_STORAGE_ERROR")
        finally:
            try:
                conn.close()
            except Exception:
                pass

    elif is_mock_allowed():
        mock_lookup_key = f"{actor_id}:{actor_role}:{endpoint}:{clean_key}"
        existing = MOCK_IDEMPOTENCY_KEYS.get(mock_lookup_key)
        if existing:
            if existing.get("processing_status") == "COMPLETED":
                if existing.get("request_hash") != req_hash:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key reused with a different request payload."
                    )
                return existing.get("response_body") or {}
            elif existing.get("processing_status") == "PROCESSING":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A request with this idempotency key is currently processing. Please retry shortly."
                )
        MOCK_IDEMPOTENCY_KEYS[mock_lookup_key] = {
            "id": f"idemp-{uuid.uuid4().hex[:16]}",
            "actor_id": actor_id,
            "actor_role": actor_role,
            "endpoint": endpoint,
            "idempotency_key": clean_key,
            "request_hash": req_hash,
            "processing_status": "PROCESSING",
            "created_at": now_utc,
            "expires_at": expires_at,
        }

    # Execute operation
    try:
        code, body = operation_fn()
    except Exception as op_err:
        # Clear or mark FAILED
        conn_err = get_db_connection()
        if conn_err:
            try:
                with conn_err.cursor() as cursor:
                    cursor.execute("""
                        UPDATE delivery_idempotency_keys 
                        SET processing_status = 'FAILED' 
                        WHERE actor_id = %s AND actor_role = %s AND endpoint = %s AND idempotency_key = %s
                    """, (actor_id, actor_role, endpoint, clean_key))
                    conn_err.commit()
            except Exception:
                pass
            finally:
                conn_err.close()
        elif is_mock_allowed():
            mock_lookup_key = f"{actor_id}:{actor_role}:{endpoint}:{clean_key}"
            if mock_lookup_key in MOCK_IDEMPOTENCY_KEYS:
                MOCK_IDEMPOTENCY_KEYS[mock_lookup_key]["processing_status"] = "FAILED"
        raise op_err

    # Mark COMPLETED with cached response
    conn_done = get_db_connection()
    if conn_done:
        try:
            with conn_done.cursor() as cursor:
                cursor.execute("""
                    UPDATE delivery_idempotency_keys 
                    SET processing_status = 'COMPLETED', response_code = %s, response_body = %s 
                    WHERE actor_id = %s AND actor_role = %s AND endpoint = %s AND idempotency_key = %s
                """, (code, json.dumps(body), actor_id, actor_role, endpoint, clean_key))
                conn_done.commit()
        except Exception as e:
            logger.warning(f"Failed to record idempotency completion: {e}")
        finally:
            conn_done.close()
    elif is_mock_allowed():
        mock_lookup_key = f"{actor_id}:{actor_role}:{endpoint}:{clean_key}"
        if mock_lookup_key in MOCK_IDEMPOTENCY_KEYS:
            MOCK_IDEMPOTENCY_KEYS[mock_lookup_key]["processing_status"] = "COMPLETED"
            MOCK_IDEMPOTENCY_KEYS[mock_lookup_key]["response_code"] = code
            MOCK_IDEMPOTENCY_KEYS[mock_lookup_key]["response_body"] = body

    return body


# ==============================================================================
# 2. DISPATCH QUEUE SCHEDULER & ENQUEUING
# ==============================================================================

def calculate_dispatch_schedule_time(order: Dict[str, Any]) -> datetime:
    """
    Implements approved Policy 3.3:
    dispatch_time = max(current_UTC_time, rental_start_time - 120 minutes)
    """
    now_utc = get_utc_now()
    raw_s = order.get("start_datetime") or order.get("startDatetime")
    if raw_s:
        parsed = parse_iso_datetime(str(raw_s))
        if parsed:
            lead_time = parsed - timedelta(minutes=120)
            return max(now_utc, lead_time)

    s_dt, _ = _extract_order_interval(order)
    if s_dt:
        lead_time = s_dt - timedelta(minutes=120)
        return max(now_utc, lead_time)

    return now_utc


def enqueue_order_for_dispatch(order_id: str) -> Optional[Dict[str, Any]]:
    """
    Evaluates order qualification and enqueues into delivery_dispatch_queue.
    Guarantees idempotency: multiple calls will not create duplicate queue entries.
    """
    order = fetch_one("SELECT * FROM orders WHERE id = %s", (order_id,))
    if not order and is_mock_allowed():
        from database import MOCK_ORDERS
        order = MOCK_ORDERS.get(order_id)

    if not order:
        logger.warning(f"Order #{order_id} not found for dispatch evaluation.")
        return None

    # Gate 1: delivery_method must be 'delivery'
    delivery_method = str(order.get("delivery_method") or "delivery").lower().strip()
    if delivery_method != "delivery":
        logger.info(f"Order #{order_id} has delivery_method='{delivery_method}'. Bypassing dispatch queue.")
        return None

    # Gate 2: payment_status must not be failed/refunded/cancelled
    payment_status = str(order.get("payment_status") or "").lower().strip()
    if payment_status in ("failed", "refunded", "cancelled", "canceled"):
        logger.info(f"Order #{order_id} payment_status='{payment_status}'. Not eligible for dispatch.")
        return None

    # Gate 3: Order status must be pending, confirmed, or ready
    ord_status = str(order.get("status") or "").lower().strip()
    if ord_status not in ("pending", "accepted", "confirmed", "ready_for_pickup", "active", "security_pending", "order_confirmed"):
        logger.info(f"Order #{order_id} status='{ord_status}' not eligible for delivery dispatch.")
        return None

    # Resolve master delivery record
    from database import get_or_create_delivery
    delivery = get_or_create_delivery(order_id, order.get("user_email") or "")
    delivery_id = delivery["id"]

    # Dispatch immediately when booked/accepted so online partners see it on Orders screen
    now_utc = get_utc_now()
    scheduled_dispatch_at = now_utc
    queue_id = f"DQ-{uuid.uuid4().hex[:12]}"
    service_area = str(order.get("city") or delivery.get("service_area_id") or "DEFAULT").upper()

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # Check existing queue entry for this delivery
                cursor.execute("""
                    SELECT * FROM delivery_dispatch_queue 
                    WHERE delivery_id = %s AND status IN ('QUEUED', 'SEARCHING', 'CLAIMED')
                """, (delivery_id,))
                existing_q = cursor.fetchone()
                if existing_q:
                    return existing_q

                cursor.execute("""
                    INSERT INTO delivery_dispatch_queue 
                    (id, delivery_id, booking_id, service_area_id, dispatch_mode, priority_score, scheduled_dispatch_at, status, current_round, max_rounds, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, 'BROADCAST', 100, %s, 'QUEUED', 1, 3, %s, %s)
                """, (queue_id, delivery_id, order_id, service_area, scheduled_dispatch_at, now_utc, now_utc))
                conn.commit()

                # Update deliveries status to DISPATCH_QUEUED if PENDING and ensure 4-digit PINs
                p_pin = delivery.get("pickup_pin") or f"{secrets.randbelow(9000) + 1000}"
                d_pin = delivery.get("dropoff_pin") or f"{secrets.randbelow(9000) + 1000}"
                cursor.execute("""
                    UPDATE deliveries 
                    SET status = 'DISPATCH_QUEUED',
                        service_area_id = %s,
                        pickup_pin = COALESCE(pickup_pin, %s),
                        dropoff_pin = COALESCE(dropoff_pin, %s),
                        updated_at = %s 
                    WHERE id = %s AND status IN ('PENDING', 'WAITING_FOR_DELIVERY_BOY')
                """, (service_area, p_pin, d_pin, now_utc.isoformat(), delivery_id))
                conn.commit()

                cursor.execute("SELECT * FROM delivery_dispatch_queue WHERE id = %s", (queue_id,))
                q_row = cursor.fetchone()
        except Exception as e:
            logger.error(f"Error enqueuing order #{order_id}: {e}")
            q_row = None
        finally:
            conn.close()
        if q_row:
            try:
                process_due_dispatch_queue()
            except Exception:
                pass
            return q_row

    if is_mock_allowed():
        for q in MOCK_DISPATCH_QUEUE.values():
            if q.get("delivery_id") == delivery_id and q.get("status") in ("QUEUED", "SEARCHING", "CLAIMED"):
                return q

        entry = {
            "id": queue_id,
            "delivery_id": delivery_id,
            "booking_id": order_id,
            "service_area_id": service_area,
            "dispatch_mode": "BROADCAST",
            "priority_score": 100,
            "scheduled_dispatch_at": scheduled_dispatch_at,
            "status": "QUEUED",
            "current_round": 1,
            "max_rounds": 3,
            "broadcast_radius_km": 10.0,
            "created_at": now_utc,
            "updated_at": now_utc,
        }
        MOCK_DISPATCH_QUEUE[queue_id] = entry
        if delivery_id in from_database_mock_deliveries():
            from_database_mock_deliveries()[delivery_id]["status"] = "DISPATCH_QUEUED"
        return entry

    return None


def from_database_mock_deliveries():
    from database import MOCK_DELIVERIES
    return MOCK_DELIVERIES


# ==============================================================================
# 3. CANDIDATE SELECTION & BROADCAST OFFER EMISSION
# ==============================================================================

def get_eligible_candidates(service_area_id: str = "DEFAULT") -> List[Dict[str, Any]]:
    """
    Returns verified, active, online, unbusy delivery partners not in cooldown.
    """
    now_utc = get_utc_now()
    candidates = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT p.* 
                    FROM delivery_partners p
                    LEFT JOIN delivery_partner_kyc k ON p.id = k.partner_id
                    WHERE p.status = 'ACTIVE' 
                      AND p.is_online = 1 
                      AND p.is_busy = 0
                      AND (k.status IS NULL OR k.status = 'APPROVED')
                      AND (p.cooldown_until IS NULL OR p.cooldown_until <= %s)
                    LIMIT 20
                """, (now_utc,))
                rows = cursor.fetchall()
                candidates = rows or []
        except Exception as e:
            logger.warning(f"DB candidate fetch error: {e}")
        finally:
            conn.close()

    if not candidates and is_mock_allowed():
        for p in MOCK_DELIVERY_PARTNERS.values():
            if not p.get("is_online") or p.get("is_busy"):
                continue
            if p.get("status") != "ACTIVE":
                continue
            # Check cooldown
            cd = p.get("cooldown_until")
            if cd:
                cd_dt = cd if isinstance(cd, datetime) else parse_iso_datetime(str(cd))
                if cd_dt and cd_dt > now_utc:
                    continue
            candidates.append(p)

    return candidates


def process_due_dispatch_queue() -> List[Dict[str, Any]]:
    """
    Polls scheduled dispatch queue jobs whose scheduled_dispatch_at <= now,
    finds eligible candidates, and emits 60-second broadcast offers.
    """
    now_utc = get_utc_now()
    emitted_offers = []

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT q.* FROM delivery_dispatch_queue q
                    JOIN deliveries d ON q.delivery_id = d.id
                    LEFT JOIN orders o ON d.booking_id = o.id
                    WHERE d.delivery_boy_id IS NULL
                      AND d.status IN ('PENDING', 'DISPATCH_QUEUED', 'WAITING_FOR_DELIVERY_BOY', 'RETURN_PENDING')
                      AND (o.status IS NULL OR LOWER(o.status) NOT IN ('cancelled', 'canceled', 'rejected', 'declined', 'completed'))
                      AND (
                        (q.status = 'QUEUED' AND q.scheduled_dispatch_at <= %s)
                        OR (
                            q.status = 'SEARCHING'
                            AND NOT EXISTS (
                                SELECT 1 FROM delivery_assignments a
                                WHERE a.queue_entry_id = q.id AND a.status IN ('OFFERED', 'ACCEPTED') AND a.expires_at > %s
                            )
                        )
                      )
                    ORDER BY q.priority_score DESC, q.scheduled_dispatch_at ASC
                    LIMIT 10
                """, (now_utc, now_utc))
                due_jobs = cursor.fetchall() or []

                for job in due_jobs:
                    qid = job["id"]
                    del_id = job["delivery_id"]
                    area_id = job.get("service_area_id") or "DEFAULT"
                    round_num = (job.get("current_round") or 1) + (1 if job.get("status") == "SEARCHING" else 0)

                    candidates = get_eligible_candidates(area_id)
                    if not candidates:
                        logger.info(f"No eligible partners currently available for Queue Job #{qid}.")
                        continue

                    # Transition queue entry to SEARCHING
                    cursor.execute("""
                        UPDATE delivery_dispatch_queue 
                        SET status = 'SEARCHING', current_round = %s, dispatched_at = %s, updated_at = %s 
                        WHERE id = %s AND status IN ('QUEUED', 'SEARCHING')
                    """, (round_num, now_utc, now_utc, qid))

                    expires_at = now_utc + timedelta(seconds=60)
                    for cand in candidates:
                        pid = cand["id"]
                        asgn_id = f"ASN-{uuid.uuid4().hex[:12]}"
                        cursor.execute("""
                            INSERT INTO delivery_assignments 
                            (id, delivery_id, queue_entry_id, round_number, partner_id, offer_type, status, offered_at, expires_at, created_at, updated_at)
                            VALUES (%s, %s, %s, %s, %s, 'BROADCAST', 'OFFERED', %s, %s, %s, %s)
                        """, (asgn_id, del_id, qid, round_num, pid, now_utc, expires_at, now_utc, now_utc))
                        emitted_offers.append({"assignment_id": asgn_id, "partner_id": pid, "delivery_id": del_id})

                conn.commit()
        except Exception as e:
            logger.error(f"Error processing due dispatch queue: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        for q in list(MOCK_DISPATCH_QUEUE.values()):
            sched = q.get("scheduled_dispatch_at")
            sched_dt = sched if isinstance(sched, datetime) else parse_iso_datetime(str(sched))
            if q.get("status") == "QUEUED" and sched_dt and sched_dt <= now_utc:
                candidates = get_eligible_candidates(q.get("service_area_id", "DEFAULT"))
                if not candidates:
                    continue
                q["status"] = "SEARCHING"
                q["dispatched_at"] = now_utc
                q["updated_at"] = now_utc
                expires_at = now_utc + timedelta(seconds=60)
                for cand in candidates:
                    asgn_id = f"ASN-{uuid.uuid4().hex[:12]}"
                    offer = {
                        "id": asgn_id,
                        "delivery_id": q["delivery_id"],
                        "queue_entry_id": q["id"],
                        "round_number": q.get("current_round", 1),
                        "partner_id": cand["id"],
                        "offer_type": "BROADCAST",
                        "status": "OFFERED",
                        "offered_at": now_utc,
                        "expires_at": expires_at,
                        "is_active_delivery_claim": None,
                        "is_active_partner_claim": None,
                        "created_at": now_utc,
                        "updated_at": now_utc,
                    }
                    MOCK_ASSIGNMENTS[asgn_id] = offer
                    emitted_offers.append({"assignment_id": asgn_id, "partner_id": cand["id"], "delivery_id": q["delivery_id"]})

    if emitted_offers:
        try:
            from delivery_partner_router import notify_partner_orders_ws_safe
            for offer in emitted_offers:
                notify_partner_orders_ws_safe(
                    offer["partner_id"],
                    "new_assignment",
                    {
                        "assignmentId": offer["assignment_id"],
                        "deliveryId": offer["delivery_id"],
                    },
                )
        except Exception:
            pass

    return emitted_offers


def expire_stale_offers() -> int:
    """
    Expires offers where expires_at <= NOW() and status = 'OFFERED'.
    Promotes round or marks queue EXHAUSTED if all round offers expire.
    """
    now_utc = get_utc_now()
    count = 0

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("""
                    UPDATE delivery_assignments 
                    SET status = 'EXPIRED', updated_at = %s 
                    WHERE status = 'OFFERED' AND expires_at <= %s
                """, (now_utc, now_utc))
                count = cursor.rowcount or 0
                conn.commit()
        except Exception as e:
            logger.warning(f"Error expiring stale offers: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        for asgn in MOCK_ASSIGNMENTS.values():
            if asgn.get("status") == "OFFERED":
                exp = asgn.get("expires_at")
                exp_dt = exp if isinstance(exp, datetime) else parse_iso_datetime(str(exp))
                if exp_dt and exp_dt <= now_utc:
                    asgn["status"] = "EXPIRED"
                    asgn["updated_at"] = now_utc
                    count += 1

    return count


# ==============================================================================
# 4. ATOMIC ASSIGNMENT ACCEPTANCE & REJECTION
# ==============================================================================

def atomic_accept_assignment(assignment_id: str, partner_id: str) -> Dict[str, Any]:
    """
    Authoritative single-transaction atomic claim.
    Enforces dual active integrity, rowcount detection, and zero-leak rollback.
    """
    now_utc = get_utc_now()

    # Pre-verification 1: Partner eligibility
    is_eligible, reason, partner_rec = check_delivery_partner_eligibility(partner_id)
    if not is_eligible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Partner ineligible to accept assignments: {reason}"
        )

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()

            # Step 1: Partner must still be active, online, not busy, and not in cooldown
            cursor.execute("""
                UPDATE delivery_partners
                SET is_busy = 1, consecutive_rejections = 0, cooldown_until = NULL, updated_at = %s
                WHERE id = %s 
                  AND status = 'ACTIVE' 
                  AND is_online = 1 
                  AND is_busy = 0
                  AND (cooldown_until IS NULL OR cooldown_until <= %s)
            """, (now_utc.isoformat(), partner_id, now_utc))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="PARTNER_NOT_ELIGIBLE_BUSY_OR_COOLING_DOWN"
                )

            # Step 2: Atomic conditional update on the assignment
            cursor.execute("""
                UPDATE delivery_assignments
                SET status = 'ACCEPTED', accepted_at = %s,
                    is_active_delivery_claim = 1, is_active_partner_claim = 1,
                    updated_at = %s
                WHERE id = %s 
                  AND partner_id = %s 
                  AND status = 'OFFERED' 
                  AND expires_at > %s
            """, (now_utc, now_utc, assignment_id, partner_id, now_utc))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED"
                )

            # Retrieve assignment metadata
            cursor.execute("SELECT * FROM delivery_assignments WHERE id = %s", (assignment_id,))
            asgn_row = cursor.fetchone()
            delivery_id = asgn_row["delivery_id"]
            queue_entry_id = asgn_row["queue_entry_id"]

            partner_name = partner_rec.get("name") or "Express Rider"
            partner_phone = partner_rec.get("phone") or ""

            # Step 3: Bind master deliveries table
            cursor.execute("SELECT delivery_type, booking_id FROM deliveries WHERE id = %s", (delivery_id,))
            del_meta = cursor.fetchone() or {}
            del_type = str(del_meta.get("delivery_type") or "OUTBOUND").upper()
            assigned_status = "RETURN_ASSIGNED" if del_type == "RETURN" else "ASSIGNED"

            cursor.execute("""
                UPDATE deliveries
                SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s,
                    status = %s, assigned_at = %s, updated_at = %s
                WHERE id = %s AND (delivery_boy_id IS NULL OR status IN ('PENDING', 'DISPATCH_QUEUED', 'WAITING_FOR_DELIVERY_BOY', 'RETURN_PENDING'))
            """, (partner_id, partner_name, partner_phone, assigned_status, now_utc.isoformat(), now_utc.isoformat(), delivery_id))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="DELIVERY_ALREADY_CLAIMED_BY_ANOTHER_PARTNER"
                )

            # Sync assigned partner to orders table for Live Rental Queue visibility
            booking_id = del_meta.get("booking_id")
            if booking_id:
                try:
                    cursor.execute("""
                        UPDATE orders
                        SET delivery_boy_id = %s, delivery_boy_name = %s, delivery_boy_phone = %s
                        WHERE id = %s
                    """, (partner_id, partner_name, partner_phone, booking_id))
                except Exception:
                    pass

            # Step 4: Resolve queue entry
            cursor.execute("""
                UPDATE delivery_dispatch_queue
                SET status = 'CLAIMED', claimed_at = %s, updated_at = %s
                WHERE id = %s AND status IN ('QUEUED', 'SEARCHING')
            """, (now_utc, now_utc, queue_entry_id))

            # Step 5: Cancel all concurrent losing broadcast offers for this delivery
            cursor.execute("""
                UPDATE delivery_assignments
                SET status = 'CANCELLED', updated_at = %s
                WHERE delivery_id = %s AND id != %s AND status = 'OFFERED'
            """, (now_utc, delivery_id, assignment_id))

            # Step 6: Insert audit log event
            cursor.execute("""
                INSERT INTO delivery_status_history
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, created_at)
                VALUES (%s, 'DISPATCH_QUEUED', %s, 'PARTNER', %s, 'Broadcast offer accepted', %s)
            """, (delivery_id, assigned_status, partner_id, now_utc))

            conn.commit()

            try:
                from database import broadcast_admin_event_safe
                broadcast_admin_event_safe("delivery.updated", {
                    "deliveryId": delivery_id,
                    "bookingId": booking_id,
                    "status": assigned_status,
                    "partnerId": partner_id,
                    "partnerName": partner_name,
                })
            except Exception:
                pass

            return {
                "success": True,
                "message": "Assignment successfully accepted.",
                "assignmentId": assignment_id,
                "deliveryId": delivery_id,
                "status": assigned_status,
                "assignedAt": now_utc.isoformat()
            }

        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            logger.error(f"Atomic acceptance exception: {e}")
            if "Duplicate entry" in str(e) or "1062" in str(e):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="CONCURRENCY_CONFLICT: Active delivery or active partner limit reached."
                )
            raise HTTPException(status_code=500, detail=f"DATABASE_TRANSACTION_FAILED: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        # In-memory atomic simulation
        asgn = MOCK_ASSIGNMENTS.get(assignment_id)
        if not asgn:
            raise HTTPException(status_code=404, detail="Assignment not found.")

        if asgn.get("partner_id") != partner_id:
            raise HTTPException(status_code=403, detail="Forbidden. Assignment belongs to another partner.")

        if asgn.get("status") != "OFFERED":
            raise HTTPException(status_code=409, detail="ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED")

        exp = asgn.get("expires_at")
        exp_dt = exp if isinstance(exp, datetime) else parse_iso_datetime(str(exp))
        if exp_dt and exp_dt <= now_utc:
            asgn["status"] = "EXPIRED"
            raise HTTPException(status_code=409, detail="ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED")

        # Check partner active delivery limit
        partner = MOCK_DELIVERY_PARTNERS.get(partner_id, {})
        if partner.get("is_busy"):
            raise HTTPException(status_code=409, detail="PARTNER_NOT_ELIGIBLE_BUSY_OR_COOLING_DOWN")

        cd = partner.get("cooldown_until")
        if cd:
            cd_dt = cd if isinstance(cd, datetime) else parse_iso_datetime(str(cd))
            if cd_dt and cd_dt > now_utc:
                raise HTTPException(status_code=409, detail="PARTNER_IN_REJECTION_COOLDOWN")

        del_id = asgn["delivery_id"]
        # Check if delivery already has an active claim
        for a in MOCK_ASSIGNMENTS.values():
            if a.get("delivery_id") == del_id and a.get("status") == "ACCEPTED":
                raise HTTPException(status_code=409, detail="DELIVERY_ALREADY_CLAIMED_BY_ANOTHER_PARTNER")

        # Execute in-memory updates
        partner["is_busy"] = True
        partner["consecutive_rejections"] = 0
        partner["cooldown_until"] = None
        asgn["status"] = "ACCEPTED"
        asgn["accepted_at"] = now_utc
        asgn["is_active_delivery_claim"] = 1
        asgn["is_active_partner_claim"] = 1

        # Cancel losing offers
        for other_id, other_a in MOCK_ASSIGNMENTS.items():
            if other_a.get("delivery_id") == del_id and other_id != assignment_id and other_a.get("status") == "OFFERED":
                other_a["status"] = "CANCELLED"

        # Update queue
        qid = asgn.get("queue_entry_id")
        if qid in MOCK_DISPATCH_QUEUE:
            MOCK_DISPATCH_QUEUE[qid]["status"] = "CLAIMED"
            MOCK_DISPATCH_QUEUE[qid]["claimed_at"] = now_utc

        # Update deliveries mock
        d_mock = from_database_mock_deliveries()
        if del_id in d_mock:
            d_mock[del_id]["delivery_boy_id"] = partner_id
            d_mock[del_id]["delivery_boy_name"] = partner.get("name") or "Express Rider"
            d_mock[del_id]["status"] = "ASSIGNED"
            d_mock[del_id]["assigned_at"] = now_utc.isoformat()

        MOCK_STATUS_HISTORY.append({
            "delivery_id": del_id,
            "from_status": "DISPATCH_QUEUED",
            "to_status": "ASSIGNED",
            "actor_type": "PARTNER",
            "actor_id": partner_id,
            "reason": "Broadcast offer accepted",
            "created_at": now_utc
        })

        return {
            "success": True,
            "message": "Assignment successfully accepted.",
            "assignmentId": assignment_id,
            "deliveryId": del_id,
            "status": "ASSIGNED",
            "assignedAt": now_utc.isoformat()
        }

    raise HTTPException(status_code=500, detail="DATABASE_UNAVAILABLE")


def record_partner_manual_rejection(assignment_id: str, partner_id: str, reason: Optional[str] = None) -> Dict[str, Any]:
    """
    Implements approved Policy 3.6:
    Explicit manual rejection increments counter. 3 consecutive rejections trigger 15-minute cooldown.
    """
    now_utc = get_utc_now()

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # 1. Update assignment to REJECTED if OFFERED
            cursor.execute("""
                UPDATE delivery_assignments 
                SET status = 'REJECTED', rejected_at = %s, rejection_reason = %s, updated_at = %s 
                WHERE id = %s AND partner_id = %s AND status = 'OFFERED'
            """, (now_utc, reason or "Manual rejection", now_utc, assignment_id, partner_id))
            if cursor.rowcount == 0:
                conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Assignment cannot be rejected (not in OFFERED status or does not belong to partner)."
                )

            # 2. Fetch partner rejection state
            cursor.execute("SELECT consecutive_rejections FROM delivery_partners WHERE id = %s", (partner_id,))
            p_row = cursor.fetchone() or {}
            curr_rejections = int(p_row.get("consecutive_rejections") or 0) + 1

            in_cooldown = False
            cooldown_until = None

            if curr_rejections >= 3:
                in_cooldown = True
                cooldown_until = now_utc + timedelta(minutes=15)
                cursor.execute("""
                    UPDATE delivery_partners 
                    SET consecutive_rejections = %s, cooldown_until = %s, updated_at = %s 
                    WHERE id = %s
                """, (curr_rejections, cooldown_until, now_utc.isoformat(), partner_id))
            else:
                cursor.execute("""
                    UPDATE delivery_partners 
                    SET consecutive_rejections = %s, updated_at = %s 
                    WHERE id = %s
                """, (curr_rejections, now_utc.isoformat(), partner_id))

            conn.commit()

            return {
                "success": True,
                "message": "Offer rejected.",
                "consecutiveRejections": curr_rejections,
                "inCooldown": in_cooldown,
                "cooldownUntil": cooldown_until.isoformat() if cooldown_until else None
            }
        except HTTPException:
            raise
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database error during rejection: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        asgn = MOCK_ASSIGNMENTS.get(assignment_id)
        if not asgn:
            raise HTTPException(status_code=404, detail="Assignment not found.")
        if asgn.get("partner_id") != partner_id:
            raise HTTPException(status_code=403, detail="Forbidden. Assignment does not belong to partner.")
        if asgn.get("status") != "OFFERED":
            raise HTTPException(status_code=400, detail="Assignment cannot be rejected (not in OFFERED status).")

        asgn["status"] = "REJECTED"
        asgn["rejected_at"] = now_utc
        asgn["rejection_reason"] = reason or "Manual rejection"

        partner = MOCK_DELIVERY_PARTNERS.get(partner_id, {})
        curr_rejections = int(partner.get("consecutive_rejections") or 0) + 1
        partner["consecutive_rejections"] = curr_rejections

        in_cooldown = False
        cooldown_until = None
        if curr_rejections >= 3:
            in_cooldown = True
            cooldown_until = now_utc + timedelta(minutes=15)
            partner["cooldown_until"] = cooldown_until

        return {
            "success": True,
            "message": "Offer rejected.",
            "consecutiveRejections": curr_rejections,
            "inCooldown": in_cooldown,
            "cooldownUntil": cooldown_until.isoformat() if cooldown_until else None
        }

    raise HTTPException(status_code=500, detail="DATABASE_UNAVAILABLE")


# ==============================================================================
# 5. DELIVERY STEP PROGRESSION & STATE MACHINE
# ==============================================================================

VALID_STEP_TRANSITIONS = {
    "ASSIGNED": ["LENDER_REACHED", "PICKUP_FAILED", "CANCELLED"],
    "LENDER_REACHED": ["ITEM_VERIFIED", "PICKUP_FAILED", "CANCELLED"],
    "PICKED_UP_FROM_VENDOR": ["ITEM_VERIFIED", "OUT_FOR_DELIVERY", "DELIVERY_FAILED", "CANCELLED"],
    "ITEM_VERIFIED": ["OUT_FOR_DELIVERY", "DELIVERY_FAILED", "CANCELLED"],
    "OUT_FOR_DELIVERY": ["CUSTOMER_REACHED", "DELIVERY_FAILED"],
    "CUSTOMER_REACHED": ["DELIVERED", "DELIVERY_FAILED"],
    "RENTER_VERIFIED": ["DELIVERED", "DELIVERY_FAILED"],
    # Return steps
    "RETURN_ASSIGNED": ["RETURN_PICKUP_REACHED", "RETURN_PICKUP_FAILED"],
    "RETURN_PICKUP_REACHED": ["RETURN_ITEM_VERIFIED", "RETURN_PICKUP_FAILED"],
    "RETURN_ITEM_VERIFIED": ["RETURN_IN_TRANSIT", "RETURN_FAILED"],
    "RETURN_IN_TRANSIT": ["RETURN_LENDER_REACHED", "RETURN_FAILED"],
    "RETURN_LENDER_REACHED": ["RETURN_COMPLETED", "RETURN_FAILED"],
}

TERMINAL_STATES = ["DELIVERED", "CANCELLED", "RETURN_COMPLETED"]

def _resolve_valid_handover_pins(delivery: Dict[str, Any]) -> Tuple[set, set]:
    """Resolves valid 4-digit pickup and drop-off PINs from delivery and rental_securities."""
    valid_pickup_pins = {str(delivery.get("pickup_pin") or "").strip()} - {""}
    valid_dropoff_pins = {str(delivery.get("dropoff_pin") or "").strip()} - {""}
    booking_id_for_pin = delivery.get("booking_id")
    if booking_id_for_pin:
        try:
            sec_row = fetch_one(
                "SELECT vendor_secret_pin, renter_secret_pin FROM rental_securities WHERE booking_id = %s LIMIT 1",
                (booking_id_for_pin,),
            )
            if sec_row:
                del_type = str(delivery.get("delivery_type") or "OUTBOUND").upper()
                v_pin = str(sec_row.get("vendor_secret_pin") or "").strip()
                r_pin = str(sec_row.get("renter_secret_pin") or "").strip()
                if del_type == "RETURN":
                    if r_pin:
                        valid_pickup_pins.add(r_pin)
                    if v_pin:
                        valid_dropoff_pins.add(v_pin)
                else:
                    if v_pin:
                        valid_pickup_pins.add(v_pin)
                    if r_pin:
                        valid_dropoff_pins.add(r_pin)
        except Exception:
            pass
    return valid_pickup_pins, valid_dropoff_pins


def verify_delivery_secret_pin(
    delivery_id: str,
    partner_id: str,
    step_action: str,
    pin: str,
) -> Dict[str, Any]:
    """Validates a 4-digit pickup or drop-off secret PIN without mutating delivery status."""
    clean_step = step_action.strip().upper()
    clean_pin = (pin or "").strip()
    if len(clean_pin) != 4 or not clean_pin.isdigit():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please enter a valid 4-digit Secret PIN.",
        )

    delivery = get_delivery(delivery_id)
    if not delivery and is_mock_allowed():
        delivery = from_database_mock_deliveries().get(delivery_id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    assigned_partner = delivery.get("delivery_boy_id")
    if not assigned_partner or assigned_partner != partner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You are not the assigned delivery partner for this delivery.",
        )

    valid_pickup_pins, valid_dropoff_pins = _resolve_valid_handover_pins(delivery)
    if clean_step in ("ITEM_VERIFIED", "RETURN_ITEM_VERIFIED"):
        if valid_pickup_pins and clean_pin not in valid_pickup_pins:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid 4-digit Secret PIN. Please verify the PIN with the lender.",
            )
    elif clean_step in ("DELIVERED", "RETURN_COMPLETED"):
        if valid_dropoff_pins and clean_pin not in valid_dropoff_pins:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid 4-digit Secret PIN. Please verify the PIN with the renter.",
            )

    return {"success": True, "message": "4-digit Secret PIN verified."}


def execute_delivery_step_progression(
    delivery_id: str,
    partner_id: str,
    step_action: str,
    notes: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    pin: Optional[str] = None,
    photos: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Validates sequential transition rules, enforces ownership, records status history,
    updates marketplace milestones, and releases partner upon terminal state.
    """
    now_utc = get_utc_now()
    clean_step = step_action.strip().upper()

    delivery = get_delivery(delivery_id)
    if not delivery and is_mock_allowed():
        delivery = from_database_mock_deliveries().get(delivery_id)

    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    # Ownership verification
    assigned_partner = delivery.get("delivery_boy_id")
    if not assigned_partner or assigned_partner != partner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You are not the assigned delivery partner for this delivery."
        )

    current_status = str(delivery.get("status") or "ASSIGNED").upper()
    allowed_next = VALID_STEP_TRANSITIONS.get(current_status, [])
    if clean_step not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid transition from '{current_status}' to '{clean_step}'. Allowed: {allowed_next}"
        )

    is_terminal = clean_step in TERMINAL_STATES

    # Server-side 4-digit PIN verification for pickup and drop-off handovers
    clean_pin = (pin or "").strip()
    if clean_step in ("ITEM_VERIFIED", "RETURN_ITEM_VERIFIED", "DELIVERED", "RETURN_COMPLETED"):
        valid_pickup_pins, valid_dropoff_pins = _resolve_valid_handover_pins(delivery)

        if clean_step in ("ITEM_VERIFIED", "RETURN_ITEM_VERIFIED"):
            if valid_pickup_pins and clean_pin not in valid_pickup_pins:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid 4-digit Pickup PIN. Please verify the PIN with the sender.",
                )
        elif clean_step in ("DELIVERED", "RETURN_COMPLETED"):
            if valid_dropoff_pins and clean_pin not in valid_dropoff_pins:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid 4-digit Drop-off PIN. Please verify the PIN with the receiver.",
                )

    photos_json = json.dumps(photos[:5]) if photos else None

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # 1. Update delivery status & optional photos/delivered_at
            pickup_photos_val = photos_json if clean_step in ("ITEM_VERIFIED", "RETURN_ITEM_VERIFIED") else None
            dropoff_photos_val = photos_json if clean_step in ("DELIVERED", "RETURN_COMPLETED") else None
            delivered_at_val = now_utc.isoformat() if clean_step in ("DELIVERED", "RETURN_COMPLETED") else None
            cursor.execute("""
                UPDATE deliveries 
                SET status = %s,
                    current_latitude = COALESCE(%s, current_latitude),
                    current_longitude = COALESCE(%s, current_longitude),
                    pickup_photos = COALESCE(%s, pickup_photos),
                    dropoff_photos = COALESCE(%s, dropoff_photos),
                    delivered_at = COALESCE(%s, delivered_at),
                    updated_at = %s 
                WHERE id = %s
            """, (clean_step, latitude, longitude, pickup_photos_val, dropoff_photos_val, delivered_at_val, now_utc.isoformat(), delivery_id))

            # 2. Release partner if terminal
            if is_terminal:
                cursor.execute("""
                    UPDATE delivery_partners 
                    SET is_busy = 0, total_deliveries_completed = total_deliveries_completed + 1, updated_at = %s 
                    WHERE id = %s
                """, (now_utc.isoformat(), partner_id))
                # Clear active claims
                cursor.execute("""
                    UPDATE delivery_assignments 
                    SET is_active_delivery_claim = NULL, is_active_partner_claim = NULL, updated_at = %s 
                    WHERE delivery_id = %s
                """, (now_utc, delivery_id))

            # 3. Insert audit log
            meta = json.dumps({"notes": notes, "latitude": latitude, "longitude": longitude})
            cursor.execute("""
                INSERT INTO delivery_status_history 
                (delivery_id, from_status, to_status, actor_type, actor_id, reason, metadata, created_at)
                VALUES (%s, %s, %s, 'PARTNER', %s, %s, %s, %s)
            """, (delivery_id, current_status, clean_step, partner_id, notes or "Step progression", meta, now_utc))

            conn.commit()
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Database update error: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        delivery["status"] = clean_step
        delivery["updated_at"] = now_utc.isoformat()
        if latitude:
            delivery["current_latitude"] = latitude
        if longitude:
            delivery["current_longitude"] = longitude

        if is_terminal:
            partner = MOCK_DELIVERY_PARTNERS.get(partner_id, {})
            partner["is_busy"] = False
            partner["total_deliveries_completed"] = int(partner.get("total_deliveries_completed") or 0) + 1
            for a in MOCK_ASSIGNMENTS.values():
                if a.get("delivery_id") == delivery_id:
                    a["is_active_delivery_claim"] = None
                    a["is_active_partner_claim"] = None

        MOCK_STATUS_HISTORY.append({
            "delivery_id": delivery_id,
            "from_status": current_status,
            "to_status": clean_step,
            "actor_type": "PARTNER",
            "actor_id": partner_id,
            "reason": notes or "Step progression",
            "metadata": {"notes": notes, "latitude": latitude, "longitude": longitude},
            "created_at": now_utc
        })
    else:
        raise HTTPException(status_code=503, detail="DATABASE_UNAVAILABLE")

    # Milestone mapping back to marketplace (Two-Way Sync to Live Rental Queue)
    booking_id = delivery.get("booking_id")
    if booking_id:
        from main import _execute_queue_milestone_transition
        from database import broadcast_admin_event_safe
        try:
            if clean_step == "DELIVERED":
                _execute_queue_milestone_transition(booking_id, "rental_in_progress", "delivery_system")
            elif clean_step == "RETURN_IN_TRANSIT":
                _execute_queue_milestone_transition(booking_id, "return_collected", "delivery_system")
            elif clean_step == "RETURN_COMPLETED":
                _execute_queue_milestone_transition(booking_id, "handed_back", "delivery_system")
        except Exception as ms_err:
            logger.warning(f"Marketplace milestone sync notice: {ms_err}")

        try:
            broadcast_admin_event_safe("delivery.updated", {
                "deliveryId": delivery_id,
                "bookingId": booking_id,
                "status": clean_step,
                "partnerId": partner_id,
            })
        except Exception:
            pass

    return {
        "success": True,
        "deliveryId": delivery_id,
        "previousStatus": current_status,
        "newStatus": clean_step,
        "isTerminal": is_terminal,
        "updatedAt": now_utc.isoformat()
    }


# ==============================================================================
# 6. RETURN DELIVERY CREATION
# ==============================================================================

def create_dedicated_return_delivery(booking_id: str) -> Dict[str, Any]:
    """
    Implements approved Policy 3.5:
    Generates a dedicated return delivery record (DEL-RET-XXXX) with reversed addresses.
    Never reopens the original outbound delivery record.
    """
    outbound = get_delivery_by_booking(booking_id)
    if not outbound and is_mock_allowed():
        for d in from_database_mock_deliveries().values():
            if d.get("booking_id") == booking_id and d.get("delivery_type", "OUTBOUND") == "OUTBOUND":
                outbound = d
                break

    if not outbound:
        raise HTTPException(status_code=404, detail="Outbound delivery not found for this booking.")

    outbound_status = str(outbound.get("status") or "").upper()
    if outbound_status not in ("DELIVERED", "RENTAL_IN_PROGRESS", "ACTIVE"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot initiate return delivery before outbound delivery is completed (current outbound status: {outbound_status})."
        )

    now_utc = get_utc_now()
    ret_del_id = f"del-ret-{uuid.uuid4().hex[:10]}"

    # Reversed addresses
    ret_pickup_address = outbound.get("delivery_address") or "Customer Location"
    ret_drop_address = outbound.get("pickup_address") or "Lender Hub"
    ret_pickup_lat = outbound.get("delivery_latitude")
    ret_pickup_lng = outbound.get("delivery_longitude")
    ret_drop_lat = outbound.get("pickup_latitude")
    ret_drop_lng = outbound.get("pickup_longitude")

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cursor:
                # Check duplicate return delivery
                cursor.execute("""
                    SELECT * FROM deliveries 
                    WHERE booking_id = %s AND delivery_type = 'RETURN'
                """, (booking_id,))
                existing_ret = cursor.fetchone()
                if existing_ret:
                    return existing_ret

                ret_pickup_pin = f"{secrets.randbelow(9000) + 1000}"
                ret_dropoff_pin = f"{secrets.randbelow(9000) + 1000}"
                cursor.execute("""
                    INSERT INTO deliveries 
                    (id, booking_id, delivery_type, parent_delivery_id, status, pickup_address, delivery_address,
                     current_latitude, current_longitude, delivery_latitude, delivery_longitude,
                     pickup_pin, dropoff_pin, created_at, updated_at)
                    VALUES (%s, %s, 'RETURN', %s, 'RETURN_PENDING', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (ret_del_id, booking_id, outbound["id"], ret_pickup_address, ret_drop_address,
                      ret_pickup_lat, ret_pickup_lng, ret_drop_lat, ret_drop_lng,
                      ret_pickup_pin, ret_dropoff_pin, now_utc.isoformat(), now_utc.isoformat()))
                conn.commit()

                # Insert into dispatch queue
                qid = f"DQ-{uuid.uuid4().hex[:12]}"
                cursor.execute("""
                    INSERT INTO delivery_dispatch_queue 
                    (id, delivery_id, booking_id, service_area_id, dispatch_mode, priority_score, scheduled_dispatch_at, status, current_round, max_rounds, created_at, updated_at)
                    VALUES (%s, %s, %s, 'DEFAULT', 'BROADCAST', 120, %s, 'QUEUED', 1, 3, %s, %s)
                """, (qid, ret_del_id, booking_id, now_utc, now_utc, now_utc))
                conn.commit()

                cursor.execute("SELECT * FROM deliveries WHERE id = %s", (ret_del_id,))
                ret_row = cursor.fetchone()
                try:
                    process_due_dispatch_queue()
                except Exception:
                    pass
                return ret_row
        except Exception as e:
            logger.error(f"Error creating return delivery: {e}")
            raise HTTPException(status_code=500, detail=f"Database error creating return delivery: {e}")
        finally:
            conn.close()

    elif is_mock_allowed():
        for d in from_database_mock_deliveries().values():
            if d.get("booking_id") == booking_id and d.get("delivery_type") == "RETURN":
                return d

        return_data = {
            "id": ret_del_id,
            "booking_id": booking_id,
            "delivery_type": "RETURN",
            "parent_delivery_id": outbound["id"],
            "status": "RETURN_PENDING",
            "pickup_address": ret_pickup_address,
            "delivery_address": ret_drop_address,
            "delivery_latitude": ret_drop_lat,
            "delivery_longitude": ret_drop_lng,
            "current_latitude": ret_pickup_lat,
            "current_longitude": ret_pickup_lng,
            "created_at": now_utc.isoformat(),
            "updated_at": now_utc.isoformat(),
        }
        from_database_mock_deliveries()[ret_del_id] = return_data

        qid = f"DQ-{uuid.uuid4().hex[:12]}"
        MOCK_DISPATCH_QUEUE[qid] = {
            "id": qid,
            "delivery_id": ret_del_id,
            "booking_id": booking_id,
            "service_area_id": "DEFAULT",
            "dispatch_mode": "BROADCAST",
            "priority_score": 120,
            "scheduled_dispatch_at": now_utc,
            "status": "QUEUED",
            "current_round": 1,
            "max_rounds": 3,
            "created_at": now_utc,
            "updated_at": now_utc,
        }
        return return_data

    raise HTTPException(status_code=500, detail="DATABASE_UNAVAILABLE")
