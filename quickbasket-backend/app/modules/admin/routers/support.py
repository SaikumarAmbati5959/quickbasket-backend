
from math import ceil
from datetime import datetime, timezone
from uuid import uuid4
from app.modules.admin.services.audit import record_admin_audit_event
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin

from app.modules.admin.models.support_ticket import SupportTicket
from app.modules.admin.models.support_comment import SupportComment
from app.modules.admin.models.support_ticket_history import SupportTicketHistory

from app.modules.admin.schemas.support import (
    SupportTicketCreateRequest,
    SupportTicketUpdateRequest,
    SupportTicketAssignRequest,
    SupportNoteCreateRequest,
    SupportTicketListResponse,
    SupportTicketListItem,
    SupportPagination,
    SupportTicketDetailResponse,
    SupportCommentsResponse,
    SupportStatisticsResponse,
)


router = APIRouter(
    prefix="/support",
    tags=["Support Management"],
)


VALID_STATUSES = {
    "open",
    "in_progress",
    "resolved",
    "closed",
}

VALID_PRIORITIES = {
    "low",
    "medium",
    "high",
    "urgent",
}


def utc_now():
    return datetime.now(timezone.utc)


def generate_ticket_number():
    return f"SUP-{uuid4().hex[:10].upper()}"


def get_ticket_or_404(db: Session, ticket_id: int):
    ticket = (
        db.query(SupportTicket)
        .filter(SupportTicket.ticket_id == ticket_id)
        .first()
    )

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Support ticket not found",
        )

    return ticket


def add_ticket_history(
    db: Session,
    ticket_id: int,
    performed_by: int,
    action: str,
    previous_status: str | None = None,
    new_status: str | None = None,
    previous_assignee: int | None = None,
    new_assignee: int | None = None,
    description: str | None = None,
):
    history = SupportTicketHistory(
        ticket_id=ticket_id,
        previous_status=previous_status,
        new_status=new_status,
        previous_assignee=previous_assignee,
        new_assignee=new_assignee,
        action=action,
        description=description,
        performed_by=performed_by,
    )

    db.add(history)
    return history


# ---------------------------------------------------------
# 1. GET /support/tickets
# Retrieve tickets with pagination and filters
# ---------------------------------------------------------

@router.get("/tickets", response_model=SupportTicketListResponse)
def get_support_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    customer_id: int | None = None,
    order_id: int | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    query = db.query(SupportTicket)

    if status:
        query = query.filter(
            SupportTicket.status == status.lower()
        )

    if priority:
        query = query.filter(
            SupportTicket.priority == priority.lower()
        )

    if category:
        query = query.filter(
            SupportTicket.category.ilike(category.strip())
        )

    if customer_id is not None:
        query = query.filter(
            SupportTicket.customer_id == customer_id
        )

    if order_id is not None:
        query = query.filter(
            SupportTicket.order_id == order_id
        )

    if search:
        search_term = f"%{search.strip()}%"

        query = query.filter(
            or_(
                SupportTicket.ticket_number.ilike(search_term),
                SupportTicket.subject.ilike(search_term),
                SupportTicket.description.ilike(search_term),
                SupportTicket.category.ilike(search_term),
            )
        )

    total_records = query.count()

    tickets = (
        query
        .order_by(SupportTicket.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    total_pages = (
        ceil(total_records / page_size)
        if total_records
        else 0
    )

    return SupportTicketListResponse(
        message="Support tickets retrieved successfully",
        data=tickets,
        pagination=SupportPagination(
            page=page,
            page_size=page_size,
            total_records=total_records,
            total_pages=total_pages,
        ),
    )


# ---------------------------------------------------------
# 2. GET /support/tickets/{ticket_id}
# Retrieve ticket details and message thread
# ---------------------------------------------------------

@router.get(
    "/tickets/{ticket_id}",
    response_model=SupportTicketDetailResponse,
)
def get_support_ticket_details(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    ticket = (
        db.query(SupportTicket)
        .options(
            joinedload(SupportTicket.comments),
            joinedload(SupportTicket.history),
        )
        .filter(SupportTicket.ticket_id == ticket_id)
        .first()
    )

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Support ticket not found",
        )

    return {
        "message": "Support ticket details retrieved successfully",
        "data": ticket,
    }


# ---------------------------------------------------------
# 3. POST /support/tickets
# Create a support ticket
# ---------------------------------------------------------

@router.post(
    "/tickets",
    status_code=201,
)
def create_support_ticket(
    payload: SupportTicketCreateRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    priority = payload.priority.lower()

    if priority not in VALID_PRIORITIES:
        raise HTTPException(
            status_code=400,
            detail="Invalid ticket priority",
        )

    ticket = SupportTicket(
        ticket_number=generate_ticket_number(),
        customer_id=payload.customer_id,
        order_id=payload.order_id,
        subject=payload.subject,
        category=payload.category,
        description=payload.description,
        priority=priority,
        status="open",
    )

    db.add(ticket)
    db.flush()

    # Record support ticket history
    add_ticket_history(
        db=db,
        ticket_id=ticket.ticket_id,
        performed_by=current_admin.user_id,
        action="ticket_created",
        new_status="open",
        description="Support ticket created",
    )

    # Record global administrative audit event
    record_admin_audit_event(
        db=db,
        admin_user_id=current_admin.user_id,
        admin_name=current_admin.name,
        action="support.ticket.created",
        module="support",
        target_id=ticket.ticket_number,
        summary=(
            f"Support ticket {ticket.ticket_number} created: "
            f"{ticket.subject}"
        ),
    )

    try:
        db.commit()
        db.refresh(ticket)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Support ticket created successfully",
        "data": {
            "ticket_id": ticket.ticket_id,
            "ticket_number": ticket.ticket_number,
            "customer_id": ticket.customer_id,
            "order_id": ticket.order_id,
            "subject": ticket.subject,
            "category": ticket.category,
            "description": ticket.description,
            "status": ticket.status,
            "priority": ticket.priority,
            "assignee_id": ticket.assignee_id,
            "created_at": ticket.created_at,
        },
    }

# ---------------------------------------------------------
# 4. PATCH /support/tickets/{ticket_id}
# Update status, priority, assignee or resolution note
# ---------------------------------------------------------

@router.patch("/tickets/{ticket_id}")
def update_support_ticket(
    ticket_id: int,
    payload: SupportTicketUpdateRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    ticket = (
        db.query(SupportTicket)
        .filter(SupportTicket.ticket_id == ticket_id)
        .with_for_update()
        .first()
    )

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Support ticket not found",
        )

    changes = payload.model_dump(
        exclude_unset=True,
        by_alias=False,
    )

    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No fields provided for update",
        )

    previous_status = ticket.status
    previous_assignee = ticket.assignee_id

    action_parts = []

    if "status" in changes:
        new_status = changes["status"]

        if new_status is not None:
            new_status = new_status.lower()

            if new_status not in VALID_STATUSES:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid ticket status",
                )

            if new_status != ticket.status:
                ticket.status = new_status
                action_parts.append("status_updated")

                if new_status in {"resolved", "closed"}:
                    ticket.resolved_at = utc_now()
                else:
                    ticket.resolved_at = None

    if "priority" in changes:
        new_priority = changes["priority"]

        if new_priority is not None:
            new_priority = new_priority.lower()

            if new_priority not in VALID_PRIORITIES:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid ticket priority",
                )

            if new_priority != ticket.priority:
                ticket.priority = new_priority
                action_parts.append("priority_updated")

    if "resolution_note" in changes:
        ticket.resolution_note = changes["resolution_note"]
        action_parts.append("resolution_note_updated")

    if "assignee" in changes:
        assignee_value = changes["assignee"]

        if assignee_value is not None:
            try:
                assignee_id = int(assignee_value)
            except (ValueError, TypeError):
                raise HTTPException(
                    status_code=400,
                    detail="Assignee must be a valid administrator ID",
                )

            if assignee_id <= 0:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid administrator ID",
                )

            from app.modules.admin.models.user import User

            admin = (
                db.query(User)
                .filter(
                    User.user_id == assignee_id,
                    User.role == "admin",
                    User.is_active.is_(True),
                )
                .first()
            )

            if not admin:
                raise HTTPException(
                    status_code=404,
                    detail="Active administrator not found",
                )

            if assignee_id != ticket.assignee_id:
                ticket.assignee_id = assignee_id
                action_parts.append("assigned")

    if not action_parts:
        raise HTTPException(
            status_code=400,
            detail="No changes detected",
        )

    action = ",".join(action_parts)

    add_ticket_history(
        db=db,
        ticket_id=ticket.ticket_id,
        performed_by=current_admin.user_id,
        action=action,
        previous_status=previous_status,
        new_status=ticket.status,
        previous_assignee=previous_assignee,
        new_assignee=ticket.assignee_id,
        description="Support ticket updated by administrator",
    )
    record_admin_audit_event(
    db=db,
    admin_user_id=current_admin.user_id,
    admin_name=current_admin.name,
    action="support.ticket.updated",
    module="support",
    target_id=ticket.ticket_number,
    summary=(
        f"Support ticket {ticket.ticket_number} updated. "
        f"Changes: {', '.join(action_parts)}"
    ),
)
    try:
        db.commit()
        db.refresh(ticket)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Support ticket updated successfully",
        "data": {
            "ticket_id": ticket.ticket_id,
            "ticket_number": ticket.ticket_number,
            "status": ticket.status,
            "priority": ticket.priority,
            "assignee_id": ticket.assignee_id,
            "resolution_note": ticket.resolution_note,
            "updated_at": ticket.updated_at,
        },
    }


# ---------------------------------------------------------
# 5. PATCH /support/tickets/{ticket_id}/assign
# Assign ticket to an administrator
# ---------------------------------------------------------

@router.patch("/tickets/{ticket_id}/assign")
def assign_support_ticket(
    ticket_id: int,
    payload: SupportTicketAssignRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    from app.modules.admin.models.user import User

    ticket = (
        db.query(SupportTicket)
        .filter(SupportTicket.ticket_id == ticket_id)
        .with_for_update()
        .first()
    )

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Support ticket not found",
        )

    admin = (
        db.query(User)
        .filter(
            User.user_id == payload.assignee,
            User.role == "admin",
            User.is_active.is_(True),
        )
        .first()
    )

    if not admin:
        raise HTTPException(
            status_code=404,
            detail="Active administrator not found",
        )

    previous_assignee = ticket.assignee_id

    if previous_assignee == payload.assignee:
        raise HTTPException(
            status_code=400,
            detail="Ticket is already assigned to this administrator",
        )

    ticket.assignee_id = payload.assignee

    add_ticket_history(
        db=db,
        ticket_id=ticket.ticket_id,
        performed_by=current_admin.user_id,
        action="assigned",
        previous_assignee=previous_assignee,
        new_assignee=payload.assignee,
        description="Support ticket assigned to administrator",
    )
    record_admin_audit_event(
    db=db,
    admin_user_id=current_admin.user_id,
    admin_name=current_admin.name,
    action="support.ticket.assigned",
    module="support",
    target_id=ticket.ticket_number,
    summary=(
        f"Support ticket {ticket.ticket_number} assigned "
        f"to administrator ID {payload.assignee}"
    ),
)
    try:
        db.commit()
        db.refresh(ticket)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Support ticket assigned successfully",
        "data": {
            "ticket_id": ticket.ticket_id,
            "assignee_id": ticket.assignee_id,
            "updated_at": ticket.updated_at,
        },
    }


# ---------------------------------------------------------
# 6. POST /support/tickets/{ticket_id}/notes
# Add internal administrative note
# ---------------------------------------------------------

@router.post(
    "/tickets/{ticket_id}/notes",
    status_code=201,
)
def create_support_note(
    ticket_id: int,
    payload: SupportNoteCreateRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    ticket = get_ticket_or_404(db, ticket_id)

    note = SupportComment(
        ticket_id=ticket.ticket_id,
        comment=payload.comment,
        is_internal=True,
        created_by=current_admin.user_id,
    )

    db.add(note)

    add_ticket_history(
        db=db,
        ticket_id=ticket.ticket_id,
        performed_by=current_admin.user_id,
        action="internal_note_added",
        description="Internal administrative note added",
    )
    record_admin_audit_event(
    db=db,
    admin_user_id=current_admin.user_id,
    admin_name=current_admin.name,
    action="support.ticket.note_added",
    module="support",
    target_id=ticket.ticket_number,
    summary=(
        f"Internal note added to support ticket "
        f"{ticket.ticket_number}"
    ),
)
    try:
        db.commit()
        db.refresh(note)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Internal support note added successfully",
        "data": {
            "comment_id": note.comment_id,
            "ticket_id": note.ticket_id,
            "comment": note.comment,
            "is_internal": note.is_internal,
            "created_by": note.created_by,
            "created_at": note.created_at,
        },
    }


# ---------------------------------------------------------
# 7. GET /support/tickets/{ticket_id}/comments
# Retrieve ticket comments
# ---------------------------------------------------------

@router.get(
    "/tickets/{ticket_id}/comments",
    response_model=SupportCommentsResponse,
)
def get_support_comments(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    get_ticket_or_404(db, ticket_id)

    comments = (
        db.query(SupportComment)
        .filter(SupportComment.ticket_id == ticket_id)
        .order_by(SupportComment.created_at.asc())
        .all()
    )

    return SupportCommentsResponse(
        message="Support comments retrieved successfully",
        data=comments,
    )


# ---------------------------------------------------------
# 8. GET /support/statistics
# Retrieve support statistics
# ---------------------------------------------------------

@router.get(
    "/statistics",
    response_model=SupportStatisticsResponse,
)
def get_support_statistics(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    total_tickets = db.query(SupportTicket).count()

    status_rows = (
        db.query(
            SupportTicket.status,
            func.count(SupportTicket.ticket_id),
        )
        .group_by(SupportTicket.status)
        .all()
    )

    priority_rows = (
        db.query(
            SupportTicket.priority,
            func.count(SupportTicket.ticket_id),
        )
        .group_by(SupportTicket.priority)
        .all()
    )

    category_rows = (
        db.query(
            SupportTicket.category,
            func.count(SupportTicket.ticket_id),
        )
        .group_by(SupportTicket.category)
        .all()
    )

    status_counts = {
        status: count
        for status, count in status_rows
    }

    priority_counts = {
        priority: count
        for priority, count in priority_rows
    }

    category_counts = {
        category: count
        for category, count in category_rows
    }

    open_tickets = (
        db.query(SupportTicket)
        .filter(SupportTicket.status == "open")
        .count()
    )

    in_progress_tickets = (
        db.query(SupportTicket)
        .filter(SupportTicket.status == "in_progress")
        .count()
    )

    resolved_tickets = (
        db.query(SupportTicket)
        .filter(
            SupportTicket.status.in_(["resolved", "closed"])
        )
        .count()
    )

    unassigned_tickets = (
        db.query(SupportTicket)
        .filter(SupportTicket.assignee_id.is_(None))
        .count()
    )

    return SupportStatisticsResponse(
        message="Support statistics retrieved successfully",
        data={
            "total_tickets": total_tickets,
            "status_counts": status_counts,
            "priority_counts": priority_counts,
            "category_counts": category_counts,
            "open_tickets": open_tickets,
            "in_progress_tickets": in_progress_tickets,
            "resolved_tickets": resolved_tickets,
            "unassigned_tickets": unassigned_tickets,
        },
    )
