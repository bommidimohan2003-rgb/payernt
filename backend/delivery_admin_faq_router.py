"""
Payent Delivery Admin FAQ Management Router (Slice 4)
Provides administrative FAQ authoring, category management, ordering,
publishing/unpublishing, and superadmin deletion for the delivery partner knowledge base.

Prefix: /api/admin/delivery/faqs
Endpoints:
- GET  / (list FAQs with filters, search, pagination)
- POST / (create new FAQ, plain-text body, audit record)
- PUT  /{id} (update FAQ fields, plain-text body, audit record)
- POST /reorder (batch transactional reorder, validates uniqueness and existence)
- POST /{id}/publish (set is_published = 1)
- POST /{id}/unpublish (set is_published = 0)
- POST /{id}/delete (superadmin only, deletes row from delivery_faqs, audit record)
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from config import DELIVERY_FAQ_CATEGORIES
from database import get_db_connection
from delivery_database import (
    is_mock_allowed,
    MOCK_DELIVERY_FAQS,
    MOCK_DELIVERY_PARTNER_AUDIT_LOGS,
)
from delivery_partner_router import get_current_admin_user

logger = logging.getLogger("payent.admin_faqs")

delivery_admin_faq_router = APIRouter(
    prefix="/api/admin/delivery/faqs",
    tags=["Admin Delivery FAQs"],
)


# ==============================================================================
# SCHEMAS
# ==============================================================================

class CreateFaqPayload(BaseModel):
    category: str = Field(..., min_length=2, max_length=64, description="Category from fixed allowed list")
    question: str = Field(..., min_length=3, max_length=255, description="FAQ question text")
    answer: str = Field(..., min_length=3, max_length=5000, description="Plain text answer")
    sort_order: Optional[int] = Field(0, alias="sortOrder", description="Relative sort order")
    is_published: Optional[bool] = Field(True, alias="isPublished", description="Publish status")
    language: Optional[str] = Field("en", max_length=10, description="Language code")

    class Config:
        populate_by_name = True


class UpdateFaqPayload(BaseModel):
    category: Optional[str] = Field(None, min_length=2, max_length=64)
    question: Optional[str] = Field(None, min_length=3, max_length=255)
    answer: Optional[str] = Field(None, min_length=3, max_length=5000)
    sort_order: Optional[int] = Field(None, alias="sortOrder")
    is_published: Optional[bool] = Field(None, alias="isPublished")
    language: Optional[str] = Field(None, max_length=10)

    class Config:
        populate_by_name = True


class ReorderFaqItem(BaseModel):
    id: str = Field(..., min_length=1, description="FAQ ID")
    sort_order: int = Field(..., alias="sortOrder", description="New integer sort order")

    class Config:
        populate_by_name = True


class ReorderFaqsPayload(BaseModel):
    items: List[ReorderFaqItem] = Field(..., min_length=1, description="List of FAQ ID and sort order pairs")


# ==============================================================================
# HELPERS
# ==============================================================================

def get_utc_now() -> datetime:
    return datetime.now(timezone.utc)


def escape_like_wildcards(val: str) -> str:
    r"""Escapes SQL LIKE wildcard characters (_, %, \) to prevent wildcard injection."""
    return val.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def is_table_missing_error(exc: Exception) -> bool:
    err_str = str(exc).lower()
    return "1146" in err_str or "doesn't exist" in err_str or ("table" in err_str and "not found" in err_str)


# ==============================================================================
# 1. LIST FAQS
# ==============================================================================

@delivery_admin_faq_router.get("")
def list_admin_delivery_faqs(
    category_filter: Optional[str] = Query(None, alias="category"),
    published_filter: Optional[str] = Query(None, alias="published"),
    language_filter: Optional[str] = Query(None, alias="language"),
    q: Optional[str] = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Lists delivery FAQs with filtering, search, and pagination.
    """
    clean_cat = category_filter.strip().upper() if category_filter and category_filter.strip() else None
    clean_lang = language_filter.strip().lower() if language_filter and language_filter.strip() else None

    # Normalize boolean published filter
    published_bool: Optional[bool] = None
    if published_filter is not None and published_filter.strip() != "":
        val = published_filter.strip().lower()
        if val in ("true", "1", "published"):
            published_bool = True
        elif val in ("false", "0", "unpublished"):
            published_bool = False

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            where_clauses = []
            params = []

            if clean_cat:
                where_clauses.append("category = %s")
                params.append(clean_cat)

            if clean_lang:
                where_clauses.append("language = %s")
                params.append(clean_lang)

            if published_bool is not None:
                where_clauses.append("is_published = %s")
                params.append(1 if published_bool else 0)

            if q and q.strip():
                escaped_q = f"%{escape_like_wildcards(q.strip())}%"
                where_clauses.append("(question LIKE %s OR answer LIKE %s OR id LIKE %s)")
                params.extend([escaped_q, escaped_q, escaped_q])

            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

            # Count total
            count_sql = f"SELECT COUNT(*) as total FROM delivery_faqs {where_sql}"
            cursor.execute(count_sql, tuple(params))
            total_row = cursor.fetchone()
            total = total_row["total"] if total_row else 0

            # Fetch rows
            select_sql = f"""
                SELECT 
                    id, category, question, answer, sort_order, is_published, language,
                    created_at, updated_at
                FROM delivery_faqs
                {where_sql}
                ORDER BY category ASC, sort_order ASC, created_at ASC
                LIMIT %s OFFSET %s
            """
            fetch_params = list(params) + [limit, offset]
            cursor.execute(select_sql, tuple(fetch_params))
            rows = cursor.fetchall() or []

            faqs = []
            for r in rows:
                faqs.append({
                    "id": r["id"],
                    "category": r["category"],
                    "question": r["question"],
                    "answer": r["answer"],
                    "sortOrder": int(r["sort_order"]),
                    "isPublished": bool(r["is_published"]),
                    "language": r["language"],
                    "createdAt": r["created_at"].isoformat() if isinstance(r["created_at"], datetime) else str(r["created_at"]),
                    "updatedAt": r["updated_at"].isoformat() if isinstance(r["updated_at"], datetime) else str(r["updated_at"]),
                })

            return {
                "success": True,
                "count": len(faqs),
                "total": total,
                "limit": limit,
                "offset": offset,
                "faqs": faqs,
            }
        except Exception as e:
            if is_table_missing_error(e):
                logger.error(f"Delivery FAQs database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required."
                )
            logger.error(f"Error listing delivery FAQs: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error listing delivery FAQs.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required."
            )

        matched = []
        for faq_id, f in MOCK_DELIVERY_FAQS.items():
            f_cat = str(f.get("category") or "").upper()
            f_lang = str(f.get("language") or "en").lower()
            f_pub = bool(f.get("is_published", True))

            if clean_cat and f_cat != clean_cat:
                continue
            if clean_lang and f_lang != clean_lang:
                continue
            if published_bool is not None and f_pub != published_bool:
                continue

            if q and q.strip():
                clean_q = q.strip().lower()
                matches_q = (
                    clean_q in faq_id.lower()
                    or clean_q in str(f.get("question") or "").lower()
                    or clean_q in str(f.get("answer") or "").lower()
                )
                if not matches_q:
                    continue

            matched.append({
                "id": faq_id,
                "category": f_cat,
                "question": f.get("question"),
                "answer": f.get("answer"),
                "sortOrder": int(f.get("sort_order", 0)),
                "isPublished": f_pub,
                "language": f_lang,
                "createdAt": str(f.get("created_at")),
                "updatedAt": str(f.get("updated_at")),
            })

        matched.sort(key=lambda x: (x["category"], x["sortOrder"], x["createdAt"]))
        total = len(matched)
        page = matched[offset : offset + limit]

        return {
            "success": True,
            "count": len(page),
            "total": total,
            "limit": limit,
            "offset": offset,
            "faqs": page,
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 2. CREATE FAQ
# ==============================================================================

@delivery_admin_faq_router.post("", status_code=status.HTTP_201_CREATED)
def create_admin_delivery_faq(
    payload: CreateFaqPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Creates a new delivery FAQ item with plain text answer.
    Enforces category from fixed configured list.
    Writes audit log inside transaction.
    """
    cat_upper = payload.category.strip().upper()
    if cat_upper not in [c.upper() for c in DELIVERY_FAQ_CATEGORIES]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid category '{payload.category}'. Allowed: {DELIVERY_FAQ_CATEGORIES}"
        )

    clean_question = payload.question.strip()
    clean_answer = payload.answer.strip()
    if not clean_question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if not clean_answer:
        raise HTTPException(status_code=400, detail="Answer cannot be empty.")

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    faq_id = f"FAQ-{uuid.uuid4().hex[:10].upper()}"
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO delivery_faqs
                (id, category, question, answer, sort_order, is_published, language, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                faq_id,
                cat_upper,
                clean_question,
                clean_answer,
                payload.sort_order or 0,
                1 if payload.is_published else 0,
                (payload.language or "en").strip().lower(),
                now_utc,
                now_utc,
            ))

            # Audit record
            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, 'SYSTEM', %s, 'FAQ_CREATE', 'Admin created delivery FAQ', %s, %s)
            """, (
                audit_id,
                admin["email"],
                json.dumps({"faq_id": faq_id, "category": cat_upper, "question": clean_question}),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {
                "success": True,
                "faq": {
                    "id": faq_id,
                    "category": cat_upper,
                    "question": clean_question,
                    "answer": clean_answer,
                    "sortOrder": payload.sort_order or 0,
                    "isPublished": bool(payload.is_published),
                    "language": (payload.language or "en").strip().lower(),
                    "createdAt": now_iso,
                    "updatedAt": now_iso,
                }
            }

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Delivery FAQs database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required."
                )
            logger.error(f"Error creating delivery FAQ: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error creating delivery FAQ.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required."
            )

        new_faq = {
            "id": faq_id,
            "category": cat_upper,
            "question": clean_question,
            "answer": clean_answer,
            "sort_order": payload.sort_order or 0,
            "is_published": bool(payload.is_published),
            "language": (payload.language or "en").strip().lower(),
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        MOCK_DELIVERY_FAQS[faq_id] = new_faq

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": "SYSTEM",
            "admin_email": admin["email"],
            "action": "FAQ_CREATE",
            "reason": "Admin created delivery FAQ",
            "metadata": {"faq_id": faq_id, "category": cat_upper, "question": clean_question},
            "created_at": now_iso,
        })

        return {
            "success": True,
            "faq": {
                "id": faq_id,
                "category": cat_upper,
                "question": clean_question,
                "answer": clean_answer,
                "sortOrder": payload.sort_order or 0,
                "isPublished": bool(payload.is_published),
                "language": (payload.language or "en").strip().lower(),
                "createdAt": now_iso,
                "updatedAt": now_iso,
            }
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 3. UPDATE FAQ
# ==============================================================================

@delivery_admin_faq_router.put("/{id}")
def update_admin_delivery_faq(
    id: str,
    payload: UpdateFaqPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Updates an existing delivery FAQ.
    Writes audit log inside transaction.
    """
    clean_id = (id or "").strip()
    if not clean_id:
        raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

    if payload.category:
        cat_upper = payload.category.strip().upper()
        if cat_upper not in [c.upper() for c in DELIVERY_FAQ_CATEGORIES]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid category '{payload.category}'. Allowed: {DELIVERY_FAQ_CATEGORIES}"
            )
    else:
        cat_upper = None

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM delivery_faqs WHERE id = %s FOR UPDATE", (clean_id,))
            faq_row = cursor.fetchone()
            if not faq_row:
                raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

            final_category = cat_upper or faq_row["category"]
            final_question = payload.question.strip() if payload.question is not None else faq_row["question"]
            final_answer = payload.answer.strip() if payload.answer is not None else faq_row["answer"]
            final_sort = payload.sort_order if payload.sort_order is not None else int(faq_row["sort_order"])
            final_pub = (1 if payload.is_published else 0) if payload.is_published is not None else int(faq_row["is_published"])
            final_lang = payload.language.strip().lower() if payload.language is not None else faq_row["language"]

            cursor.execute("""
                UPDATE delivery_faqs
                SET category = %s, question = %s, answer = %s, sort_order = %s,
                    is_published = %s, language = %s, updated_at = %s
                WHERE id = %s
            """, (
                final_category,
                final_question,
                final_answer,
                final_sort,
                final_pub,
                final_lang,
                now_utc,
                clean_id,
            ))

            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, 'SYSTEM', %s, 'FAQ_UPDATE', 'Admin updated delivery FAQ', %s, %s)
            """, (
                audit_id,
                admin["email"],
                json.dumps({"faq_id": clean_id, "category": final_category}),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {
                "success": True,
                "faq": {
                    "id": clean_id,
                    "category": final_category,
                    "question": final_question,
                    "answer": final_answer,
                    "sortOrder": final_sort,
                    "isPublished": bool(final_pub),
                    "language": final_lang,
                    "createdAt": faq_row["created_at"].isoformat() if isinstance(faq_row["created_at"], datetime) else str(faq_row["created_at"]),
                    "updatedAt": now_iso,
                }
            }

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Delivery FAQs database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required."
                )
            logger.error(f"Error updating delivery FAQ {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error updating delivery FAQ.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_FAQS:
            raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

        faq = MOCK_DELIVERY_FAQS[clean_id]
        if cat_upper:
            faq["category"] = cat_upper
        if payload.question is not None:
            faq["question"] = payload.question.strip()
        if payload.answer is not None:
            faq["answer"] = payload.answer.strip()
        if payload.sort_order is not None:
            faq["sort_order"] = payload.sort_order
        if payload.is_published is not None:
            faq["is_published"] = bool(payload.is_published)
        if payload.language is not None:
            faq["language"] = payload.language.strip().lower()
        faq["updated_at"] = now_iso

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": "SYSTEM",
            "admin_email": admin["email"],
            "action": "FAQ_UPDATE",
            "reason": "Admin updated delivery FAQ",
            "metadata": {"faq_id": clean_id, "category": faq.get("category")},
            "created_at": now_iso,
        })

        return {
            "success": True,
            "faq": {
                "id": clean_id,
                "category": faq.get("category"),
                "question": faq.get("question"),
                "answer": faq.get("answer"),
                "sortOrder": faq.get("sort_order"),
                "isPublished": faq.get("is_published"),
                "language": faq.get("language"),
                "createdAt": faq.get("created_at"),
                "updatedAt": now_iso,
            }
        }

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 4. BATCH REORDER FAQS
# ==============================================================================

@delivery_admin_faq_router.post("/reorder")
def reorder_admin_delivery_faqs(
    payload: ReorderFaqsPayload,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Transactional batch update of FAQ sort orders.
    Validates that:
    - All IDs in batch exist
    - No duplicate IDs are submitted
    - Entire batch updates inside a single database transaction
    """
    items = payload.items
    if not items:
        raise HTTPException(status_code=400, detail="Reorder items list cannot be empty.")

    # 1. Check duplicate IDs in payload
    seen_ids = set()
    for it in items:
        clean_it_id = it.id.strip()
        if clean_it_id in seen_ids:
            raise HTTPException(status_code=400, detail=f"Duplicate FAQ ID '{clean_it_id}' in reorder request.")
        seen_ids.add(clean_it_id)

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # 2. Check all IDs exist
            for clean_it_id in seen_ids:
                cursor.execute("SELECT id FROM delivery_faqs WHERE id = %s", (clean_it_id,))
                if not cursor.fetchone():
                    raise HTTPException(status_code=404, detail=f"FAQ '{clean_it_id}' not found.")

            # 3. Update all sort orders inside single transaction
            for it in items:
                cursor.execute("""
                    UPDATE delivery_faqs
                    SET sort_order = %s, updated_at = %s
                    WHERE id = %s
                """, (it.sort_order, now_utc, it.id.strip()))

            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, 'SYSTEM', %s, 'FAQ_REORDER', %s, %s, %s)
            """, (
                audit_id,
                admin["email"],
                f"Reordered {len(items)} delivery FAQs",
                json.dumps({"count": len(items)}),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {"success": True, "reorderedCount": len(items)}

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Delivery FAQs database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required."
                )
            logger.error(f"Error reordering delivery FAQs: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error during FAQ reorder.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required."
            )

        for clean_it_id in seen_ids:
            if clean_it_id not in MOCK_DELIVERY_FAQS:
                raise HTTPException(status_code=404, detail=f"FAQ '{clean_it_id}' not found.")

        for it in items:
            MOCK_DELIVERY_FAQS[it.id.strip()]["sort_order"] = it.sort_order
            MOCK_DELIVERY_FAQS[it.id.strip()]["updated_at"] = now_iso

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": "SYSTEM",
            "admin_email": admin["email"],
            "action": "FAQ_REORDER",
            "reason": f"Reordered {len(items)} delivery FAQs",
            "metadata": {"count": len(items)},
            "created_at": now_iso,
        })

        return {"success": True, "reorderedCount": len(items)}

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 5. PUBLISH & UNPUBLISH
# ==============================================================================

@delivery_admin_faq_router.post("/{id}/publish")
def publish_admin_delivery_faq(
    id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Publishes a delivery FAQ (is_published = 1)."""
    return _set_faq_publish_status(id, True, admin)


@delivery_admin_faq_router.post("/{id}/unpublish")
def unpublish_admin_delivery_faq(
    id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """Unpublishes a delivery FAQ (is_published = 0)."""
    return _set_faq_publish_status(id, False, admin)


def _set_faq_publish_status(faq_id: str, is_pub: bool, admin: Dict[str, Any]) -> Dict[str, Any]:
    clean_id = (faq_id or "").strip()
    if not clean_id:
        raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"
    action_name = "FAQ_PUBLISH" if is_pub else "FAQ_UNPUBLISH"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM delivery_faqs WHERE id = %s FOR UPDATE", (clean_id,))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

            cursor.execute("""
                UPDATE delivery_faqs
                SET is_published = %s, updated_at = %s
                WHERE id = %s
            """, (1 if is_pub else 0, now_utc, clean_id))

            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, 'SYSTEM', %s, %s, %s, %s, %s)
            """, (
                audit_id,
                admin["email"],
                action_name,
                f"FAQ {'published' if is_pub else 'unpublished'}",
                json.dumps({"faq_id": clean_id, "is_published": is_pub}),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {"success": True, "id": clean_id, "isPublished": is_pub}

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Delivery FAQs database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required."
                )
            logger.error(f"Error toggling publish on FAQ {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error updating FAQ publish status.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_FAQS:
            raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

        MOCK_DELIVERY_FAQS[clean_id]["is_published"] = is_pub
        MOCK_DELIVERY_FAQS[clean_id]["updated_at"] = now_iso

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": "SYSTEM",
            "admin_email": admin["email"],
            "action": action_name,
            "reason": f"FAQ {'published' if is_pub else 'unpublished'}",
            "metadata": {"faq_id": clean_id, "is_published": is_pub},
            "created_at": now_iso,
        })

        return {"success": True, "id": clean_id, "isPublished": is_pub}

    raise HTTPException(status_code=503, detail="Database connection unavailable.")


# ==============================================================================
# 6. DELETE FAQ (SUPERADMIN ONLY)
# ==============================================================================

@delivery_admin_faq_router.post("/{id}/delete")
def delete_admin_delivery_faq(
    id: str,
    admin: Dict[str, Any] = Depends(get_current_admin_user),
):
    """
    Deletes a delivery FAQ.
    STRICT SECURITY RULE: Superadmin authorization required.
    Plain admins receive HTTP 403 Forbidden.
    Never executes DELETE on any other table.
    Writes audit log inside transaction.
    """
    clean_id = (id or "").strip()
    if not clean_id:
        raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

    # Superadmin role check
    admin_role = str(admin.get("role") or "").lower()
    if admin_role != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superadmin authorization required to delete delivery FAQs."
        )

    now_utc = get_utc_now()
    now_iso = now_utc.isoformat()
    audit_id = f"AUD-{uuid.uuid4().hex[:12]}"

    conn = get_db_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, category, question FROM delivery_faqs WHERE id = %s FOR UPDATE", (clean_id,))
            faq_row = cursor.fetchone()
            if not faq_row:
                raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

            cat = faq_row["category"]
            q_text = faq_row["question"]

            # DELETE strictly from delivery_faqs only
            cursor.execute("DELETE FROM delivery_faqs WHERE id = %s", (clean_id,))

            cursor.execute("""
                INSERT INTO delivery_partner_admin_audit_logs
                (id, partner_id, admin_email, action, reason, metadata, created_at)
                VALUES (%s, 'SYSTEM', %s, 'FAQ_DELETE', 'Superadmin deleted delivery FAQ', %s, %s)
            """, (
                audit_id,
                admin["email"],
                json.dumps({"faq_id": clean_id, "category": cat, "question": q_text}),
                now_utc.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            ))

            conn.commit()
            return {"success": True, "id": clean_id, "deleted": True}

        except HTTPException:
            conn.rollback()
            raise
        except Exception as e:
            conn.rollback()
            if is_table_missing_error(e):
                logger.error(f"Delivery FAQs database table missing: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="Delivery FAQs table not initialized in database. Migration required."
                )
            logger.error(f"Error deleting delivery FAQ {clean_id}: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Database error deleting delivery FAQ.")
        finally:
            conn.close()

    elif is_mock_allowed():
        if MOCK_DELIVERY_FAQS is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery FAQs table not initialized in database. Migration required."
            )

        if clean_id not in MOCK_DELIVERY_FAQS:
            raise HTTPException(status_code=404, detail="Delivery FAQ not found.")

        faq = MOCK_DELIVERY_FAQS.pop(clean_id)

        MOCK_DELIVERY_PARTNER_AUDIT_LOGS.append({
            "id": audit_id,
            "partner_id": "SYSTEM",
            "admin_email": admin["email"],
            "action": "FAQ_DELETE",
            "reason": "Superadmin deleted delivery FAQ",
            "metadata": {
                "faq_id": clean_id,
                "category": faq.get("category"),
                "question": faq.get("question")
            },
            "created_at": now_iso,
        })

        return {"success": True, "id": clean_id, "deleted": True}

    raise HTTPException(status_code=503, detail="Database connection unavailable.")
