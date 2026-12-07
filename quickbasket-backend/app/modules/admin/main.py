from pathlib import Path
import json
from app.modules.admin.routers.support import router as support_router
from app.modules.admin.routers.refunds import router as refunds_router
from app.modules.admin.routers.categories import router as categories_router
from app.modules.admin.routers.reports import router as reports_router
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.exc import SQLAlchemyError
from fastapi import HTTPException, Request
from fastapi.responses import Response
from app.modules.admin.database import engine, get_db
from app.modules.admin.core.dependencies import get_current_admin
from fastapi import FastAPI, Depends
from sqlalchemy import text
from app.modules.admin.routers.rider_complaints import (
    router as rider_complaints_router,
)
from app.modules.admin.routers.riders import router as riders_router
from app.modules.admin.routers.customers import router as customers_router
from sqlalchemy.orm import Session
from app.modules.admin.models.password_reset_token import PasswordResetToken
from app.modules.admin.config import settings
from app.modules.admin.database import get_db
from app.modules.admin.routers.admin_users import router as admin_users_router
from app.modules.admin.routers.auth import router as auth_router
from app.modules.admin.routers.dashboard import router as dashboard_router
from app.modules.admin.routers.orders import router as orders_router
from app.modules.admin.routers.issues import router as issues_router
from app.modules.admin.routers.platform_settings import router as platform_settings_router
from app.modules.admin.routers.audit_events import router as audit_events_router
from app.modules.admin.routers.profile import router as profile_router
from app.modules.admin.routers.notifications import router as notifications_router
app = FastAPI(
    title=settings.APP_NAME,
    description="QuickBasket Platform Administration Backend",
    version="1.0.0",
)


@app.middleware("http")
async def add_frontend_list_compatibility(request: Request, call_next):
    """Preserve legacy `data` lists and add `items` for Admin Web listItems()."""
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    if "application/json" not in content_type:
        return response

    body = b"".join([chunk async for chunk in response.body_iterator])
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
        return Response(content=body, status_code=response.status_code,
                        headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
                        media_type=content_type.split(";")[0])

    if isinstance(payload, dict) and isinstance(payload.get("data"), list) and "items" not in payload:
        payload["items"] = payload["data"]
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        headers = {k: v for k, v in response.headers.items()
                   if k.lower() not in {"content-length", "content-type"}}
        return Response(content=body, status_code=response.status_code,
                        headers=headers, media_type="application/json")

    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(content=body, status_code=response.status_code,
                    headers=headers, media_type=content_type.split(";")[0])

# Admin API base path
ADMIN_API_PREFIX = f"{settings.API_V1_PREFIX}/admin"


# Register Admin API routers
app.include_router(
    auth_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    rider_complaints_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    profile_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    dashboard_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    customers_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    orders_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    notifications_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    platform_settings_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    issues_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    support_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    audit_events_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    riders_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(
    admin_users_router,
    prefix=ADMIN_API_PREFIX,
)
app.include_router(refunds_router, prefix=ADMIN_API_PREFIX)
app.include_router(categories_router, prefix=ADMIN_API_PREFIX)
app.include_router(reports_router, prefix=ADMIN_API_PREFIX)

@app.get("/")
def root():
    return {
        "message": "Welcome to QuickBasket Admin API",
        "status": "running",
    }



@app.get(f"{settings.API_V1_PREFIX}/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))

    return {
        "application": "QuickBasket",
        "status": "healthy",
        "database": "connected",
    }

@app.get(
    f"{settings.API_V1_PREFIX}/health/database",
    tags=["Health and System Monitoring"],
)
def database_health_check(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    try:
        # 1. Verify database connectivity
        db.execute(text("SELECT 1"))

        # 2. Read current Alembic migration revision
        alembic_ini_path = (
            Path(__file__).resolve().parent.parent / "alembic.ini"
        )

        alembic_config = Config(str(alembic_ini_path))
        script_directory = ScriptDirectory.from_config(
            alembic_config
        )

        migration_context = MigrationContext.configure(
            db.connection()
        )

        current_revisions = migration_context.get_current_heads()
        latest_revisions = script_directory.get_heads()

        migrations_up_to_date = (
            set(current_revisions) == set(latest_revisions)
        )

        # 3. Read SQLAlchemy connection pool statistics
        pool = engine.pool

        return {
            "application": "QuickBasket",
            "database": {
                "status": "connected",
                "pool_size": pool.size(),
                "checked_out": pool.checkedout(),
                "checked_in": pool.checkedin(),
                "overflow": pool.overflow(),
                "max_overflow": engine.pool._max_overflow,
            },
            "migrations": {
                "status": (
                    "up_to_date"
                    if migrations_up_to_date
                    else "pending"
                ),
                "current_revision": current_revisions,
                "latest_revision": latest_revisions,
            },
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database health check failed",
        )
