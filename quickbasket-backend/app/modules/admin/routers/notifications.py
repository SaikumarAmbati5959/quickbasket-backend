
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin

from app.modules.admin.models.user import User
from app.modules.admin.models.notification import Notification
from app.modules.admin.models.notification_read import NotificationRead

from app.modules.admin.schemas.notifications import (
    NotificationResponse,
    NotificationPagination,
    NotificationListResponse,
    NotificationDetailResponse,
    NotificationReadRequest,
    NotificationReadResponse,
    NotificationUnreadCountResponse,
)


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)


def get_visible_notifications_query(
    db: Session,
    admin_id: int,
):
    """Return notifications visible to the authenticated admin."""

    return db.query(Notification).filter(
        or_(
            Notification.recipient_id == admin_id,
            Notification.recipient_id.is_(None),
        )
    )


def get_notification_read(
    db: Session,
    notification_id: int,
    admin_id: int,
):
    return (
        db.query(NotificationRead)
        .filter(
            NotificationRead.notification_id == notification_id,
            NotificationRead.admin_user_id == admin_id,
        )
        .first()
    )


def build_notification_response(
    notification: Notification,
    read_record: NotificationRead | None,
):
    return NotificationResponse(
        notification_id=notification.notification_id,
        title=notification.title,
        message=notification.message,
        notification_type=notification.notification_type,
        recipient_id=notification.recipient_id,
        target_url=notification.target_url,
        is_read=read_record is not None,
        read_at=read_record.read_at if read_record else None,
        created_at=notification.created_at,
    )


def mark_notifications_read(
    db: Session,
    notifications: list[Notification],
    admin_id: int,
):
    """Mark notifications as read for one administrator only."""

    if not notifications:
        return 0

    notification_ids = [
        notification.notification_id
        for notification in notifications
    ]

    existing_records = (
        db.query(NotificationRead.notification_id)
        .filter(
            NotificationRead.admin_user_id == admin_id,
            NotificationRead.notification_id.in_(notification_ids),
        )
        .all()
    )

    existing_ids = {row[0] for row in existing_records}

    new_records = [
        NotificationRead(
            notification_id=notification_id,
            admin_user_id=admin_id,
        )
        for notification_id in notification_ids
        if notification_id not in existing_ids
    ]

    if new_records:
        db.add_all(new_records)

    return len(new_records)


# ---------------------------------------------------------
# 1. GET /notifications
# Retrieve notifications with pagination and filters
# ---------------------------------------------------------

@router.get("", response_model=NotificationListResponse)
def get_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    is_read: bool | None = Query(None),
    notification_type: str | None = Query(None),
    query: str | None = Query(None, max_length=200),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    db_query = get_visible_notifications_query(
        db,
        current_admin.user_id,
    )

    if notification_type:
        db_query = db_query.filter(
            Notification.notification_type == notification_type
        )

    if query and query.strip():
        search_term = f"%{query.strip()}%"
        db_query = db_query.filter(
            or_(
                Notification.title.ilike(search_term),
                Notification.message.ilike(search_term),
            )
        )

    if is_read is not None:
        read_subquery = (
            db.query(NotificationRead.notification_id)
            .filter(
                NotificationRead.admin_user_id == current_admin.user_id
            )
        )

        if is_read:
            db_query = db_query.filter(
                Notification.notification_id.in_(read_subquery)
            )
        else:
            db_query = db_query.filter(
                ~Notification.notification_id.in_(read_subquery)
            )

    total_records = db_query.count()

    notifications = (
        db_query
        .order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    notification_ids = [
        item.notification_id for item in notifications
    ]

    read_records = []

    if notification_ids:
        read_records = (
            db.query(NotificationRead)
            .filter(
                NotificationRead.admin_user_id == current_admin.user_id,
                NotificationRead.notification_id.in_(notification_ids),
            )
            .all()
        )

    read_map = {
        record.notification_id: record
        for record in read_records
    }

    data = [
        build_notification_response(
            notification,
            read_map.get(notification.notification_id),
        )
        for notification in notifications
    ]

    return NotificationListResponse(
        message="Notifications retrieved successfully",
        data=data,
        pagination=NotificationPagination(
            page=page,
            page_size=page_size,
            total_records=total_records,
            total_pages=ceil(total_records / page_size)
            if total_records else 0,
        ),
    )


# ---------------------------------------------------------
# 2. PATCH /notifications/read
# Batch mark notifications as read
# ---------------------------------------------------------

@router.patch("/read", response_model=NotificationReadResponse)
def mark_notifications_as_read(
    payload: NotificationReadRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    db_query = get_visible_notifications_query(
        db,
        current_admin.user_id,
    )

    if payload.all:
        notifications = db_query.all()
    else:
        notification_ids = list({
            int(notification_id)
            for notification_id in payload.ids
        })

        notifications = (
            db_query
            .filter(
                Notification.notification_id.in_(notification_ids)
            )
            .all()
        )

        if len(notifications) != len(notification_ids):
            raise HTTPException(
                status_code=404,
                detail="One or more notifications were not found",
            )

    try:
        updated_count = mark_notifications_read(
            db,
            notifications,
            current_admin.user_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return NotificationReadResponse(
        message="Notifications marked as read successfully",
        data={
            "updated_count": updated_count,
            "requested_count": len(notifications),
        },
    )


# ---------------------------------------------------------
# 3. PATCH /notifications/read-all
# Mark all visible notifications as read
# ---------------------------------------------------------

@router.patch(
    "/read-all",
    response_model=NotificationReadResponse,
)
def mark_all_notifications_as_read(
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    notifications = get_visible_notifications_query(
        db,
        current_admin.user_id,
    ).all()

    try:
        updated_count = mark_notifications_read(
            db,
            notifications,
            current_admin.user_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return NotificationReadResponse(
        message="All notifications marked as read successfully",
        data={
            "updated_count": updated_count,
        },
    )


# ---------------------------------------------------------
# 4. GET /notifications/unread-count
# Retrieve unread notification count
# ---------------------------------------------------------

@router.get(
    "/unread-count",
    response_model=NotificationUnreadCountResponse,
)
def get_unread_notification_count(
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    visible_query = get_visible_notifications_query(
        db,
        current_admin.user_id,
    )

    read_subquery = (
        db.query(NotificationRead.notification_id)
        .filter(
            NotificationRead.admin_user_id == current_admin.user_id
        )
    )

    unread_count = (
        visible_query
        .filter(
            ~Notification.notification_id.in_(read_subquery)
        )
        .count()
    )

    return NotificationUnreadCountResponse(
        message="Unread notification count retrieved successfully",
        data={
            "unread_count": unread_count,
        },
    )


# ---------------------------------------------------------
# 5. PATCH /notifications/{notification_id}/read
# Mark a single notification as read
# ---------------------------------------------------------

@router.patch(
    "/{notification_id}/read",
    response_model=NotificationReadResponse,
)
def mark_single_notification_as_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    notification = (
        get_visible_notifications_query(
            db,
            current_admin.user_id,
        )
        .filter(
            Notification.notification_id == notification_id
        )
        .first()
    )

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found",
        )

    existing_record = get_notification_read(
        db,
        notification_id,
        current_admin.user_id,
    )

    if existing_record:
        return NotificationReadResponse(
            message="Notification is already marked as read",
            data={
                "notification_id": notification_id,
                "is_read": True,
                "read_at": existing_record.read_at,
            },
        )

    read_record = NotificationRead(
        notification_id=notification_id,
        admin_user_id=current_admin.user_id,
    )

    try:
        db.add(read_record)
        db.commit()
        db.refresh(read_record)
    except Exception:
        db.rollback()
        raise

    return NotificationReadResponse(
        message="Notification marked as read successfully",
        data={
            "notification_id": notification_id,
            "is_read": True,
            "read_at": read_record.read_at,
        },
    )


# ---------------------------------------------------------
# 6. GET /notifications/{notification_id}
# Retrieve notification details
# ---------------------------------------------------------

@router.get(
    "/{notification_id}",
    response_model=NotificationDetailResponse,
)
def get_notification_details(
    notification_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin),
):
    notification = (
        get_visible_notifications_query(
            db,
            current_admin.user_id,
        )
        .filter(
            Notification.notification_id == notification_id
        )
        .first()
    )

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found",
        )

    read_record = get_notification_read(
        db,
        notification_id,
        current_admin.user_id,
    )

    return NotificationDetailResponse(
        message="Notification details retrieved successfully",
        data=build_notification_response(
            notification,
            read_record,
        ),
    )
