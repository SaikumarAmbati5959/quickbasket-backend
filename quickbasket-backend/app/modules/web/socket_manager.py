
"""
QuickBasket Socket.IO Real-Time Tracking Manager

Room format:
    order:<orderId>

Client events:
    tracking:subscribe
    tracking:unsubscribe

Server events:
    tracking:location
    tracking:status
    tracking:eta
    order.status.updated
"""

from urllib.parse import parse_qs

import socketio

from jose import JWTError, jwt
from sqlalchemy import select
from fastapi.encoders import jsonable_encoder

from app.modules.web.config import settings
from app.modules.web.database import AsyncSessionLocal
from app.modules.web.models import Order


# ============================================================
# CORS CONFIGURATION
# ============================================================

_raw_origins = settings.CORS_ORIGINS or ""

_allowed_origins = [
    origin.strip()
    for origin in _raw_origins.split(",")
    if origin.strip()
]

# Local development origins
_allowed_origins.extend([
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
])

_allowed_origins = list(set(_allowed_origins))


# ============================================================
# SOCKET.IO SERVER
# ============================================================

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins=_allowed_origins,
    logger=True,
    engineio_logger=True,
)


# ============================================================
# TOKEN EXTRACTION
# ============================================================

def extract_token(environ, auth):
    """
    Extract JWT from Socket.IO authentication payload
    or query parameters.
    """

    if isinstance(auth, dict) and auth.get("token"):
        return auth["token"]

    query_string = environ.get("QUERY_STRING", "")
    query_values = parse_qs(query_string)

    return query_values.get("token", [None])[0]


# ============================================================
# SOCKET.IO CONNECTION AUTHENTICATION
# ============================================================

@sio.event
async def connect(sid, environ, auth):

    print(f"[Socket.IO] Connection attempt: {sid}")

    token = extract_token(environ, auth)

    if not token:
        print("[Socket.IO] Connection rejected: Missing JWT")
        return False

    try:

        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )

        customer_id = payload.get("sub")

        if not customer_id:
            print(
                "[Socket.IO] Connection rejected: "
                "Missing customer ID"
            )
            return False

    except JWTError as exc:

        print(
            f"[Socket.IO] JWT authentication failed: {exc}"
        )
        return False

    await sio.save_session(
        sid,
        {
            "customer_id": str(customer_id),
        },
    )

    print(
        "[Socket.IO] Customer authenticated successfully: "
        f"{customer_id}"
    )

    return True


# ============================================================
# DISCONNECT
# ============================================================

@sio.event
async def disconnect(sid, reason=None):

    print(
        f"[Socket.IO] Client disconnected: {sid}, "
        f"reason: {reason}"
    )


# ============================================================
# TRACKING SUBSCRIBE
# ============================================================

@sio.on("tracking:subscribe")
async def tracking_subscribe(sid, data):

    print(f"[Socket.IO] Subscribe request from: {sid}")

    if not isinstance(data, dict) or not data.get("orderId"):

        return {
            "ok": False,
            "error": "orderId is required",
        }

    session = await sio.get_session(sid)

    customer_id = session.get("customer_id")
    order_id = str(data["orderId"])

    if not customer_id:

        return {
            "ok": False,
            "error": "Unauthenticated",
        }

    try:

        # Verify customer ownership of the order.
        async with AsyncSessionLocal() as db:

            result = await db.execute(
                select(Order.id).where(
                    Order.id == order_id,
                    Order.customer_id == customer_id,
                )
            )

            owned_order_id = result.scalar_one_or_none()

        if not owned_order_id:

            print(
                "[Socket.IO] Subscription rejected: "
                f"Order {order_id} not owned by "
                f"customer {customer_id}"
            )

            return {
                "ok": False,
                "error": "Order not found",
            }

        room = f"order:{order_id}"

        await sio.enter_room(
            sid,
            room,
        )

        print(
            f"[Socket.IO] Customer {customer_id} "
            f"joined room {room}"
        )

        return {
            "ok": True,
            "orderId": order_id,
            "room": room,
        }

    except Exception as exc:

        print(
            f"[Socket.IO] Subscription error: {exc}"
        )

        return {
            "ok": False,
            "error": "Subscription failed",
        }


# ============================================================
# TRACKING UNSUBSCRIBE
# ============================================================

@sio.on("tracking:unsubscribe")
async def tracking_unsubscribe(sid, data):

    if not isinstance(data, dict) or not data.get("orderId"):

        return {
            "ok": False,
            "error": "orderId is required",
        }

    order_id = str(data["orderId"])
    room = f"order:{order_id}"

    await sio.leave_room(
        sid,
        room,
    )

    print(
        f"[Socket.IO] Client {sid} left room {room}"
    )

    return {
        "ok": True,
        "orderId": order_id,
    }


# ============================================================
# COMMON TRACKING EVENT BROADCAST
# ============================================================

async def emit_tracking_event(
    order_id: str,
    event: str,
    payload: dict,
):
    """
    Broadcast tracking event to subscribers
    of a specific order room.

    Converts Decimal, datetime, UUID and other
    non-JSON-native values into JSON-compatible values.
    """

    room = f"order:{order_id}"

    # Convert payload before passing it to Socket.IO.
    safe_payload = jsonable_encoder(payload)

    await sio.emit(
        event,
        safe_payload,
        room=room,
    )

    print(
        f"[Socket.IO] Event emitted: {event}, room: {room}"
    )


# ============================================================
# ETA EVENT
# ============================================================

async def emit_tracking_eta(
    order_id: str,
    eta_payload: dict,
):
    """
    Emit ETA only when the backend genuinely recalculates it.

    Required fields:
        arrivalAt
        distanceMeters
        source

    Optional:
        points
    """

    required_fields = {
        "arrivalAt",
        "distanceMeters",
        "source",
    }

    if not required_fields.issubset(eta_payload):

        raise ValueError(
            f"ETA payload must include: {sorted(required_fields)}"
        )

    await emit_tracking_event(
        order_id,
        "tracking:eta",
        {
            "orderId": order_id,
            **eta_payload,
        },
    )
