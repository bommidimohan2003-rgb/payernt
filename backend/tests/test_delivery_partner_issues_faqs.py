"""
Payent Delivery Partner Issues & FAQs API Test Suite
Tests partner-facing endpoints in backend/delivery_partner_router.py:
- POST /api/delivery-partner/issues (auth, validation, plain text, rate limit, BOLA on deliveryId)
- GET  /api/delivery-partner/issues (own issues only, pagination, status filter)
- GET  /api/delivery-partner/issues/{id} (own thread only, BOLA, 404 for others)
- POST /api/delivery-partner/issues/{id}/messages (reply, closed rejection, rate limit, plain text)
- GET  /api/delivery-partner/faqs (auth, published-only, category & language filters, ordering, Cache-Control header)
- Missing table 503 behavior
"""

import sys
import os
import uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token, hash_password
from database import MOCK_USERS, MOCK_DELIVERIES, RATE_LIMIT_STORE
import delivery_database
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
from config import DELIVERY_ISSUE_CATEGORIES, DELIVERY_FAQ_CATEGORIES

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
    delivery_database.MOCK_DELIVERY_FAQS = {}
    RATE_LIMIT_STORE.clear()
    yield
    MOCK_USERS.clear()
    MOCK_DELIVERIES.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES = {}
    delivery_database.MOCK_DELIVERY_AGENT_ISSUE_MESSAGES = []
    delivery_database.MOCK_DELIVERY_FAQS = {}
    RATE_LIMIT_STORE.clear()


def make_partner_token(partner_id: str = "PAY-DEL-PARTNER-1", phone: str = "+919876543210") -> str:
    return create_access_token(
        data={
            "sub": partner_id,
            "partner_id": partner_id,
            "account_type": "delivery_partner",
            "role": "delivery_partner",
            "phone": phone,
        },
        expires_delta=timedelta(hours=2),
    )


def make_admin_token(email: str = "admin@payent.in") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Operations Admin",
        "role": "admin",
        "password_hash": hash_password("AdminPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "admin", "account_type": "admin"},
        expires_delta=timedelta(hours=2),
    )


def make_customer_token(email: str = "customer@example.com") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Customer",
        "role": "customer",
        "password_hash": hash_password("CustomerPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "customer", "account_type": "customer"},
        expires_delta=timedelta(hours=2),
    )


def seed_partner(partner_id: str, status: str = "ACTIVE", name: str = "Rider Test", phone: str = "+919876500001"):
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": name,
        "phone": phone,
        "email": f"{partner_id.lower()}@test.payent.in",
        "status": status,
        "is_online": True,
        "is_busy": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def seed_delivery(delivery_id: str, partner_id: str):
    MOCK_DELIVERIES[delivery_id] = {
        "id": delivery_id,
        "delivery_boy_id": partner_id,
        "order_id": "ORD-1234",
        "status": "ACCEPTED",
        "pickup_address": "123 Indiranagar, Bangalore",
        "delivery_address": "456 Koramangala, Bangalore",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# ==============================================================================
# 1. AUTHENTICATION & RBAC ENFORCEMENT
# ==============================================================================

def test_auth_enforcement_partner_issues_and_faqs():
    """Verifies that missing, customer, admin, deleted, and suspended tokens are rejected."""
    seed_partner("PAY-DEL-ACTIVE", status="ACTIVE")
    seed_partner("PAY-DEL-DELETED", status="DELETED")
    seed_partner("PAY-DEL-SUSPENDED", status="SUSPENDED")
    seed_partner("PAY-DEL-BLOCKED", status="BLOCKED")

    active_tok = make_partner_token("PAY-DEL-ACTIVE")
    deleted_tok = make_partner_token("PAY-DEL-DELETED")
    suspended_tok = make_partner_token("PAY-DEL-SUSPENDED")
    blocked_tok = make_partner_token("PAY-DEL-BLOCKED")
    admin_tok = make_admin_token()
    customer_tok = make_customer_token()

    endpoints = [
        ("POST", "/api/delivery-partner/issues", {"category": "PAYMENT", "subject": "Test", "description": "Details"}),
        ("GET", "/api/delivery-partner/issues", None),
        ("GET", "/api/delivery-partner/issues/ISS-TEST-1", None),
        ("POST", "/api/delivery-partner/issues/ISS-TEST-1/messages", {"body": "Reply"}),
        ("GET", "/api/delivery-partner/faqs", None),
    ]

    for method, path, body in endpoints:
        # 1. Missing token -> 401
        r_anon = client.request(method, path, json=body)
        assert r_anon.status_code == 401, f"{method} {path} should reject unauthenticated request with 401"

        # 2. Customer token -> 403
        r_cust = client.request(method, path, json=body, headers={"Authorization": f"Bearer {customer_tok}"})
        assert r_cust.status_code == 403, f"{method} {path} should reject customer token with 403"

        # 3. Admin token -> 403 (partner endpoints require delivery partner token)
        r_admin = client.request(method, path, json=body, headers={"Authorization": f"Bearer {admin_tok}"})
        assert r_admin.status_code == 403, f"{method} {path} should reject admin token with 403"

        # 4. Deleted partner token -> 401
        r_del = client.request(method, path, json=body, headers={"Authorization": f"Bearer {deleted_tok}"})
        assert r_del.status_code == 401, f"{method} {path} should reject deleted partner with 401"

        # 5. Suspended partner token -> 403
        r_susp = client.request(method, path, json=body, headers={"Authorization": f"Bearer {suspended_tok}"})
        assert r_susp.status_code == 403, f"{method} {path} should reject suspended partner with 403"

        # 6. Blocked partner token -> 403
        r_blk = client.request(method, path, json=body, headers={"Authorization": f"Bearer {blocked_tok}"})
        assert r_blk.status_code == 403, f"{method} {path} should reject blocked partner with 403"


# ==============================================================================
# 2. ISSUE CREATION & VALIDATION
# ==============================================================================

def test_create_issue_validation():
    """Asserts validation on category, priority, subject, and description."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    tok = make_partner_token("PAY-DEL-1")
    headers = {"Authorization": f"Bearer {tok}"}

    # Invalid category
    r_cat = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "INVALID_CATEGORY_XYZ",
        "subject": "Valid Subject",
        "description": "Valid Description",
    })
    assert r_cat.status_code == 400
    assert "Invalid category" in r_cat.json()["detail"]

    # Invalid priority
    r_pri = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "PAYMENT",
        "priority": "CRITICAL_SUPER",
        "subject": "Valid Subject",
        "description": "Valid Description",
    })
    assert r_pri.status_code == 400
    assert "Invalid priority" in r_pri.json()["detail"]

    # Empty / whitespace subject
    r_subj = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "PAYMENT",
        "subject": "   ",
        "description": "Valid Description",
    })
    assert r_subj.status_code == 400 or r_subj.status_code == 422

    # Empty / whitespace description
    r_desc = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "PAYMENT",
        "subject": "Valid Subject",
        "description": "   ",
    })
    assert r_desc.status_code == 400 or r_desc.status_code == 422

    # Subject > 150 chars
    r_long_subj = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "PAYMENT",
        "subject": "A" * 151,
        "description": "Valid Description",
    })
    assert r_long_subj.status_code == 422

    # Description > 2000 chars
    r_long_desc = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "PAYMENT",
        "subject": "Valid Subject",
        "description": "D" * 2001,
    })
    assert r_long_desc.status_code == 422


def test_create_issue_success_and_plain_text():
    """Asserts successful issue creation, default priority, and plain-text persistence."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    tok = make_partner_token("PAY-DEL-1")
    headers = {"Authorization": f"Bearer {tok}"}

    raw_subject = "<script>alert('pwn')</script> Payment mismatch"
    raw_desc = "<b>Important</b>: Fare calculated was 50 & 100 > 90."

    res = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "PAYMENT",
        "subject": raw_subject,
        "description": raw_desc,
    })
    assert res.status_code == 201
    data = res.json()
    assert data["success"] is True

    issue = data["issue"]
    assert issue["partner_id"] == "PAY-DEL-1"
    assert issue["category"] == "PAYMENT"
    assert issue["priority"] == "MEDIUM"
    assert issue["status"] == "OPEN"
    # Plain text: not stripped, verbatim
    assert issue["subject"] == raw_subject
    assert issue["description"] == raw_desc

    first_msg = data["message"]
    assert first_msg["author_type"] == "PARTNER"
    assert first_msg["author_id"] == "PAY-DEL-1"
    assert first_msg["body"] == raw_desc

    # Verify persisted in mock storage
    issue_id = issue["id"]
    assert issue_id in delivery_database.MOCK_DELIVERY_AGENT_ISSUES
    stored_issue = delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_id]
    assert stored_issue["subject"] == raw_subject
    assert stored_issue["description"] == raw_desc


# ==============================================================================
# 3. BOLA ON DELIVERY ID & RESOURCE ACCESS
# ==============================================================================

def test_delivery_id_bola_protection():
    """Asserts partner can only attach their own deliveryId to an issue."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    seed_partner("PAY-DEL-2", status="ACTIVE")
    seed_delivery("DEL-OWNED", "PAY-DEL-1")
    seed_delivery("DEL-OTHER", "PAY-DEL-2")

    tok_p1 = make_partner_token("PAY-DEL-1")
    headers_p1 = {"Authorization": f"Bearer {tok_p1}"}

    # 1. Partner 1 attaches non-existent delivery -> 404
    r_nonexistent = client.post("/api/delivery-partner/issues", headers=headers_p1, json={
        "category": "APP_ISSUE",
        "subject": "Missing order",
        "description": "Order not appearing",
        "deliveryId": "DEL-NONEXISTENT",
    })
    assert r_nonexistent.status_code == 404

    # 2. Partner 1 attaches Partner 2's delivery -> 404
    r_other = client.post("/api/delivery-partner/issues", headers=headers_p1, json={
        "category": "APP_ISSUE",
        "subject": "Wrong order",
        "description": "Order attached to other partner",
        "deliveryId": "DEL-OTHER",
    })
    assert r_other.status_code == 404

    # 3. Partner 1 attaches own delivery -> 201
    r_own = client.post("/api/delivery-partner/issues", headers=headers_p1, json={
        "category": "APP_ISSUE",
        "subject": "My order",
        "description": "Correct delivery issue",
        "deliveryId": "DEL-OWNED",
    })
    assert r_own.status_code == 201
    assert r_own.json()["issue"]["delivery_id"] == "DEL-OWNED"


def test_issues_list_and_isolation():
    """Verifies that listing issues only returns own issues, supporting pagination and filters."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    seed_partner("PAY-DEL-2", status="ACTIVE")
    tok_p1 = make_partner_token("PAY-DEL-1")
    tok_p2 = make_partner_token("PAY-DEL-2")

    # Partner 1 creates 3 issues
    for i in range(3):
        client.post("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p1}"}, json={
            "category": "GEAR_DAMAGE",
            "subject": f"P1 Issue {i}",
            "description": f"Damage detail {i}",
        })

    # Partner 2 creates 2 issues
    for i in range(2):
        client.post("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p2}"}, json={
            "category": "PAYMENT",
            "subject": f"P2 Issue {i}",
            "description": f"Payment detail {i}",
        })

    # Partner 1 lists issues
    r_p1 = client.get("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p1}"})
    assert r_p1.status_code == 200
    p1_data = r_p1.json()
    assert p1_data["total"] == 3
    assert len(p1_data["issues"]) == 3
    # Ensure no Partner 2 issues appear
    for iss in p1_data["issues"]:
        assert iss["partner_id"] == "PAY-DEL-1"

    # Partner 2 lists issues
    r_p2 = client.get("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p2}"})
    assert r_p2.status_code == 200
    p2_data = r_p2.json()
    assert p2_data["total"] == 2
    for iss in p2_data["issues"]:
        assert iss["partner_id"] == "PAY-DEL-2"

    # Pagination on Partner 1
    r_paged = client.get("/api/delivery-partner/issues?limit=2&offset=0", headers={"Authorization": f"Bearer {tok_p1}"})
    assert r_paged.status_code == 200
    assert len(r_paged.json()["issues"]) == 2
    assert r_paged.json()["total"] == 3


def test_issue_detail_and_bola():
    """Verifies GET /issues/{id} allows owner access and returns 404 for another partner."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    seed_partner("PAY-DEL-2", status="ACTIVE")
    tok_p1 = make_partner_token("PAY-DEL-1")
    tok_p2 = make_partner_token("PAY-DEL-2")

    # P1 creates issue
    res = client.post("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p1}"}, json={
        "category": "CUSTOMER_DISPUTE",
        "subject": "Customer refused OTP",
        "description": "Customer was argumentative.",
    })
    issue_id = res.json()["issue"]["id"]

    # P1 reads own issue detail
    r_own = client.get(f"/api/delivery-partner/issues/{issue_id}", headers={"Authorization": f"Bearer {tok_p1}"})
    assert r_own.status_code == 200
    data = r_own.json()
    assert data["issue"]["id"] == issue_id
    assert len(data["messages"]) == 1
    assert data["messages"][0]["body"] == "Customer was argumentative."

    # P2 attempts to read P1's issue -> 404
    r_other = client.get(f"/api/delivery-partner/issues/{issue_id}", headers={"Authorization": f"Bearer {tok_p2}"})
    assert r_other.status_code == 404
    assert "not found" in r_other.json()["detail"].lower()

    # P1 reads non-existent issue -> 404
    r_non = client.get("/api/delivery-partner/issues/ISS-NONEXISTENT", headers={"Authorization": f"Bearer {tok_p1}"})
    assert r_non.status_code == 404


# ==============================================================================
# 4. MESSAGING & CLOSED ISSUE REJECTION
# ==============================================================================

def test_issue_reply_success_and_bola():
    """Verifies replying to an issue appends message, updates timestamp, and enforces BOLA."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    seed_partner("PAY-DEL-2", status="ACTIVE")
    tok_p1 = make_partner_token("PAY-DEL-1")
    tok_p2 = make_partner_token("PAY-DEL-2")

    # P1 creates issue
    res = client.post("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p1}"}, json={
        "category": "OTHER",
        "subject": "Flat tyre",
        "description": "Need assistance near MG Road",
    })
    issue_id = res.json()["issue"]["id"]

    # P2 attempts to reply -> 404
    r_other = client.post(
        f"/api/delivery-partner/issues/{issue_id}/messages",
        headers={"Authorization": f"Bearer {tok_p2}"},
        json={"body": "I can help."},
    )
    assert r_other.status_code == 404

    # P1 replies with empty body -> 400
    r_empty = client.post(
        f"/api/delivery-partner/issues/{issue_id}/messages",
        headers={"Authorization": f"Bearer {tok_p1}"},
        json={"body": "   "},
    )
    assert r_empty.status_code == 400

    # P1 replies with plain text
    reply_body = "Tyre repair mechanic found. Will update soon. <i>Status</i>"
    r_reply = client.post(
        f"/api/delivery-partner/issues/{issue_id}/messages",
        headers={"Authorization": f"Bearer {tok_p1}"},
        json={"body": reply_body},
    )
    assert r_reply.status_code == 201
    assert r_reply.json()["message"]["body"] == reply_body
    assert r_reply.json()["message"]["author_type"] == "PARTNER"

    # Detail now has 2 messages
    detail = client.get(f"/api/delivery-partner/issues/{issue_id}", headers={"Authorization": f"Bearer {tok_p1}"}).json()
    assert len(detail["messages"]) == 2
    assert detail["messages"][1]["body"] == reply_body


def test_issue_reply_closed_rejected():
    """Asserts that replying to a CLOSED issue returns 400 and does NOT reopen it."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    tok_p1 = make_partner_token("PAY-DEL-1")

    # Create issue
    res = client.post("/api/delivery-partner/issues", headers={"Authorization": f"Bearer {tok_p1}"}, json={
        "category": "ACCIDENT",
        "subject": "Minor skid",
        "description": "Fell on gravel, safe now.",
    })
    issue_id = res.json()["issue"]["id"]

    # Admin marks issue CLOSED in storage
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_id]["status"] = "CLOSED"

    # Partner attempts to reply
    r_reply = client.post(
        f"/api/delivery-partner/issues/{issue_id}/messages",
        headers={"Authorization": f"Bearer {tok_p1}"},
        json={"body": "Actually one more thing happened."},
    )
    assert r_reply.status_code == 400
    assert "closed" in r_reply.json()["detail"].lower()

    # Confirm status is still CLOSED and message was not added
    assert delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_id]["status"] == "CLOSED"
    detail = client.get(f"/api/delivery-partner/issues/{issue_id}", headers={"Authorization": f"Bearer {tok_p1}"}).json()
    assert len(detail["messages"]) == 1


# ==============================================================================
# 5. RATE LIMITING
# ==============================================================================

def test_rate_limiting_issues_and_messages():
    """Asserts 5 issues/hr limit (6th locks) and 20 messages/min limit (21st locks)."""
    seed_partner("PAY-DEL-RL", status="ACTIVE")
    tok = make_partner_token("PAY-DEL-RL")
    headers = {"Authorization": f"Bearer {tok}"}

    # 1. Issue creation rate limit: 5 allowed, 6th rejected
    for i in range(5):
        r_create = client.post("/api/delivery-partner/issues", headers=headers, json={
            "category": "OTHER",
            "subject": f"Issue RL {i}",
            "description": f"Description RL {i}",
        })
        assert r_create.status_code == 201, f"Attempt {i+1} should succeed"

    # 6th request triggers 429
    r_sixth = client.post("/api/delivery-partner/issues", headers=headers, json={
        "category": "OTHER",
        "subject": "Issue RL 6",
        "description": "Description RL 6",
    })
    assert r_sixth.status_code == 429
    assert "Rate limit exceeded" in r_sixth.json()["detail"]

    # 2. Message reply rate limit: 20 allowed, 21st rejected
    # Seed an issue directly
    issue_id = "ISS-MSG-RL"
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES[issue_id] = {
        "id": issue_id,
        "partner_id": "PAY-DEL-RL",
        "category": "OTHER",
        "priority": "MEDIUM",
        "status": "OPEN",
        "subject": "Msg RL Test",
        "description": "Initial msg",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    for i in range(20):
        r_msg = client.post(f"/api/delivery-partner/issues/{issue_id}/messages", headers=headers, json={
            "body": f"Reply message {i}",
        })
        assert r_msg.status_code == 201, f"Message attempt {i+1} should succeed"

    # 21st message triggers 429
    r_msg_locked = client.post(f"/api/delivery-partner/issues/{issue_id}/messages", headers=headers, json={
        "body": "Message 21 triggers rate limit",
    })
    assert r_msg_locked.status_code == 429
    assert "Rate limit exceeded" in r_msg_locked.json()["detail"]


# ==============================================================================
# 6. KNOWLEDGE BASE FAQS
# ==============================================================================

def test_faqs_published_only_and_cache_control():
    """Asserts that only published FAQs are returned, with ordering, filters, and Cache-Control header."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    tok = make_partner_token("PAY-DEL-1")
    headers = {"Authorization": f"Bearer {tok}"}

    # Seed FAQs in mock storage: published and unpublished
    delivery_database.MOCK_DELIVERY_FAQS = {
        "FAQ-1": {
            "id": "FAQ-1",
            "category": "ONBOARDING",
            "question": "How to register?",
            "answer": "Complete registration form.",
            "sort_order": 2,
            "is_published": True,
            "language": "en",
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
        },
        "FAQ-2": {
            "id": "FAQ-2",
            "category": "ONBOARDING",
            "question": "What documents are needed?",
            "answer": "Driving license and Aadhaar.",
            "sort_order": 1,
            "is_published": True,
            "language": "en",
            "created_at": "2026-01-01T00:00:01Z",
            "updated_at": "2026-01-01T00:00:01Z",
        },
        "FAQ-3": {
            "id": "FAQ-3",
            "category": "EARNINGS",
            "question": "When are payouts made?",
            "answer": "Weekly on Wednesdays.",
            "sort_order": 1,
            "is_published": True,
            "language": "en",
            "created_at": "2026-01-01T00:00:02Z",
            "updated_at": "2026-01-01T00:00:02Z",
        },
        "FAQ-4-DRAFT": {
            "id": "FAQ-4-DRAFT",
            "category": "EARNINGS",
            "question": "Internal Draft FAQ?",
            "answer": "Not yet public.",
            "sort_order": 0,
            "is_published": False,  # UNPUBLISHED
            "language": "en",
            "created_at": "2026-01-01T00:00:03Z",
            "updated_at": "2026-01-01T00:00:03Z",
        },
        "FAQ-5-HI": {
            "id": "FAQ-5-HI",
            "category": "GENERAL",
            "question": "Payent क्या है?",
            "answer": "Payent एक टेक गियर रेंटल प्लेटफॉर्म है।",
            "sort_order": 1,
            "is_published": True,
            "language": "hi",
            "created_at": "2026-01-01T00:00:04Z",
            "updated_at": "2026-01-01T00:00:04Z",
        },
    }

    # 1. Fetch all published FAQs
    res = client.get("/api/delivery-partner/faqs", headers=headers)
    assert res.status_code == 200
    # Assert Cache-Control header
    assert res.headers.get("cache-control") == "private, max-age=300"

    data = res.json()
    assert data["success"] is True
    faqs = data["faqs"]
    assert len(faqs) == 4  # 4 published, draft excluded

    # Assert unpublished FAQ is NEVER in response
    faq_ids = [f["id"] for f in faqs]
    assert "FAQ-4-DRAFT" not in faq_ids

    # Assert no admin fields leaked
    for f in faqs:
        assert "audit" not in f
        assert "admin" not in f
        assert "notes" not in f

    # 2. Filter by category
    res_earn = client.get("/api/delivery-partner/faqs?category=EARNINGS", headers=headers)
    assert res_earn.status_code == 200
    earn_faqs = res_earn.json()["faqs"]
    assert len(earn_faqs) == 1
    assert earn_faqs[0]["id"] == "FAQ-3"

    # 3. Filter by language
    res_hi = client.get("/api/delivery-partner/faqs?language=hi", headers=headers)
    assert res_hi.status_code == 200
    hi_faqs = res_hi.json()["faqs"]
    assert len(hi_faqs) == 1
    assert hi_faqs[0]["id"] == "FAQ-5-HI"

    # 4. Assert sorting: category ASC, sort_order ASC
    # Onboarding has sort_order 1 (FAQ-2) before sort_order 2 (FAQ-1)
    res_onboard = client.get("/api/delivery-partner/faqs?category=ONBOARDING", headers=headers)
    assert res_onboard.status_code == 200
    onboard_faqs = res_onboard.json()["faqs"]
    assert len(onboard_faqs) == 2
    assert onboard_faqs[0]["id"] == "FAQ-2"
    assert onboard_faqs[1]["id"] == "FAQ-1"


# ==============================================================================
# 7. MISSING TABLE BEHAVIOR (503)
# ==============================================================================

def test_missing_table_503_behavior():
    """Simulates absent database tables and asserts 503 Service Unavailable."""
    seed_partner("PAY-DEL-1", status="ACTIVE")
    tok = make_partner_token("PAY-DEL-1")
    headers = {"Authorization": f"Bearer {tok}"}

    # Set mock tables to None to simulate missing table state
    delivery_database.MOCK_DELIVERY_AGENT_ISSUES = None
    delivery_database.MOCK_DELIVERY_FAQS = None

    try:
        # POST /issues
        r_post = client.post("/api/delivery-partner/issues", headers=headers, json={
            "category": "PAYMENT",
            "subject": "Table Missing",
            "description": "Should fail with 503",
        })
        assert r_post.status_code == 503

        # GET /issues
        r_get_issues = client.get("/api/delivery-partner/issues", headers=headers)
        assert r_get_issues.status_code == 503

        # GET /issues/{id}
        r_get_detail = client.get("/api/delivery-partner/issues/ISS-TEST", headers=headers)
        assert r_get_detail.status_code == 503

        # POST /issues/{id}/messages
        r_msg = client.post("/api/delivery-partner/issues/ISS-TEST/messages", headers=headers, json={
            "body": "Should fail with 503",
        })
        assert r_msg.status_code == 503

        # GET /faqs
        r_faqs = client.get("/api/delivery-partner/faqs", headers=headers)
        assert r_faqs.status_code == 503
    finally:
        delivery_database.MOCK_DELIVERY_AGENT_ISSUES = {}
        delivery_database.MOCK_DELIVERY_FAQS = {}
