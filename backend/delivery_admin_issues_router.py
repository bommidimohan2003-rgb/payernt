"""
Payent Delivery Admin Agent Issues Router (Slice 3)
Provides administrative oversight, ticket inspection, messaging/reply,
status transitions, and assignment for delivery agent issues.

Prefix: /api/admin/delivery/issues
Endpoints:
- GET  / (list issues with filters, search, pagination)
- GET  /{id} (detailed thread, linked partner and delivery)
- POST /{id}/reply (admin response message, plain-text body, audit record)
- POST /{id}/status (status transition enforcement, resolved_at timestamps, audit record)
- POST /{id}/assign (assign admin, audit record)
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from database import get_db_connection
from delivery_database import (
    get_delivery_partner_by_id,
    is_mock_allowed,
    MOCK_DELIVERY_AGENT_ISSUES,
    MOCK_DELIVERY_AGENT_ISSUE_MESSAGES,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
from delivery_dispatch_service import from_database_mock_deliveries
from delivery_partner_router import get_current_admin_user

logger = logging.getLogger("payent.admin_issues")

delivery_admin_issues_router = APIRouter(
    prefix="/api/admin/delivery/issues",
    tags=["Admin Delivery Issues"],
)

VALID_STATUSES = {"OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED"}
VALID_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "URGENT"}
VALID_CATEGORIES = {
    "PAYMENT",
    "GEAR_DAMAGE",
    "APP_ISSUE",
    "CUSTOMER_DISPUTE",
    "ACCIDENT",
    "OTHER",
}

VALID_STATUS_TRANSITIONS = {
    "OPEN": {"IN_PROGRESS", "RESOLVED", "CLOSED"},
    "IN_PROGRESS": {"OPEN", "RESOLVED", "CLOSED"},
    "RESOLVED": {"OPEN", "IN_PROGRESS", "CLOSED"},
    "CLOSED": {"OPEN", "IN_PROGRESS"},
}


# ==============================================================================
# SCHEMAS
# ==============================================================================

class AdminIssueReplyPayload(BaseModel):
    body: str = Field(..., min_length=1, max_length=5000, description="Plain text reply content")


class AdminIssueStatusPayload(BaseModel):
    status: str = Field(..., description="Target issue status: OPEN, IN_PROGRESS, RESOLVED, CLOSED")
    reason: Optional[str] = Field(None, max_length=500, description="Optional audit reason")
    priority: Optional[str] = Field(None, description="Optional priority update: LOW, MEDIUM, HIGH, URGENT")


class AdminIssueAssignPayload(BaseModel):
    assigned_admin: Optional[str] = Field(None, alias="assignedAdmin", description="Admin email or None/empty to unassign")
    notes: Optional[str] = Field(None, max_length=500, description="Optional assignment notes")

    class Config:
        populate_by_name = True


# ==============================================================================
# HELPERS
# ==============================================================================

def get_utc_now() -> datetime:
    return datetime.now(timezone.utc)


def escape_like_wildcards(val: str) -> str:
    r"""Escapes SQL LIKE wildcard characters (_, %, \) to prevent wildcard injection."""
    return val.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def is_table_missing_error(exc: Exception) -> bool:
    """Detects if exception was caused by missing agent issues table in MySQL/TiDB."""
    err_str = str(exc).lower()
    return "1146" in err_str or "doesn't exist" in err_str or "table" in err_str and "not found" in err_str


# ==============================================================================
# 1. LIST ISSUES
# ==============================================================================

@delivery_admin_issues_router.get("")
def list_admin_agent_issues(
    status_filter: Optional[str] = Query(None, alias="status"),
    priority_filter: Optional[str] = Query(None, alias="priority"),
    category_filter: Optional[str] = Query(None, alias="category"),
    assigned_filter: Optional[str] = Query(None, alias="assigned"),
    q: Optional[str] = Query(None, max_length=100),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Lists delivery agent issues with filtering, search, and pagination.
    """
    clean_status = status_filter.strip().upper() if status_filter and status_filter.strip() else None
    clean_priority = priority_filter.strip().upper() if priority_filter and priority_filter.strip() else None
    clean_category = category_filter.strip().upper() if category_filter and category_filter.strip() else None
    clean_assigned = assigned_filter.strip() if assigned_filter and assigned_filter.strip() else None

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            where_clauses = []
            params = []

            if clean_status:
                where_clauses.append("i.status = %s")
                params.append(clean_status)

            if clean_priority:
                where_clauses.append("i.priority = %s")
                params.append(clean_priority)

            if clean_category:
                where_clauses.append("i.category = %s")
                params.append(clean_category)

            if clean_assigned:
                if clean_assigned.lower() == "me":
                    where_clauses.append("i.assigned_admin = %s")
                    params.append(admin["email"])
                elif clean_assigned.lower() == "unassigned":
                    where_clauses.append("(i.assigned_admin IS NULL OR i.assigned_admin = '')")
                else:
                    where_clauses.append("i.assigned_admin = %s")
                    params.append(clean_assigned)

            if q and q.strip():
                escaped_q = f"%{escape_like_wildcards(q.strip())}%"
                where_clauses.append(
                    "(i.id LIKE %s OR i.partner_id LIKE %s OR i.delivery_id LIKE %s OR i.subject LIKE %s OR i.description LIKE %s)"
                )
                params.extend([escaped_q, escaped_q, escaped_q, escaped_q, escaped_q])

            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

            # Count total
            count_sql = f"SELECT COUNT(*) as total FROM delivery_agent_issues i {where_sql}"
            cursor.execute(count_sql, tuple(params))
            total_row = cursor.fetchone()
            total = total_row["total"] if total_row else 0

            # Fetch rows
            select_sql = f"""
                SELECT 
                    i.id, i.partner_id, i.delivery_id, i.category, i.priority,
                    i.status, i.subject, i.description, i.assigned_admin,
                    i.created_at, i.updated_at, i.resolved_at,
                    p.name as partner_name,
                    (SELECT COUNT(*) FROM delivery_agent_issue_messages m WHERE m.issue_id = i.id) as message_count
                FROM delivery_agent_issues i
                LEFT JOIN delivery_partners p ON i.partner_id = p.id
                {where_sql}
                ORDER BY 
                    CASE i.priority 
                        WHEN 'URGENT' THEN 1 
                        WHEN 'HIGH' THEN 2 
                        WHEN 'MEDIUM' THEN 3 
                        WHEN 'LOW' THEN 4 
                        ELSE 5 
                    END,
                    i.created_at DESC
                LIMIT %s OFFSET %s
            """
            fetch_params = list(params) + [limit, offset]
            cursor.execute(select_sql, tuple(fetch_params))
            rows = cursor.fetchall() or []

            issues = []
            for r in rows:
                issues.append({
                    "id": r["id"],
                    "partnerId": r["partner_id"],
                    "partnerName": r.get("partner_name") or "-",
                    "deliveryId": r.get("delivery_id"),
                    "category": r["category"],
                    "priority": r["priority"],
                    "status": r["status"],
                    "subject": r["subject"],
                    "description": r["description"],
                    "assignedAdmin": r.get("assigned_admin"),
                    "createdAt": r["created_at"].isoformat() if isinstance(r["created_at"], datetime) else str(r["created_at"]),
                    "updatedAt": r["updated_at"].isoformat() if isinstance(r["updated_at"], datetime) else str(r["updated_at"]),
                    "resolvedAt": r["resolved_at"].isoformat() if isinstance(r.get("resolved_at"), datetime) else (str(r["resolved_at"]) if r.get("resolved_at") else None),
                    "messageCount": int(r.get("message_count") or 0),
                })

            return {
                "success": True,
                "count": len(issues),
                "total": total,
                "limit": limit,
                "offset": offset,
                "issues": issues,
            }
        except Exception as e:
            if is_table_missing_error(e):
                logger.error(f"Agent issues database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Agent issues table not initialized in database. Migration required."
                )
            logger.error(f"Error listing agent issues: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error listing agent issues.")
        finally:
            conn.close()

    elif is_mock_allowed():
        # Check simulated missing table condition
        if MOCK_DELIVERY_AGENT_ISSUES is None:
            raise HTTPException(
                status_code=503,
                detail="Agent issues table not initialized in database. Migration required."
            )

        matched = []
        for issue_id, issue in MOCK_DELIVERY_AGENT_ISSUES.items():
            i_status = str(issue.get("status") or "").upper()
            i_priority = str(issue.get("priority") or "").upper()
            i_category = str(issue.get("category") or "").upper()
            i_assigned = str(issue.get("assigned_admin") or "")

            if clean_status and i_status != clean_status:
                continue
            if clean_priority and i_priority != clean_priority:
                continue
            if clean_category and i_category != clean_category:
                continue
            if clean_assigned:
                if clean_assigned.lower() == "me" and i_assigned.lower() != admin["email"].lower():
                    continue
                elif clean_assigned.lower() == "unassigned" and i_assigned != "":
                    continue
                elif clean_assigned.lower() not in ("me", "unassigned") and i_assigned.lower() != clean_assigned.lower():
                    continue

            if q and q.strip():
                clean_q = q.strip().lower()
                matches_q = (
                    clean_q in issue_id.lower()
                    or clean_q in str(issue.get("partner_id") or "").lower()
                    or clean_q in str(issue.get("delivery_id") or "").lower()
                    or clean_q in str(issue.get("subject") or "").lower()
                    or clean_q in str(issue.get("description") or "").lower()
                )
                if not matches_q:
                    continue

            # Count messages
            msg_count = sum(1 for m in MOCK_DELIVERY_AGENT_ISSUE_MESSAGES if m.get("issue_id") == issue_id)
            partner = get_delivery_partner_by_id(issue.get("partner_id"))

            matched.append({
                "id": issue_id,
                "partnerId": issue.get("partner_id"),
                "partnerName": partner.get("name") if partner else "-",
                "deliveryId": issue.get("delivery_id"),
                "category": i_category,
                "priority": i_priority,
                "status": i_status,
                "subject": issue.get("subject"),
                "description": issue.get("description"),
                "assignedAdmin": issue.get("assigned_admin") or None,
                "createdAt": str(issue.get("created_at")),
                "updatedAt": str(issue.get("updated_at")),
                "resolvedAt": str(issue.get("resolved_at")) if issue.get("resolved_at") else None,
                "messageCount": msg_count,
            })

        priority_order = {"URGENT": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}
        matched.sort(
            key=lambda x: (
                priority_order.get(x["priority"], 5),
                x["createdAt"]
            ),
            reverse=False,
        )

        total = len(matched)
        page = matched[offset : offset + limit]

        return {
            "success": True,
            "count": len(page),
            "total": total,
            "limit": limit,
            "offset": offset,
            "issues": page,
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 2. GET ISSUE DETAIL
# ==============================================================================

@delivery_admin_issues_router.get("/{id}")
def get_admin_agent_issue_detail(
    id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Returns full details of an agent issue, linked delivery (if any), partner info, and thread messages.
    """
    clean_id = (id or "").strip()
    if not clean_id:
        raise HTTPException(status_code=404, detail="Agent issue not found.")

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    i.id, i.partner_id, i.delivery_id, i.category, i.priority,
                    i.status, i.subject, i.description, i.assigned_admin,
                    i.created_at, i.updated_at, i.resolved_at,
                    p.name as partner_name, p.phone as partner_phone
                FROM delivery_agent_issues i
                LEFT JOIN delivery_partners p ON i.partner_id = p.id
                WHERE i.id = %s
            """, (clean_id,))
            issue_row = cursor.fetchone()
            if not issue_row:
                raise HTTPException(status_code=404, detail="Agent issue not found.")

            # Fetch linked delivery
            delivery_data = None
            if issue_row.get("delivery_id"):
                cursor.execute("""
                    SELECT id, booking_id, delivery_type, status
                    FROM deliveries WHERE id = %s
                """, (issue_row["delivery_id"],))
                d_row = cursor.fetchone()
                if d_row:
                    delivery_data = {
                        "id": d_row["id"],
                        "bookingId": d_row["booking_id"],
                        "deliveryType": d_row["delivery_type"],
                        "status": d_row["status"],
                    }

            # Fetch messages
            cursor.execute("""
                SELECT id, issue_id, author_type, author_id, body, created_at
                FROM delivery_agent_issue_messages
                WHERE issue_id = %s
                ORDER BY created_at ASC
            """, (clean_id,))
            msg_rows = cursor.fetchall() or []

            messages = []
            for m in msg_rows:
                author_display = "Support Admin" if m["author_type"] == "ADMIN" else (issue_row.get("partner_name") or "Agent")
                messages.append({
                    "id": m["id"],
                    "issueId": m["issue_id"],
                    "authorType": m["author_type"],
                    "authorId": m["author_id"],
                    "authorName": author_display,
                    "body": m["body"],
                    "createdAt": m["created_at"].isoformat() if isinstance(m["created_at"], datetime) else str(m["created_at"]),
                })

            res_issue = {
                "id": issue_row["id"],
                "partnerId": issue_row["partner_id"],
                "partnerName": issue_row.get("partner_name") or "-",
                "deliveryId": issue_row.get("delivery_id"),
                "delivery": delivery_data,
                "category": issue_row["category"],
                "priority": issue_row["priority"],
                "status": issue_row["status"],
                "subject": issue_row["subject"],
                "description": issue_row["description"],
                "assignedAdmin": issue_row.get("assigned_admin"),
                "createdAt": issue_row["created_at"].isoformat() if isinstance(issue_row["created_at"], datetime) else str(issue_row["created_at"]),
                "updatedAt": issue_row["updated_at"].isoformat() if isinstance(issue_row["updated_at"], datetime) else str(issue_row["updated_at"]),
                "resolvedAt": issue_row["resolved_at"].isoformat() if isinstance(issue_row.get("resolved_at"), datetime) else (str(issue_row["resolved_at"]) if issue_row.get("resolved_at") else None),
                "messages": messages,
            }

            # Best-effort VIEW_ISSUE audit record (like partner views)
            try:
                audit_id = f"AUD-{uuid.uuid4().hex[:12]}"
                cursor.execute("""
                    INSERT INTO delivery_partner_admin_audit_logs
                    (id, partner_id, admin_email, action, reason, metadata, created_at)
                    VALUES (%s, %s, %s, 'VIEW_ISSUE', 'Admin viewed issue detail', %s, %s)
                """, (
                    audit_id,
                    issue_row["partner_id"],
                    admin["email"],
                    json.dumps({"issue_id": clean_id}),
                    datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                ))
                conn.commit()
            except Exception as ae:
                logger.error(f"Failed to record VIEW_ISSUE audit log for {clean_id}: {ae}")

            return {"success": True, "issue": res_issue}

        except HTTPException:
            raise
        except Exception as e:
            if is_table_missing_error(e):
                logger.error(f"Agent issues database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Agent issues table not initialized in database. Migration required."
                )
            logger.error(f"Error fetching issue detail {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error retrieving agent issue.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_AGENT_ISSUES is None:
            raise HTTPException(
                status_code=503,
                detail="Agent issues table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_AGENT_ISSUES:
            raise HTTPException(status_code=404, detail="Agent issue not found.")

        issue = MOCK_DELIVERY_AGENT_ISSUES[clean_id]
        partner = get_delivery_partner_by_id(issue.get("partner_id"))

        delivery_data = None
        if issue.get("delivery_id"):
            d_mocks = from_database_mock_deliveries()
            d_row = d_mocks.get(issue["delivery_id"])
            if d_row:
                delivery_data = {
                    "id": d_row["id"],
                    "bookingId": d_row.get("booking_id"),
                    "deliveryType": d_row.get("delivery_type", "OUTBOUND"),
                    "status": d_row.get("status"),
                }

        # Filter messages
        messages = []
        for m in MOCK_DELIVERY_AGENT_ISSUE_MESSAGES:
            if m.get("issue_id") == clean_id:
                author_display = "Support Admin" if m["author_type"] == "ADMIN" else (partner.get("name") if partner else "Agent")
                messages.append({
                    "id": m["id"],
                    "issueId": m["issue_id"],
                    "authorType": m["author_type"],
                    "authorId": m["author_id"],
                    "authorName": author_display,
                    "body": m["body"],
                    "createdAt": str(m["created_at"]),
                })

        messages.sort(key=lambda x: x["createdAt"])

        res_issue = {
            "id": clean_id,
            "partnerId": issue.get("partner_id"),
            "partnerName": partner.get("name") if partner else "-",
            "deliveryId": issue.get("delivery_id"),
            "delivery": delivery_data,
            "category": issue.get("category"),
            "priority": issue.get("priority"),
            "status": issue.get("status"),
            "subject": issue.get("subject"),
            "description": issue.get("description"),
            "assignedAdmin": issue.get("assigned_admin"),
            "createdAt": str(issue.get("created_at")),
            "updatedAt": str(issue.get("updated_at")),
            "resolvedAt": str(issue.get("resolved_at")) if issue.get("resolved_at") else None,
            "messages": messages,
        }

        # Record VIEW_ISSUE audit log
        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": f"AUD-{uuid.uuid4().hex[:12]}",
            "partner_id": issue.get("partner_id"),
            "admin_email": admin["email"],
            "action": "VIEW_ISSUE",
            "reason": "Admin viewed issue detail",
            "metadata": {"issue_id": clean_id},
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

        return {"success": True, "issue": res_issue}

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 3. REPLY TO ISSUE
# ==============================================================================

@delivery_admin_issues_router.post("/{id}/reply")
def reply_to_agent_issue(
    id: str,
    payload: AdminIssueReplyPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Submits an administrative reply to an agent issue.
    - Plain-text storage only
    - Automatically shifts status from OPEN -> IN_PROGRESS
    - Writes an audit log record inside transaction
    """
    clean_id = (id or "").strip()
    clean_body = (payload.body or "").strip()
    if not clean_body:
        raise HTTPException(status_code=400, detail="Reply message cannot be empty.")

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    msg_id = f"MSG-{uuid.uuid4().hex[:12]}"
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # 1. Lock issue row FOR UPDATE
            cursor.execute("SELECT id, partner_id, status FROM delivery_agent_issues WHERE id = %s FOR UPDATE", (clean_id,))
            issue_row = cursor.fetchone()
            if not issue_row:
                raise HTTPException(status_code=404, detail="Agent issue not found.")

            partner_id = issue_row["partner_id"]
            curr_status = issue_row["status"]
            if curr_status == "CLOSED":
                raise HTTPException(
                    status_code=400,
                    detail="Cannot reply to a closed issue. Please reopen the issue first."
                )
            new_status = "IN_PROGRESS" if curr_status == "OPEN" else curr_status

            # 2. Insert message
            cursor.execute("""
                INSERT INTO delivery_agent_issue_messages
                (id, issue_id, author_type, author_id, body, created_at)
                VALUES (%s, %s, 'ADMIN', %s, %s, %s)
            """, (msg_id, clean_id, admin["email"], clean_body, now_utc))

            # 3. Update issue status and updated_at
            cursor.execute("""
                UPDATE delivery_agent_issues
                SET status = %s, updated_at = %s
                WHERE id = %s
            """, (new_status, now_utc, clean_id))

            # 4. Insert audit log inside same transaction
            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, %s, %s, 'ISSUE_REPLY', 'Admin posted issue reply', %s, %s)
            """, (
                audit_id,
                partner_id,
                admin["email"],
                json.dumps({"issue_id": clean_id, "message_id": msg_id, "new_status": new_status}),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {
                "success": True,
                "issueId": clean_id,
                "messageId": msg_id,
                "status": new_status,
                "body": clean_body,
                "createdAt": now_iso,
            }

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Agent issues database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Agent issues table not initialized in database. Migration required."
                )
            logger.error(f"Error replying to agent issue {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error replying to agent issue.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_AGENT_ISSUES is None:
            raise HTTPException(
                status_code=503,
                detail="Agent issues table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_AGENT_ISSUES:
            raise HTTPException(status_code=404, detail="Agent issue not found.")

        issue = MOCK_DELIVERY_AGENT_ISSUES[clean_id]
        partner_id = issue.get("partner_id")
        curr_status = issue.get("status", "OPEN")
        if curr_status == "CLOSED":
            raise HTTPException(
                status_code=400,
                detail="Cannot reply to a closed issue. Please reopen the issue first."
            )
        new_status = "IN_PROGRESS" if curr_status == "OPEN" else curr_status

        new_msg = {
            "id": msg_id,
            "issue_id": clean_id,
            "author_type": "ADMIN",
            "author_id": admin["email"],
            "body": clean_body,
            "created_at": now_iso,
        }
        MOCK_DELIVERY_AGENT_ISSUE_MESSAGES.append(new_msg)

        issue["status"] = new_status
        issue["updated_at"] = now_iso

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": partner_id,
            "admin_email": admin["email"],
            "action": "ISSUE_REPLY",
            "reason": "Admin posted issue reply",
            "metadata": {"issue_id": clean_id, "message_id": msg_id, "new_status": new_status},
            "created_at": now_iso,
        })

        return {
            "success": True,
            "issueId": clean_id,
            "messageId": msg_id,
            "status": new_status,
            "body": clean_body,
            "createdAt": now_iso,
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 4. UPDATE ISSUE STATUS & PRIORITY
# ==============================================================================

@delivery_admin_issues_router.post("/{id}/status")
def update_agent_issue_status(
    id: str,
    payload: AdminIssueStatusPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Updates the workflow status of an agent issue.
    - Validates state transitions (OPEN -> IN_PROGRESS -> RESOLVED -> CLOSED)
    - Automatically updates resolved_at timestamp when entering RESOLVED/CLOSED
    - Writes an audit log record inside transaction
    """
    clean_id = (id or "").strip()
    target_status = (payload.status or "").strip().upper()
    if target_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status '{payload.status}'. Allowed: {sorted(list(VALID_STATUSES))}"
        )

    target_priority = (payload.priority or "").strip().upper() if payload.priority else None
    if target_priority and target_priority not in VALID_PRIORITIES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid priority '{payload.priority}'. Allowed: {sorted(list(VALID_PRIORITIES))}"
        )

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"
    reason_str = (payload.reason or "").strip() or f"Status changed to {target_status}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, partner_id, status, priority, resolved_at FROM delivery_agent_issues WHERE id = %s FOR UPDATE", (clean_id,))
            issue_row = cursor.fetchone()
            if not issue_row:
                raise HTTPException(status_code=404, detail="Agent issue not found.")

            curr_status = issue_row["status"]
            partner_id = issue_row["partner_id"]

            if curr_status != target_status:
                allowed_next = VALID_STATUS_TRANSITIONS.get(curr_status, set())
                if target_status not in allowed_next:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid status transition from {curr_status} to {target_status}."
                    )

            # Determine resolved_at
            if target_status in ("RESOLVED", "CLOSED"):
                resolved_val = now_utc
            else:
                resolved_val = None

            final_priority = target_priority or issue_row["priority"]

            cursor.execute("""
                UPDATE delivery_agent_issues
                SET status = %s, priority = %s, resolved_at = %s, updated_at = %s
                WHERE id = %s
            """, (target_status, final_priority, resolved_val, now_utc, clean_id))

            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, %s, %s, 'ISSUE_STATUS_CHANGE', %s, %s, %s)
            """, (
                audit_id,
                partner_id,
                admin["email"],
                reason_str,
                json.dumps({
                    "issue_id": clean_id,
                    "from_status": curr_status,
                    "to_status": target_status,
                    "priority": final_priority
                }),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {
                "success": True,
                "issueId": clean_id,
                "previousStatus": curr_status,
                "status": target_status,
                "priority": final_priority,
                "resolvedAt": resolved_val.isoformat() if resolved_val else None,
            }

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Agent issues database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Agent issues table not initialized in database. Migration required."
                )
            logger.error(f"Error updating issue status {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error updating issue status.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_AGENT_ISSUES is None:
            raise HTTPException(
                status_code=503,
                detail="Agent issues table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_AGENT_ISSUES:
            raise HTTPException(status_code=404, detail="Agent issue not found.")

        issue = MOCK_DELIVERY_AGENT_ISSUES[clean_id]
        curr_status = issue.get("status", "OPEN")
        partner_id = issue.get("partner_id")

        if curr_status != target_status:
            allowed_next = VALID_STATUS_TRANSITIONS.get(curr_status, set())
            if target_status not in allowed_next:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid status transition from {curr_status} to {target_status}."
                )

        if target_status in ("RESOLVED", "CLOSED"):
            resolved_val = now_iso
        else:
            resolved_val = None

        final_priority = target_priority or issue.get("priority", "MEDIUM")

        issue["status"] = target_status
        issue["priority"] = final_priority
        issue["resolved_at"] = resolved_val
        issue["updated_at"] = now_iso

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": partner_id,
            "admin_email": admin["email"],
            "action": "ISSUE_STATUS_CHANGE",
            "reason": reason_str,
            "metadata": {
                "issue_id": clean_id,
                "from_status": curr_status,
                "to_status": target_status,
                "priority": final_priority,
            },
            "created_at": now_iso,
        })

        return {
            "success": True,
            "issueId": clean_id,
            "previousStatus": curr_status,
            "status": target_status,
            "priority": final_priority,
            "resolvedAt": resolved_val,
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 5. ASSIGN ISSUE
# ==============================================================================

@delivery_admin_issues_router.post("/{id}/assign")
def assign_agent_issue(
    id: str,
    payload: AdminIssueAssignPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Assigns an issue to a specific admin or unassigns it.
    Writes an audit log record inside transaction.
    """
    clean_id = (id or "").strip()
    assigned_email = (payload.assigned_admin or "").strip().lower() if payload.assigned_admin else None
    notes = (payload.notes or "").strip() or f"Assigned to {assigned_email or 'unassigned'}"

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, partner_id, assigned_admin FROM delivery_agent_issues WHERE id = %s FOR UPDATE", (clean_id,))
            issue_row = cursor.fetchone()
            if not issue_row:
                raise HTTPException(status_code=404, detail="Agent issue not found.")

            partner_id = issue_row["partner_id"]
            old_admin = issue_row.get("assigned_admin")

            # Validate assigned admin exists and has admin/superadmin role
            if assigned_email:
                cursor.execute("SELECT email, role FROM users WHERE LOWER(email) = %s", (assigned_email,))
                u_row = cursor.fetchone()
                if not u_row or str(u_row.get("role") or "").lower() not in ("admin", "superadmin"):
                    raise HTTPException(
                        status_code=400,
                        detail="Assigned admin must be a registered administrator."
                    )

            cursor.execute("""
                UPDATE delivery_agent_issues
                SET assigned_admin = %s, updated_at = %s
                WHERE id = %s
            """, (assigned_email, now_utc, clean_id))

            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, %s, %s, 'ISSUE_ASSIGN', %s, %s, %s)
            """, (
                audit_id,
                partner_id,
                admin["email"],
                notes,
                json.dumps({
                    "issue_id": clean_id,
                    "previous_assigned_admin": old_admin,
                    "assigned_admin": assigned_email,
                }),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {
                "success": True,
                "issueId": clean_id,
                "assignedAdmin": assigned_email,
            }

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Agent issues database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Agent issues table not initialized in database. Migration required."
                )
            logger.error(f"Error assigning issue {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error assigning agent issue.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_AGENT_ISSUES is None:
            raise HTTPException(
                status_code=503,
                detail="Agent issues table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_AGENT_ISSUES:
            raise HTTPException(status_code=404, detail="Agent issue not found.")

        issue = MOCK_DELIVERY_AGENT_ISSUES[clean_id]
        partner_id = issue.get("partner_id")
        old_admin = issue.get("assigned_admin")

        # Validate assigned admin exists and has admin/superadmin role
        if assigned_email:
            from database import MOCK_USERS
            u_row = MOCK_USERS.get(assigned_email)
            if not u_row or str(u_row.get("role") or "").lower() not in ("admin", "superadmin"):
                raise HTTPException(
                    status_code=400,
                    detail="Assigned admin must be a registered administrator."
                )

        issue["assigned_admin"] = assigned_email
        issue["updated_at"] = now_iso

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": partner_id,
            "admin_email": admin["email"],
            "action": "ISSUE_ASSIGN",
            "reason": notes,
            "metadata": {
                "issue_id": clean_id,
                "previous_assigned_admin": old_admin,
                "assigned_admin": assigned_email,
            },
            "created_at": now_iso,
        })

        return {
            "success": True,
            "issueId": clean_id,
            "assignedAdmin": assigned_email,
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")
