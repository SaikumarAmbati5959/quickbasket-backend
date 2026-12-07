"""
QuickBasket Unified Backend
Runs Admin, Customer Mobile, and Customer Web APIs in a single FastAPI app.

Mount points (single URL):
- /api/v1/admin/*   -> Admin dashboard API (sync, psycopg)
- /api/v1/mobile/*  -> Customer Mobile API (sync, psycopg)
- /api/v1/web/*     -> Customer Web API (async, asyncpg) + websockets/socket.io
- /health           -> unified health
- /docs             -> combined OpenAPI docs
"""
import json
import os
from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings

# --- Admin (sync) ---
from app.modules.admin.database import engine as admin_engine, get_db as admin_get_db
from app.modules.admin.routers.admin_users import router as admin_users_router
from app.modules.admin.routers.auth import router as admin_auth_router
from app.modules.admin.routers.dashboard import router as admin_dashboard_router
from app.modules.admin.routers.orders import router as admin_orders_router
from app.modules.admin.routers.issues import router as admin_issues_router
from app.modules.admin.routers.platform_settings import router as admin_platform_settings_router
from app.modules.admin.routers.audit_events import router as admin_audit_events_router
from app.modules.admin.routers.profile import router as admin_profile_router
from app.modules.admin.routers.notifications import router as admin_notifications_router
from app.modules.admin.routers.rider_complaints import router as admin_rider_complaints_router
from app.modules.admin.routers.riders import router as admin_riders_router
from app.modules.admin.routers.customers import router as admin_customers_router
from app.modules.admin.routers.support import router as admin_support_router
from app.modules.admin.routers.refunds import router as admin_refunds_router
from app.modules.admin.routers.categories import router as admin_categories_router
from app.modules.admin.routers.reports import router as admin_reports_router

# --- Mobile (sync) ---
from app.modules.mobile.database import Base as MobileBase, engine as mobile_engine
from app.modules.mobile.routers import (
    addresses as m_addresses,
    auth as m_auth,
    cart as m_cart,
    catalog as m_catalog,
    checkout as m_checkout,
    customer_extras as m_customer_extras,
    engagement as m_engagement,
    favourites as m_favourites,
    geo as m_geo,
    home as m_home,
    payments as m_payments,
    search as m_search,
    users as m_users,
    wallet as m_wallet,
)

# --- Web (async) ---
from app.modules.web.database import engine as web_engine, Base as WebBase, AsyncSessionLocal
from app.modules.web.seed import seed_database
from app.modules.web.services.inventory_expiry import inventory_expiry_worker
from app.modules.web.socket_manager import sio
from app.modules.web.routers import (
    auth as w_auth,
    storefront as w_storefront,
    products as w_products,
    categories as w_categories,
    serviceability as w_serviceability,
    customer as w_customer,
    location as w_location,
    cart as w_cart,
    coupons as w_coupons,
    payments as w_payments,
    webhooks as w_webhooks,
    orders as w_orders,
    customer_api as w_customer_api,
    merchant as w_merchant,
    notifications as w_notifications,
    support as w_support,
    tracking as w_tracking,
    rider as w_rider,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Mobile: create tables in dev (safe no-op if exist)
    if settings.APP_ENV != "production":
        try:
            MobileBase.metadata.create_all(bind=mobile_engine)
        except Exception:
            pass
        # Web: create tables + seed in dev
        try:
            async with web_engine.begin() as conn:
                await conn.run_sync(WebBase.metadata.create_all)
            async with AsyncSessionLocal() as db:
                await seed_database(db)
        except Exception:
            # Do not block startup if one DB is not configured; health will report.
            pass

    # Start web inventory expiry worker
    expiry_task = None
    try:
        import asyncio
        expiry_task = asyncio.create_task(inventory_expiry_worker())
        app.state.inventory_expiry_task = expiry_task
    except Exception:
        pass

    try:
        yield
    finally:
        if expiry_task:
            expiry_task.cancel()
            try:
                await expiry_task
            except Exception:
                pass


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Unified QuickBasket backend (Admin + Customer Mobile + Customer Web) running as a single service.",
    lifespan=lifespan,
)

# CORS
_origins = [o.strip() for o in (settings.CORS_ORIGINS or "").split(",") if o.strip()] or [
    "http://localhost:3000", "http://localhost:8080"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static uploads (web)
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.join(settings.UPLOAD_DIR, "issues"), exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


# Admin compatibility middleware (preserve legacy `data` list -> also add `items`)
@app.middleware("http")
async def admin_list_compatibility(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/v1/admin"):
        return response
    content_type = response.headers.get("content-type", "")
    if "application/json" not in content_type:
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    try:
        payload = json.loads(body)
    except Exception:
        return Response(content=body, status_code=response.status_code,
                        headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
                        media_type=content_type.split(";")[0])
    if isinstance(payload, dict) and isinstance(payload.get("data"), list) and "items" not in payload:
        payload["items"] = payload["data"]
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        headers = {k: v for k, v in response.headers.items() if k.lower() not in {"content-length", "content-type"}}
        return Response(content=body, status_code=response.status_code, headers=headers, media_type="application/json")
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(content=body, status_code=response.status_code, headers=headers, media_type=content_type.split(";")[0])


# ---------- Mount ADMIN (/api/v1/admin) ----------
ADMIN_PREFIX = f"{settings.API_V1_PREFIX}/admin"
for r in [
    admin_auth_router, admin_rider_complaints_router, admin_profile_router, admin_dashboard_router,
    admin_customers_router, admin_orders_router, admin_notifications_router, admin_platform_settings_router,
    admin_issues_router, admin_support_router, admin_audit_events_router, admin_riders_router,
    admin_users_router, admin_refunds_router, admin_categories_router, admin_reports_router,
]:
    app.include_router(r, prefix=ADMIN_PREFIX)


# ---------- Mount MOBILE (/api/v1/mobile) ----------
MOBILE_PREFIX = f"{settings.API_V1_PREFIX}/mobile"
for r in [
    m_auth.router, m_users.router, m_geo.router, m_home.router, m_catalog.router, m_search.router,
    m_cart.router, m_addresses.router, m_favourites.router, m_payments.router, m_checkout.router,
    m_wallet.router, m_customer_extras.router, m_engagement.router,
]:
    app.include_router(r, prefix=MOBILE_PREFIX)


# ---------- Mount WEB (/api/v1/web) ----------
WEB_PREFIX = f"{settings.API_V1_PREFIX}/web"
for r in [
    w_auth.router, w_customer.router, w_location.router, w_serviceability.router,
    w_storefront.router, w_categories.router, w_products.router, w_cart.router, w_coupons.router,
    w_payments.router, w_orders.router, w_tracking.router, w_rider.router, w_webhooks.router,
    w_customer_api.router, w_notifications.router, w_support.router, w_merchant.router,
]:
    app.include_router(r, prefix=WEB_PREFIX)


@app.get("/", tags=["Health"])
def root():
    return {
        "service": "quickbasket-unified-backend",
        "status": "running",
        "apis": {
            "admin": f"{ADMIN_PREFIX}",
            "mobile": f"{MOBILE_PREFIX}",
            "web": f"{WEB_PREFIX}",
        },
    }


@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "quickbasket-unified-backend"}


@app.get(f"{settings.API_V1_PREFIX}/health", tags=["Health"])
def health_v1():
    # best-effort DB pings
    status = {"admin_db": "unknown", "mobile_db": "unknown", "web_db": "async-configured"}
    try:
        with admin_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        status["admin_db"] = "connected"
    except Exception as e:
        status["admin_db"] = f"error:{type(e).__name__}"
    try:
        with mobile_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        status["mobile_db"] = "connected"
    except Exception as e:
        status["mobile_db"] = f"error:{type(e).__name__}"
    return {"status": "ok", "components": status}


# Socket.IO ASGI app wrapping FastAPI (web realtime)
socket_app = socketio.ASGIApp(sio, other_asgi_app=app, socketio_path="socket.io")
