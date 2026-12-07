
import asyncio
import logging

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.database import AsyncSessionLocal
from app.modules.web.models import Order, StoreInventory
from app.modules.web.ws_manager import ws_manager
from app.modules.web.socket_manager import emit_tracking_event


logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 30
BATCH_SIZE = 100


async def expire_one_order(
    db: AsyncSession,
    order: Order,
    now: datetime
) -> bool:
    """
    Expire one payment reservation.

    The caller must already have locked the order row.
    """

    if order.status != "PENDING_PAYMENT":
        return False

    reservation_status = (
        order.inventory_reservation_status or "NONE"
    ).upper()

    if reservation_status != "RESERVED":
        return False

    business_module = (
        (order.business_module or "GROCERY").upper()
    )

    items = list(order.items_snapshot or [])

    # Restore grocery inventory exactly once.
    if business_module == "GROCERY":

        updated_items = []

        for item in items:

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
                        raise RuntimeError(
                            f"Inventory missing for order {order.id}, "
                            f"product {product_id}"
                        )

                    inventory.available_quantity += quantity

                item_copy["stockRestored"] = True

            updated_items.append(item_copy)

        order.items_snapshot = updated_items

    # Release reservation and expire payment.
    order.inventory_reservation_status = "RELEASED"
    order.payment_expires_at = None
    order.status = "PAYMENT_EXPIRED"
    order.tracking_available = False

    history = list(order.status_history or [])

    history.append({
        "status": "PAYMENT_EXPIRED",
        "at": now.isoformat(),
        "reason": "PAYMENT_RESERVATION_TIMEOUT"
    })

    order.status_history = history

    return True


async def process_expired_reservations() -> int:
    """
    Process one batch of expired payment reservations.

    SKIP LOCKED allows multiple application workers to run
    without processing the same order simultaneously.
    """

    processed_order_ids = []

    now = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as db:

        try:

            result = await db.execute(
                select(Order)
                .where(
                    Order.status == "PENDING_PAYMENT",
                    Order.inventory_reservation_status == "RESERVED",
                    Order.payment_expires_at.is_not(None),
                    Order.payment_expires_at <= now
                )
                .order_by(Order.payment_expires_at.asc())
                .limit(BATCH_SIZE)
                .with_for_update(skip_locked=True)
            )

            expired_orders = result.scalars().all()

            for order in expired_orders:

                changed = await expire_one_order(
                    db,
                    order,
                    now
                )

                if changed:
                    processed_order_ids.append(order.id)

            await db.commit()

        except Exception:
            await db.rollback()
            logger.exception(
                "Failed to process expired inventory reservations"
            )
            return 0

    # Publish events only after successful database commit.
    for order_id in processed_order_ids:

        notification_data = {
            "orderId": order_id,
            "status": "PAYMENT_EXPIRED",
            "reservationStatus": "RELEASED",
            "at": now.isoformat()
        }

        try:
            await ws_manager.broadcast(
                order_id,
                "order.status.updated",
                notification_data
            )

            await emit_tracking_event(
                order_id,
                "tracking:status",
                notification_data
            )

            await emit_tracking_event(
                order_id,
                "order.status.updated",
                notification_data
            )

        except Exception:
            logger.exception(
                "Failed to publish expiry event for order %s",
                order_id
            )

    if processed_order_ids:
        logger.info(
            "Expired %s payment reservations",
            len(processed_order_ids)
        )

    return len(processed_order_ids)


async def inventory_expiry_worker() -> None:
    """
    Background worker. Runs until application shutdown.
    """

    logger.info("Inventory expiry worker started")

    while True:

        try:
            await process_expired_reservations()

        except asyncio.CancelledError:
            logger.info("Inventory expiry worker stopped")
            raise

        except Exception:
            logger.exception(
                "Unexpected inventory expiry worker error"
            )

        await asyncio.sleep(POLL_INTERVAL_SECONDS)
