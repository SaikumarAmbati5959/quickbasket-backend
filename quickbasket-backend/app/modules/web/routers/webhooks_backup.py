
"""
Section 5.3 — Payment Webhook
POST /webhooks/payments/{provider}

Features:
- HMAC-SHA256 signature verification
- Swagger request body support
- Atomic webhook idempotency
- Duplicate event protection
- Existing database schema reused
"""

import hmac
import hashlib

from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.modules.web.config import settings
from app.modules.web.database import get_db
from app.modules.web.models import Order, IdempotencyKey
from app.modules.web.security import api_error


router = APIRouter(
    prefix="/webhooks/payments",
    tags=["Webhooks"]
)


# ─── Payment Webhook Request Schema ─────────────────────────────────────────

class PaymentWebhookIn(BaseModel):

    orderId: str = Field(
        ...,
        description="QuickBasket order ID"
    )

    status: str = Field(
        default="PAID",
        description="Payment status: PAID, SUCCESS, CAPTURED, FAILED, PENDING"
    )

    paymentMethod: str = Field(
        default="UPI",
        description="Payment method used by customer"
    )

    eventId: Optional[str] = Field(
        default=None,
        description="Unique payment provider event ID"
    )


# ─── Payment Webhook Endpoint ───────────────────────────────────────────────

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

    # 1. Read exact raw request body
    raw_body = await request.body()

    # 2. Verify HMAC-SHA256 signature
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

        expected = hmac.new(
            settings.WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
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

    # 3. Extract validated payload
    order_id = payload.orderId
    event_status = payload.status.strip().upper()
    payment_method = payload.paymentMethod.strip().upper()
    provider_name = provider.strip().lower()

    # 4. Build a stable idempotency identity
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

    # 5. Atomically claim this webhook event.
    # PostgreSQL ON CONFLICT prevents concurrent duplicate processing.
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

    # 6. Duplicate event handling
    if claim_result.rowcount == 0:

        # Select only the JSON column.
        # This avoids accessing an expired ORM attribute.
        existing_result = await db.execute(
            select(IdempotencyKey.response).where(
                IdempotencyKey.key == idempotency_key
            )
        )

        stored_response = existing_result.scalar_one_or_none()

        # Copy the JSON before rollback.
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

    # 7. Find order
    order_result = await db.execute(
        select(Order).where(
            Order.id == order_id
        )
    )

    order = order_result.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found."
        )

    now = datetime.now(timezone.utc)

    # 8. Process successful payment only once.
    if event_status in ("PAID", "SUCCESS", "CAPTURED"):

        # Do not reset an order that is already confirmed
        # or has progressed to another status.
        if order.status == "PENDING_PAYMENT":

            order.status = "CONFIRMED"
            order.payment_method = payment_method
            order.tracking_available = True

            order.cancellable_until = (
                now + timedelta(seconds=60)
            )

            history = list(order.status_history or [])

            history.append({
                "status": "CONFIRMED",
                "at": now.isoformat()
            })

            order.status_history = history

    # 9. Prepare response before commit
    response_payload = {
        "received": True,
        "provider": provider_name,
        "orderId": order_id,
        "status": order.status,
        "duplicate": False
    }

    # 10. Save final webhook response in the same transaction
    await db.execute(
        update(IdempotencyKey)
        .where(
            IdempotencyKey.key == idempotency_key
        )
        .values(
            response=response_payload
        )
    )

    # Order update and idempotency record commit together
    await db.commit()

    return response_payload
