"""Read-only category directory for the Admin Web catalog browser.

Categories remain merchant-managed. This router aggregates existing merchant
categories for platform-wide browsing and deliberately exposes no mutations.
"""
from math import ceil

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, distinct, and_
from sqlalchemy.orm import Session

from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.database import get_db
from app.modules.admin.models.category import Category
from app.modules.admin.models.product import Product

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("")
def list_categories(
    query: str | None = Query(None, max_length=150),
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    """Aggregate merchant-managed categories by normalized name."""
    base = (
        db.query(
            func.min(Category.category_id).label("category_id"),
            func.lower(func.trim(Category.name)).label("name_key"),
            func.min(Category.name).label("name"),
            func.count(distinct(Category.merchant_id)).label("store_count"),
            func.bool_or(Category.is_active).label("is_active"),
            func.count(distinct(Product.product_id)).label("product_count"),
        )
        .outerjoin(
            Product,
            and_(
                Product.merchant_id == Category.merchant_id,
                Product.category_id == Category.category_id,
            ),
        )
        .group_by(func.lower(func.trim(Category.name)))
    )

    if query and query.strip():
        base = base.having(func.min(Category.name).ilike(f"%{query.strip()}%"))

    normalized_status = status.strip().lower() if status else None
    if normalized_status in {"active", "inactive"}:
        base = base.having(
            func.bool_or(Category.is_active) == (normalized_status == "active")
        )

    total = base.count()
    rows = (
        base.order_by(func.min(Category.name).asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = [
        {
            "id": row.name_key,
            "categoryId": row.category_id,
            "name": row.name,
            "productCount": int(row.product_count or 0),
            "storeCount": int(row.store_count or 0),
            "status": "Active" if row.is_active else "Inactive",
            "isActive": bool(row.is_active),
        }
        for row in rows
    ]
    return {
        "message": "Categories retrieved successfully",
        "data": items,
        "items": items,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": ceil(total / page_size) if total else 0,
        },
    }
