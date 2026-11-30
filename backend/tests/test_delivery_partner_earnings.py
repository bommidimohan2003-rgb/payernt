"""
Payent Delivery Partner Earnings API Test Suite
Tests partner-facing endpoints in backend/delivery_partner_router.py:
- GET /api/delivery-partner/earnings/summary (auth, BOLA, summary aggregation, integer paise)
- GET /api/delivery-partner/earnings (auth, BOLA, pagination, status filtering, omission of admin fields)
- Suspended (403) and Soft-deleted (404) partner enforcement
- Missing table (503) error handling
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
from database import MOCK_USERS
import delivery_database
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_mock_state():
    """Resets mock storage between tests."""
    MOCK_USERS.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    delivery_database.MOCK_DELIVERY_EARNINGS = {}
    delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS = []
    yield
    MOCK_USERS.clear()
    MOCK_DELIVERY_PARTNERS.clear()
    MOCK_DELIVERY_PARTNER_CREDENTIALS.clear()
    delivery_database.MOCK_DELIVERY_EARNINGS = {}
    delivery_database.MOCK_DELIVERY_PAYOUT_SETTINGS = []


def make_partner(partner_id: str = "PAY-DEL-PARTNER-1", status: str = "ACTIVE") -> str:
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "full_name": f"Partner {partner_id}",
        "phone": "+919876543210",
        "email": f"{partner_id.lower()}@example.com",
        "status": status,
        "is_deleted": status == "DELETED",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return create_access_token(
        data={
            "sub": partner_id,
            "partner_id": partner_id,
            "account_type": "delivery_partner",
            "role": "delivery_partner",
            "phone": "+919876543210",
        },
        expires_delta=timedelta(hours=2),
    )


def make_customer_token(email: str = "customer@example.com") -> str:
    MOCK_USERS[email] = {
        "email": email,
        "full_name": "Customer User",
        "role": "customer",
        "password_hash": hash_password("CustomerPass123!"),
    }
    return create_access_token(
        data={"sub": email, "role": "customer", "account_type": "customer"},
        expires_delta=timedelta(hours=2),
    )


# ==============================================================================
# AUTH & ROLE TESTS
# ==============================================================================

def test_earnings_summary_no_token_returns_401():
    resp = client.get("/api/delivery-partner/earnings/summary")
    assert resp.status_code == 401


def test_earnings_summary_customer_token_returns_403():
    token = make_customer_token()
    resp = client.get(
        "/api/delivery-partner/earnings/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


def test_earnings_list_no_token_returns_401():
    resp = client.get("/api/delivery-partner/earnings")
    assert resp.status_code == 401


def test_earnings_list_customer_token_returns_403():
    token = make_customer_token()
    resp = client.get(
        "/api/delivery-partner/earnings",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ==============================================================================
# SUMMARY AGGREGATION & INTEGER PAISE
# ==============================================================================

def test_earnings_summary_aggregates_correctly():
    p1_token = make_partner("PARTNER-1")
    p2_token = make_partner("PARTNER-2")

    # Add earnings for PARTNER-1
    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-1"] = {
        "id": "ERN-1",
        "partner_id": "PARTNER-1",
        "delivery_id": "DEL-1",
        "delivery_type": "OUTBOUND",
        "amount_paise": 15000,
        "status": "PENDING",
        "settings_id": "SET-1",
        "accrued_at": "2026-11-28T10:00:00Z",
        "approved_by": None,
    }
    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-2"] = {
        "id": "ERN-2",
        "partner_id": "PARTNER-1",
        "delivery_id": "DEL-2",
        "delivery_type": "OUTBOUND",
        "amount_paise": 20000,
        "status": "APPROVED",
        "settings_id": "SET-1",
        "accrued_at": "2026-11-29T10:00:00Z",
        "approved_by": "admin@payent.in",
    }
    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-3"] = {
        "id": "ERN-3",
        "partner_id": "PARTNER-1",
        "delivery_id": "DEL-3",
        "delivery_type": "RETURN",
        "amount_paise": 25000,
        "status": "PAID",
        "settings_id": "SET-1",
        "accrued_at": "2026-11-27T10:00:00Z",
        "paid_reference": "TXN12345",
    }

    # Add earnings for PARTNER-2 (must not leak into PARTNER-1)
    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-4"] = {
        "id": "ERN-4",
        "partner_id": "PARTNER-2",
        "delivery_id": "DEL-4",
        "delivery_type": "OUTBOUND",
        "amount_paise": 99999,
        "status": "PAID",
        "settings_id": "SET-1",
        "accrued_at": "2026-11-29T10:00:00Z",
    }

    resp = client.get(
        "/api/delivery-partner/earnings/summary",
        headers={"Authorization": f"Bearer {p1_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["success"] is True
    assert data["currency"] == "INR"
    assert isinstance(data["totalEarnedPaise"], int)
    assert isinstance(data["pendingPaise"], int)
    assert isinstance(data["approvedPaise"], int)
    assert isinstance(data["paidPaise"], int)

    assert data["pendingPaise"] == 15000
    assert data["approvedPaise"] == 20000
    assert data["paidPaise"] == 25000
    assert data["totalEarnedPaise"] == 45000  # approved + paid


def test_earnings_summary_empty_when_no_earnings():
    token = make_partner("PARTNER-NEW")
    resp = client.get(
        "/api/delivery-partner/earnings/summary",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["totalEarnedPaise"] == 0
    assert data["pendingPaise"] == 0
    assert data["approvedPaise"] == 0
    assert data["paidPaise"] == 0


# ==============================================================================
# BOLA ISOLATION & LIST PAGINATION
# ==============================================================================

def test_earnings_list_bola_isolation():
    p1_token = make_partner("PARTNER-A")
    p2_token = make_partner("PARTNER-B")

    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-A"] = {
        "id": "ERN-A",
        "partner_id": "PARTNER-A",
        "delivery_id": "DEL-A",
        "delivery_type": "OUTBOUND",
        "amount_paise": 10000,
        "status": "APPROVED",
        "settings_id": "SET-1",
        "accrued_at": "2026-11-28T10:00:00Z",
        "approved_by": "admin@payent.in",
    }
    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-B"] = {
        "id": "ERN-B",
        "partner_id": "PARTNER-B",
        "delivery_id": "DEL-B",
        "delivery_type": "RETURN",
        "amount_paise": 12000,
        "status": "PAID",
        "settings_id": "SET-1",
        "accrued_at": "2026-11-29T10:00:00Z",
    }

    # Partner A sees only ERN-A
    resp_a = client.get("/api/delivery-partner/earnings", headers={"Authorization": f"Bearer {p1_token}"})
    assert resp_a.status_code == 200
    items_a = resp_a.json()["earnings"]
    assert len(items_a) == 1
    assert items_a[0]["id"] == "ERN-A"
    assert items_a[0]["amountPaise"] == 10000
    assert isinstance(items_a[0]["amountPaise"], int)

    # Partner B sees only ERN-B
    resp_b = client.get("/api/delivery-partner/earnings", headers={"Authorization": f"Bearer {p2_token}"})
    assert resp_b.status_code == 200
    items_b = resp_b.json()["earnings"]
    assert len(items_b) == 1
    assert items_b[0]["id"] == "ERN-B"
    assert items_b[0]["amountPaise"] == 12000


def test_earnings_list_omits_sensitive_admin_fields():
    token = make_partner("PARTNER-SENSITIVE")
    delivery_database.MOCK_DELIVERY_EARNINGS["ERN-SECRET"] = {
        "id": "ERN-SECRET",
        "partner_id": "PARTNER-SENSITIVE",
        "delivery_id": "DEL-S",
        "delivery_type": "OUTBOUND",
        "amount_paise": 15000,
        "status": "APPROVED",
        "settings_id": "SETTING-INTERNAL-UUID-SECRET",
        "accrued_at": "2026-11-28T10:00:00Z",
        "approved_by": "superadmin-secret@payent.in",
    }

    resp = client.get("/api/delivery-partner/earnings", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    item = resp.json()["earnings"][0]

    assert "approved_by" not in item
    assert "approvedBy" not in item
    assert "settings_id" not in item
    assert "settingsId" not in item


def test_earnings_list_pagination_and_status_filter():
    token = make_partner("PARTNER-PAGINATE")
    for i in range(5):
        status = "APPROVED" if i % 2 == 0 else "PENDING"
        earn_id = f"ERN-PAG-{i}"
        delivery_database.MOCK_DELIVERY_EARNINGS[earn_id] = {
            "id": earn_id,
            "partner_id": "PARTNER-PAGINATE",
            "delivery_id": f"DEL-PAG-{i}",
            "delivery_type": "OUTBOUND",
            "amount_paise": 10000 + (i * 1000),
            "status": status,
            "settings_id": "SET-1",
            "accrued_at": f"2026-11-28T1{i}:00:00Z",
        }

    # Limit=2, Offset=0
    resp1 = client.get("/api/delivery-partner/earnings?limit=2&offset=0", headers={"Authorization": f"Bearer {token}"})
    assert resp1.status_code == 200
    d1 = resp1.json()
    assert d1["total"] == 5
    assert len(d1["earnings"]) == 2

    # Filter status=APPROVED (3 items: 0, 2, 4)
    resp2 = client.get("/api/delivery-partner/earnings?status=APPROVED", headers={"Authorization": f"Bearer {token}"})
    assert resp2.status_code == 200
    d2 = resp2.json()
    assert d2["total"] == 3
    for it in d2["earnings"]:
        assert it["status"] == "APPROVED"


# ==============================================================================
# SOFT-DELETED & SUSPENDED ENFORCEMENT
# ==============================================================================

def test_soft_deleted_partner_rejected():
    token = make_partner("PARTNER-DELETED", status="DELETED")
    resp_sum = client.get("/api/delivery-partner/earnings/summary", headers={"Authorization": f"Bearer {token}"})
    assert resp_sum.status_code in (401, 404)

    resp_list = client.get("/api/delivery-partner/earnings", headers={"Authorization": f"Bearer {token}"})
    assert resp_list.status_code in (401, 404)


def test_suspended_partner_returns_403():
    token = make_partner("PARTNER-SUSPENDED", status="SUSPENDED")
    resp_sum = client.get("/api/delivery-partner/earnings/summary", headers={"Authorization": f"Bearer {token}"})
    assert resp_sum.status_code == 403

    resp_list = client.get("/api/delivery-partner/earnings", headers={"Authorization": f"Bearer {token}"})
    assert resp_list.status_code == 403


# ==============================================================================
# MISSING TABLE 503 ERROR
# ==============================================================================

def test_missing_table_returns_503():
    token = make_partner("PARTNER-503")
    delivery_database.MOCK_DELIVERY_EARNINGS = None

    resp_sum = client.get("/api/delivery-partner/earnings/summary", headers={"Authorization": f"Bearer {token}"})
    assert resp_sum.status_code == 503

    resp_list = client.get("/api/delivery-partner/earnings", headers={"Authorization": f"Bearer {token}"})
    assert resp_list.status_code == 503
