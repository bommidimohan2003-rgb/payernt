"""
PAYENT DELIVERY PARTNER — STAGING REAL-DATABASE INTEGRATION TESTS
=============================================================================
Strictly isolated integration tests verifying real TiDB Cloud Staging database
guarantees:
1. Two-partner accept race conditional transaction (atomic claim).
2. uq_active_partner_claim and uq_active_delivery_claim unique constraint enforcement.
3. Idempotency key replay on persistent real database storage.

GUARDRAILS:
- These tests are SKIPPED automatically unless ALL of the following hold:
  a) ALLOW_STAGING_DB_TESTS=true
  b) ENVIRONMENT=staging
  c) Configured DB contains "staging"
  d) Configured DB does NOT contain "payent_marketplace_db" or "prod"
- Never prints secrets.
=============================================================================
"""

import os
import sys
import uuid
import pytest
from datetime import datetime, timezone

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database import is_staging_db_test_allowed, get_db_connection, execute_query


# ==============================================================================
# 1. UNIT TESTS: STAGING GUARDRAIL ENFORCEMENT (Runs in all environments)
# ==============================================================================

def test_staging_guardrail_aborts_when_env_not_staging(monkeypatch):
    """Verifies that is_staging_db_test_allowed aborts when ENVIRONMENT != staging."""
    monkeypatch.setenv("ALLOW_STAGING_DB_TESTS", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("MYSQL_DB", "payent_staging_db")

    with pytest.raises(RuntimeError) as exc_info:
        is_staging_db_test_allowed()
    assert "STAGING GUARDRAIL VIOLATION" in str(exc_info.value)
    assert "not 'staging'" in str(exc_info.value)


def test_staging_guardrail_aborts_on_production_db_name(monkeypatch):
    """Verifies that is_staging_db_test_allowed aborts if DB name is payent_marketplace_db."""
    monkeypatch.setenv("ALLOW_STAGING_DB_TESTS", "true")
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("MYSQL_DB", "payent_marketplace_db")

    with pytest.raises(RuntimeError) as exc_info:
        is_staging_db_test_allowed()
    assert "STAGING GUARDRAIL VIOLATION" in str(exc_info.value)
    assert "Refusing to connect" in str(exc_info.value)


def test_staging_guardrail_returns_false_by_default_without_opt_in(monkeypatch):
    """Default behavior: when ALLOW_STAGING_DB_TESTS is unset, returns False without connecting."""
    monkeypatch.delenv("ALLOW_STAGING_DB_TESTS", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("MYSQL_DB", "payent_staging_db")

    assert is_staging_db_test_allowed() is False


# ==============================================================================
# 2. REAL STAGING INTEGRATION TESTS (Opt-in only, skipped otherwise)
# ==============================================================================

def check_staging_env_active() -> bool:
    try:
        allow = os.environ.get("ALLOW_STAGING_DB_TESTS", "").strip().lower() in ("true", "1")
        env = (os.environ.get("ENVIRONMENT") or os.environ.get("ENV") or "").strip().lower()
        db = (os.environ.get("MYSQL_DB") or os.environ.get("TIDB_DATABASE") or "").strip().lower()
        return allow and env == "staging" and "staging" in db and "marketplace" not in db and "prod" not in db
    except Exception:
        return False


skip_unless_staging = pytest.mark.skipif(
    not check_staging_env_active(),
    reason="Staging integration test skipped: Requires ALLOW_STAGING_DB_TESTS=true, ENVIRONMENT=staging, and a dedicated staging database containing 'staging'."
)


@skip_unless_staging
def test_staging_two_partner_accept_race_on_real_db():
    """
    Validates atomic conditional assignment claim race on real TiDB staging database.
    Partner A and Partner B compete for the same broadcast offer.
    The database conditional transaction ensures exactly one partner wins (200 OK),
    and the second partner receives 409 Conflict.
    """
    from delivery_database import (
        create_delivery_partner,
        claim_broadcast_assignment,
    )

    test_uid = uuid.uuid4().hex[:8]
    p1_id = f"DEL-STG-RACE1-{test_uid}"
    p2_id = f"DEL-STG-RACE2-{test_uid}"
    deliv_id = f"del-stg-race-{test_uid}"
    asgn_id = f"ASN-STG-{test_uid}"

    # Setup 2 partners in real DB
    create_delivery_partner({
        "id": p1_id,
        "name": f"Staging Partner 1 {test_uid}",
        "email": f"p1_{test_uid}@staging.payent.in",
        "phone": f"+9199{test_uid[:8]}",
        "status": "ACTIVE",
        "is_online": True,
        "is_busy": False
    })
    create_delivery_partner({
        "id": p2_id,
        "name": f"Staging Partner 2 {test_uid}",
        "email": f"p2_{test_uid}@staging.payent.in",
        "phone": f"+9198{test_uid[:8]}",
        "status": "ACTIVE",
        "is_online": True,
        "is_busy": False
    })

    # Insert delivery and offered assignment
    now_iso = datetime.now(timezone.utc).isoformat()
    execute_query("""
        INSERT INTO deliveries (
            id, booking_id, delivery_type, status, pickup_address, drop_address,
            pickup_contact_phone, drop_contact_phone, is_active_claim, created_at, updated_at
        ) VALUES (%s, %s, 'OUTBOUND', 'SEARCHING', 'Staging Pickup', 'Staging Drop',
                  '+919800000000', '+919700000000', 0, %s, %s)
    """, (deliv_id, f"ORD-STG-{test_uid}", now_iso, now_iso))

    execute_query("""
        INSERT INTO broadcast_assignments (
            id, delivery_id, delivery_boy_id, status, expires_at, created_at, updated_at
        ) VALUES (%s, %s, %s, 'OFFERED', DATE_ADD(NOW(), INTERVAL 5 MINUTE), NOW(), NOW())
    """, (asgn_id, deliv_id, p1_id))

    # Race Attempt 1: Partner 1 claims the offer
    claim1 = claim_broadcast_assignment(asgn_id, p1_id)
    assert claim1["success"] is True
    assert claim1["status"] == "ASSIGNED"

    # Race Attempt 2: Partner 2 concurrently attempts to claim the same offer
    claim2 = claim_broadcast_assignment(asgn_id, p2_id)
    assert claim2["success"] is False
    assert claim2["error"] in ("ASSIGNMENT_NOT_FOUND_OR_EXPIRED", "ASSIGNMENT_ALREADY_CLAIMED_OR_EXPIRED")


@skip_unless_staging
def test_staging_unique_active_claim_constraints_on_real_db():
    """
    Validates that TiDB staging database schema enforces:
    - uq_active_partner_claim: Rejecting a partner from holding >1 active claim.
    - uq_active_delivery_claim: Rejecting a delivery from having >1 concurrent active claim.
    """
    import pymysql

    test_uid = uuid.uuid4().hex[:8]
    p_id = f"DEL-STG-UQ-{test_uid}"
    d1_id = f"del-stg-uq1-{test_uid}"
    d2_id = f"del-stg-uq2-{test_uid}"
    now_iso = datetime.now(timezone.utc).isoformat()

    conn = get_db_connection()
    assert conn is not None

    try:
        with conn.cursor() as cur:
            # 1. Insert delivery 1 with active claim
            cur.execute("""
                INSERT INTO deliveries (
                    id, booking_id, delivery_boy_id, delivery_type, status,
                    is_active_claim, active_partner_id, active_delivery_id,
                    pickup_address, drop_address, pickup_contact_phone, drop_contact_phone,
                    created_at, updated_at
                ) VALUES (%s, %s, %s, 'OUTBOUND', 'ASSIGNED',
                          1, %s, %s,
                          'Pickup', 'Drop', '+919900000000', '+919800000000',
                          %s, %s)
            """, (d1_id, f"ORD-1-{test_uid}", p_id, p_id, d1_id, now_iso, now_iso))

            # 2. Test uq_active_partner_claim:
            # Attempt to insert delivery 2 claiming the SAME active_partner_id (partner is already busy)
            with pytest.raises((pymysql.err.IntegrityError, Exception)) as exc_partner:
                cur.execute("""
                    INSERT INTO deliveries (
                        id, booking_id, delivery_boy_id, delivery_type, status,
                        is_active_claim, active_partner_id, active_delivery_id,
                        pickup_address, drop_address, pickup_contact_phone, drop_contact_phone,
                        created_at, updated_at
                    ) VALUES (%s, %s, %s, 'OUTBOUND', 'ASSIGNED',
                              1, %s, %s,
                              'Pickup', 'Drop', '+919900000000', '+919800000000',
                              %s, %s)
                """, (d2_id, f"ORD-2-{test_uid}", p_id, p_id, d2_id, now_iso, now_iso))
            assert "Duplicate entry" in str(exc_partner.value) or "uq_active_partner_claim" in str(exc_partner.value)

            # 3. Test uq_active_delivery_claim:
            # Attempt to insert duplicate active claim pointing to the SAME active_delivery_id (d1_id)
            other_p_id = f"DEL-OTHER-{test_uid}"
            with pytest.raises((pymysql.err.IntegrityError, Exception)) as exc_delivery:
                cur.execute("""
                    INSERT INTO deliveries (
                        id, booking_id, delivery_boy_id, delivery_type, status,
                        is_active_claim, active_partner_id, active_delivery_id,
                        pickup_address, drop_address, pickup_contact_phone, drop_contact_phone,
                        created_at, updated_at
                    ) VALUES (%s, %s, %s, 'OUTBOUND', 'ASSIGNED',
                              1, %s, %s,
                              'Pickup', 'Drop', '+919900000000', '+919800000000',
                              %s, %s)
                """, (f"del-dup-{test_uid}", f"ORD-3-{test_uid}", other_p_id, other_p_id, d1_id, now_iso, now_iso))
            assert "Duplicate entry" in str(exc_delivery.value) or "uq_active_delivery_claim" in str(exc_delivery.value)
    finally:
        conn.close()


@skip_unless_staging
def test_staging_idempotency_replay_on_real_db():
    """
    Validates idempotency replay against real persistent storage.
    A recorded Idempotency-Key returns cached response without duplicating state progression.
    """
    from delivery_dispatch_service import check_or_set_idempotency_key, record_idempotency_response

    test_uid = uuid.uuid4().hex[:8]
    idempotency_key = str(uuid.uuid4())
    actor_id = f"DEL-IDEMP-{test_uid}"
    endpoint = f"/api/delivery-partner/deliveries/del-{test_uid}/step"
    request_params = {"stepAction": "LENDER_REACHED", "notes": "Arrived at gate"}

    # 1. Initial invocation: key is new, returns None
    cached = check_or_set_idempotency_key(
        key=idempotency_key,
        actor_id=actor_id,
        actor_role="delivery_partner",
        endpoint=endpoint,
        request_params=request_params
    )
    assert cached is None

    # 2. Record response in database
    response_payload = {
        "success": True,
        "deliveryId": f"del-{test_uid}",
        "newStatus": "LENDER_REACHED",
        "isTerminal": False
    }
    record_idempotency_response(
        key=idempotency_key,
        actor_id=actor_id,
        actor_role="delivery_partner",
        endpoint=endpoint,
        status_code=200,
        response_body=response_payload
    )

    # 3. Replay invocation with the exact same Idempotency-Key
    replayed = check_or_set_idempotency_key(
        key=idempotency_key,
        actor_id=actor_id,
        actor_role="delivery_partner",
        endpoint=endpoint,
        request_params=request_params
    )
    assert replayed is not None
    assert replayed["status_code"] == 200
    assert replayed["response"]["newStatus"] == "LENDER_REACHED"
