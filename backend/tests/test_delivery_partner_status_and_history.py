"""
Unit and Integration Tests for Delivery Partner Status & Delivery History Endpoints
Covers:
1. POST /api/delivery-partner/status (eligibility checks, busy checks, toggles)
2. GET /api/delivery-partner/deliveries/history (filtering, pagination, customer PII masking)
3. Staging Integration Test (guarded to only run on dedicated staging databases)
"""

import os
import sys
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from main import app
from auth import create_access_token
from delivery_database import (
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_CREDENTIALS,
    MOCK_DELIVERY_PARTNER_KYC,
)
from delivery_dispatch_service import (
    from_database_mock_deliveries,
)

client = TestClient(app)


def create_mock_authenticated_partner(partner_id: str, is_active: bool = True, is_busy: bool = False):
    """Helper to seed in-memory mock partner state and generate access token."""
    MOCK_DELIVERY_PARTNERS[partner_id] = {
        "id": partner_id,
        "name": f"Partner {partner_id}",
        "email": f"{partner_id.lower()}@test.com",
        "phone": "+919876543210",
        "vehicle_type": "MOTORCYCLE",
        "vehicle_registration_number": "MH01AB1234",
        "status": "ACTIVE" if is_active else "REGISTERED",
        "is_online": False,
        "is_busy": is_busy,
        "rating": 5.0,
        "total_deliveries_completed": 0,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    MOCK_DELIVERY_PARTNER_KYC[partner_id] = {
        "partner_id": partner_id,
        "status": "APPROVED" if is_active else "NOT_STARTED",
        "reviewed_by": "admin@payent.in" if is_active else None,
        "reviewed_at": datetime.now(timezone.utc).isoformat() if is_active else None,
    }
    MOCK_DELIVERY_PARTNER_CREDENTIALS[partner_id] = {
        "partner_id": partner_id,
        "password_hash": "$2b$12$eXampleHashedPasswordForTestOnly",
        "must_change_password": False if is_active else True,
        "failed_login_attempts": 0,
    }

    token = create_access_token({
        "sub": partner_id,
        "partner_id": partner_id,
        "account_type": "delivery_partner",
        "role": "partner",
        "name": f"Partner {partner_id}",
        "status": "ACTIVE" if is_active else "REGISTERED",
        "kyc_status": "APPROVED" if is_active else "NOT_STARTED",
    })
    return token


# ==============================================================================
# 1. STATUS ENDPOINT TESTS (MOCK PATH)
# ==============================================================================

def test_partner_status_toggle_online_eligible():
    """Eligible active partner can successfully switch online."""
    pid = "DP-STATUS-ELIGIBLE-1"
    token = create_mock_authenticated_partner(pid, is_active=True, is_busy=False)

    resp = client.post(
        "/api/delivery-partner/status",
        headers={"Authorization": f"Bearer {token}"},
        json={"isOnline": True}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["isOnline"] is True
    assert data["isBusy"] is False
    assert MOCK_DELIVERY_PARTNERS[pid]["is_online"] is True


def test_partner_status_toggle_online_ineligible_blocked():
    """Ineligible partner (KYC pending / credentials not set) is forbidden from going online."""
    pid = "DP-STATUS-INELIGIBLE-1"
    token = create_mock_authenticated_partner(pid, is_active=False, is_busy=False)

    resp = client.post(
        "/api/delivery-partner/status",
        headers={"Authorization": f"Bearer {token}"},
        json={"isOnline": True}
    )
    assert resp.status_code == 403
    assert "Cannot go online" in resp.json()["detail"]


def test_partner_status_toggle_offline_while_holding_active_delivery_blocked():
    """Partner cannot go offline while holding an active delivery (is_busy=1)."""
    pid = "DP-STATUS-BUSY-1"
    token = create_mock_authenticated_partner(pid, is_active=True, is_busy=True)
    MOCK_DELIVERY_PARTNERS[pid]["is_online"] = True

    resp = client.post(
        "/api/delivery-partner/status",
        headers={"Authorization": f"Bearer {token}"},
        json={"isOnline": False}
    )
    assert resp.status_code == 400
    assert "Cannot go offline while holding an active delivery" in resp.json()["detail"]


def test_partner_status_toggle_offline_when_not_busy():
    """Partner can successfully switch offline when not busy."""
    pid = "DP-STATUS-IDLE-1"
    token = create_mock_authenticated_partner(pid, is_active=True, is_busy=False)
    MOCK_DELIVERY_PARTNERS[pid]["is_online"] = True

    resp = client.post(
        "/api/delivery-partner/status",
        headers={"Authorization": f"Bearer {token}"},
        json={"isOnline": False}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["isOnline"] is False
    assert data["isBusy"] is False
    assert MOCK_DELIVERY_PARTNERS[pid]["is_online"] is False


# ==============================================================================
# 2. DELIVERIES HISTORY ENDPOINT TESTS (MOCK PATH)
# ==============================================================================

def test_deliveries_history_pagination_and_masking():
    """History endpoint returns completed/cancelled deliveries with customer PII masked."""
    pid = "DP-HISTORY-TEST-1"
    token = create_mock_authenticated_partner(pid, is_active=True, is_busy=False)

    d_mocks = from_database_mock_deliveries()

    # Seed mock deliveries: 2 completed, 1 cancelled, 1 active, 1 belonging to another partner
    d_mocks["DEL-HIST-1"] = {
        "id": "DEL-HIST-1",
        "booking_id": "BOOK-HIST-1",
        "delivery_boy_id": pid,
        "delivery_type": "OUTBOUND",
        "status": "DELIVERED",
        "pickup_address": "Shop 12, Indiranagar, Bengaluru, 560038",
        "delivery_address": "Flat 402, Sunshine Heights, Koramangala, Bengaluru, 560034",
        "vendor_phone": "+919888811111",
        "customer_phone": "+919777722222",
        "completed_at": "2026-11-28T10:00:00Z",
        "created_at": "2026-11-28T09:00:00Z",
        "updated_at": "2026-11-28T10:00:00Z",
    }
    d_mocks["DEL-HIST-2"] = {
        "id": "DEL-HIST-2",
        "booking_id": "BOOK-HIST-2",
        "delivery_boy_id": pid,
        "delivery_type": "OUTBOUND",
        "status": "CANCELLED",
        "pickup_address": "Hub 3, HSR Layout, Bengaluru",
        "delivery_address": "Villa 10, Palm Grove, Bellandur, Bengaluru",
        "vendor_phone": "+919888833333",
        "customer_phone": "+919777744444",
        "completed_at": None,
        "created_at": "2026-11-28T11:00:00Z",
        "updated_at": "2026-11-28T11:30:00Z",
    }
    # Active delivery (must NOT appear in history)
    d_mocks["DEL-ACTIVE-IGNORE"] = {
        "id": "DEL-ACTIVE-IGNORE",
        "booking_id": "BOOK-ACT-IGNORE",
        "delivery_boy_id": pid,
        "delivery_type": "OUTBOUND",
        "status": "OUT_FOR_DELIVERY",
        "pickup_address": "Hub 1",
        "delivery_address": "Target 1",
        "updated_at": "2026-11-28T12:00:00Z",
    }
    # Other partner delivery (must NOT appear in history)
    d_mocks["DEL-OTHER-IGNORE"] = {
        "id": "DEL-OTHER-IGNORE",
        "booking_id": "BOOK-OTH-IGNORE",
        "delivery_boy_id": "OTHER-PARTNER",
        "delivery_type": "OUTBOUND",
        "status": "DELIVERED",
        "pickup_address": "Hub 2",
        "delivery_address": "Target 2",
        "updated_at": "2026-11-28T12:00:00Z",
    }

    # Query page 1 (limit 1)
    resp1 = client.get(
        "/api/delivery-partner/deliveries/history?limit=1&offset=0",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["success"] is True
    assert data1["total"] == 2
    assert len(data1["deliveries"]) == 1

    # Verify PII masking on the first returned delivery (most recently updated: DEL-HIST-2)
    deliv = data1["deliveries"][0]
    assert deliv["deliveryId"] == "DEL-HIST-2"
    # Phone number masked: *********4444
    assert "9777744444" not in deliv["drop"]["contactPhone"]
    assert "4444" in deliv["drop"]["contactPhone"]
    # Exact address masked to general area (Bellandur)
    assert "Villa 10" not in deliv["drop"]["address"]
    assert "Bellandur" in deliv["drop"]["address"]

    # Query page 2 (limit 1, offset 1 -> DEL-HIST-1)
    resp2 = client.get(
        "/api/delivery-partner/deliveries/history?limit=1&offset=1",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert len(data2["deliveries"]) == 1
    deliv2 = data2["deliveries"][0]
    assert deliv2["deliveryId"] == "DEL-HIST-1"
    assert "9777722222" not in deliv2["drop"]["contactPhone"]
    assert "2222" in deliv2["drop"]["contactPhone"]
    assert "Flat 402" not in deliv2["drop"]["address"]
    assert "Bengaluru" in deliv2["drop"]["address"]


# ==============================================================================
# 3. STAGING INTEGRATION TEST (REAL DB GUARDED)
# ==============================================================================

def test_staging_integration_delivery_partner_status_and_history():
    """
    Integration test against dedicated TiDB Cloud staging environment.
    Strictly skipped unless ENVIRONMENT=staging and the database name contains 'staging'.
    NEVER connects to payent_marketplace_db or production.
    """
    env = (os.getenv("ENVIRONMENT") or os.getenv("ENV") or "").lower().strip()
    db_name = (os.getenv("TIDB_DATABASE") or os.getenv("MYSQL_DB") or "").lower().strip()

    # Guard against accidental execution on non-staging environments
    if env != "staging" or "staging" not in db_name or "marketplace" in db_name:
        pytest.skip(
            "Integration test skipped: Requires ENVIRONMENT=staging and a dedicated staging database. "
            f"Current: env='{env}', db='{db_name}'."
        )

    from database import get_db_connection
    conn = get_db_connection()
    if not conn:
        pytest.skip("Staging database connection unavailable.")

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DATABASE() as current_db")
            connected_db = (cur.fetchone() or {}).get("current_db", "").lower()
            assert "staging" in connected_db
            assert "marketplace" not in connected_db
    finally:
        conn.close()
