"""
Payent Delivery Admin KYC Review Router
Provides admin endpoints for the KYC Review dashboard page.

Prefix: /api/admin/delivery/kyc
Endpoints:
- GET /summary  — counts per KYC status, oldest pending submitted_at. Admin only.
  (Approve / reject / preview / detail are served by admin_delivery_partner_router
   which already exists in delivery_partner_router.py)
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from database import get_db_connection
from delivery_database import (
    is_mock_allowed,
    MOCK_DELIVERY_PARTNERS,
    MOCK_DELIVERY_PARTNER_KYC,
    get_delivery_partner_by_id,
    get_partner_kyc,
    get_partner_documents,
    record_admin_audit_log,
)
from delivery_partner_router import get_current_admin_user, mask_identifier

logger = logging.getLogger("payent.admin_kyc")

delivery_admin_kyc_router = APIRouter(
    prefix="/api/admin/delivery/kyc",
    tags=["Admin Delivery KYC"],
)

# KYC statuses to track in summary
_ALL_KYC_STATUSES = [
    "NOT_STARTED",
    "IN_PROGRESS",
    "SUBMITTED",
    "UNDER_REVIEW",
    "APPROVED",
    "REJECTED",
    "DELETED",
]


def is_table_missing_error(exc: Exception) -> bool:
    err_str = str(exc).lower()
    return "1146" in err_str or "doesn't exist" in err_str or ("table" in err_str and "not found" in err_str)


@delivery_admin_kyc_router.get("/summary")
def get_kyc_summary(
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Returns KYC status counts (per status) and the submitted_at timestamp
    of the oldest application awaiting review (SUBMITTED or UNDER_REVIEW).
    Admin only. Excludes DELETED partners from counts.
    """
    counts: Dict[str, int] = {s: 0 for s in _ALL_KYC_STATUSES}
    oldest_pending_submitted_at: Optional[str] = None

    conn = get_db_connection()
    if conn:
        try:
            with conn.cursor() as cur:
                # Count per KYC status, excluding DELETED partners
                cur.execute("""
                    SELECT k.status, COUNT(*) as cnt
                    FROM delivery_partner_kyc k
                    JOIN delivery_partners p ON k.partner_id = p.id
                    WHERE p.status != 'DELETED'
                    GROUP BY k.status
                """)
                rows = cur.fetchall() or []
                for r in rows:
                    s = str(r.get("status") or "NOT_STARTED").upper()
                    if s in counts:
                        counts[s] = int(r.get("cnt") or 0)

                # Oldest pending submitted_at
                cur.execute("""
                    SELECT k.submitted_at
                    FROM delivery_partner_kyc k
                    JOIN delivery_partners p ON k.partner_id = p.id
                    WHERE k.status IN ('SUBMITTED', 'UNDER_REVIEW')
                      AND p.status != 'DELETED'
                    ORDER BY k.submitted_at ASC
                    LIMIT 1
                """)
                row = cur.fetchone()
                if row and row.get("submitted_at"):
                    oldest_pending_submitted_at = str(row["submitted_at"])
        except Exception as e:
            logger.error(f"Error fetching KYC summary: {e}")
            if is_table_missing_error(e):
                raise HTTPException(
                    status_code=503,
                    detail="Delivery KYC tables not initialized in database. Migration required.",
                )
            raise HTTPException(status_code=500, detail="Database error fetching KYC summary.")
        finally:
            conn.close()
    elif is_mock_allowed():
        for pid, k in MOCK_DELIVERY_PARTNER_KYC.items():
            p = MOCK_DELIVERY_PARTNERS.get(pid, {})
            if p.get("status") == "DELETED":
                continue
            s = str(k.get("status") or "NOT_STARTED").upper()
            if s in counts:
                counts[s] += 1

        # Oldest pending
        pending_times = []
        for pid, k in MOCK_DELIVERY_PARTNER_KYC.items():
            p = MOCK_DELIVERY_PARTNERS.get(pid, {})
            if p.get("status") == "DELETED":
                continue
            if k.get("status") in ("SUBMITTED", "UNDER_REVIEW") and k.get("submitted_at"):
                pending_times.append(str(k["submitted_at"]))
        if pending_times:
            oldest_pending_submitted_at = sorted(pending_times)[0]
    else:
        raise HTTPException(status_code=503, detail="Database service temporarily unavailable.")

    pending_count = counts.get("SUBMITTED", 0) + counts.get("UNDER_REVIEW", 0)

    return {
        "success": True,
        "summary": {
            "counts": counts,
            "pending_count": pending_count,
            "oldest_pending_submitted_at": oldest_pending_submitted_at,
        },
    }


@delivery_admin_kyc_router.get("/{partner_id}")
def get_kyc_partner_detail(
    partner_id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Returns KYC review details for a delivery partner.
    - Masks identity numbers (PAN, Aadhaar, Driving License) and bank account numbers to the last 4 characters.
    - Writes a view audit record (VIEW_KYC_DETAIL) with partner_id and admin_email, containing NO PII in metadata.
    - Returns 404 for non-existent or DELETED partners.
    """
    clean_id = partner_id.strip()
    partner = get_delivery_partner_by_id(clean_id)
    if not partner:
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    if partner.get("status") == "DELETED":
        raise HTTPException(status_code=404, detail="Delivery partner not found.")

    kyc = get_partner_kyc(clean_id) or {}
    docs = [
        d for d in get_partner_documents(clean_id)
        if d.get("document_storage_path") != "DELETED"
    ]

    formatted_docs = [
        {
            "id": d["id"],
            "document_type": d["document_type"],
            "file_name": d["document_file_name"],
            "mime_type": d["document_mime_type"],
            "file_size": d["document_file_size"],
            "is_verified": d.get("is_verified", False),
            "preview_url": f"/api/admin/delivery-partners/{clean_id}/documents/{d['id']}",
            "created_at": d.get("created_at"),
        }
        for d in docs
    ]

    masked_kyc = {
        "status": kyc.get("status", "NOT_STARTED"),
        "pan_number_masked": mask_identifier(kyc.get("pan_number_masked") or kyc.get("pan_number")),
        "aadhaar_number_masked": mask_identifier(kyc.get("aadhaar_number_masked") or kyc.get("aadhaar_number")),
        "driving_license_number_masked": mask_identifier(kyc.get("driving_license_number_masked") or kyc.get("driving_license_number")),
        "bank_account_number_masked": mask_identifier(kyc.get("bank_account_number_masked") or kyc.get("bank_account_number")),
        "bank_ifsc_code": kyc.get("bank_ifsc_code"),
        "bank_account_holder_name": kyc.get("bank_account_holder_name"),
        "submitted_at": kyc.get("submitted_at"),
        "reviewed_by": kyc.get("reviewed_by"),
        "reviewed_at": kyc.get("reviewed_at"),
        "rejection_reason": kyc.get("rejection_reason"),
    }

    record_admin_audit_log(
        partner_id=clean_id,
        admin_email=admin["email"],
        action="VIEW_KYC_DETAIL",
        metadata={"partner_id": clean_id},
    )

    return {
        "success": True,
        "data": {
            "id": partner["id"],
            "name": partner.get("name"),
            "email": partner.get("email"),
            "phone": partner.get("phone"),
            "address": partner.get("address"),
            "vehicle_type": partner.get("vehicle_type"),
            "vehicle_registration_number": partner.get("vehicle_registration_number"),
            "status": partner.get("status"),
            "is_online": bool(partner.get("is_online", False)),
            "is_busy": bool(partner.get("is_busy", False)),
            "rating": None,
            "completed_deliveries": partner.get("total_deliveries_completed") or 0,
            "created_at": partner.get("created_at"),
            "updated_at": partner.get("updated_at"),
            "kyc": masked_kyc,
            "documents": formatted_docs,
        },
    }
