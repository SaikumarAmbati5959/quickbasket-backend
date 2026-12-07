
from math import ceil
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin

from app.modules.admin.models.issue import Issue
from app.modules.admin.models.issue_decision import IssueDecision
from app.modules.admin.models.issue_note import IssueNote
from app.modules.admin.models.issue_history import IssueHistory

from app.modules.admin.schemas.issues import (
    IssueListResponse,
    IssueListItem,
    IssuePagination,
    IssueDetailResponseWrapper,
    IssueDecisionRequest,
    IssueDecisionResponseWrapper,
    IssueOverrideRequest,
    IssueOverrideResponseWrapper,
    IssueEscalationRequest,
    IssueStatusUpdateRequest,
    IssueNoteCreateRequest,
    IssueNoteResponseWrapper,
    IssueHistoryListResponse,
)

router = APIRouter(
    prefix="/issues",
    tags=["Issues & Complaints"],
)


# ---------------------------------------------------------
# 1. GET /issues
# Retrieve issues with pagination and filters
# ---------------------------------------------------------

@router.get("", response_model=IssueListResponse)
def get_issues(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    issue_type: str | None = None,
    customer_id: int | None = None,
    merchant_id: int | None = None,
    is_high_value: bool | None = None,
    is_duplicate: bool | None = None,
    is_repeated_complaint: bool | None = None,
    is_escalated: bool | None = None,
    search: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    query = db.query(Issue)

    if status:
        query = query.filter(Issue.status == status)

    if issue_type:
        query = query.filter(Issue.issue_type == issue_type)

    if customer_id is not None:
        query = query.filter(Issue.customer_id == customer_id)

    if merchant_id is not None:
        query = query.filter(Issue.merchant_id == merchant_id)

    if is_high_value is not None:
        query = query.filter(
            Issue.is_high_value == is_high_value
        )

    if is_duplicate is not None:
        query = query.filter(
            Issue.is_duplicate == is_duplicate
        )

    if is_repeated_complaint is not None:
        query = query.filter(
            Issue.is_repeated_complaint
            == is_repeated_complaint
        )

    if is_escalated is not None:
        query = query.filter(
            Issue.is_escalated == is_escalated
        )

    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Issue.issue_number.ilike(search_term),
                Issue.description.ilike(search_term),
            )
        )

    if date_from:
        query = query.filter(Issue.created_at >= date_from)

    if date_to:
        query = query.filter(Issue.created_at <= date_to)

    total_records = query.count()

    issues = (
        query
        .order_by(Issue.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    total_pages = (
        ceil(total_records / page_size)
        if total_records else 0
    )

    return IssueListResponse(
        message="Issues retrieved successfully",
        data=issues,
        items=issues,
        pagination=IssuePagination(
            page=page,
            page_size=page_size,
            total_records=total_records,
            total_pages=total_pages,
        ),
    )


# ---------------------------------------------------------
# 2. GET /issues/statistics
# Retrieve issue statistics
# ---------------------------------------------------------

@router.get("/statistics")
def get_issue_statistics(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    total_issues = db.query(Issue).count()

    status_rows = (
        db.query(
            Issue.status,
            func.count(Issue.issue_id),
        )
        .group_by(Issue.status)
        .all()
    )

    status_counts = {
        status: count
        for status, count in status_rows
    }

    high_value_count = (
        db.query(Issue)
        .filter(Issue.is_high_value.is_(True))
        .count()
    )

    duplicate_count = (
        db.query(Issue)
        .filter(Issue.is_duplicate.is_(True))
        .count()
    )

    repeated_complaint_count = (
        db.query(Issue)
        .filter(
            Issue.is_repeated_complaint.is_(True)
        )
        .count()
    )

    escalated_count = (
        db.query(Issue)
        .filter(Issue.is_escalated.is_(True))
        .count()
    )

    return {
        "message": "Issue statistics retrieved successfully",
        "data": {
            "total_issues": total_issues,
            "status_counts": status_counts,
            "high_value_issues": high_value_count,
            "duplicate_issues": duplicate_count,
            "repeated_complaints": repeated_complaint_count,
            "escalated_issues": escalated_count,
        },
    }


# ---------------------------------------------------------
# 3. GET /issues/{issue_id}
# Retrieve complete issue details
# ---------------------------------------------------------

@router.get(
    "/{issue_id}",
    response_model=IssueDetailResponseWrapper,
)
def get_issue_details(
    issue_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .options(
            joinedload(Issue.decisions),
            joinedload(Issue.notes),
            joinedload(Issue.history),
        )
        .filter(Issue.issue_id == issue_id)
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    return {
        "message": "Issue details retrieved successfully",
        "data": issue,
    }


# ---------------------------------------------------------
# 4. POST /issues/{issue_id}/decisions
# Submit direct administrative decision
# ---------------------------------------------------------

@router.post(
    "/{issue_id}/decisions",
    response_model=IssueDecisionResponseWrapper,
    status_code=201,
)
def create_issue_decision(
    issue_id: int,
    payload: IssueDecisionRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .filter(Issue.issue_id == issue_id)
        .with_for_update()
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    decision = IssueDecision(
        issue_id=issue.issue_id,
        decision_by="admin",
        decision=payload.decision,
        reason=payload.reason,
        amount=payload.amount,
        decided_by_user_id=current_admin.user_id,
    )

    history = IssueHistory(
        issue_id=issue.issue_id,
        previous_status=issue.status,
        new_status=payload.decision,
        action="decision",
        description=payload.reason or payload.decision,
        performed_by=current_admin.user_id,
    )

    issue.status = payload.decision
    db.add(decision)
    db.add(history)

    try:
        db.commit()
        db.refresh(decision)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Issue decision submitted successfully",
        "data": decision,
    }


# ---------------------------------------------------------
# 5. POST /issues/{issue_id}/override
# Override unfair merchant rejection
# ---------------------------------------------------------

@router.post(
    "/{issue_id}/override",
    response_model=IssueOverrideResponseWrapper,
    status_code=201,
)
def override_issue_decision(
    issue_id: int,
    payload: IssueOverrideRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .filter(Issue.issue_id == issue_id)
        .with_for_update()
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    if (
        not issue.merchant_decision
        or issue.merchant_decision.upper() != "REJECTED"
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Override is allowed only when "
                "the merchant decision is REJECTED"
            ),
        )

    decision = IssueDecision(
        issue_id=issue.issue_id,
        decision_by="admin_override",
        decision=payload.decision,
        reason=payload.reason,
        amount=payload.amount,
        decided_by_user_id=current_admin.user_id,
    )

    history = IssueHistory(
        issue_id=issue.issue_id,
        previous_status=issue.status,
        new_status=payload.decision,
        action="override",
        description=payload.reason,
        performed_by=current_admin.user_id,
    )

    issue.status = payload.decision
    db.add(decision)
    db.add(history)

    try:
        db.commit()
        db.refresh(decision)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Issue decision overridden successfully",
        "data": decision,
    }


# ---------------------------------------------------------
# 6. POST /issues/{issue_id}/escalate
# Escalate issue for senior executive review
# ---------------------------------------------------------

@router.post("/{issue_id}/escalate")
def escalate_issue(
    issue_id: int,
    payload: IssueEscalationRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .filter(Issue.issue_id == issue_id)
        .with_for_update()
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    if issue.is_escalated:
        raise HTTPException(
            status_code=400,
            detail="Issue is already escalated",
        )

    issue.is_escalated = True

    history = IssueHistory(
        issue_id=issue.issue_id,
        previous_status=issue.status,
        new_status=issue.status,
        action="escalated",
        description=payload.reason,
        performed_by=current_admin.user_id,
    )

    db.add(history)

    try:
        db.commit()
        db.refresh(issue)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Issue escalated successfully",
        "data": {
            "issue_id": issue.issue_id,
            "issue_number": issue.issue_number,
            "is_escalated": issue.is_escalated,
            "updated_at": issue.updated_at,
        },
    }


# ---------------------------------------------------------
# 7. PATCH /issues/{issue_id}/status
# Update issue status
# ---------------------------------------------------------

@router.patch("/{issue_id}/status")
def update_issue_status(
    issue_id: int,
    payload: IssueStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .filter(Issue.issue_id == issue_id)
        .with_for_update()
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    allowed_statuses = {"open", "pending_decision", "under_review", "approved", "rejected", "escalated", "resolved"}
    normalized_status = payload.status.strip().lower().replace(" ", "_")
    if normalized_status not in allowed_statuses:
        raise HTTPException(status_code=422, detail=f"Unsupported issue status. Allowed: {', '.join(sorted(allowed_statuses))}")

    previous_status = issue.status

    if previous_status == normalized_status:
        raise HTTPException(
            status_code=400,
            detail="Issue already has this status",
        )

    history = IssueHistory(
        issue_id=issue.issue_id,
        previous_status=previous_status,
        new_status=normalized_status,
        action="status_updated",
        description=payload.reason,
        performed_by=current_admin.user_id,
    )

    issue.status = normalized_status

    db.add(history)

    try:
        db.commit()
        db.refresh(issue)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Issue status updated successfully",
        "data": {
            "issue_id": issue.issue_id,
            "issue_number": issue.issue_number,
            "previous_status": previous_status,
            "new_status": issue.status,
            "updated_at": issue.updated_at,
        },
    }


# ---------------------------------------------------------
# 8. POST /issues/{issue_id}/notes
# Add investigation note
# ---------------------------------------------------------

@router.post(
    "/{issue_id}/notes",
    response_model=IssueNoteResponseWrapper,
    status_code=201,
)
def create_issue_note(
    issue_id: int,
    payload: IssueNoteCreateRequest,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .filter(Issue.issue_id == issue_id)
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    note = IssueNote(
        issue_id=issue.issue_id,
        note=payload.note,
        created_by=current_admin.user_id,
    )

    db.add(note)

    try:
        db.commit()
        db.refresh(note)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Investigation note added successfully",
        "data": note,
    }


# ---------------------------------------------------------
# 9. GET /issues/{issue_id}/history
# Retrieve issue history and audit timeline
# ---------------------------------------------------------

@router.get(
    "/{issue_id}/history",
    response_model=IssueHistoryListResponse,
)
def get_issue_history(
    issue_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    issue = (
        db.query(Issue)
        .filter(Issue.issue_id == issue_id)
        .first()
    )

    if not issue:
        raise HTTPException(
            status_code=404,
            detail="Issue not found",
        )

    history = (
        db.query(IssueHistory)
        .filter(IssueHistory.issue_id == issue_id)
        .order_by(IssueHistory.created_at.asc())
        .all()
    )

    return IssueHistoryListResponse(
        message="Issue history retrieved successfully",
        data=history,
    )
