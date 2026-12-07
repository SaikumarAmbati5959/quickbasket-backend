
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.models.rider import Rider
from app.modules.admin.models.rider_complaint import (
    RiderComplaint,
    RiderComplaintHistory,
)
from app.modules.admin.schemas.rider_complaints import RiderComplaintReviewRequest


router = APIRouter(
    prefix="/rider-complaints",
    tags=["Rider Complaints"],
)

VALID_STATUSES = {
    "Pending",
    "Under Review",
    "Resolved",
    "Rejected",
}


def utc_now():
    return datetime.now(timezone.utc)


def get_complaint_or_404(db: Session, complaint_number: str):
    complaint = (
        db.query(RiderComplaint)
        .filter(
            RiderComplaint.complaint_number == complaint_number
        )
        .options(joinedload(RiderComplaint.history))
        .first()
    )

    if not complaint:
        raise HTTPException(
            status_code=404,
            detail="Rider complaint not found",
        )

    return complaint


def serialize_complaint(complaint, rider_name):
    return {
        "id": complaint.complaint_number,
        "complaintType": complaint.complaint_type,
        "riderId": complaint.rider_id,
        "riderName": rider_name,
        "orderId": complaint.order_id,
        "category": complaint.category,
        "status": complaint.status,
        "description": complaint.description,
        "evidence": complaint.evidence or [],
        "resolutionAction": complaint.resolution_action,
        "adminNote": complaint.admin_note,
        "createdAt": complaint.created_at,
        "resolvedAt": complaint.resolved_at,
        "updatedAt": complaint.updated_at,
        "history": [
            {
                "id": item.history_id,
                "action": item.action,
                "actor": item.actor_name,
                "reason": item.reason,
                "previousRiderStatus": item.previous_rider_status,
                "newRiderStatus": item.new_rider_status,
                "timestamp": item.created_at,
            }
            for item in complaint.history
        ],
    }


@router.get("")
def list_rider_complaints(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    records = (
        db.query(RiderComplaint, Rider.name)
        .join(
            Rider,
            Rider.rider_id == RiderComplaint.rider_id,
        )
        .options(joinedload(RiderComplaint.history))
        .order_by(RiderComplaint.created_at.desc())
        .all()
    )

    data = [
        serialize_complaint(complaint, rider_name)
        for complaint, rider_name in records
    ]

    return {
        "message": "Rider complaints retrieved successfully",
        "data": data,
    }


@router.patch("/{complaint_id}/review")
def review_rider_complaint(
    complaint_id: str,
    payload: RiderComplaintReviewRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    complaint = get_complaint_or_404(db, complaint_id)

    next_status = payload.status.strip() if payload.status else None

    if next_status and next_status not in VALID_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Status must be Pending, Under Review, Resolved or Rejected",
        )

    reason = payload.reason.strip()

    if len(reason) < 8 and next_status != "Under Review":
        raise HTTPException(
            status_code=400,
            detail="Investigation reason must contain at least 8 characters",
        )

    if payload.history_only or not next_status:
        final_status = complaint.status
    else:
        final_status = next_status

    now = utc_now()

    # Update complaint fields only when this is not a history-only action.
    if not payload.history_only:
        if next_status:
            complaint.status = next_status

        if payload.resolution_action:
            complaint.resolution_action = (
                payload.resolution_action.strip()
            )

        if reason:
            complaint.admin_note = reason

        complaint.resolved_at = (
            complaint.resolved_at or now
            if final_status in {"Resolved", "Rejected"}
            else None
        )

        complaint.updated_at = now

    action = (
        payload.resolution_action.strip()
        if payload.resolution_action and not payload.history_only
        else (
            f"Status set to {next_status}"
            if next_status and not payload.history_only
            else "Investigation note"
        )
    )

    history_entry = RiderComplaintHistory(
        complaint_id=complaint.complaint_id,
        action=action,
        actor_id=current_admin.user_id,
        actor_name=current_admin.name,
        reason=reason or "Marked under review for investigation.",
        previous_rider_status=payload.previous_rider_status,
        new_rider_status=payload.new_rider_status,
        created_at=now,
    )

    db.add(history_entry)

    try:
        db.commit()
        db.refresh(complaint)
    except Exception:
        db.rollback()
        raise

    rider = (
        db.query(Rider)
        .filter(Rider.rider_id == complaint.rider_id)
        .first()
    )

    return {
        "message": "Rider complaint review updated successfully",
        "data": serialize_complaint(complaint, rider.name),
    }
