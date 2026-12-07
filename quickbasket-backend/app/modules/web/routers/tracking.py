"""
Section 10 — Live Delivery Tracking & Real-Time Engine

GET  /api/orders/{orderId}/tracking
GET  /api/orders/{orderId}/cancel-status
POST /api/orders/{orderId}/cancel
PUT  /api/orders/{orderId}/delivery-instructions
POST /api/orders/{orderId}/tip
POST /api/orders/{orderId}/rating
POST /api/orders/{orderId}/status
POST /api/orders/{orderId}/simulate
"""

from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.web.config import settings
from app.modules.web.database import get_db
from app.modules.web.models import Order, RiderLocation, StoreInventory
from app.modules.web.schemas import (
    CancelOrderIn,
    DeliveryInstructionsIn,
    TipIn,
    RatingIn,
    AdvanceStatusIn,
)
from app.modules.web.security import (
    get_current_customer,
    require_admin_key,
    api_error,
)
from app.modules.web.ws_manager import ws_manager
from app.modules.web.socket_manager import emit_tracking_event, emit_tracking_eta


router = APIRouter(
    prefix="/api/orders",
    tags=["Live Tracking"],
)


ALLOWED_INSTRUCTIONS = {
    "NO_BELL",
    "LEAVE_AT_DOOR",
    "PET_AT_HOME",
    "CALL_ON_ARRIVAL",
    "GUARD",
}

ALLOWED_TIPS = {10, 20, 30, 50}

STATUS_SEQUENCE = [
    "CONFIRMED",
    "PACKED",
    "PICKED_UP",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]


# ============================================================
# TRACKING SNAPSHOT
# ============================================================

async def build_tracking_snapshot(
    db: AsyncSession,
    order: Order,
) -> dict:

    partner_loc = None

    if order.status in ("PICKED_UP", "OUT_FOR_DELIVERY"):

        loc_res = await db.execute(
            select(RiderLocation)
            .where(RiderLocation.order_id == order.id)
            .order_by(RiderLocation.seq.desc())
            .limit(1)
        )

        loc = loc_res.scalar_one_or_none()

        if loc:
            partner_loc = {
                "lat": loc.lat,
                "lng": loc.lng,
                "accuracy": loc.accuracy,
                "heading": loc.heading,
                "seq": loc.seq,
                "recordedAt": (
                    loc.recorded_at.isoformat()
                    if loc.recorded_at
                    else None
                ),
            }

    addr = order.delivery_address_snapshot or {}
    store_obj = order.store

    store_lat = float(store_obj.lat) if store_obj else 12.9121
    store_lng = float(store_obj.lng) if store_obj else 77.6446

    return {
        "orderId": order.id,
        "isDemo": order.is_demo,
        "status": order.status,
        "statusHistory": order.status_history or [],
        "placedAt": order.created_at.isoformat(),

        "cancellableUntil": (
            order.cancellable_until.isoformat()
            if order.cancellable_until
            else None
        ),

        "store": {
            "id": order.store_id,
            "name": (
                store_obj.name
                if store_obj
                else "QuickBasket Dark Store"
            ),
            "location": {
                "lat": store_lat,
                "lng": store_lng,
            },
        },

        "customer": {
            "name": addr.get("recipient", "Customer"),
            "address": {
                "label": addr.get("label"),
                "line1": addr.get("line1"),
                "line2": addr.get("line2"),
            },
            "location": {
                "lat": addr.get("lat") or store_lat + 0.01,
                "lng": addr.get("lng") or store_lng + 0.01,
            },
        },

        "partner": order.partner_snapshot,

        "route": {
            "points": [
                {
                    "lat": store_lat,
                    "lng": store_lng,
                },
                {
                    "lat": (
                        addr.get("lat")
                        or store_lat + 0.01
                    ),
                    "lng": (
                        addr.get("lng")
                        or store_lng + 0.01
                    ),
                },
            ]
        },

        "eta": {
            "arrivalAt": (
                order.created_at + timedelta(minutes=15)
            ).isoformat(),
            "distanceMeters": 1400,
            "source": "estimate",
        },

        "partnerLocation": partner_loc,

        "items": [
            {
                "id": item.get("id"),
                "name": item.get("name"),
                "unit": item.get("unit"),
                "qty": item.get("quantity"),
                "price": item.get("price"),
            }
            for item in (order.items_snapshot or [])
        ],

        "billing": {
            "itemTotal": order.subtotal,
            "deliveryFee": order.delivery_fee,
            "handlingFee": 0,
            "discount": order.discount,
            "total": order.total,
        },

        "paymentMethod": order.payment_method or "UPI",
        "deliveryInstructions": order.delivery_instructions or [],
        "tipAmount": order.tip_amount,
        "rated": order.rated,
    }


# ============================================================
# SHARED STATUS EVENT PUBLISHER
# ============================================================

async def publish_order_status_event(
    order: Order,
    changed_at: str,
    tracking: dict | None = None,
):
    """
    Publish status updates through both transports.

    Native WebSocket:
        order.status.updated

    Socket.IO:
        tracking:status       (legacy)
        order.status.updated  (contract-aligned)
    """

    payload = {
        "orderId": order.id,
        "status": order.status,
        "at": changed_at,
    }

    if tracking is not None:
        payload["tracking"] = tracking

    # Native WebSocket notification.
    await ws_manager.broadcast(
        order.id,
        "order.status.updated",
        payload,
    )

    # Socket.IO legacy event retained for existing clients.
    await emit_tracking_event(
        order.id,
        "tracking:status",
        {
            "orderId": order.id,
            "status": order.status,
            "at": changed_at,
        },
    )

    # Socket.IO contract-aligned event.
    await emit_tracking_event(
        order.id,
        "order.status.updated",
        payload,
    )


# ============================================================
# 10.1 GET TRACKING SNAPSHOT
# ============================================================

@router.get("/{orderId}/tracking")
async def get_tracking_snapshot(
    orderId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    res = await db.execute(
        select(Order)
        .options(selectinload(Order.store))
        .where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    return await build_tracking_snapshot(db, order)


# ============================================================
# 10.2 GET CANCEL STATUS
# ============================================================

@router.get("/{orderId}/cancel-status")
async def get_cancel_status(
    orderId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    now = datetime.now(timezone.utc)

    cutoff = (
        order.cancellable_until.replace(tzinfo=timezone.utc)
        if order.cancellable_until
        else now
    )

    seconds_left = max(
        0,
        int((cutoff - now).total_seconds()),
    )

    cancellable = (
        order.status in ("CONFIRMED", "PACKED")
        and seconds_left > 0
    )

    return {
        "orderId": order.id,
        "status": order.status,
        "cancellable": cancellable,
        "cancellableUntil": cutoff.isoformat(),
        "secondsLeft": seconds_left,
    }


# ============================================================
# 10.3 CANCEL ORDER
# ============================================================

@router.post("/{orderId}/cancel")
async def cancel_tracked_order(
    orderId: str,
    body: CancelOrderIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    res = await db.execute(
        select(Order)
        .where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
        .with_for_update()
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    now = datetime.now(timezone.utc)

    if order.status not in (
        "CONFIRMED",
        "PACKED",
        "PENDING_PAYMENT",
    ):
        api_error(
            409,
            "ORDER_NOT_CANCELLABLE",
            f"Cannot cancel order in {order.status} status.",
        )

    if (
        order.cancellable_until
        and now > order.cancellable_until.replace(
            tzinfo=timezone.utc
        )
    ):
        api_error(
            409,
            "CANCELLATION_WINDOW_EXPIRED",
            "Cancellation window has expired.",
        )

    now_iso = now.isoformat()

    order.status = "CANCELLED"
    order.tracking_available = False

    hist = list(order.status_history or [])

    hist.append({
        "status": "CANCELLED",
        "at": now_iso,
        "reason": body.reason,
    })

    order.status_history = hist

    # Release reserved inventory.
    for item in (order.items_snapshot or []):

        prod_id = item.get("productId")
        qty = int(item.get("quantity", 0))

        if prod_id and qty > 0:

            inv_res = await db.execute(
                select(StoreInventory)
                .where(
                    StoreInventory.store_id == order.store_id,
                    StoreInventory.product_id == prod_id,
                )
                .with_for_update()
            )

            inv = inv_res.scalar_one_or_none()

            if inv:
                inv.available_quantity += qty

    # Commit before publishing notifications.
    await db.commit()

    await publish_order_status_event(
        order=order,
        changed_at=now_iso,
    )

    return {
        "orderId": order.id,
        "status": "CANCELLED",
        "cancelledAt": now_iso,
        "reason": body.reason,
    }


# ============================================================
# 10.4 UPDATE DELIVERY INSTRUCTIONS
# ============================================================

@router.put("/{orderId}/delivery-instructions")
async def update_delivery_instructions(
    orderId: str,
    body: DeliveryInstructionsIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    invalid = [
        instruction
        for instruction in body.instructions
        if instruction not in ALLOWED_INSTRUCTIONS
    ]

    if invalid:
        api_error(
            400,
            "INVALID_INSTRUCTIONS",
            f"Invalid instructions: {invalid}",
        )

    res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    order.delivery_instructions = body.instructions

    await db.commit()

    return {
        "instructions": order.delivery_instructions,
    }


# ============================================================
# 10.5 TIP RIDER
# ============================================================

@router.post("/{orderId}/tip")
async def tip_rider(
    orderId: str,
    body: TipIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    if body.amount not in ALLOWED_TIPS:
        api_error(
            400,
            "INVALID_TIP_AMOUNT",
            "Allowed tip amounts: 10, 20, 30, 50.",
        )

    res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    if order.status not in (
        "CONFIRMED",
        "PACKED",
        "PICKED_UP",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ):
        api_error(
            409,
            "ORDER_NOT_ELIGIBLE_FOR_TIP",
            f"Cannot add tip when order is in {order.status} status.",
        )

    if order.tip_amount and order.tip_amount > 0:
        api_error(
            409,
            "TIP_ALREADY_ADDED",
            "Only one tip per order is allowed.",
        )

    order.tip_amount = body.amount

    await db.commit()

    return {
        "amount": body.amount,
        "status": "PENDING_PAYMENT",
    }


# ============================================================
# 10.6 RATE DELIVERY
# ============================================================

@router.post("/{orderId}/rating")
async def rate_delivery(
    orderId: str,
    body: RatingIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    order.rated = True

    await db.commit()

    return {
        "ok": True,
    }


# ============================================================
# 10.8 ADVANCE ORDER STATUS
# ============================================================

@router.post(
    "/{orderId}/status",
    dependencies=[Depends(require_admin_key)],
)
async def advance_order_status(
    orderId: str,
    body: AdvanceStatusIn,
    db: AsyncSession = Depends(get_db),
):

    if body.status not in STATUS_SEQUENCE:
        api_error(
            400,
            "INVALID_STATUS",
            f"status must be one of {STATUS_SEQUENCE}",
        )

    res = await db.execute(
        select(Order)
        .options(selectinload(Order.store))
        .where(Order.id == orderId)
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    if body.partner:

        order.partner_id = body.partner.get("id")

        order.partner_snapshot = {
            "id": body.partner.get("id"),
            "name": body.partner.get("name"),
            "photoUrl": body.partner.get("photoUrl"),
            "rating": body.partner.get("rating", 4.8),
            "vehicle": body.partner.get("vehicle"),
            "contactNumber": body.partner.get(
                "maskedNumber",
                "+91-XXXX-XX90",
            ),
        }

    now_iso = datetime.now(timezone.utc).isoformat()

    order.status = body.status

    order.tracking_available = body.status in (
        "CONFIRMED",
        "PACKED",
        "PICKED_UP",
        "OUT_FOR_DELIVERY",
    )

    hist = list(order.status_history or [])

    hist.append({
        "status": body.status,
        "at": now_iso,
    })

    order.status_history = hist

    await db.commit()
    await db.refresh(order)

    snapshot = await build_tracking_snapshot(db, order)

    # Publish status through Native WebSocket and Socket.IO.
    await publish_order_status_event(
        order=order,
        changed_at=now_iso,
        tracking=snapshot,
    )

    # Preserve the existing ETA event.
    eta_data = snapshot.get("eta", {})
    route_data = snapshot.get("route", {})

    if (
        eta_data.get("arrivalAt")
        and eta_data.get("distanceMeters") is not None
    ):
        await emit_tracking_eta(
            order.id,
            {
                "arrivalAt": eta_data["arrivalAt"],
                "distanceMeters": eta_data["distanceMeters"],
                "source": eta_data.get("source", "estimate"),
                "points": route_data.get("points", []),
            },
        )

    return snapshot


# ============================================================
# 10.9 SIMULATE DELIVERY
# ============================================================

@router.post("/{orderId}/simulate")
async def simulate_delivery(
    orderId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    if settings.APP_ENV == "production":
        api_error(
            403,
            "FORBIDDEN",
            "Simulator not available in production.",
        )

    res = await db.execute(
        select(Order)
        .options(selectinload(Order.store))
        .where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    now_iso = datetime.now(timezone.utc).isoformat()

    order.is_demo = True
    order.status = "OUT_FOR_DELIVERY"
    order.tracking_available = True
    order.partner_id = "rider_demo_01"

    order.partner_snapshot = {
        "id": "rider_demo_01",
        "name": "Ramesh K.",
        "photoUrl": "https://cdn.quickbasket.in/riders/demo.jpg",
        "rating": 4.9,
        "vehicle": "KA-01-QB-1234",
        "contactNumber": "+91-XXXX-XX01",
    }

    hist = list(order.status_history or [])

    hist.append({
        "status": "OUT_FOR_DELIVERY",
        "at": now_iso,
    })

    order.status_history = hist

    # Save changes before notifications.
    await db.commit()

    # Reload order with store details.
    res = await db.execute(
        select(Order)
        .options(selectinload(Order.store))
        .where(Order.id == order.id)
    )

    order = res.scalar_one()

    # Build tracking snapshot.
    snapshot = await build_tracking_snapshot(db, order)

    # Publish status through both transports.
    await publish_order_status_event(
        order=order,
        changed_at=now_iso,
        tracking=snapshot,
    )

    # Preserve the existing ETA event.
    eta_data = snapshot.get("eta", {})
    route_data = snapshot.get("route", {})

    if (
        eta_data.get("arrivalAt")
        and eta_data.get("distanceMeters") is not None
    ):
        await emit_tracking_eta(
            order.id,
            {
                "arrivalAt": eta_data["arrivalAt"],
                "distanceMeters": eta_data["distanceMeters"],
                "source": eta_data.get("source", "estimate"),
                "points": route_data.get("points", []),
            },
        )

    return snapshot