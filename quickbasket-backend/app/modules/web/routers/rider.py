
"""
Section 10.7 — Rider GPS Ingest
POST /api/rider/location
"""

import math
import uuid
from datetime import datetime, timedelta, timezone
from app.modules.web.socket_manager import emit_tracking_event

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.web.database import get_db
from app.modules.web.models import Order, RiderLocation
from app.modules.web.schemas import RiderLocationIn
from app.modules.web.security import require_rider_key, api_error
from app.modules.web.ws_manager import ws_manager


router = APIRouter(prefix="/api/rider", tags=["Rider"])


# GPS validation configuration
MAX_ACCURACY_METERS = 50
MAX_SPEED_MPS = 40

FUTURE_TIMESTAMP_TOLERANCE_SECONDS = 30
MAX_TIMESTAMP_AGE_SECONDS = 300

# Maximum allowed distance-based speed between consecutive GPS points
MAX_MOVEMENT_SPEED_MPS = 40

ELIGIBLE_ORDER_STATUSES = {
    "PICKED_UP",
    "OUT_FOR_DELIVERY",
}


def calculate_distance_meters(lat1, lng1, lat2, lng2):
    """Calculate distance between two GPS coordinates using Haversine."""

    earth_radius = 6371000

    lat1 = math.radians(lat1)
    lat2 = math.radians(lat2)

    delta_lat = math.radians(lat2 - lat1)
    delta_lng = math.radians(lng2 - lng1)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lng / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius * c


def normalize_datetime(value):
    """Convert datetime into timezone-aware UTC."""

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


@router.post("/location", dependencies=[Depends(require_rider_key)])
async def ingest_rider_location(
    body: RiderLocationIn,
    db: AsyncSession = Depends(get_db),
):
    # 1. Validate GPS coordinates
    if body.lat == 0 or body.lng == 0:
        api_error(
            422,
            "NULL_ISLAND_REJECTED",
            "Zero coordinates are not allowed."
        )

    if not (-90 <= body.lat <= 90):
        api_error(
            422,
            "INVALID_LATITUDE",
            "Latitude must be between -90 and 90."
        )

    if not (-180 <= body.lng <= 180):
        api_error(
            422,
            "INVALID_LONGITUDE",
            "Longitude must be between -180 and 180."
        )

    # 2. Validate GPS accuracy
    if body.accuracy > MAX_ACCURACY_METERS:
        api_error(
            422,
            "LOW_ACCURACY",
            "GPS accuracy must be <= 50 metres."
        )

    # 3. Validate reported speed
    if body.speed is not None and body.speed > MAX_SPEED_MPS:
        api_error(
            422,
            "UNREALISTIC_SPEED",
            "Speed must be <= 40 m/s."
        )

    # 4. Parse and validate GPS timestamp
    try:
        recorded_dt = datetime.fromisoformat(
            body.recordedAt.replace("Z", "+00:00")
        )
        recorded_dt = normalize_datetime(recorded_dt)

    except (ValueError, TypeError):
        api_error(
            422,
            "INVALID_TIMESTAMP",
            "recordedAt must be a valid ISO 8601 timestamp."
        )

    now = datetime.now(timezone.utc)

    if recorded_dt > now + timedelta(
        seconds=FUTURE_TIMESTAMP_TOLERANCE_SECONDS
    ):
        api_error(
            422,
            "FUTURE_TIMESTAMP",
            "GPS timestamp cannot be in the future."
        )

    if recorded_dt < now - timedelta(
        seconds=MAX_TIMESTAMP_AGE_SECONDS
    ):
        api_error(
            422,
            "STALE_TIMESTAMP",
            "GPS timestamp is too old."
        )

    # 5. Find order
    ord_res = await db.execute(
        select(Order).where(Order.id == body.orderId)
    )

    order = ord_res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found."
        )

    # 6. Validate assigned rider
    if not order.partner_id:
        api_error(
            403,
            "RIDER_NOT_ASSIGNED",
            "No rider is assigned to this order."
        )

    if order.partner_id != body.riderId:
        api_error(
            403,
            "RIDER_MISMATCH",
            "riderId does not match assigned partner.id."
        )

    # 7. Validate order status
    if order.status not in ELIGIBLE_ORDER_STATUSES:
        api_error(
            409,
            "ORDER_NOT_TRACKABLE",
            "Rider GPS updates are allowed only for PICKED_UP or OUT_FOR_DELIVERY orders."
        )

    # 8. Fetch latest GPS location
    last_res = await db.execute(
        select(RiderLocation)
        .where(RiderLocation.order_id == body.orderId)
        .order_by(RiderLocation.seq.desc())
        .limit(1)
    )

    last = last_res.scalar_one_or_none()

    if last:
        # 9. Validate monotonic sequence
        if body.seq <= last.seq:
            api_error(
                409,
                "STALE_SEQUENCE",
                f"seq must be strictly greater than {last.seq}."
            )

        last_recorded_dt = normalize_datetime(last.recorded_at)

        # 10. Validate timestamp ordering
        if recorded_dt <= last_recorded_dt:
            api_error(
                409,
                "NON_MONOTONIC_TIMESTAMP",
                "GPS timestamp must be later than the previous location timestamp."
            )

        # 11. Validate movement between GPS points
        elapsed_seconds = (
            recorded_dt - last_recorded_dt
        ).total_seconds()

        if elapsed_seconds > 0:
            distance = calculate_distance_meters(
                last.lat,
                last.lng,
                body.lat,
                body.lng,
            )

            calculated_speed = distance / elapsed_seconds

            if calculated_speed > MAX_MOVEMENT_SPEED_MPS:
                api_error(
                    422,
                    "UNREALISTIC_MOVEMENT",
                    "Distance between consecutive GPS points indicates unrealistic movement."
                )

    # 12. Save GPS location
    loc = RiderLocation(
        id=str(uuid.uuid4()),
        order_id=body.orderId,
        rider_id=body.riderId,
        lat=body.lat,
        lng=body.lng,
        accuracy=body.accuracy,
        heading=body.heading,
        speed=body.speed,
        recorded_at=recorded_dt,
        seq=body.seq,
    )

    db.add(loc)
    await db.commit()

    
    # 13. Broadcast live location through existing WebSocket
    await ws_manager.broadcast(
        body.orderId,
        "tracking:location",
        {
            "orderId": body.orderId,
            "lat": body.lat,
            "lng": body.lng,
            "accuracy": body.accuracy,
            "heading": body.heading,
            "speed": body.speed,
            "recordedAt": recorded_dt.isoformat(),
            "seq": body.seq,
        }
    )

    # 14. Broadcast live location through Socket.IO
    await emit_tracking_event(
        body.orderId,
        "tracking:location",
        {
            "orderId": body.orderId,
            "lat": body.lat,
            "lng": body.lng,
            "accuracy": body.accuracy,
            "heading": body.heading,
            "speed": body.speed,
            "recordedAt": recorded_dt.isoformat(),
            "seq": body.seq,
        },
    )
