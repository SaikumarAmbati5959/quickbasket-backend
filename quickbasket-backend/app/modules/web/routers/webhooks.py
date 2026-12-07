
import hmac
import hashlib
import json

from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from sqlalchemy.dialects.postgresql import insert

from app.modules.web.config import settings
from app.modules.web.database import get_db
from app.modules.web.models import (
    Order,
    IdempotencyKey,
    Cart,
    CartItem,
    StoreInventory,
)
from app.modules.web.security import api_error

from app.modules.web.ws_manager import ws_manager
from app.modules.web.socket_manager import emit_tracking_event


router = APIRouter(
    prefix="/webhooks/payments",
    tags=["Webhooks"]
)

PAYMENT_RESERVATION_MINUTES = 10


# ============================================================
# Payment Webhook Request Schema
# ============================================================

class PaymentWebhookIn(BaseModel):
    orderId: str = Field(
        ...,
        description="QuickBasket order ID"
    )

    status: str = Field(
        default="PAID",
        description="PAID, SUCCESS, CAPTURED, FAILED, FAILURE, DECLINED, PENDING"
    )

    paymentMethod: str = Field(
        default="UPI",
        description="Payment method used by customer"
    )

    eventId: Optional[str] = Field(
        default=None,
        description="Unique payment provider event ID"
    )


# ============================================================
# Helpers
# ============================================================

def get_canonical_payload(payload: PaymentWebhookIn) -> bytes:
    payload_data = payload.dict(exclude_none=True)

    canonical_json = json.dumps(
        payload_data,
        sort_keys=True,
        separators=(",", ":")
    )

    return canonical_json.encode("utf-8")


def get_reservation_status(order: Order) -> str:
    return (
        getattr(order, "inventory_reservation_status", None)
        or "NONE"
    ).upper()


def get_order_items(order: Order) -> list:
    return list(order.items_snapshot or [])


async def restore_reserved_inventory(
    db: AsyncSession,
    order: Order
) -> bool:
    """
    Restore grocery stock only when the order currently owns
    a stock reservation.

    The order row must already be locked with FOR UPDATE.
    """

    reservation_status = get_reservation_status(order)

    # Prevent duplicate restoration.
    if reservation_status != "RESERVED":
        return False

    business_module = (
        (order.business_module or "GROCERY").upper()
    )

    if business_module == "GROCERY":

        updated_items = []

        for item in get_order_items(order):

            item_copy = dict(item)

            if not item_copy.get("stockRestored", False):

                product_id = item_copy.get("productId")
                quantity = int(item_copy.get("quantity", 0))

                if product_id and quantity > 0:

                    inventory_result = await db.execute(
                        select(StoreInventory)
                        .where(
                            StoreInventory.store_id == order.store_id,
                            StoreInventory.product_id == product_id
                        )
                        .with_for_update()
                    )

                    inventory = (
                        inventory_result.scalar_one_or_none()
                    )

                    if inventory is None:
                        api_error(
                            409,
                            "INVENTORY_NOT_FOUND",
                            f"Inventory record missing for product {product_id}."
                        )

                    inventory.available_quantity += quantity

                item_copy["stockRestored"] = True

            updated_items.append(item_copy)

        order.items_snapshot = updated_items

    order.inventory_reservation_status = "RELEASED"
    order.payment_expires_at = None

    return True


def append_order_history(
    order: Order,
    status: str,
    now: datetime,
    reason: Optional[str] = None
) -> None:

    history = list(order.status_history or [])

    entry = {
        "status": status,
        "at": now.isoformat()
    }

    if reason:
        entry["reason"] = reason

    history.append(entry)
    order.status_history = history


# ============================================================
# Development-only Swagger Signature Helper
# ============================================================

@router.post("/test-signature")
async def generate_test_signature(
    payload: PaymentWebhookIn
):

    if settings.APP_ENV != "development":
        api_error(
            404,
            "NOT_FOUND",
            "Endpoint not available."
        )

    if not settings.WEBHOOK_SECRET:
        api_error(
            500,
            "WEBHOOK_MISCONFIGURED",
            "Webhook secret is not configured."
        )

    canonical_body = get_canonical_payload(payload)

    signature = hmac.new(
        settings.WEBHOOK_SECRET.encode("utf-8"),
        canonical_body,
        hashlib.sha256
    ).hexdigest()

    return {
        "signature": signature,
        "algorithm": "HMAC-SHA256",
        "message": "Copy this signature into the X-Signature header."
    }


# ============================================================
# Payment Webhook Endpoint
# ============================================================

@router.post("/{provider}")
async def payment_webhook(
    provider: str,
    request: Request,
    payload: PaymentWebhookIn,
    x_signature: Optional[str] = Header(
        None,
        alias="X-Signature"
    ),
    db: AsyncSession = Depends(get_db),
):

    # 1. Read exact raw request body.
    raw_body = await request.body()

    # 2. Verify HMAC-SHA256 signature.
    if settings.WEBHOOK_SECRET or settings.APP_ENV == "production":

        if not settings.WEBHOOK_SECRET:
            api_error(
                500,
                "WEBHOOK_MISCONFIGURED",
                "Webhook secret is not configured."
            )

        if not x_signature:
            api_error(
                401,
                "MISSING_WEBHOOK_SIGNATURE",
                "X-Signature header is required."
            )

        if settings.APP_ENV == "development":
            body_to_verify = get_canonical_payload(payload)
        else:
            body_to_verify = raw_body

        expected = hmac.new(
            settings.WEBHOOK_SECRET.encode("utf-8"),
            body_to_verify,
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(
            expected,
            x_signature.strip()
        ):
            api_error(
                401,
                "INVALID_WEBHOOK_SIGNATURE",
                "Webhook signature verification failed."
            )

    # 3. Extract validated payload.
    order_id = payload.orderId
    event_status = payload.status.strip().upper()
    payment_method = payload.paymentMethod.strip().upper()
    provider_name = provider.strip().lower()

    # 4. Build stable idempotency identity.
    if payload.eventId:
        event_identity = (
            f"{provider_name}:{payload.eventId.strip()}"
        )
    else:
        event_identity = (
            f"{provider_name}:{order_id}:"
            f"{event_status}:{payment_method}"
        )

    event_hash = hashlib.sha256(
        event_identity.encode("utf-8")
    ).hexdigest()

    idempotency_key = f"webhook:{event_hash}"

    # 5. Atomically claim webhook event.
    claim_stmt = (
        insert(IdempotencyKey)
        .values(
            key=idempotency_key,
            response={
                "received": True,
                "provider": provider_name,
                "orderId": order_id,
                "status": "PROCESSING"
            }
        )
        .on_conflict_do_nothing(
            index_elements=[IdempotencyKey.key]
        )
    )

    claim_result = await db.execute(claim_stmt)

    # 6. Duplicate event handling.
    if claim_result.rowcount == 0:

        existing_result = await db.execute(
            select(IdempotencyKey.response).where(
                IdempotencyKey.key == idempotency_key
            )
        )

        stored_response = existing_result.scalar_one_or_none()

        duplicate_response = dict(stored_response or {})

        await db.rollback()

        if not duplicate_response:
            api_error(
                409,
                "WEBHOOK_DUPLICATE_STATE_ERROR",
                "Duplicate webhook event response could not be retrieved."
            )

        duplicate_response["duplicate"] = True

        return duplicate_response

    # 7. Find and lock order.
    order_result = await db.execute(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )

    order = order_result.scalar_one_or_none()

    if not order:
        await db.rollback()

        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found."
        )

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    status_changed = False
    cart_cleared = False
    stock_restored = False
    payment_review_required = False

    reservation_status = get_reservation_status(order)

    # ========================================================
    # 8A. SUCCESSFUL PAYMENT
    # ========================================================

    if event_status in ("PAID", "SUCCESS", "CAPTURED"):

        if order.status == "PENDING_PAYMENT":

            # A reservation already released cannot be used
            # to confirm an order.
            if reservation_status == "RELEASED":

                order.status = "PAYMENT_REVIEW"
                order.tracking_available = False

                payment_review_required = True
                status_changed = True

                append_order_history(
                    order,
                    "PAYMENT_REVIEW",
                    now,
                    "PAYMENT_CAPTURED_AFTER_RESERVATION_RELEASE"
                )

            else:

                # Protect against a payment callback arriving
                # after the 10-minute reservation deadline.
                payment_deadline = order.payment_expires_at

                if payment_deadline is not None:

                    if payment_deadline.tzinfo is None:
                        payment_deadline = payment_deadline.replace(
                            tzinfo=timezone.utc
                        )

                    if now >= payment_deadline:

                        stock_restored = (
                            await restore_reserved_inventory(
                                db,
                                order
                            )
                        )

                        order.status = "PAYMENT_REVIEW"
                        order.tracking_available = False

                        payment_review_required = True
                        status_changed = True

                        append_order_history(
                            order,
                            "PAYMENT_REVIEW",
                            now,
                            "PAYMENT_CAPTURED_AFTER_RESERVATION_EXPIRY"
                        )

                if not payment_review_required:

                    order.status = "CONFIRMED"
                    order.payment_method = payment_method
                    order.tracking_available = True

                    # Mark reservation committed only when
                    # this order actually held a reservation.
                    if reservation_status == "RESERVED":
                        order.inventory_reservation_status = "COMMITTED"

                    order.payment_expires_at = None

                    order.cancellable_until = (
                        now + timedelta(seconds=60)
                    )

                    append_order_history(
                        order,
                        "CONFIRMED",
                        now
                    )

                    status_changed = True

                    # Clear Grocery cart only.
                    business_module = (
                        (order.business_module or "GROCERY").upper()
                    )

                    if business_module == "GROCERY":

                        grocery_cart_ids = (
                            select(Cart.id)
                            .where(
                                Cart.customer_id == order.customer_id,
                                Cart.business_module == "GROCERY"
                            )
                        )

                        await db.execute(
                            delete(CartItem).where(
                                CartItem.cart_id.in_(grocery_cart_ids)
                            )
                        )

                        cart_cleared = True

        # Do not overwrite already confirmed, cancelled,
        # expired, failed, or review-required orders.

    # ========================================================
    # 8B. FAILED PAYMENT
    # ========================================================

    elif event_status in ("FAILED", "FAILURE", "DECLINED"):

        if order.status == "PENDING_PAYMENT":

            stock_restored = (
                await restore_reserved_inventory(
                    db,
                    order
                )
            )

            order.status = "PAYMENT_FAILED"
            order.tracking_available = False

            append_order_history(
                order,
                "PAYMENT_FAILED",
                now,
                "PAYMENT_PROVIDER_FAILED"
            )

            status_changed = True

    # ========================================================
    # 8C. OTHER / PENDING PAYMENT EVENTS
    # ========================================================

    # Unknown or pending provider statuses do not modify
    # the order or its inventory reservation.

    # ========================================================
    # 9. Prepare response
    # ========================================================

    response_payload = {
        "received": True,
        "provider": provider_name,
        "orderId": order_id,
        "status": order.status,
        "reservationStatus": get_reservation_status(order),
        "duplicate": False,
        "cartCleared": cart_cleared,
        "stockRestored": stock_restored,
        "paymentReviewRequired": payment_review_required
    }

    # ========================================================
    # 10. Save final webhook response
    # ========================================================

    await db.execute(
        update(IdempotencyKey)
        .where(
            IdempotencyKey.key == idempotency_key
        )
        .values(
            response=response_payload
        )
    )

    # ========================================================
    # 11. Commit transaction
    # ========================================================

    await db.commit()

    # ========================================================
    # 12. Publish notifications after commit
    # ========================================================

    if status_changed:

        notification_data = {
            "orderId": order_id,
            "status": order.status,
            "reservationStatus": get_reservation_status(order),
            "at": now_iso
        }

        if payment_review_required:
            notification_data["reason"] = (
                "PAYMENT_CAPTURED_AFTER_RESERVATION_RELEASE"
            )

        # Native WebSocket.
        await ws_manager.broadcast(
            order_id,
            "order.status.updated",
            notification_data
        )

        # Socket.IO legacy event.
        await emit_tracking_event(
            order_id,
            "tracking:status",
            notification_data
        )

        # Socket.IO contract-aligned event.
        await emit_tracking_event(
            order_id,
            "order.status.updated",
            notification_data
        )

    return response_payload
