
"""
Section 5.3.1, 5.4, 5.5, 5.6 — Orders & Payment Retry

POST /orders/{orderId}/payment-session
GET  /orders
GET  /orders/{orderId}
POST /orders/{orderId}/cancel
"""

import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.web.database import get_db
from app.modules.web.models import Order, IdempotencyKey, StoreInventory
from app.modules.web.schemas import CancelOrderIn, CancelOrderOut
from app.modules.web.security import get_current_customer, api_error
from app.modules.web.ws_manager import ws_manager
from app.modules.web.socket_manager import emit_tracking_event


router = APIRouter(prefix="/orders", tags=["Orders"])

PAYMENT_RESERVATION_MINUTES = 10


def normalize_module(module: str) -> str:
    """Validate and normalize the business module."""
    module = module.strip().upper()

    if module not in ("GROCERY", "RESTAURANT"):
        api_error(
            400,
            "INVALID_BUSINESS_MODULE",
            "Module must be GROCERY or RESTAURANT."
        )

    return module


def serialize_order(o: Order, include_history: bool = False) -> dict:
    """Convert order model into JSON-compatible response."""

    data = {
        "id": str(o.id),
        "orderNumber": o.order_number,
        "status": o.status,
        "createdAt": o.created_at.isoformat(),
        "total": float(o.total) if o.total is not None else 0.0,
        "subtotal": float(o.subtotal) if o.subtotal is not None else 0.0,
        "deliveryFee": float(o.delivery_fee) if o.delivery_fee is not None else 0.0,
        "discount": float(o.discount) if o.discount is not None else 0.0,
        "items": o.items_snapshot or [],
        "deliveryAddress": o.delivery_address_snapshot or {},
        "trackingAvailable": o.tracking_available,
    }

    if include_history:
        data["statusHistory"] = o.status_history or []
        data["cancellableUntil"] = (
            o.cancellable_until.isoformat()
            if o.cancellable_until
            else None
        )

    return data


# ============================================================
# 5.3.1 POST /orders/{orderId}/payment-session
# Payment Retry
# ============================================================

@router.post("/{orderId}/payment-session")
async def retry_payment_session(
    orderId: str,
    idempotency_key: Optional[str] = Header(
        None,
        alias="Idempotency-Key"
    ),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    if not idempotency_key:
        api_error(
            400,
            "MISSING_IDEMPOTENCY_KEY",
            "Idempotency-Key header is mandatory."
        )

    scoped_key = f"{customer.id}:{idempotency_key}"

    # --------------------------------------------------------
    # 1. CHECK IDEMPOTENCY
    # --------------------------------------------------------

    idem_res = await db.execute(
        select(IdempotencyKey).where(
            IdempotencyKey.key == scoped_key
        )
    )

    cached = idem_res.scalar_one_or_none()

    now = datetime.now(timezone.utc)

    if cached:
        created_at = cached.created_at

        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        if (now - created_at) < timedelta(minutes=5):
            return cached.response

    # --------------------------------------------------------
    # 2. LOCK CUSTOMER ORDER
    # --------------------------------------------------------

    res = await db.execute(
        select(Order)
        .where(
            Order.id == orderId,
            Order.customer_id == customer.id
        )
        .with_for_update()
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found."
        )

    # --------------------------------------------------------
    # 3. VALIDATE ORDER STATUS
    # --------------------------------------------------------

    retryable_statuses = (
        "PENDING_PAYMENT",
        "PAYMENT_FAILED",
        "PAYMENT_EXPIRED",
    )

    if order.status not in retryable_statuses:
        api_error(
            409,
            "ORDER_NOT_ELIGIBLE_FOR_PAYMENT_RETRY",
            "Payment retry is not applicable for this order status."
        )

    previous_status = order.status

    # A pending order can only reuse its current reservation
    # while its payment deadline is still active.
    if previous_status == "PENDING_PAYMENT":
        expiry = order.payment_expires_at

        if expiry is not None:
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)

            if expiry <= now:
                api_error(
                    409,
                    "PAYMENT_SESSION_EXPIRED",
                    "Payment session has expired. Please retry after the order is marked expired."
                )

        if order.inventory_reservation_status != "RESERVED":
            api_error(
                409,
                "INVALID_RESERVATION_STATE",
                "Pending payment order does not have an active inventory reservation."
            )

    # --------------------------------------------------------
    # 4. RE-RESERVE INVENTORY FOR FAILED / EXPIRED ORDERS
    # --------------------------------------------------------

    if previous_status in ("PAYMENT_FAILED", "PAYMENT_EXPIRED"):

        if order.inventory_reservation_status == "COMMITTED":
            api_error(
                409,
                "INVENTORY_ALREADY_COMMITTED",
                "Inventory has already been committed and cannot be reserved again."
            )

        if order.inventory_reservation_status == "RESERVED":
            api_error(
                409,
                "INVALID_RESERVATION_STATE",
                "This order already has an active reservation. Please contact support."
            )

        if (order.business_module or "GROCERY").upper() == "GROCERY":

            for item in (order.items_snapshot or []):

                prod_id = item.get("productId")
                qty = int(item.get("quantity", 0))

                if not prod_id or qty <= 0:
                    continue

                inv_res = await db.execute(
                    select(StoreInventory)
                    .where(
                        StoreInventory.store_id == order.store_id,
                        StoreInventory.product_id == prod_id
                    )
                    .with_for_update()
                )

                inv = inv_res.scalar_one_or_none()

                if inv is None:
                    await db.rollback()

                    api_error(
                        409,
                        "INVENTORY_NOT_FOUND",
                        f"Inventory record missing for product {prod_id}."
                    )

                if inv.available_quantity < qty:
                    await db.rollback()

                    api_error(
                        409,
                        "INSUFFICIENT_STOCK",
                        (
                            f"Insufficient stock to retry payment for "
                            f"product {prod_id}. Available: "
                            f"{inv.available_quantity}, required: {qty}."
                        )
                    )

                # Reserve stock again.
                inv.available_quantity -= qty

        # Reset item-level restoration flags.
        updated_snapshot = []

        for item in (order.items_snapshot or []):
            updated_item = dict(item)
            updated_item["stockRestored"] = False
            updated_snapshot.append(updated_item)

        order.items_snapshot = updated_snapshot

        # Reset order-level reservation state.
        order.inventory_reservation_status = "RESERVED"

        # New 10-minute payment deadline.
        order.payment_expires_at = (
            now + timedelta(minutes=PAYMENT_RESERVATION_MINUTES)
        )

        order.status = "PENDING_PAYMENT"
        order.tracking_available = False

        retry_history = list(order.status_history or [])

        retry_history.append({
            "status": "PENDING_PAYMENT",
            "at": now.isoformat(),
            "reason": "PAYMENT_RETRY",
            "inventoryReservationStatus": "RESERVED",
            "paymentExpiresAt": order.payment_expires_at.isoformat(),
        })

        order.status_history = retry_history

    # --------------------------------------------------------
    # 5. CREATE NEW PAYMENT SESSION
    # --------------------------------------------------------

    new_session_id = f"paysess_{uuid.uuid4().hex[:16]}"

    order.payment_session_id = new_session_id

    resp_payload = {
        "paymentSessionId": new_session_id,
        "orderId": str(order.id),
        "amount": (
            float(order.total)
            if order.total is not None
            else 0.0
        ),
        "currency": order.currency,
        "redirectUrl": (
            f"https://pay.quickbasket.in/checkout/{new_session_id}"
        ),
        "status": "pending_payment",
        "paymentExpiresAt": (
            order.payment_expires_at.isoformat()
            if order.payment_expires_at
            else None
        ),
    }

    # --------------------------------------------------------
    # 6. SAVE IDEMPOTENCY RESPONSE
    # --------------------------------------------------------

    if cached:
        cached.response = resp_payload
    else:
        db.add(
            IdempotencyKey(
                key=scoped_key,
                response=resp_payload
            )
        )

    # Inventory changes, reservation state and payment session
    # are committed together in one database transaction.
    await db.commit()

    return resp_payload


# ============================================================
# 5.4 GET /orders
# Customer Orders List — Module Scoped
# ============================================================

@router.get("")
async def list_orders(
    module: str = Query("GROCERY"),
    status: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=50),
    cursor: Optional[str] = Query(None),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    business_module = normalize_module(module)

    stmt = (
        select(Order)
        .where(
            Order.customer_id == customer.id,
            Order.business_module == business_module
        )
        .order_by(Order.created_at.desc())
    )

    if status:
        stmt = stmt.where(Order.status == status)

    res = await db.execute(stmt)

    orders = res.scalars().all()

    start_idx = 0

    if cursor:
        for i, order in enumerate(orders):
            if str(order.id) == cursor:
                start_idx = i + 1
                break

    page = orders[start_idx:start_idx + limit]

    next_cursor = (
        str(page[-1].id)
        if (start_idx + limit) < len(orders) and page
        else None
    )

    return {
        "items": [
            serialize_order(order)
            for order in page
        ],
        "nextCursor": next_cursor,
    }


# ============================================================
# 5.5 GET /orders/{orderId}
# Customer Order Details
# ============================================================

@router.get("/{orderId}")
async def get_order_detail(
    orderId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found."
        )

    return serialize_order(
        order,
        include_history=True
    )


# ============================================================
# 5.6 POST /orders/{orderId}/cancel
# Cancel Order
# ============================================================

@router.post(
    "/{orderId}/cancel",
    response_model=CancelOrderOut
)
async def cancel_order(
    orderId: str,
    body: CancelOrderIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    # --------------------------------------------------------
    # 1. LOCK ORDER
    # --------------------------------------------------------

    res = await db.execute(
        select(Order)
        .where(
            Order.id == orderId,
            Order.customer_id == customer.id
        )
        .with_for_update()
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found."
        )

    now = datetime.now(timezone.utc)

    # --------------------------------------------------------
    # 2. VALIDATE CANCELLATION
    # --------------------------------------------------------

    if order.status in ("DELIVERED", "CANCELLED"):
        api_error(
            409,
            "ORDER_NOT_CANCELLABLE",
            f"Order in {order.status} state cannot be cancelled."
        )

    if (
        order.cancellable_until
        and now > order.cancellable_until.replace(tzinfo=timezone.utc)
    ):
        api_error(
            409,
            "CANCELLATION_WINDOW_EXPIRED",
            "The 60-second cancellation window has expired."
        )

    now_iso = now.isoformat()

    # --------------------------------------------------------
    # 3. UPDATE ORDER STATUS
    # --------------------------------------------------------

    order.status = "CANCELLED"
    order.tracking_available = False

    hist = list(order.status_history or [])

    hist.append({
        "status": "CANCELLED",
        "at": now_iso,
        "reason": body.reason,
    })

    order.status_history = hist

    # --------------------------------------------------------
    # 4. RESTORE INVENTORY ONLY ONCE
    # --------------------------------------------------------

    # RESERVED:
    # Stock was temporarily deducted for payment.
    #
    # COMMITTED:
    # Payment succeeded and stock was consumed. If this order
    # is cancelled within the allowed cancellation window,
    # restore the consumed stock.
    #
    # RELEASED:
    # Stock was already restored. Do not restore it again.
    #
    # NONE:
    # No tracked reservation exists.

    reservation_status = order.inventory_reservation_status

    if (
        (order.business_module or "GROCERY").upper() == "GROCERY"
        and reservation_status in ("RESERVED", "COMMITTED")
    ):

        for item in (order.items_snapshot or []):

            prod_id = item.get("productId")
            qty = int(item.get("quantity", 0))

            if not prod_id or qty <= 0:
                continue

            inv_res = await db.execute(
                select(StoreInventory)
                .where(
                    StoreInventory.store_id == order.store_id,
                    StoreInventory.product_id == prod_id
                )
                .with_for_update()
            )

            inv = inv_res.scalar_one_or_none()

            if inv is None:
                await db.rollback()

                api_error(
                    409,
                    "INVENTORY_NOT_FOUND",
                    f"Inventory record missing for product {prod_id}."
                )

            inv.available_quantity += qty

        # Mark stock as released so repeated cancellation or
        # another release process cannot restore it again.
        order.inventory_reservation_status = "RELEASED"

        # Mark snapshot items as restored for audit purposes.
        updated_snapshot = []

        for item in (order.items_snapshot or []):
            updated_item = dict(item)
            updated_item["stockRestored"] = True
            updated_snapshot.append(updated_item)

        order.items_snapshot = updated_snapshot

    # A payment reservation should not remain active after cancel.
    order.payment_expires_at = None

    # --------------------------------------------------------
    # 5. COMMIT DATABASE CHANGES
    # --------------------------------------------------------

    await db.commit()

    # --------------------------------------------------------
    # 6. NATIVE WEBSOCKET NOTIFICATION
    # --------------------------------------------------------

    await ws_manager.broadcast(
        order.id,
        "order.status.updated",
        {
            "orderId": str(order.id),
            "status": "CANCELLED",
            "at": now_iso,
        },
    )

    # --------------------------------------------------------
    # 7. SOCKET.IO LEGACY EVENT
    # --------------------------------------------------------

    await emit_tracking_event(
        order.id,
        "tracking:status",
        {
            "orderId": str(order.id),
            "status": "CANCELLED",
            "at": now_iso,
        },
    )

    # --------------------------------------------------------
    # 8. SOCKET.IO CONTRACT-ALIGNED EVENT
    # --------------------------------------------------------

    await emit_tracking_event(
        order.id,
        "order.status.updated",
        {
            "orderId": str(order.id),
            "status": "CANCELLED",
            "at": now_iso,
        },
    )

    return CancelOrderOut(
        orderId=order.id,
        status="CANCELLED",
        cancelledAt=now_iso,
        reason=body.reason,
    )
