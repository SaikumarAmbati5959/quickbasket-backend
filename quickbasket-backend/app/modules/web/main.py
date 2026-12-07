
"""
QuickBasket Customer Web API (v1.7)
FastAPI + PostgreSQL + WebSocket + Socket.IO
"""

import os
import asyncio
import socketio

from contextlib import asynccontextmanager

from fastapi import (
    FastAPI,
    Request,
    WebSocket,
    WebSocketDisconnect,
    HTTPException,
)

from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from jose import JWTError, jwt

from sqlalchemy import select

from app.modules.web.config import settings
from app.modules.web.database import engine, Base, AsyncSessionLocal
from app.modules.web.seed import seed_database
from app.modules.web.ws_manager import ws_manager
from app.modules.web.socket_manager import sio

# Automatic inventory reservation expiry worker
from app.modules.web.services.inventory_expiry import inventory_expiry_worker

from app.modules.web.routers import (
    auth,
    storefront,
    products,
    categories,
    serviceability,
    customer,
    location,
    cart,
    coupons,
    payments,
    webhooks,
    orders,
    customer_api,
    merchant,
    notifications,
    support,
    tracking,
    rider,
)


# ============================================================
# DATABASE LIFESPAN + INVENTORY EXPIRY WORKER
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    # Development: create tables and seed database.
    # Production: use Alembic migrations.

    if settings.APP_ENV != "production":

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncSessionLocal() as db:
            await seed_database(db)

    # Start automatic inventory expiry worker
    expiry_task = asyncio.create_task(
        inventory_expiry_worker()
    )

    app.state.inventory_expiry_task = expiry_task

    try:
        yield

    finally:
        # Stop worker safely when server shuts down
        expiry_task.cancel()

        try:
            await expiry_task
        except asyncio.CancelledError:
            pass


# ============================================================
# SWAGGER TAG ORDER
# ============================================================

SWAGGER_TAGS = [
    {"name": "Health", "description": "API and service health checks."},
    {"name": "Authentication", "description": "OTP login, token refresh and logout."},
    {"name": "Customer", "description": "Customer profile, saved addresses and customer details."},
    {"name": "Location", "description": "Location search and reverse geocoding."},
    {"name": "Serviceability", "description": "Delivery location serviceability checks."},
    {"name": "Storefront", "description": "Store details, banners and storefront catalog."},
    {"name": "Categories", "description": "Location-based product categories."},
    {"name": "Products", "description": "Product listing, details and reviews."},
    {"name": "Cart", "description": "Cart and basket operations."},
    {"name": "Coupons", "description": "Coupon listing and validation."},
    {"name": "Payments", "description": "Checkout and payment-session creation."},
    {"name": "Orders", "description": "Customer order history, details and cancellation."},
    {"name": "Live Tracking", "description": "Order tracking and delivery updates."},
    {"name": "Rider", "description": "Rider GPS location updates."},
    {"name": "Webhooks", "description": "Payment-provider webhook callbacks."},
    {"name": "Customer Issues & Reorder", "description": "Customer issue reporting and reorder."},
    {"name": "Merchant Refunds", "description": "Merchant-side refund and issue resolution."},
    {"name": "Notify Me", "description": "Back-in-stock notification subscriptions."},
    {"name": "Support", "description": "Customer support ticket creation."},
]


# ============================================================
# FASTAPI APPLICATION
# ============================================================

fastapi_app = FastAPI(
    title="QuickBasket Customer Web API",
    version="1.7.0",
    lifespan=lifespan,
    openapi_tags=SWAGGER_TAGS,
)


# ============================================================
# CORS CONFIGURATION
# ============================================================

_raw_origins = settings.CORS_ORIGINS or ""

_origins = [
    origin.strip()
    for origin in _raw_origins.split(",")
    if origin.strip()
]

if not _origins:

    _origins = [
        "http://localhost:3000",
        "http://localhost:8080",
    ]


fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# STATIC FILES
# ============================================================

os.makedirs("uploads/issues", exist_ok=True)

fastapi_app.mount(
    "/uploads",
    StaticFiles(directory="uploads"),
    name="uploads",
)


# ============================================================
# STANDARD HTTP EXCEPTION HANDLER
# ============================================================

@fastapi_app.exception_handler(HTTPException)
async def http_exception_handler(
    request: Request,
    exc: HTTPException,
):

    if isinstance(exc.detail, dict) and "error" in exc.detail:

        return JSONResponse(
            status_code=exc.status_code,
            content=exc.detail,
        )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": "HTTP_ERROR",
                "message": str(exc.detail),
                "details": [],
            }
        },
    )


# ============================================================
# REQUEST VALIDATION EXCEPTION HANDLER
# ============================================================

@fastapi_app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):

    details = [
        {
            "field": ".".join(
                str(loc)
                for loc in err.get("loc", [])
                if loc != "body"
            ),
            "message": err.get("msg", "Invalid value"),
        }
        for err in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed.",
                "details": details,
            }
        },
    )


# ============================================================
# ROUTER REGISTRATION — SEQUENTIAL ORDER
# ============================================================

# 1. Authentication
fastapi_app.include_router(auth.router)

# 2. Customer Profile and Addresses
fastapi_app.include_router(customer.router)

# 3. Location and Serviceability
fastapi_app.include_router(location.router)
fastapi_app.include_router(serviceability.router)

# 4. Storefront and Product Discovery
fastapi_app.include_router(storefront.router)
fastapi_app.include_router(categories.router)
fastapi_app.include_router(products.router)

# 5. Cart and Coupons
fastapi_app.include_router(cart.router)
fastapi_app.include_router(coupons.router)

# 6. Payments and Orders
fastapi_app.include_router(payments.router)
fastapi_app.include_router(orders.router)

# 7. Live Tracking and Rider
fastapi_app.include_router(tracking.router)
fastapi_app.include_router(rider.router)

# 8. Payment Webhooks
fastapi_app.include_router(webhooks.router)

# 9. Customer Issues, Notifications and Support
fastapi_app.include_router(customer_api.router)
fastapi_app.include_router(notifications.router)
fastapi_app.include_router(support.router)

# 10. Merchant Refunds
fastapi_app.include_router(merchant.router)


# ============================================================
# HEALTH CHECK
# ============================================================

@fastapi_app.get("/health", tags=["Health"])
async def health():

    return {
        "status": "ok",
        "service": "quickbasket-api",
        "version": "1.7.0",
    }


# ============================================================
# LEGACY WEBSOCKET — LIVE ORDER TRACKING
# ============================================================

@fastapi_app.websocket("/ws/orders/{order_id}")
async def order_tracking_ws(
    websocket: WebSocket,
    order_id: str,
):
    """
    Existing native WebSocket endpoint.

    JWT authentication required.

    Close code 4001: Authentication failed.
    Close code 4003: Order ownership verification failed.

    Token can be passed through:
    1. ?token=<jwt>
    2. Authorization: Bearer <jwt>
    """

    token = websocket.query_params.get("token")

    if not token:

        auth_header = websocket.headers.get(
            "authorization",
            "",
        )

        if auth_header.startswith("Bearer "):

            token = auth_header.split(
                " ",
                1,
            )[1]

    if not token:

        await websocket.close(code=4001)
        return

    try:

        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )

        customer_id: str = payload.get("sub")

        if not customer_id:
            raise JWTError("missing sub")

    except JWTError:

        await websocket.close(code=4001)
        return

    # Verify order ownership.

    from app.modules.web.models import Order

    async with AsyncSessionLocal() as db:

        res = await db.execute(
            select(Order).where(
                Order.id == order_id,
                Order.customer_id == customer_id,
            )
        )

        order = res.scalar_one_or_none()

    if not order:

        await websocket.close(code=4003)
        return

    await ws_manager.connect(
        order_id,
        websocket,
    )

    await websocket.send_json(
        {
            "event": "connected",
            "orderId": order_id,
        }
    )

    try:

        while True:

            data = await websocket.receive_json()

            if data.get("event") == "tracking:subscribe":

                await websocket.send_json(
                    {
                        "event": "subscribed",
                        "orderId": order_id,
                    }
                )

    except WebSocketDisconnect:

        ws_manager.disconnect(
            order_id,
            websocket,
        )


# ============================================================
# SOCKET.IO ASGI INTEGRATION
# ============================================================

# FastAPI handles all existing HTTP routes and native WebSockets.
# Socket.IO handles real-time connections at /socket.io/.

app = socketio.ASGIApp(
    sio,
    other_asgi_app=fastapi_app,
    socketio_path="socket.io",
)
