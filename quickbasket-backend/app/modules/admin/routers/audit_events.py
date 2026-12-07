
from math import ceil
from datetime import datetime, timezone
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin

from app.modules.admin.models.audit_event import AuditEvent
from app.modules.admin.models.user import User

from app.modules.admin.schemas.audit_events import (
    AuditEventCreateRequest,
    AuditEventCreateResponse,
    AuditEventResponse,
    AuditEventListResponse,
    AuditEventDetailResponse,
    UserAuditHistoryResponse,
    AuditEventStatisticsResponse,
    AuditEventPagination,
)


router = APIRouter(
    prefix="/audit-events",
    tags=["Audit Events"],
)


def validate_metadata(metadata: dict[str, Any] | None):
    """Prevent common sensitive fields from being stored in metadata."""

    sensitive_terms = {
        "password",
        "passwordhash",
        "accesstoken",
        "refreshtoken",
        "authorization",
        "secret",
        "cookie",
    }

    def inspect(value):
        if isinstance(value, dict):
            for key, nested_value in value.items():
                normalized_key = str(key).lower().replace("_", "")
                if any(term in normalized_key for term in sensitive_terms):
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "Sensitive information cannot be stored "
                            "in audit metadata"
                        ),
                    )
                inspect(nested_value)

        elif isinstance(value, list):
            for item in value:
                inspect(item)

    if metadata is not None:
        inspect(metadata)


def build_pagination(page: int, page_size: int, total: int):
    return AuditEventPagination(
        page=page,
        page_size=page_size,
        total_records=total,
        total_pages=ceil(total / page_size) if total else 0,
    )


# ---------------------------------------------------------
# 1. GET /audit-events
# Retrieve audit events with filters and pagination
# ---------------------------------------------------------

@router.get("", response_model=AuditEventListResponse)
def get_audit_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    query: str | None = Query(None, max_length=200),
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
    module: list[str] | None = Query(None),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="'from' date cannot be later than 'to' date",
        )

    db_query = db.query(AuditEvent)

    if query and query.strip():
        search_term = f"%{query.strip()}%"
        db_query = db_query.filter(
            or_(
                AuditEvent.admin_name.ilike(search_term),
                AuditEvent.action.ilike(search_term),
                AuditEvent.module.ilike(search_term),
                AuditEvent.target_id.ilike(search_term),
                AuditEvent.summary.ilike(search_term),
            )
        )

    if date_from:
        db_query = db_query.filter(
            AuditEvent.created_at >= date_from
        )

    if date_to:
        db_query = db_query.filter(
            AuditEvent.created_at <= date_to
        )

    if module:
        db_query = db_query.filter(
            AuditEvent.module.in_(module)
        )

    total_records = db_query.count()

    events = (
        db_query
        .order_by(AuditEvent.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return AuditEventListResponse(
        message="Audit events retrieved successfully",
        data=events,
        pagination=build_pagination(
            page,
            page_size,
            total_records,
        ),
    )


# ---------------------------------------------------------
# 2. POST /audit-events
# Record an administrative audit event
# ---------------------------------------------------------

@router.post(
    "",
    response_model=AuditEventCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_audit_event(
    payload: AuditEventCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    validate_metadata(payload.metadata)

    event = AuditEvent(
        admin_user_id=current_admin.user_id,
        admin_name=current_admin.name,
        action=payload.action.strip(),
        module=payload.module.strip(),
        target_id=payload.target_id,
        summary=payload.summary.strip(),
        ip_address=(
            request.client.host if request.client else None
        ),
        user_agent=request.headers.get("user-agent"),
        event_metadata=payload.metadata,
    )

    try:
        db.add(event)
        db.commit()
        db.refresh(event)
    except Exception:
        db.rollback()
        raise

    return AuditEventCreateResponse(
        message="Audit event recorded successfully",
        data=event,
    )


# ---------------------------------------------------------
# 3. GET /audit-events/users/{user_id}
# Retrieve events performed by a particular admin
# ---------------------------------------------------------

@router.get(
    "/users/{user_id}",
    response_model=UserAuditHistoryResponse,
)
def get_user_audit_history(
    user_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    user = (
        db.query(User)
        .filter(User.user_id == user_id)
        .first()
    )

    if not user:
        raise HTTPException(
            status_code=404,
            detail="Admin user not found",
        )

    db_query = db.query(AuditEvent).filter(
        AuditEvent.admin_user_id == user_id
    )

    total_records = db_query.count()

    events = (
        db_query
        .order_by(AuditEvent.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return UserAuditHistoryResponse(
        message="User audit history retrieved successfully",
        data=events,
        pagination=build_pagination(
            page,
            page_size,
            total_records,
        ),
    )


# ---------------------------------------------------------
# 4. GET /audit-events/statistics
# Retrieve audit activity statistics
# ---------------------------------------------------------

@router.get(
    "/statistics",
    response_model=AuditEventStatisticsResponse,
)
def get_audit_event_statistics(
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    total_events = db.query(AuditEvent).count()

    module_rows = (
        db.query(
            AuditEvent.module,
            func.count(AuditEvent.id),
        )
        .group_by(AuditEvent.module)
        .all()
    )

    action_rows = (
        db.query(
            AuditEvent.action,
            func.count(AuditEvent.id),
        )
        .group_by(AuditEvent.action)
        .all()
    )

    today_start = datetime.now(timezone.utc).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    events_today = (
        db.query(AuditEvent)
        .filter(AuditEvent.created_at >= today_start)
        .count()
    )

    return AuditEventStatisticsResponse(
        message="Audit statistics retrieved successfully",
        data={
            "total_events": total_events,
            "events_today": events_today,
            "events_by_module": {
                module_name: count
                for module_name, count in module_rows
            },
            "events_by_action": {
                action_name: count
                for action_name, count in action_rows
            },
        },
    )


# ---------------------------------------------------------
# 5. GET /audit-events/{log_id}
# Retrieve an individual audit event
# ---------------------------------------------------------

@router.get(
    "/{log_id}",
    response_model=AuditEventDetailResponse,
)
def get_audit_event(
    log_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    event = (
        db.query(AuditEvent)
        .filter(AuditEvent.id == log_id)
        .first()
    )

    if not event:
        raise HTTPException(
            status_code=404,
            detail="Audit event not found",
        )

    return AuditEventDetailResponse(
        message="Audit event retrieved successfully",
        data=event,
    )
