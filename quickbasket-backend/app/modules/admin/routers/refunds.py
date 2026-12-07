"""Administrative refund governance APIs.

This module stores platform refund policy and reports on recorded issue decisions.
It never calls a payment gateway or moves money. Merchant decisions remain the
primary ACCEPTED/REJECTED decision as required by the API requirements document.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.database import get_db
from app.modules.admin.models.issue import Issue
from app.modules.admin.models.issue_decision import IssueDecision
from app.modules.admin.models.platform_setting import PlatformSetting
from app.modules.admin.services.audit import record_admin_audit_event

router = APIRouter(tags=["Refund Governance"])
RULES_KEY = "refund_rules"


class RefundRulesPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    eligibleCategories: list[str] = Field(default_factory=list, max_length=100)
    refundWindowDays: int = Field(ge=0, le=365)
    maxRefundAmountPerOrder: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    highValueThreshold: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    autoApprovalLimit: Decimal = Field(ge=0, max_digits=12, decimal_places=2)

    @field_validator("eligibleCategories")
    @classmethod
    def clean_categories(cls, values):
        cleaned = [v.strip() for v in values if isinstance(v, str) and v.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("eligibleCategories must not contain duplicates")
        return cleaned


@router.get("/refund-rules")
def get_refund_rules(db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    setting = db.query(PlatformSetting).filter(PlatformSetting.setting_key == RULES_KEY).first()
    if not setting:
        # Do not silently promote preview/demo values to production policy.
        return {
            "message": "Refund rules have not been configured",
            "data": None,
            "configured": False,
        }
    return {"message": "Refund rules retrieved successfully", "data": setting.setting_value, "configured": True,
            "updatedAt": setting.updated_at}


@router.patch("/refund-rules")
def update_refund_rules(payload: RefundRulesPayload, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    values = payload.model_dump(mode="json")
    setting = db.query(PlatformSetting).filter(PlatformSetting.setting_key == RULES_KEY).first()
    now = datetime.now(timezone.utc)
    if setting:
        setting.setting_value = values
        setting.updated_by = current_admin.user_id
        setting.updated_at = now
    else:
        setting = PlatformSetting(setting_key=RULES_KEY, setting_value=values,
                                  description="Platform refund governance rules", updated_by=current_admin.user_id,
                                  created_at=now, updated_at=now)
        db.add(setting)
    record_admin_audit_event(db, current_admin.user_id, current_admin.name,
                             "refund_rules_updated", "refund_rules", RULES_KEY,
                             "Updated platform refund governance rules")
    try:
        db.commit()
        db.refresh(setting)
    except Exception:
        db.rollback()
        raise
    return {"message": "Refund rules updated successfully", "data": setting.setting_value,
            "configured": True, "updatedAt": setting.updated_at}


@router.get("/refund-analytics")
def get_refund_analytics(db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    total_cases = db.query(func.count(Issue.issue_id)).scalar() or 0
    escalated = db.query(func.count(Issue.issue_id)).filter(Issue.is_escalated.is_(True)).scalar() or 0
    high_value = db.query(func.count(Issue.issue_id)).filter(Issue.is_high_value.is_(True)).scalar() or 0
    duplicate = db.query(func.count(Issue.issue_id)).filter(Issue.is_duplicate.is_(True)).scalar() or 0
    repeated = db.query(func.count(Issue.issue_id)).filter(Issue.is_repeated_complaint.is_(True)).scalar() or 0

    admin_decisions = db.query(IssueDecision).filter(IssueDecision.decision_by.in_(["admin", "admin_override"]))
    approved_rows = admin_decisions.filter(func.upper(IssueDecision.decision) == "APPROVED").all()
    rejected_count = admin_decisions.filter(func.upper(IssueDecision.decision) == "REJECTED").count()
    approved_count = len(approved_rows)
    approved_total = sum((Decimal(str(row.amount or 0)) for row in approved_rows), Decimal("0.00"))

    pending = db.query(func.count(Issue.issue_id)).filter(
        ~Issue.issue_id.in_(db.query(IssueDecision.issue_id).filter(IssueDecision.decision_by.in_(["admin", "admin_override"])))
    ).scalar() or 0

    merchant_rows = db.query(Issue.merchant_id, func.count(Issue.issue_id)).filter(
        Issue.merchant_id.is_not(None)
    ).group_by(Issue.merchant_id).all()
    by_merchant = [{"merchantId": str(merchant_id), "merchant": str(merchant_id),
                    "cases": count, "totalRequested": None, "totalApproved": None}
                   for merchant_id, count in merchant_rows]

    return {"message": "Refund analytics retrieved successfully", "data": {
        "totalCases": total_cases, "pendingDecisions": pending,
        "approved": approved_count, "rejected": rejected_count,
        "escalated": escalated, "totalRefundValue": float(approved_total),
        "highValueCount": high_value, "duplicateCount": duplicate,
        "repeatedComplaintCount": repeated,
        # Payment-failure flags and requested refund amounts are not columns in
        # the current Issue model; report them as unavailable, not fabricated.
        "paymentFailureCount": None, "byMerchant": by_merchant,
    }, "limitations": ["Requested refund amounts and payment-failure flags are not stored in the current Admin issue schema.",
                        "Merchant display names require the Merchant Gateway integration.",
                        "Approved values are administrative decisions only; this endpoint does not indicate payment settlement."]}


# Read-only refund review records. These are administrative issue decisions,
# not payment-gateway transactions or settlement confirmations.
from math import ceil
from sqlalchemy.orm import joinedload


@router.get("/refunds")
def list_refund_review_records(
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="page must be >= 1 and page_size must be between 1 and 100")

    query = db.query(IssueDecision).options(joinedload(IssueDecision.issue)).filter(
        IssueDecision.decision_by.in_(["admin", "admin_override"])
    )
    if status:
        query = query.filter(func.lower(IssueDecision.decision) == status.strip().lower())

    total = query.count()
    decisions = query.order_by(IssueDecision.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size).all()

    items = [{
        "refund_id": row.decision_id,
        "issue_id": row.issue_id,
        "order_id": row.issue.order_id if row.issue else None,
        "customer_id": row.issue.customer_id if row.issue else None,
        "merchant_id": row.issue.merchant_id if row.issue else None,
        "decision": row.decision,
        "decision_by": row.decision_by,
        "reason": row.reason,
        "amount": str(row.amount) if row.amount is not None else None,
        "reviewed_by": row.decided_by_user_id,
        "created_at": row.created_at,
        "record_type": "administrative_refund_review",
        "settlement_status": "not_managed_by_admin_backend",
    } for row in decisions]

    return {
        "message": "Refund review records retrieved successfully",
        "data": items,
        "items": items,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": ceil(total / page_size) if total else 0,
        },
        "note": "These are administrative review decisions, not payment transactions or proof of settlement.",
    }


@router.get("/refunds/statistics")
def get_refund_review_statistics(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    admin_rows = db.query(IssueDecision).filter(
        IssueDecision.decision_by.in_(["admin", "admin_override"])
    ).all()
    approved = [row for row in admin_rows if str(row.decision).upper() == "APPROVED"]
    rejected = [row for row in admin_rows if str(row.decision).upper() == "REJECTED"]
    pending = db.query(func.count(Issue.issue_id)).filter(
        ~Issue.issue_id.in_(
            db.query(IssueDecision.issue_id).filter(
                IssueDecision.decision_by.in_(["admin", "admin_override"])
            )
        )
    ).scalar() or 0
    approved_total = sum((Decimal(str(row.amount or 0)) for row in approved), Decimal("0.00"))
    return {
        "message": "Refund review statistics retrieved successfully",
        "data": {
            "total_review_records": len(admin_rows),
            "pending_decisions": pending,
            "approved_decisions": len(approved),
            "rejected_decisions": len(rejected),
            "administratively_approved_amount": str(approved_total),
            "settlement_total": None,
        },
        "note": "Settlement totals are unavailable because payment movement is outside this backend's scope.",
    }


@router.get("/refunds/{refund_id}")
def get_refund_review_record(
    refund_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    row = db.query(IssueDecision).options(joinedload(IssueDecision.issue)).filter(
        IssueDecision.decision_id == refund_id,
        IssueDecision.decision_by.in_(["admin", "admin_override"]),
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Refund review record not found")
    return {
        "message": "Refund review record retrieved successfully",
        "data": {
            "refund_id": row.decision_id,
            "issue_id": row.issue_id,
            "order_id": row.issue.order_id if row.issue else None,
            "customer_id": row.issue.customer_id if row.issue else None,
            "merchant_id": row.issue.merchant_id if row.issue else None,
            "decision": row.decision,
            "decision_by": row.decision_by,
            "reason": row.reason,
            "amount": str(row.amount) if row.amount is not None else None,
            "reviewed_by": row.decided_by_user_id,
            "created_at": row.created_at,
            "record_type": "administrative_refund_review",
            "settlement_status": "not_managed_by_admin_backend",
        },
        "note": "This is an administrative review decision, not a payment transaction or proof of settlement.",
    }
