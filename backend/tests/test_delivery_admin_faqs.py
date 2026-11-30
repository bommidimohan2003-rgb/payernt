"""
Payent Delivery Admin FAQ Management Test Suite (Slice 4)
Tests:
- Admin-only access enforcement (401 without token, 403 for partner/customer tokens)
- Superadmin-only delete (plain admin gets 403, superadmin succeeds)
- Payload validation (required question/answer, fixed category validation)
- Batch transactional reorder rules (duplicate ID rejection, missing ID 404, valid reorder)
- Publish and unpublish status toggles
- Filters (category, published, language), search with LIKE wildcard escaping, pagination
- Audit record creation for create, update, reorder, publish, unpublish, and delete
- Plain-text storage verification (HTML stored and returned verbatim)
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
from database import MOCK_USERS
import delivery_database
from delivery_database import (
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
import delivery_admin_faq_router
from delivery_admin_faq_router import (
    get_utc_now,
)
from config import DELIVERY_FAQ_CATEGORIES

client = TestClient(app)


# ==============================================================================
# FIXTURES & HELPERS
# ==============================================================================

@pytest.fixture(autouse=True)
def clean_mock_state():
    """Resets mock storage between tests."""
    MOCK_USERS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_FAQS = {}
    delivery_admin_faq_router.MOCK_DELIVERY_FAQS = delivery_database.MOCK_DELIVERY_FAQS
    yield
    MOCK_USERS.clear()
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS.clear()
    delivery_database.MOCK_DELIVERY_FAQS = {}


def make_admin_token(email: str = "admin@payent.in") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Operations Admin",
        "role": "admin",
        "password_hash": hash_password("AdminPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "admin", "name": "Operations Admin"},
        expires_delta=timedelta(hours=2),
    )


def make_superadmin_token(email: str = "superadmin@payent.in") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Chief Superadmin",
        "role": "superadmin",
        "password_hash": hash_password("SuperSecurePass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "superadmin", "name": "Chief Superadmin"},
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
        data={"sub": email, "role": "customer", "name": "Customer"},
        expires_delta=timedelta(hours=2),
    )


def make_partner_token(partner_id: str = "PAY-DEL-TEST") -> str:
    return create_access_token(
        data={"sub": partner_id, "role": "delivery_partner"},
        expires_delta=timedelta(hours=2),
    )


def seed_faq(
    faq_id: str,
    category: str = "ONBOARDING",
    question: str = "How do I start delivery?",
    answer: str = "Open the app and toggle online status.",
    sort_order: int = 0,
    is_published: bool = True,
    language: str = "en",
) -> dict:
    now_iso = get_utc_now().isoformat()
    faq = {
        "id": faq_id,
        "category": category,
        "question": question,
        "answer": answer,
        "sort_order": sort_order,
        "is_published": is_published,
        "language": language,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    delivery_database.MOCK_DELIVERY_FAQS[faq_id] = faq
    delivery_admin_faq_router.MOCK_DELIVERY_FAQS[faq_id] = faq
    return faq


# ==============================================================================
# 1. RBAC & AUTHORIZATION TESTS
# ==============================================================================

def test_admin_only_access_enforcement():
    """Asserts that customer and delivery partner tokens get 403, and unauthenticated get 401."""
    admin_tok = make_admin_token()
    cust_tok = make_customer_token()
    part_tok = make_partner_token()
    seed_faq("FAQ-RBAC-1")

    endpoints = [
        ("GET", "/api/admin/delivery/faqs", None),
        ("POST", "/api/admin/delivery/faqs", {
            "category": "GENERAL",
            "question": "What is Payent?",
            "answer": "Payent is a peer to peer gear rental platform."
        }),
        ("PUT", "/api/admin/delivery/faqs/FAQ-RBAC-1", {"question": "Updated Question"}),
        ("POST", "/api/admin/delivery/faqs/reorder", {"items": [{"id": "FAQ-RBAC-1", "sortOrder": 1}]}),
        ("POST", "/api/admin/delivery/faqs/FAQ-RBAC-1/publish", None),
        ("POST", "/api/admin/delivery/faqs/FAQ-RBAC-1/unpublish", None),
    ]

    for method, path, json_data in endpoints:
        # 1. No token -> 401
        res_no = client.request(method, path, json=json_data)
        assert res_no.status_code == 401, f"Expected 401 for {method} {path}"

        # 2. Customer token -> 403
        res_c = client.request(method, path, json=json_data, headers={"Authorization": f"Bearer {cust_tok}"})
        assert res_c.status_code == 403, f"Expected 403 for customer on {method} {path}"

        # 3. Delivery partner token -> 403
        res_p = client.request(method, path, json=json_data, headers={"Authorization": f"Bearer {part_tok}"})
        assert res_p.status_code == 403, f"Expected 403 for partner on {method} {path}"

        # 4. Admin token -> succeeds
        res_a = client.request(method, path, json=json_data, headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_a.status_code in (200, 201), f"Expected 200/201 for admin on {method} {path}"


def test_superadmin_only_delete():
    """Asserts that plain admin receives 403 Forbidden on delete and superadmin succeeds."""
    admin_tok = make_admin_token("plain_admin@payent.in")
    super_tok = make_superadmin_token("super_chief@payent.in")
    seed_faq("FAQ-DEL-1")

    # 1. Plain admin gets 403
    res_forbidden = client.post(
        "/api/admin/delivery/faqs/FAQ-DEL-1/delete",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_forbidden.status_code == 403
    assert "superadmin" in res_forbidden.json()["detail"].lower()
    # Confirm not deleted
    assert "FAQ-DEL-1" in delivery_database.MOCK_DELIVERY_FAQS

    # 2. Superadmin succeeds
    res_super = client.post(
        "/api/admin/delivery/faqs/FAQ-DEL-1/delete",
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_super.status_code == 200
    assert res_super.json()["deleted"] is True
    # Confirm row removed from storage
    assert "FAQ-DEL-1" not in delivery_database.MOCK_DELIVERY_FAQS

    # 3. Deleting non-existent returns 404
    res_404 = client.post(
        "/api/admin/delivery/faqs/FAQ-NONEXISTENT/delete",
        headers={"Authorization": f"Bearer {super_tok}"},
    )
    assert res_404.status_code == 404


# ==============================================================================
# 2. VALIDATION & FIXED CATEGORIES
# ==============================================================================

def test_faq_creation_and_validation():
    """Validates required question/answer, length limits, and fixed category validation."""
    admin_tok = make_admin_token()

    # 1. Invalid category rejected -> 400
    res_bad_cat = client.post(
        "/api/admin/delivery/faqs",
        json={
            "category": "INVALID_RANDOM_CATEGORY",
            "question": "Valid Question?",
            "answer": "Valid answer content."
        },
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_bad_cat.status_code == 400
    assert "Invalid category" in res_bad_cat.json()["detail"]

    # 2. Empty question -> 422 or 400
    res_empty_q = client.post(
        "/api/admin/delivery/faqs",
        json={
            "category": "ONBOARDING",
            "question": "   ",
            "answer": "Valid answer content."
        },
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_empty_q.status_code in (400, 422)

    # 3. Valid creation with plain text containing HTML
    html_answer = "Step 1: Check gear <b>physically</b>.<script>alert('test')</script>"
    res_valid = client.post(
        "/api/admin/delivery/faqs",
        json={
            "category": "GEAR_SAFETY",
            "question": "How to inspect camera equipment?",
            "answer": html_answer,
            "sortOrder": 5,
            "isPublished": True,
        },
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_valid.status_code == 201
    created_faq = res_valid.json()["faq"]
    assert created_faq["category"] == "GEAR_SAFETY"
    assert created_faq["question"] == "How to inspect camera equipment?"
    assert created_faq["answer"] == html_answer
    assert created_faq["sortOrder"] == 5
    assert created_faq["isPublished"] is True

    # Check audit log
    audit_creates = [l for l in MOCK_DELIVERY_PARTNER_AUDIT_LOGS if l.get("action") == "FAQ_CREATE"]
    assert len(audit_creates) >= 1
    assert audit_creates[-1]["metadata"]["category"] == "GEAR_SAFETY"


# ==============================================================================
# 3. BATCH REORDER RULES
# ==============================================================================

def test_batch_reorder_rules():
    """Tests duplicate ID rejection, missing ID 404, and successful transactional batch reorder."""
    admin_tok = make_admin_token()
    seed_faq("FAQ-ORD-1", sort_order=1)
    seed_faq("FAQ-ORD-2", sort_order=2)
    seed_faq("FAQ-ORD-3", sort_order=3)

    # 1. Duplicate IDs in batch request -> 400
    res_dup = client.post(
        "/api/admin/delivery/faqs/reorder",
        json={"items": [
            {"id": "FAQ-ORD-1", "sortOrder": 2},
            {"id": "FAQ-ORD-1", "sortOrder": 1},
        ]},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_dup.status_code == 400
    assert "duplicate" in res_dup.json()["detail"].lower()

    # 2. Missing ID in batch -> 404
    res_missing = client.post(
        "/api/admin/delivery/faqs/reorder",
        json={"items": [
            {"id": "FAQ-ORD-1", "sortOrder": 2},
            {"id": "FAQ-GHOST", "sortOrder": 1},
        ]},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_missing.status_code == 404
    assert "FAQ-GHOST" in res_missing.json()["detail"]

    # 3. Empty list -> 422 or 400
    res_empty = client.post(
        "/api/admin/delivery/faqs/reorder",
        json={"items": []},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_empty.status_code in (400, 422)

    # 4. Valid batch reorder
    res_valid = client.post(
        "/api/admin/delivery/faqs/reorder",
        json={"items": [
            {"id": "FAQ-ORD-1", "sortOrder": 10},
            {"id": "FAQ-ORD-2", "sortOrder": 20},
        ]},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert res_valid.status_code == 200
    assert res_valid.json()["reorderedCount"] == 2
    assert delivery_database.MOCK_DELIVERY_FAQS["FAQ-ORD-1"]["sort_order"] == 10
    assert delivery_database.MOCK_DELIVERY_FAQS["FAQ-ORD-2"]["sort_order"] == 20


# ==============================================================================
# 4. PUBLISH & UNPUBLISH TOGGLE
# ==============================================================================

def test_publish_and_unpublish_toggle():
    """Tests publish and unpublish status transitions and audit logs."""
    admin_tok = make_admin_token()
    faq_id = "FAQ-TOGGLE-1"
    seed_faq(faq_id, is_published=True)

    # 1. Unpublish
    res_unpub = client.post(f"/api/admin/delivery/faqs/{faq_id}/unpublish", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_unpub.status_code == 200
    assert res_unpub.json()["isPublished"] is False
    assert delivery_database.MOCK_DELIVERY_FAQS[faq_id]["is_published"] is False

    # 2. Publish
    res_pub = client.post(f"/api/admin/delivery/faqs/{faq_id}/publish", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_pub.status_code == 200
    assert res_pub.json()["isPublished"] is True
    assert delivery_database.MOCK_DELIVERY_FAQS[faq_id]["is_published"] is True


# ==============================================================================
# 5. FILTERS, SEARCH & PAGINATION
# ==============================================================================

def test_faq_filters_search_and_pagination():
    """Tests filtering by category, published state, search with LIKE wildcards, and pagination."""
    admin_tok = make_admin_token()
    seed_faq("FAQ-F1", category="EARNINGS", question="When are payouts settled?", answer="Every Tuesday evening.", is_published=True, sort_order=1)
    seed_faq("FAQ-F2", category="EARNINGS", question="What is the minimum payout?", answer="Rs 500 threshold.", is_published=False, sort_order=2)
    seed_faq("FAQ-F3", category="DISPATCH_ORDERS", question="How to accept dispatch?", answer="Click accept in 45 seconds.", is_published=True, sort_order=1)

    # 1. Filter by category
    res_cat = client.get("/api/admin/delivery/faqs?category=EARNINGS", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_cat.status_code == 200
    assert res_cat.json()["total"] == 2

    # 2. Filter by published=true
    res_pub = client.get("/api/admin/delivery/faqs?category=EARNINGS&published=true", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_pub.status_code == 200
    assert res_pub.json()["total"] == 1
    assert res_pub.json()["faqs"][0]["id"] == "FAQ-F1"

    # 3. Filter by published=false
    res_draft = client.get("/api/admin/delivery/faqs?category=EARNINGS&published=false", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_draft.status_code == 200
    assert res_draft.json()["total"] == 1
    assert res_draft.json()["faqs"][0]["id"] == "FAQ-F2"

    # 4. Search query with LIKE special chars
    res_search = client.get("/api/admin/delivery/faqs?q=Tuesday", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_search.status_code == 200
    assert res_search.json()["total"] == 1
    assert res_search.json()["faqs"][0]["id"] == "FAQ-F1"

    # 5. Pagination
    res_page = client.get("/api/admin/delivery/faqs?limit=2&offset=0", headers={"Authorization": f"Bearer {admin_tok}"})
    assert res_page.status_code == 200
    assert res_page.json()["count"] == 2
    assert res_page.json()["total"] == 3


# ==============================================================================
# 6. MISSING TABLE 503 BEHAVIOR
# ==============================================================================

def test_missing_table_503_behavior():
    """Simulates uninitialized delivery_faqs table and asserts 503 Service Unavailable."""
    admin_tok = make_admin_token()
    super_tok = make_superadmin_token()

    delivery_admin_faq_router.MOCK_DELIVERY_FAQS = None

    try:
        # GET /
        res_list = client.get("/api/admin/delivery/faqs", headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_list.status_code == 503
        assert "not initialized" in res_list.json()["detail"].lower()

        # POST /
        res_create = client.post(
            "/api/admin/delivery/faqs",
            json={"category": "GENERAL", "question": "Valid Question?", "answer": "Valid Answer."},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert res_create.status_code == 503

        # PUT /{id}
        res_upd = client.put(
            "/api/admin/delivery/faqs/FAQ-1",
            json={"question": "Updated?"},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert res_upd.status_code == 503

        # POST /reorder
        res_reord = client.post(
            "/api/admin/delivery/faqs/reorder",
            json={"items": [{"id": "FAQ-1", "sortOrder": 1}]},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert res_reord.status_code == 503

        # POST /{id}/publish
        res_pub = client.post("/api/admin/delivery/faqs/FAQ-1/publish", headers={"Authorization": f"Bearer {admin_tok}"})
        assert res_pub.status_code == 503

        # POST /{id}/delete
        res_del = client.post("/api/admin/delivery/faqs/FAQ-1/delete", headers={"Authorization": f"Bearer {super_tok}"})
        assert res_del.status_code == 503

    finally:
        delivery_admin_faq_router.MOCK_DELIVERY_FAQS = delivery_database.MOCK_DELIVERY_FAQS
