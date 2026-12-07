
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.models.rider import Rider
from app.modules.admin.schemas.riders import RiderStatusUpdate


router = APIRouter(
    prefix="/riders",
    tags=["Rider Management"],
)


def get_rider_or_404(db: Session, rider_id: int):
    rider = (
        db.query(Rider)
        .filter(Rider.rider_id == rider_id)
        .first()
    )

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found",
        )

    return rider


@router.get("")
def list_riders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    status: str | None = None,
    city: str | None = None,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    query = db.query(Rider)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Rider.name.ilike(term),
                Rider.phone.ilike(term),
                Rider.vehicle_number.ilike(term),
                Rider.city.ilike(term),
            )
        )

    if status:
        query = query.filter(
            Rider.status == status.strip().lower()
        )

    if city:
        query = query.filter(
            Rider.city.ilike(f"%{city.strip()}%")
        )

    total = query.count()

    riders = (
        query.order_by(Rider.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    data = [
        {
            "rider_id": rider.rider_id,
            "name": rider.name,
            "phone": rider.phone,
            "vehicle_type": rider.vehicle_type,
            "vehicle_number": rider.vehicle_number,
            "city": rider.city,
            "total_deliveries": rider.total_deliveries,
            "rating": float(rider.rating),
            "status": rider.status,
            "suspension_reason": rider.suspension_reason,
            "created_at": rider.created_at,
            "updated_at": rider.updated_at,
        }
        for rider in riders
    ]

    return {
        "message": "Riders retrieved successfully",
        "data": data,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": ceil(total / page_size) if total else 0,
        },
    }


@router.patch("/{rider_id}/status")
def update_rider_status(
    rider_id: int,
    payload: RiderStatusUpdate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    rider = get_rider_or_404(db, rider_id)

    new_status = payload.status.strip().lower()

    allowed_statuses = {
        "active",
        "offline",
        "suspended",
    }

    if new_status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Status must be active, offline or suspended",
        )

    reason = payload.reason.strip() if payload.reason else None

    if new_status == "suspended":
        if not reason or len(reason) < 8:
            raise HTTPException(
                status_code=400,
                detail="Suspension reason must contain at least 8 characters",
            )

    if rider.status.lower() == new_status:
        raise HTTPException(
            status_code=400,
            detail=f"Rider is already {new_status}",
        )

    previous_status = rider.status

    rider.status = new_status
    rider.suspension_reason = (
        reason if new_status == "suspended" else None
    )

    try:
        db.commit()
        db.refresh(rider)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Rider status updated successfully",
        "data": {
            "rider_id": rider.rider_id,
            "previous_status": previous_status,
            "status": rider.status,
            "suspension_reason": rider.suspension_reason,
            "updated_at": rider.updated_at,
        },
    }
