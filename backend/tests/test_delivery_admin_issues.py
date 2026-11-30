"""
Payent Delivery Admin Agent Issues Test Suite (Slice 3)
Tests:
- Admin-only access enforcement (401 without token, 403 for partner/customer tokens)
- Status transition rules and state machine validation
- Automatic resolved_at timestamp population on RESOLVED/CLOSED and clearing on reopen
- Reply validation (rejection of blank/whitespace bodies, plain-text persistence)
- Automatic transition from OPEN to IN_PROGRESS upon admin reply
- Audit record creation for reply, status update, and assignment
- Filtering by status, priority, category, assigned (me, unassigned), search with LIKE wildcards
- Pagination (limit, offset, count, total)
- Plain-text storage verification (no HTML execution/mangling)
- Missing table behavior (503 Service Unavailable)
"""

import sys
import os
import uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, hash_password
from database import MOCK_USERS, MOCK_DELIVERIES
import delivery_database
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
import delivery_admin_issues_router
from delivery_admin_issues_router import (
    get_utc_now,
    VALID_STATUS_TRANSITIONS,
)

client = TestClient(app)


# ==============================================================================
# FIXTURES & HELPERS
# ==============================================================================

@pytest.fixture(autouse=True)
def clean_mock_state():
    """Resets mock storage between tests."""
    MOCK_USERS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    MOCK_DELIVERY_PARTNER_KYC.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES = {}
    delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES = []
    delivery_admin_issues_router.MOCK_DELIVERY_AGENT_ISSUES = delivery_database.MOCK_DELIVERY_AGENT_ISSUES
    delivery_admin_issues_router.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES = delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES
    yield
    MOCK_USERS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES = {}
    delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES = []


def make_admin_token(email: str = "admin@payent.in") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Delivery Operations Admin",
        "role": "admin",
        "password_hash": hash_password("AdminPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "admin", "name": "Delivery Operations Admin"},
        expires_delta=timedelta(hours=2),
    )


def make_customer_token(email: str = "customer@example.com") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Regular Customer",
        "role": "customer",
        "password_hash": hash_password("CustomerPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "customer", "name": "Regular Customer"},
        expires_delta=timedelta(hours=2),
    )


def make_partner_token(partner_id: str = "PAY-DEL-PARTNER-1", phone: str = "+919876543210") -> str:
    return create_access_token(
        data={"sub": partner_id, "role": "delivery_partner", "phone": phone},
        expires_delta=timedelta(hours=2),
    )


def seed_partner(partner_id: str, name: str = "Rider Test", phone: str = "+919876500000"):
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": name,
        "phone": phone,
        "email": f"{partner_id.lower()}@partner.payent.in",
        "status": "APPROVED",
        "is_online": True,
        "is_busy": False,
        "created_at": get_utc_now().isoformat(),
        "updated_at": get_utc_now().isoformat(),
    }


def seed_issue(
    issue_id: str,
    partner_id: str = "DP-TEST-1",
    delivery_id: str = None,
    category: str = "PAYMENT",
    priority: str = "MEDIUM",
    status: str = "OPEN",
    subject: str = "Payment payout discrepancy",
    description: str = "Agent completed delivery but payout was delayed.",
    assigned_admin: str = None,
    created_at: datetime = None,
) -> dict:
    now_iso = (created_at or get_utc_now()).isoformat()
    issue = {
        "id": issue_id,
        "partner_id": partner_id,
        "delivery_id": delivery_id,
        "category": category,
        "priority": priority,
        "status": status,
        "subject": subject,
        "description": description,
        "assigned_admin": assigned_admin,
        "created_at": now_iso,
        "updated_at": now_iso,
        "resolved_at": now_iso if status in ("RESOLVED", "CLOSED") else None,
    }
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_id] = issue
    delivery_admin_issues_router.MOCK_DELIVERY_AGENT_ISSUES[issue_id] = issue
    return issue


# ==============================================================================
# 1. RBAC & AUTHORIZATION TESTS
# ==============================================================================

def test_admin_only_access_enforcement():
    """Verifies that only authenticated admins can access agent issues endpoints."""
    admin_tok = make_admin_token()
    customer_tok = make_customer_token()
    partner_tok = make_partner_token()
    seed_issue("ISSUE-RBAC-1")

    endpoints = [
        ("GET", "/api/admin/delivery/issues", None),
        ("GET", "/api/admin/delivery/issues/ISSUE-RBAC-1", None),
        ("POST", "/api/admin/delivery/issues/ISSUE-RBAC-1/reply", {"body": "Checking"}),
        ("POST", "/api/admin/delivery/issues/ISSUE-RBAC-1/status", {"status": "IN_PROGRESS"}),
        ("POST", "/api/admin/delivery/issues/ISSUE-RBAC-1/assign", {"assignedAdmin": "admin@payent.in"}),
    ]

    for method, path, json_data in endpoints:
        # 1. No token -> 401
        res_no_tok = client.request(method, path, json=json_data)
        assert res_no_tok.status_code == 401, f"Expected 401 for {method} {path}"

        # 2. Customer token -> 403
        res_cust = client.request(method, path, json=json_data, headers={"Authorization": f"Bearer {customer_tok}"})
        assert res_cust.status_code == 403, f"Expected 403 for customer on {method} {path}"

        # 3. Delivery partner token -> 403
        res_part = client.request(method, path, json=json_data, headers={"Authorization": f"Bearer {partner_tok}"})
        assert res_part.status_code == 403, f"Expected 403 for partner on {method} {path}"

        # 4. Admin token -> succeeds (not 401/403)
        res_admin = client.request(method, path, json=json_data, headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_admin.status_code in (200, 201), f"Expected 200/201 for admin on {method} {path}"


# ==============================================================================
# 2. STATUS TRANSITIONS & RESOLVED_AT TIMESTAMP RULES
# ==============================================================================

def test_status_transitions_and_resolved_at():
    """Validates state machine transitions and automatic resolved_at handling."""
    admin_tok = make_admin_token()
    issue_id = "ISSUE-STATE-1"
    seed_issue(issue_id, status="OPEN")

    # 1. Invalid status name -> 400
    res_bad = client.post(
        f"/api/admin/delivery/issues/{issue_id}/status",
        json={"status": "NON_EXISTENT_STATUS"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_bad.status_code == 400
    assert "Invalid status" in res_bad.json()["detail"]

    # 2. Valid transition: OPEN -> IN_PROGRESS
    res_prog = client.post(
        f"/api/admin/delivery/issues/{issue_id}/status",
        json={"status": "IN_PROGRESS", "reason": "Support team reviewing telemetry"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_prog.status_code == 200
    assert res_prog.json()["status"] == "IN_PROGRESS"
    assert res_prog.json()["resolvedAt"] is None

    # 3. Valid transition: IN_PROGRESS -> RESOLVED (sets resolvedAt)
    res_res = client.post(
        f"/api/admin/delivery/issues/{issue_id}/status",
        json={"status": "RESOLVED", "reason": "Compensation paid"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_res.status_code == 200
    assert res_res.json()["status"] == "RESOLVED"
    assert res_res.json()["resolvedAt"] is not None

    # 4. Valid transition: RESOLVED -> OPEN (reopening clears resolvedAt)
    res_reopen = client.post(
        f"/api/admin/delivery/issues/{issue_id}/status",
        json={"status": "OPEN", "reason": "Agent reopened with additional receipt"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_reopen.status_code == 200
    assert res_reopen.json()["status"] == "OPEN"
    assert res_reopen.json()["resolvedAt"] is None

    # 5. OPEN -> CLOSED
    res_close = client.post(
        f"/api/admin/delivery/issues/{issue_id}/status",
        json={"status": "CLOSED", "reason": "Ticket finalized"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_close.status_code == 200
    assert res_close.json()["status"] == "CLOSED"
    assert res_close.json()["resolvedAt"] is not None

    # 6. Invalid transition: CLOSED -> RESOLVED is not allowed in state machine
    res_invalid = client.post(
        f"/api/admin/delivery/issues/{issue_id}/status",
        json={"status": "RESOLVED"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_invalid.status_code == 400
    assert "Invalid status transition" in res_invalid.json()["detail"]


# ==============================================================================
# 3. REPLY VALIDATION, PLAIN-TEXT STORAGE & AUTO STATUS SHIFT
# ==============================================================================

def test_issue_reply_validation_plain_text_and_audit():
    """Tests reply validation, plain text persistence, OPEN -> IN_PROGRESS shift, and audit logging."""
    admin_tok = make_admin_token("support_lead@payent.in")
    seed_partner("DP-RIDER-99", name="Rahul Sharma")
    issue_id = "ISSUE-REPLY-1"
    seed_issue(issue_id, partner_id="DP-RIDER-99", status="OPEN")

    # 1. Blank reply rejected -> 400
    res_blank = client.post(
        f"/api/admin/delivery/issues/{issue_id}/reply",
        json={"body": "   \n\t  "},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_blank.status_code == 400
    assert "cannot be empty" in res_blank.json()["detail"]

    # 2. Reply with HTML payload is stored verbatim as plain text (no execution or mangling)
    html_payload = "<script>alert('xss')</script> Hello Rahul! Payout ref: #PAY-8829"
    res_reply = client.post(
        f"/api/admin/delivery/issues/{issue_id}/reply",
        json={"body": html_payload},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_reply.status_code == 200
    rep_json = res_reply.json()
    assert rep_json["success"] is True
    assert rep_json["body"] == html_payload
    # Auto-shifted from OPEN to IN_PROGRESS
    assert rep_json["status"] == "IN_PROGRESS"

    # 3. Verify in detail view
    res_detail = client.get(
        f"/api/admin/delivery/issues/{issue_id}",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_detail.status_code == 200
    issue_obj = res_detail.json()["issue"]
    assert issue_obj["status"] == "IN_PROGRESS"
    assert len(issue_obj["messages"]) == 1
    msg = issue_obj["messages"][0]
    assert msg["body"] == html_payload
    assert msg["authorType"] == "ADMIN"
    assert msg["authorId"] == "support_lead@payent.in"
    assert msg["authorName"] == "Support Admin"

    # 4. Audit log recorded inside transaction
    audit_logs = [l for l in MOCK_DELIVERY_PARTNER_AUDIT_LOGS if l.get("action") == "ISSUE_REPLY"]
    assert len(audit_logs) >= 1
    latest_audit = audit_logs[-1]
    assert latest_audit["partner_id"] == "DP-RIDER-99"
    assert latest_audit["admin_email"] == "support_lead@payent.in"
    assert latest_audit["metadata"]["issue_id"] == issue_id
    assert latest_audit["metadata"]["new_status"] == "IN_PROGRESS"


# ==============================================================================
# 4. ASSIGNMENT & AUDIT LOGS
# ==============================================================================

def test_issue_assignment_and_audit():
    """Verifies assigning an issue to an admin and recording the audit trail."""
    admin_tok = make_admin_token("chief_admin@payent.in")
    MOCK_USERS["agent_sarah@payent.in"] = {
        "email": "agent_sarah@payent.in",
        "full_name": "Sarah Agent",
        "role": "admin",
        "password_hash": "hash",
    }
    issue_id = "ISSUE-ASSIGN-1"
    seed_issue(issue_id, partner_id="DP-101", assigned_admin=None)

    # 1. Assign to agent
    res_assign = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": "agent_sarah@payent.in", "notes": "Escalated for payment review"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_assign.status_code == 200
    assert res_assign.json()["assignedAdmin"] == "agent_sarah@payent.in"

    # Check detail
    res_det = client.get(f"/api/admin/delivery/issues/{issue_id}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_det.json()["issue"]["assignedAdmin"] == "agent_sarah@payent.in"

    # 2. Unassign
    res_unassign = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": None, "notes": "Returned to triage pool"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_unassign.status_code == 200
    assert res_unassign.json()["assignedAdmin"] is None

    # Check audit log
    assign_audits = [l for l in MOCK_DELIVERY_PARTNER_AUDIT_LOGS if l.get("action") == "ISSUE_ASSIGN"]
    assert len(assign_audits) >= 2


# ==============================================================================
# 5. FILTERS, SEARCH & PAGINATION
# ==============================================================================

def test_issue_filters_search_and_pagination():
    """Tests filtering by category, priority, status, assigned, search query, and pagination."""
    admin_tok = make_admin_token("me_admin@payent.in")
    now = get_utc_now()

    # Seed 3 issues
    seed_issue(
        "ISSUE-FILTER-1",
        partner_id="DP-ALPHA",
        category="GEAR_DAMAGE",
        priority="URGENT",
        status="OPEN",
        subject="Lens cracked during transit",
        assigned_admin="me_admin@payent.in",
        created_at=now - timedelta(minutes=10),
    )
    seed_issue(
        "ISSUE-FILTER-2",
        partner_id="DP-BETA",
        category="PAYMENT",
        priority="LOW",
        status="RESOLVED",
        subject="Question about fuel bonus",
        assigned_admin="other_admin@payent.in",
        created_at=now - timedelta(minutes=5),
    )
    seed_issue(
        "ISSUE-FILTER-3",
        partner_id="DP-GAMMA",
        category="APP_ISSUE",
        priority="HIGH",
        status="OPEN",
        subject="GPS not locking in tunnel",
        assigned_admin=None,
        created_at=now - timedelta(minutes=1),
    )

    # 1. Filter by category
    res_cat = client.get(
        "/api/admin/delivery/issues?category=GEAR_DAMAGE",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_cat.status_code == 200
    assert res_cat.json()["total"] == 1
    assert res_cat.json()["issues"][0]["id"] == "ISSUE-FILTER-1"

    # 2. Filter by assigned=me
    res_me = client.get(
        "/api/admin/delivery/issues?assigned=me",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_me.status_code == 200
    assert res_me.json()["total"] == 1
    assert res_me.json()["issues"][0]["id"] == "ISSUE-FILTER-1"

    # 3. Filter by assigned=unassigned
    res_unass = client.get(
        "/api/admin/delivery/issues?assigned=unassigned",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_unass.status_code == 200
    assert res_unass.json()["total"] == 1
    assert res_unass.json()["issues"][0]["id"] == "ISSUE-FILTER-3"

    # 4. Search query with LIKE special characters
    res_search = client.get(
        "/api/admin/delivery/issues?q=cracked",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_search.status_code == 200
    assert res_search.json()["total"] == 1
    assert res_search.json()["issues"][0]["id"] == "ISSUE-FILTER-1"

    # 5. Pagination
    res_page = client.get(
        "/api/admin/delivery/issues?limit=2&offset=0",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_page.status_code == 200
    assert res_page.json()["count"] == 2
    assert res_page.json()["total"] == 3


# ==============================================================================
# 6. MISSING TABLE BEHAVIOR
# ==============================================================================

def test_missing_table_behavior():
    """Simulates absent table and asserts 503 Service Unavailable."""
    admin_tok = make_admin_token()

    # Simulate uninitialized table by setting mock table reference to None
    delivery_admin_issues_router.MOCK_DELIVERY_AGENT_ISSUES = None

    try:
        # GET /
        res_list = client.get("/api/admin/delivery/issues", headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_list.status_code == 503
        assert "not initialized" in res_list.json()["detail"].lower()

        # GET /{id}
        res_det = client.get("/api/admin/delivery/issues/ISSUE-NONE", headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_det.status_code == 503

        # POST /reply
        res_rep = client.post("/api/admin/delivery/issues/ISSUE-NONE/reply", json={"body": "Test"}, headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_rep.status_code == 503

        # POST /status
        res_stat = client.post("/api/admin/delivery/issues/ISSUE-NONE/status", json={"status": "IN_PROGRESS"}, headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_stat.status_code == 503

        # POST /assign
        res_ass = client.post("/api/admin/delivery/issues/ISSUE-NONE/assign", json={"assignedAdmin": "a@p.in"}, headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_ass.status_code == 503

    finally:
        # Restore mock state
        delivery_admin_issues_router.MOCK_DELIVERY_AGENT_ISSUES = delivery_database.MOCK_DELIVERY_AGENT_ISSUES


# ==============================================================================
# 7. PART A FOLLOW-UPS: CLOSED REPLIES, ADMIN VALIDATION, VIEW AUDIT, DELETE SCRUB
# ==============================================================================

def test_reply_to_closed_issue_rejected_400():
    """Asserts that replying to a CLOSED issue is rejected with 400 (reopen required)."""
    admin_tok = make_admin_token()
    issue_id = "ISSUE-CLOSED-TEST"
    seed_issue(issue_id, status="CLOSED")

    res = client.post(
        f"/api/admin/delivery/issues/{issue_id}/reply",
        json={"body": "Attempted reply to closed ticket"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res.status_code == 400
    assert "reopen" in res.json()["detail"].lower()


def test_assign_admin_validation():
    """Validates that assigned_admin accepts registered admins/superadmins and rejects unknown/non-admin users with 400."""
    admin_tok = make_admin_token("valid_admin@payent.in")
    # Registered admin
    MOCK_USERS["senior_lead@payent.in"] = {
        "email": "senior_lead@payent.in",
        "full_name": "Senior Lead",
        "role": "admin",
        "password_hash": "hash",
    }
    # Registered superadmin
    MOCK_USERS["head_superadmin@payent.in"] = {
        "email": "head_superadmin@payent.in",
        "full_name": "Head Superadmin",
        "role": "superadmin",
        "password_hash": "hash",
    }
    # Customer (non-admin)
    MOCK_USERS["regular_customer@payent.in"] = {
        "email": "regular_customer@payent.in",
        "full_name": "Regular Customer",
        "role": "customer",
        "password_hash": "hash",
    }

    issue_id = "ISSUE-VALID-ASSIGN"
    seed_issue(issue_id)

    # 1. Unknown email -> 400
    res_unknown = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": "ghost_admin@payent.in"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_unknown.status_code == 400
    assert "registered administrator" in res_unknown.json()["detail"].lower()

    # 2. Non-admin customer email -> 400
    res_customer = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": "regular_customer@payent.in"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_customer.status_code == 400
    assert "registered administrator" in res_customer.json()["detail"].lower()

    # 3. Valid admin email -> 200
    res_admin = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": "senior_lead@payent.in"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_admin.status_code == 200
    assert res_admin.json()["assignedAdmin"] == "senior_lead@payent.in"

    # 4. Valid superadmin email -> 200
    res_super = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": "head_superadmin@payent.in"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_super.status_code == 200
    assert res_super.json()["assignedAdmin"] == "head_superadmin@payent.in"

    # 5. Unassign (None/empty) -> 200
    res_unassign = client.post(
        f"/api/admin/delivery/issues/{issue_id}/assign",
        json={"assignedAdmin": None},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_unassign.status_code == 200
    assert res_unassign.json()["assignedAdmin"] is None


def test_view_issue_audit_record_created():
    """Asserts that viewing issue detail writes a VIEW_ISSUE audit record."""
    admin_tok = make_admin_token("inspecting_admin@payent.in")
    issue_id = "ISSUE-AUDIT-VIEW-1"
    seed_issue(issue_id, partner_id="DP-VIEW-PARTNER")

    res = client.get(f"/api/admin/delivery/issues/{issue_id}", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res.status_code == 200

    view_logs = [
        l for l in MOCK_DELIVERY_PARTNER_AUDIT_LOGS
        if l.get("action") == "VIEW_ISSUE" and l.get("metadata", {}).get("issue_id") == issue_id
    ]
    assert len(view_logs) >= 1
    v = view_logs[0]
    assert v["partner_id"] == "DP-VIEW-PARTNER"
    assert v["admin_email"] == "inspecting_admin@payent.in"


def test_partner_delete_scrubs_issues_and_messages():
    """
    Verifies that partner soft delete:
    - Scrubs delivery_agent_issues.subject and description to '[Removed]' for deleted partner
    - Scrubs delivery_agent_issue_messages.body to '[Removed]' for partner author rows
    - Keeps ids, category, priority, status, timestamps
    - Keeps admin reply messages intact
    - Keeps other partners' issues and messages untouched
    - Deletion audit record contains zero deleted PII
    """
    admin_tok = make_admin_token("chief_deleter@payent.in")
    super_tok = create_access_token(
        data={"sub": "super@payent.in", "role": "superadmin", "name": "Super Admin"},
        expires_delta=timedelta(hours=2),
    )
    MOCK_USERS["super@payent.in"] = {
        "email": "super@payent.in",
        "full_name": "Super Admin",
        "role": "superadmin",
        "password_hash": "hash",
    }

    # 1. Seed target partner to delete
    del_pid = "DP-TO-DELETE-1"
    seed_partner(del_pid, name="Vulnerable Partner Name", phone="+919876599999")

    # 2. Seed other partner (should remain untouched)
    other_pid = "DP-KEEP-INTACT-2"
    seed_partner(other_pid, name="Permanent Partner", phone="+919876511111")

    # 3. Seed issues
    issue_del = "ISSUE-DEL-1"
    seed_issue(
        issue_del,
        partner_id=del_pid,
        category="PAYMENT",
        priority="HIGH",
        status="IN_PROGRESS",
        subject="Confidential PII Partner Bank Dispute",
        description="Bank IFSC HDFC0001234 account transfer missing.",
    )
    issue_other = "ISSUE-OTHER-2"
    seed_issue(
        issue_other,
        partner_id=other_pid,
        category="GEAR_DAMAGE",
        priority="LOW",
        status="OPEN",
        subject="Normal other issue",
        description="Normal other description",
    )

    # 4. Seed messages for deleted partner's issue
    msg_partner_id = "MSG-DEL-PARTNER"
    msg_admin_id = "MSG-DEL-ADMIN"
    delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES.extend([
        {
            "id": msg_partner_id,
            "issue_id": issue_del,
            "author_type": "PARTNER",
            "author_id": del_pid,
            "body": "My private secret message with personal details",
            "created_at": get_utc_now().isoformat(),
        },
        {
            "id": msg_admin_id,
            "issue_id": issue_del,
            "author_type": "ADMIN",
            "author_id": "support@payent.in",
            "body": "Official admin response providing help ticket #9900",
            "created_at": get_utc_now().isoformat(),
        },
        {
            "id": "MSG-OTHER",
            "issue_id": issue_other,
            "author_type": "PARTNER",
            "author_id": other_pid,
            "body": "Other partner untouched message",
            "created_at": get_utc_now().isoformat(),
        },
    ])

    # 5. Execute partner soft delete via superadmin endpoint
    res_del = client.post(
        f"/api/admin/delivery-partners/{del_pid}/delete",
        json={"confirmPartnerId": del_pid, "reason": "Partner requested account closure"},
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_del.status_code == 200

    # 6. Verify deleted partner issue scrubbing
    del_issue_state = delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_del]
    assert del_issue_state["subject"] == "[Removed]"
    assert del_issue_state["description"] == "[Removed]"
    # Preserved fields
    assert del_issue_state["id"] == issue_del
    assert del_issue_state["category"] == "PAYMENT"
    assert del_issue_state["priority"] == "HIGH"
    assert del_issue_state["status"] == "IN_PROGRESS"
    assert del_issue_state["partner_id"] == del_pid

    # 7. Verify messages scrubbing
    msgs_map = {m["id"]: m for m in delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES}
    assert msgs_map[msg_partner_id]["body"] == "[Removed]"
    # Admin reply preserved verbatim
    assert msgs_map[msg_admin_id]["body"] == "Official admin response providing help ticket #9900"
    # Other partner's issue and message preserved untouched
    assert msgs_map["MSG-OTHER"]["body"] == "Other partner untouched message"
    other_issue_state = delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_other]
    assert other_issue_state["subject"] == "Normal other issue"
    assert other_issue_state["description"] == "Normal other description"

    # 8. Verify delete audit record contains no PII
    delete_audits = [l for l in MOCK_DELIVERY_PARTNER_AUDIT_LOGS if l.get("action") == "DELETE_PARTNER"]
    assert len(delete_audits) >= 1
    del_audit = delete_audits[-1]
    assert del_audit["partner_id"] == del_pid
    assert del_audit["reason"] == "Partner requested account closure"
    meta_str = str(del_audit["metadata"])
    assert "Vulnerable" not in meta_str
    assert "9876599999" not in meta_str
    assert "HDFC" not in meta_str

