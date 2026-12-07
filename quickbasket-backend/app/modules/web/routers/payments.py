
"""
Section 5.3 — Checkout & Payment Session

Existing:
POST /payments/session

New:
POST /api/v1/customer/orders/checkout

Supports:
- Grocery checkout
- Module-specific coupons
- Module-specific order creation
- Idempotency protection
- Single-store inventory reservation
- 10-minute inventory reservation expiry

Restaurant checkout will be enabled after Restaurant
catalog and inventory integration.
"""

import uuid
import random

from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.web.database import get_db
from app.modules.web.models import (
    Address,
    Product,
    StoreInventory,
    Coupon,
    Order,
    IdempotencyKey,
)
from app.modules.web.schemas import CheckoutIn, CheckoutOut
from app.modules.web.security import get_current_customer, api_error
from app.modules.web.utils.store_resolver import resolve_store


router = APIRouter(prefix="/payments", tags=["Payments"])

TWO_PLACES = Decimal("0.01")

# Inventory is reserved for 10 minutes while payment is pending.
PAYMENT_RESERVATION_MINUTES = 10


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _dec(value) -> Decimal:
    """Convert numeric values safely to Decimal."""
    return Decimal(str(value)) if value is not None else Decimal("0")


def normalize_business_module(module: str) -> str:
    """Validate business module."""

    module = (module or "GROCERY").strip().upper()

    if module not in ("GROCERY", "RESTAURANT"):
        api_error(
            400,
            "INVALID_BUSINESS_MODULE",
            "businessModule must be GROCERY or RESTAURANT."
        )

    return module


def get_utc_datetime(value):
    """Normalize database datetime to timezone-aware UTC."""

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value


# ============================================================
# CHECKOUT SERVICE
# ============================================================

async def process_checkout(
    body: CheckoutIn,
    idempotency_key: Optional[str],
    customer,
    db: AsyncSession,
):
    """
    Common checkout implementation.

    Grocery:
        Uses Product and StoreInventory.

    Restaurant:
        Disabled until Restaurant catalog/inventory is integrated.

    Inventory:
        Stock is deducted and reserved for 10 minutes.
        If payment is not completed within this period,
        a separate expiry worker will restore the stock.
    """

    # --------------------------------------------------------
    # 1. Validate idempotency key
    # --------------------------------------------------------

    if not idempotency_key:
        api_error(
            400,
            "MISSING_IDEMPOTENCY_KEY",
            "Idempotency-Key header is mandatory."
        )

    business_module = normalize_business_module(
        body.businessModule
    )

    scoped_key = f"{customer.id}:{idempotency_key}"

    # --------------------------------------------------------
    # 2. Check cached idempotent response
    # --------------------------------------------------------

    idem_res = await db.execute(
        select(IdempotencyKey).where(
            IdempotencyKey.key == scoped_key
        )
    )

    cached = idem_res.scalar_one_or_none()

    now = datetime.now(timezone.utc)

    if cached:
        created_at = get_utc_datetime(cached.created_at)

        if (now - created_at) < timedelta(minutes=5):
            return CheckoutOut(**cached.response)

    # --------------------------------------------------------
    # 3. Restaurant checkout is not configured yet
    # --------------------------------------------------------

    if business_module == "RESTAURANT":
        api_error(
            501,
            "RESTAURANT_CHECKOUT_NOT_CONFIGURED",
            (
                "Restaurant checkout is not available yet. "
                "Restaurant catalog, pricing and inventory "
                "integration are pending."
            )
        )

    # --------------------------------------------------------
    # 4. Validate delivery address belongs to customer
    # --------------------------------------------------------

    addr_res = await db.execute(
        select(Address).where(
            Address.id == body.deliveryAddressId,
            Address.customer_id == customer.id
        )
    )

    address = addr_res.scalar_one_or_none()

    if not address:
        api_error(
            404,
            "ADDRESS_NOT_FOUND",
            "Delivery address not found."
        )

    # --------------------------------------------------------
    # 5. Resolve Grocery dark store
    # --------------------------------------------------------

    store = await resolve_store(
        db,
        store_id=body.storeId,
        postal_code=address.postal_code,
        lat=float(address.lat) if address.lat else None,
        lng=float(address.lng) if address.lng else None,
    )

    if not store:
        api_error(
            422,
            "STORE_UNSERVICEABLE",
            "No dark store serves the selected delivery address."
        )

    if not store.is_open:
        api_error(
            409,
            "STORE_CLOSED",
            "The dark store is currently closed."
        )

    # --------------------------------------------------------
    # 6. Validate products and reserve stock
    # --------------------------------------------------------

    subtotal = Decimal("0")
    items_snapshot = []

    for item in body.items:

        inv_res = await db.execute(
            select(StoreInventory)
            .options(selectinload(StoreInventory.product))
            .where(
                StoreInventory.store_id == store.id,
                StoreInventory.product_id == item.productId,
            )
            .with_for_update()
        )

        inv = inv_res.scalar_one_or_none()

        if not inv:

            product_res = await db.execute(
                select(Product).where(
                    Product.id == item.productId,
                    Product.is_active == True
                )
            )

            product_check = product_res.scalar_one_or_none()

            if not product_check:
                api_error(
                    404,
                    "PRODUCT_NOT_FOUND",
                    f"Product {item.productId} not found."
                )

            api_error(
                409,
                "CROSS_STORE_NOT_ALLOWED",
                (
                    f"Product {item.productId} "
                    f"is not carried at {store.name}."
                )
            )

        product = inv.product

        if not product or not product.is_active:
            api_error(
                404,
                "PRODUCT_NOT_FOUND",
                f"Product {item.productId} is not available."
            )

        if inv.available_quantity < item.quantity:
            api_error(
                409,
                "INSUFFICIENT_STOCK",
                (
                    f"Insufficient stock for {product.name} "
                    f"(available: {inv.available_quantity})."
                )
            )

        # Use actual database price, never frontend price.
        unit_price = _dec(
            inv.store_price
            if inv.store_price is not None
            else product.selling_price
        )

        item_total = (
            unit_price * item.quantity
        ).quantize(
            TWO_PLACES,
            rounding=ROUND_HALF_UP
        )

        subtotal += item_total

        # Reserve stock while inventory row is locked.
        inv.available_quantity -= item.quantity

        items_snapshot.append({
            "id": str(uuid.uuid4()),
            "productId": product.id,
            "name": product.name,
            "price": float(unit_price),
            "quantity": item.quantity,
            "unit": product.unit,
            "imageUrl": product.image_url,

            # Tracks whether this item's reserved stock
            # has already been restored.
            "stockRestored": False,
        })

    # --------------------------------------------------------
    # 7. Calculate delivery fee
    # --------------------------------------------------------

    min_free = _dec(store.min_order_free_delivery)

    delivery_fee = (
        Decimal("0")
        if subtotal >= min_free
        else _dec(store.delivery_fee)
    )

    # --------------------------------------------------------
    # 8. Validate module-specific coupon
    # --------------------------------------------------------

    discount = Decimal("0")

    coupon_code = (
        body.couponCode.strip().upper()
        if body.couponCode
        else None
    )

    if coupon_code:

        coupon_res = await db.execute(
            select(Coupon).where(
                Coupon.code == coupon_code,
                Coupon.business_module == business_module
            )
        )

        coupon = coupon_res.scalar_one_or_none()

        if coupon and subtotal >= _dec(coupon.min_order_value):

            if coupon.discount_type == "percentage":

                discount = (
                    subtotal * _dec(coupon.value) / 100
                ).quantize(
                    TWO_PLACES,
                    rounding=ROUND_HALF_UP
                )

                if coupon.max_discount is not None:
                    discount = min(
                        discount,
                        _dec(coupon.max_discount)
                    )

            else:
                discount = _dec(coupon.value)

            discount = discount.quantize(
                TWO_PLACES,
                rounding=ROUND_HALF_UP
            )

            # Discount must never exceed subtotal.
            discount = min(discount, subtotal)

    # --------------------------------------------------------
    # 9. Calculate final amount
    # --------------------------------------------------------

    subtotal = subtotal.quantize(
        TWO_PLACES,
        rounding=ROUND_HALF_UP
    )

    total = max(
        Decimal("0"),
        subtotal - discount + delivery_fee
    ).quantize(
        TWO_PLACES,
        rounding=ROUND_HALF_UP
    )

    # --------------------------------------------------------
    # 10. Generate order and payment session
    # --------------------------------------------------------

    order_id = str(uuid.uuid4())

    order_number = (
        f"QB-{random.randint(10000000, 99999999)}"
    )

    payment_session_id = (
        f"paysess_{uuid.uuid4().hex[:16]}"
    )

    now_iso = now.isoformat()

    # Payment reservation expiry is 10 minutes from checkout.
    payment_expires_at = (
        now + timedelta(minutes=PAYMENT_RESERVATION_MINUTES)
    )

    # --------------------------------------------------------
    # 11. Create Order
    # --------------------------------------------------------

    order = Order(
        id=order_id,
        order_number=order_number,
        customer_id=customer.id,
        store_id=store.id,

        # Explicit module assignment.
        business_module=business_module,

        status="PENDING_PAYMENT",

        # Inventory reservation lifecycle.
        inventory_reservation_status="RESERVED",
        payment_expires_at=payment_expires_at,

        total=total,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        discount=discount,

        coupon_code=coupon_code,

        currency=body.currency or "INR",

        items_snapshot=items_snapshot,

        delivery_address_snapshot={
            "id": address.id,
            "label": address.label,
            "recipient": address.recipient,
            "phone": address.phone,
            "line1": address.line1,
            "line2": address.line2,
            "landmark": address.landmark,
            "city": address.city,
            "state": address.state,
            "postalCode": address.postal_code,
            "lat": (
                float(address.lat)
                if address.lat is not None
                else None
            ),
            "lng": (
                float(address.lng)
                if address.lng is not None
                else None
            ),
        },

        payment_session_id=payment_session_id,
        payment_method="UPI",

        status_history=[
            {
                "status": "PENDING_PAYMENT",
                "at": now_iso
            }
        ],

        # Existing customer cancellation window remains 60 seconds.
        cancellable_until=now + timedelta(seconds=60),

        tracking_available=False,
    )

    db.add(order)

    # --------------------------------------------------------
    # 12. Prepare payment response
    # --------------------------------------------------------

    resp_payload = {
        "paymentSessionId": payment_session_id,
        "orderId": order_id,
        "orderNumber": order_number,
        "amount": float(total),
        "currency": body.currency or "INR",
        "redirectUrl": (
            f"https://pay.quickbasket.in/checkout/{payment_session_id}"
        ),
        "clientSecret": f"cs_{uuid.uuid4().hex}",
        "status": "pending_payment",
    }

    # --------------------------------------------------------
    # 13. Save idempotency response
    # --------------------------------------------------------

    db.add(
        IdempotencyKey(
            key=scoped_key,
            response=resp_payload
        )
    )

    # --------------------------------------------------------
    # 14. Commit order and inventory reservation
    # --------------------------------------------------------

    await db.commit()

    return CheckoutOut(**resp_payload)


# ============================================================
# EXISTING ENDPOINT
# POST /payments/session
# Backward compatibility
# ============================================================

@router.post(
    "/session",
    response_model=CheckoutOut,
    status_code=201
)
async def create_payment_session(
    body: CheckoutIn,
    idempotency_key: Optional[str] = Header(
        None,
        alias="Idempotency-Key"
    ),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    """
    Existing payment session endpoint.

    Requests without businessModule default to GROCERY.
    """

    return await process_checkout(
        body=body,
        idempotency_key=idempotency_key,
        customer=customer,
        db=db,
    )


# ============================================================
# NEW ENDPOINT
# POST /api/v1/customer/orders/checkout
# ============================================================

@router.post(
    "/api/v1/customer/orders/checkout",
    response_model=CheckoutOut,
    status_code=201
)
async def customer_checkout(
    body: CheckoutIn,
    idempotency_key: Optional[str] = Header(
        None,
        alias="Idempotency-Key"
    ),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    """
    New customer checkout endpoint.

    GROCERY:
        Uses Grocery product and inventory data.

    RESTAURANT:
        Returns 501 until Restaurant catalog and inventory
        integration is completed.
    """

    return await process_checkout(
        body=body,
        idempotency_key=idempotency_key,
        customer=customer,
        db=db,
    )
