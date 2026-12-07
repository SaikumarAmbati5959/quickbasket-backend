"""
Section 6.4 — Merchant Refund Resolution Endpoints
GET  /api/merchant/refunds
GET  /api/merchant/refunds/{id}
POST /api/merchant/refunds/{id}/resolve
POST /api/merchant/refunds/{id}/reject
POST /api/merchant/refunds/{id}/notes
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.web.database import get_db
from app.modules.web.models import Issue, IssueNote, Order
from app.modules.web.schemas import RefundResolveIn, RefundRejectIn, MerchantNoteIn
from app.modules.web.security import api_error

router = APIRouter(prefix="/api/merchant/refunds", tags=["Merchant Refunds"])


@router.get("")
async def list_merchant_refunds(
    status: Optional[str] = Query(None),
    issueFilter: Optional[str] = Query(None),
    fromDate: Optional[str] = Query(None),
    toDate: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Issue).order_by(Issue.created_at.desc())
    if status:
        stmt = stmt.where(Issue.status == status.upper())
    if issueFilter:
        stmt = stmt.where(Issue.reason == issueFilter.upper())

    res = await db.execute(stmt)
    all_issues = res.scalars().all()

    offset = (page - 1) * limit
    paged = all_issues[offset: offset + limit]

    return {
        "page": page,
        "limit": limit,
        "total": len(all_issues),
        "items": [
            {
                "id": i.id,
                "orderId": i.order_id,
                "reason": i.reason,
                "description": i.description,
                "status": i.status,
                "resolution": i.resolution,
                "refundAmount": i.refund_amount,
                "createdAt": i.created_at.isoformat(),
            }
            for i in paged
        ],
    }


@router.get("/{id}")
async def inspect_merchant_refund(id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Issue).options(selectinload(Issue.order), selectinload(Issue.notes)).where(Issue.id == id)
    )
    issue = res.scalar_one_or_none()
    if not issue:
        api_error(404, "REFUND_REQUEST_NOT_FOUND", "Refund request not found.")

    return {
        "id": issue.id,
        "orderId": issue.order_id,
        "reason": issue.reason,
        "description": issue.description,
        "status": issue.status,
        "resolution": issue.resolution,
        "refundAmount": issue.refund_amount,
        "attachments": issue.attachments or [],
        "orderItems": issue.order.items_snapshot if issue.order else [],
        "orderCreatedAt": issue.order.created_at.isoformat() if issue.order else None,
        "history": issue.history or [],
        "notes": [{"id": n.id, "note": n.note, "createdAt": n.created_at.isoformat()} for n in issue.notes],
        "createdAt": issue.created_at.isoformat(),
    }


@router.post("/{id}/resolve")
async def resolve_refund(
    id: str,
    body: RefundResolveIn,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Issue).where(Issue.id == id))
    issue = res.scalar_one_or_none()
    if not issue:
        api_error(404, "REFUND_REQUEST_NOT_FOUND", "Refund request not found.")

    now_iso = datetime.now(timezone.utc).isoformat()
    issue.status = "RESOLVED"
    issue.resolution = body.resolutionType
    issue.refund_amount = body.refundAmount
    hist = list(issue.history or [])
    hist.append({
        "status": "RESOLVED",
        "at": now_iso,
        "note": body.notes or f"Resolved via {body.resolutionType}",
    })
    issue.history = hist
    await db.commit()
    await db.refresh(issue)

    return {
        "success": True,
        "issue": {
            "id": issue.id,
            "status": issue.status,
            "resolution": issue.resolution,
            "refundAmount": issue.refund_amount,
            "history": issue.history,
        },
    }


@router.post("/{id}/reject")
async def reject_refund(
    id: str,
    body: RefundRejectIn,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Issue).where(Issue.id == id))
    issue = res.scalar_one_or_none()
    if not issue:
        api_error(404, "REFUND_REQUEST_NOT_FOUND", "Refund request not found.")

    now_iso = datetime.now(timezone.utc).isoformat()
    issue.status = "REJECTED"
    hist = list(issue.history or [])
    hist.append({"status": "REJECTED", "at": now_iso, "note": body.rejectionNote})
    issue.history = hist
    await db.commit()
    await db.refresh(issue)

    return {
        "success": True,
        "issue": {
            "id": issue.id,
            "status": issue.status,
            "history": issue.history,
        },
    }


@router.post("/{id}/notes")
async def add_merchant_note(
    id: str,
    body: MerchantNoteIn,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Issue).where(Issue.id == id))
    issue = res.scalar_one_or_none()
    if not issue:
        api_error(404, "REFUND_REQUEST_NOT_FOUND", "Refund request not found.")

    note = IssueNote(id=str(uuid.uuid4()), issue_id=id, note=body.note)
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return {"success": True, "note": {"id": note.id, "note": note.note, "createdAt": note.created_at.isoformat()}}

