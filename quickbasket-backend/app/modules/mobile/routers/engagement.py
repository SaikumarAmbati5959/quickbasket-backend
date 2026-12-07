from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import iso_z, money
from app.modules.mobile.models import Device, FAQ, Notification, User
from app.modules.mobile.schemas import DeviceRegisterRequest, NotificationsReadRequest
from app.modules.mobile.security import current_customer, current_user, rate_limit

router = APIRouter(tags=["Push Notifications, Support & App Config"])


def _parse_version(v: str) -> tuple[int, ...]:
    parts = []
    for p in v.strip().lstrip("v").split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts)


@router.post("/devices")
def register_device(
    body: DeviceRegisterRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.device_id == body.device_id).first()
    if device:
        device.user_id = user.id
        device.platform = body.platform
        device.push_token = body.push_token
        device.app_version = body.app_version
        device.is_active = True
    else:
        db.add(
            Device(
                user_id=user.id,
                device_id=body.device_id,
                platform=body.platform,
                push_token=body.push_token,
                app_version=body.app_version,
                is_active=True,
            )
        )
    db.commit()
    return {"success": True}


@router.get("/notifications")
def list_notifications(
    page: int = Query(default=1, ge=1),
    unread_only: bool = Query(default=False),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == user.id, Notification.read == False)
        .count()
    )
    q = db.query(Notification).filter(Notification.user_id == user.id)
    if unread_only:
        q = q.filter(Notification.read == False)

    limit = 20
    rows = (
        q.order_by(Notification.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {
        "success": True,
        "unread_count": unread_count,
        "notifications": [
            {
                "id": n.id,
                "type": n.type,
                "title": n.title,
                "body": n.body,
                "deep_link": n.deep_link,
                "read": n.read,
                "created_at": iso_z(n.created_at),
            }
            for n in rows
        ],
    }


@router.patch("/notifications/read")
def mark_notifications_read(
    body: NotificationsReadRequest,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    q = db.query(Notification).filter(Notification.user_id == user.id, Notification.read == False)
    if body.all:
        q.update({"read": True}, synchronize_session=False)
    elif body.ids:
        q.filter(Notification.id.in_(body.ids)).update({"read": True}, synchronize_session=False)
    db.commit()

    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == user.id, Notification.read == False)
        .count()
    )
    return {"success": True, "unread_count": unread_count}


@router.get("/app/config", dependencies=[Depends(rate_limit("app_config", max_requests=60, window_seconds=60))])
def get_app_config(
    response: Response,
    platform: Literal["ANDROID", "IOS", "WEB"] = Query(...),
    app_version: str = Query(...),
):
    response.headers["Cache-Control"] = "public, max-age=300"

    if platform == "ANDROID":
        min_v, latest_v, store_url = settings.android_min_version, settings.android_latest_version, settings.android_store_url
    elif platform == "IOS":
        min_v, latest_v, store_url = settings.ios_min_version, settings.ios_latest_version, settings.ios_store_url
    else:
        min_v, latest_v, store_url = settings.web_min_version, settings.web_latest_version, settings.web_store_url

    installed = _parse_version(app_version)
    if installed < _parse_version(min_v):
        update_type = "FORCE"
    elif installed < _parse_version(latest_v):
        update_type = "SOFT"
    else:
        update_type = "NONE"

    return {
        "success": True,
        "update": {
            "type": update_type,
            "min_version": min_v,
            "latest_version": latest_v,
            "store_url": store_url,
        },
        "maintenance": {
            "active": settings.maintenance_active,
            "message": settings.maintenance_message,
        },
        "features": {
            "google_login": True,
            "cod": True,
            "scratch_cards": True,
            "birthdays": True,
            "gift_cards": False,
        },
        "support": {
            "phone": settings.support_phone,
            "whatsapp": settings.support_whatsapp,
            "email": settings.support_email,
        },
        "pricing_labels": {
            "free_delivery_min": money(settings.free_delivery_min),
            "free_gift_min": money(settings.free_gift_min),
        },
    }


@router.get("/support/faqs", dependencies=[Depends(rate_limit("support_faqs", max_requests=60, window_seconds=60))])
def get_support_faqs(
    topic: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(FAQ).filter(FAQ.is_active == True)
    if topic:
        q = q.filter(FAQ.topic.ilike(f"%{topic.strip()}%"))
    rows = q.order_by(FAQ.topic.asc(), FAQ.sort_order.asc()).all()

    grouped: dict[str, list[dict]] = {}
    for r in rows:
        grouped.setdefault(r.topic, []).append({"q": r.question, "a": r.answer})

    if not grouped and not topic:
        grouped = {
            "Payments & refunds": [
                {
                    "q": "When will I get my refund?",
                    "a": "Wallet refunds are instant; bank refunds take 5-7 days.",
                }
            ]
        }

    return {
        "success": True,
        "topics": [{"topic": t, "faqs": faqs} for t, faqs in grouped.items()],
    }
