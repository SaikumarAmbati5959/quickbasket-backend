
"""
Section 8 — Notify Me – Back-in-Stock Alerts

POST   /api/storefront/notifications/subscribe
GET    /api/storefront/notifications/check
GET    /api/storefront/notifications/my-subscriptions
DELETE /api/storefront/notifications/subscribe/{id}
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.database import get_db
from app.modules.web.models import NotifySubscription, Product
from app.modules.web.schemas import NotifySubscribeIn, NotifySubscribeOut
from app.modules.web.security import get_current_customer, api_error


router = APIRouter(
    prefix="/api/storefront/notifications",
    tags=["Notify Me"]
)


def normalize_phone(phone: str) -> str:
    """Normalize phone number to its last 10 digits."""
    digits = "".join(c for c in phone if c.isdigit())
    return digits[-10:]


# ─── 8.1 POST /subscribe ─────────────────────────────────────────────

@router.post("/subscribe", response_model=NotifySubscribeOut)
async def subscribe_notification(
    body: NotifySubscribeIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    # Verify product exists
    prod_res = await db.execute(
        select(Product).where(Product.id == body.productId)
    )
    product = prod_res.scalar_one_or_none()

    if not product:
        api_error(
            404,
            "PRODUCT_NOT_FOUND",
            f"Product {body.productId} not found."
        )

    # Use only the authenticated customer's registered phone
    registered_phone = normalize_phone(customer.phone)

    if len(registered_phone) != 10:
        api_error(
            400,
            "INVALID_REGISTERED_PHONE",
            "Your registered account mobile number is invalid."
        )

    # Reject any different phone number
    submitted_phone = normalize_phone(body.phone)

    if submitted_phone != registered_phone:
        api_error(
            403,
            "PHONE_NUMBER_MISMATCH",
            "Only your registered account mobile number can be used for Notify Me."
        )

    sub = NotifySubscription(
        id=f"sub_{uuid.uuid4().hex[:8]}",
        customer_id=customer.id,
        product_id=body.productId,
        phone=registered_phone,
        channel=body.channel,
        store_id=body.storeId or "default",
        status="ACTIVE",
    )

    db.add(sub)
    await db.commit()
    await db.refresh(sub)

    return NotifySubscribeOut(
        subscriptionId=sub.id,
        status=sub.status,
        productId=sub.product_id,
        phone=sub.phone,
        channel=sub.channel,
    )


# ─── 8.2 GET /check ──────────────────────────────────────────────────

@router.get("/check")
async def check_notification(
    productId: str = Query(...),
    storeId: Optional[str] = Query(None),
    phone: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(NotifySubscription).where(
        NotifySubscription.product_id == productId,
        NotifySubscription.status == "ACTIVE",
    )

    if storeId:
        stmt = stmt.where(
            NotifySubscription.store_id == storeId
        )

    if phone:
        normalized_phone = normalize_phone(phone)
        stmt = stmt.where(
            NotifySubscription.phone == normalized_phone
        )

    res = await db.execute(stmt)
    sub = res.scalars().first()

    return {
        "subscribed": bool(sub),
        "subscriptionId": sub.id if sub else None,
    }


# ─── 8.3 GET /my-subscriptions ───────────────────────────────────────

@router.get("/my-subscriptions")
async def my_subscriptions(
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(NotifySubscription, Product)
        .join(
            Product,
            Product.id == NotifySubscription.product_id
        )
        .where(
            NotifySubscription.customer_id == customer.id,
            NotifySubscription.status == "ACTIVE",
        )
        .order_by(NotifySubscription.created_at.desc())
    )

    items = [
        {
            "id": sub.id,
            "productId": sub.product_id,
            "productName": prod.name,
            "phone": sub.phone,
            "channel": sub.channel,
            "createdAt": sub.created_at.isoformat(),
        }
        for sub, prod in res.all()
    ]

    return {"items": items}


# ─── 8.4 DELETE /subscribe/{id} ──────────────────────────────────────

@router.delete("/subscribe/{id}")
async def cancel_subscription(
    id: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    # Find subscription belonging to the logged-in customer only
    res = await db.execute(
        select(NotifySubscription).where(
            NotifySubscription.id == id,
            NotifySubscription.customer_id == customer.id,
        )
    )

    sub = res.scalar_one_or_none()

    if not sub:
        api_error(
            404,
            "SUBSCRIPTION_NOT_FOUND",
            "Subscription not found."
        )

    await db.delete(sub)
    await db.commit()

    return {
        "success": True,
        "message": "Subscription cancelled."
    }
