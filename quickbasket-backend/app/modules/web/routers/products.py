"""
Section 3.2, 3.3, 3.4, 3.5 & 11.7 — Products & Reviews
GET  /products
GET  /products/{productId}
GET  /products/{productId}/reviews
POST /products/{productId}/reviews
"""
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.web.database import get_db
from app.modules.web.models import Product, StoreInventory, ProductReview, Order
from app.modules.web.schemas import ReviewIn
from app.modules.web.security import get_current_customer, get_optional_customer, api_error
from app.modules.web.utils.store_resolver import resolve_store, build_product_out

router = APIRouter(prefix="/products", tags=["Products"])


# ─── 3.2 GET /products ────────────────────────────────────────────────────────
@router.get("")
async def list_products(
    storeId: Optional[str] = Query(None),
    postalCode: Optional[str] = Query(None),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    query: Optional[str] = Query(None),
    categoryId: Optional[str] = Query(None),
    subcategoryId: Optional[str] = Query(None),
    sort: Optional[str] = Query("popular"),
    limit: int = Query(20, ge=1, le=50),
    cursor: Optional[str] = Query(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    store = await resolve_store(
        db, store_id=storeId, postal_code=postalCode, lat=lat, lng=lng, customer=customer
    )

    if store:
        stmt = (
            select(Product, StoreInventory)
            .join(StoreInventory, StoreInventory.product_id == Product.id)
            .options(selectinload(Product.category), selectinload(Product.subcategory))
            .where(StoreInventory.store_id == store.id, Product.is_active == True)
        )
        res = await db.execute(stmt)
        rows = res.all()
        items = [build_product_out(p, inv) for p, inv in rows]
    else:
        stmt = (
            select(Product)
            .options(selectinload(Product.category), selectinload(Product.subcategory))
            .where(Product.is_active == True)
        )
        res = await db.execute(stmt)
        items = [build_product_out(p, None) for p in res.scalars().all()]

    if categoryId:
        items = [p for p in items if p["categoryId"] == categoryId]
    if subcategoryId:
        items = [p for p in items if p["subcategoryId"] == subcategoryId]
    if query and query.strip():
        q = query.strip().lower()
        items = [
            p for p in items
            if q in p["name"].lower()
            or (p.get("description") and q in p["description"].lower())
            or (p.get("badge") and q in p["badge"].lower())
        ]

    if sort == "price_asc":
        items.sort(key=lambda x: x["sellingPrice"])
    elif sort == "price_desc":
        items.sort(key=lambda x: x["sellingPrice"], reverse=True)
    elif sort == "newest":
        items.sort(key=lambda x: x["id"], reverse=True)
    else:  # popular
        items.sort(key=lambda x: x.get("reviewCount", 0), reverse=True)

    total = len(items)
    start_idx = 0
    if cursor:
        for i, item in enumerate(items):
            if item["id"] == cursor:
                start_idx = i + 1
                break

    page_items = items[start_idx: start_idx + limit]
    next_cursor = page_items[-1]["id"] if (start_idx + limit) < total and page_items else None

    if store:
        for p in page_items:
            p["merchant"] = {
                "id": "QB-1001",
                "name": store.name,
                "deliveryEstimate": store.delivery_estimate,
                "distanceKm": 1.0,
            }

    return {
        "serviceable": bool(store),
        "storeId": store.id if store else None,
        "items": page_items,
        "nextCursor": next_cursor,
        "total": total,
    }


# ─── 3.3 GET /products/{productId} ───────────────────────────────────────────
@router.get("/{productId}")
async def get_product_detail(
    productId: str,
    storeId: Optional[str] = Query(None),
    postalCode: Optional[str] = Query(None),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Product)
        .options(selectinload(Product.category), selectinload(Product.subcategory))
        .where(Product.id == productId, Product.is_active == True)
    )
    product = res.scalar_one_or_none()
    if not product:
        api_error(404, "PRODUCT_NOT_FOUND", f"Product {productId} not found.")

    store = await resolve_store(
        db, store_id=storeId, postal_code=postalCode, lat=lat, lng=lng, customer=customer
    )

    inv = None
    if store:
        inv_res = await db.execute(
            select(StoreInventory).where(
                StoreInventory.store_id == store.id,
                StoreInventory.product_id == productId,
            )
        )
        inv = inv_res.scalar_one_or_none()
        if not inv:
            api_error(404, "PRODUCT_NOT_AVAILABLE_AT_LOCATION",
                      "Product exists globally but is not stocked at your location.")

    out = build_product_out(product, inv)
    if store:
        out["merchant"] = {
            "id": "QB-1001",
            "name": store.name,
            "deliveryEstimate": store.delivery_estimate,
            "distanceKm": 1.0,
        }
    return out


# ─── 3.4 GET /products/{productId}/reviews ───────────────────────────────────
@router.get("/{productId}/reviews")
async def get_product_reviews(productId: str, db: AsyncSession = Depends(get_db)):
    prod_res = await db.execute(select(Product).where(Product.id == productId))
    if not prod_res.scalar_one_or_none():
        api_error(404, "PRODUCT_NOT_FOUND", f"Product {productId} not found.")

    rev_res = await db.execute(
        select(ProductReview)
        .options(selectinload(ProductReview.customer), selectinload(ProductReview.product))
        .where(ProductReview.product_id == productId)
        .order_by(ProductReview.created_at.desc())
    )
    reviews = rev_res.scalars().all()

    total = len(reviews)
    avg = round(sum(r.rating for r in reviews) / total, 1) if total > 0 else 0.0
    counts = {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0}
    for r in reviews:
        counts[str(r.rating)] = counts.get(str(r.rating), 0) + 1

    return {
        "productId": productId,
        "averageRating": avg,
        "totalReviews": total,
        "ratingCounts": counts,
        "reviews": [
            {
                "id": r.id,
                "productId": r.product_id,
                "productName": r.product.name if r.product else None,
                "orderId": r.order_id,
                "customerName": r.customer.name if (r.customer and r.customer.name) else "Verified Customer",
                "rating": r.rating,
                "title": r.title,
                "comment": r.comment,
                "createdAt": r.created_at.isoformat(),
                "verifiedPurchase": r.verified_purchase,
            }
            for r in reviews
        ],
    }


# ─── 3.5 POST /products/{productId}/reviews ──────────────────────────────────
@router.post("/{productId}/reviews", status_code=201)
async def create_product_review(
    productId: str,
    body: ReviewIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    prod_res = await db.execute(select(Product).where(Product.id == productId))
    product = prod_res.scalar_one_or_none()
    if not product:
        api_error(404, "PRODUCT_NOT_FOUND", f"Product {productId} not found.")

    ord_res = await db.execute(
        select(Order).where(Order.id == body.orderId, Order.customer_id == customer.id)
    )
    order = ord_res.scalar_one_or_none()
    if not order:
        api_error(403, "ORDER_NOT_FOUND", "Order not found or does not belong to you.")
    if order.status != "DELIVERED":
        api_error(422, "ORDER_NOT_DELIVERED", "Product can only be reviewed after delivery.")

    # Verify the reviewed product was actually part of this order
    ordered_pids = {it.get("productId") for it in (order.items_snapshot or [])}
    if productId not in ordered_pids:
        api_error(422, "PRODUCT_NOT_IN_ORDER", "This product was not part of the specified order.")

    # Prevent duplicate review for the same product + customer + order
    dup_res = await db.execute(
        select(ProductReview).where(
            ProductReview.product_id == productId,
            ProductReview.customer_id == customer.id,
            ProductReview.order_id == body.orderId,
        )
    )
    if dup_res.scalar_one_or_none():
        api_error(409, "DUPLICATE_REVIEW", "You have already reviewed this product for this order.")

    review = ProductReview(
        id=f"rev_{uuid.uuid4().hex[:12]}",
        product_id=productId,
        customer_id=customer.id,
        order_id=body.orderId,
        rating=body.rating,
        title=body.title,
        comment=body.comment.strip(),
        verified_purchase=True,
    )
    db.add(review)
    await db.flush()

    # Recompute product aggregates
    all_revs_res = await db.execute(
        select(ProductReview).where(ProductReview.product_id == productId)
    )
    all_revs = all_revs_res.scalars().all()
    product.review_count = len(all_revs)
    product.rating = round(sum(r.rating for r in all_revs) / len(all_revs), 1)
    await db.commit()
    await db.refresh(review)

    return {
        "id": review.id,
        "productId": review.product_id,
        "orderId": review.order_id,
        "rating": review.rating,
        "title": review.title,
        "comment": review.comment,
        "customerName": customer.name or "Verified Customer",
        "verifiedPurchase": True,
        "createdAt": review.created_at.isoformat(),
    }

