
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# Common pagination response
class IssuePagination(BaseModel):
    page: int
    page_size: int
    total_records: int
    total_pages: int


# Issue list item
class IssueListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    issue_id: int
    issue_number: str
    order_id: int | None = None
    customer_id: int
    merchant_id: int | None = None
    issue_type: str
    description: str
    status: str
    merchant_decision: str | None = None
    is_high_value: bool
    is_duplicate: bool
    is_repeated_complaint: bool
    is_escalated: bool
    created_at: datetime
    updated_at: datetime


class IssueListResponse(BaseModel):
    message: str = "Issues retrieved successfully"
    data: list[IssueListItem]
    # `items` is included for the Admin Web shared listItems() helper.
    items: list[IssueListItem] = Field(default_factory=list)
    pagination: IssuePagination


# Issue decision response
class IssueDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision_id: int
    issue_id: int
    decision_by: str
    decision: str
    reason: str | None = None
    amount: Decimal | None = None
    decided_by_user_id: int | None = None
    created_at: datetime


# Issue note response
class IssueNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    note_id: int
    issue_id: int
    note: str
    created_by: int
    created_at: datetime


# Issue history response
class IssueHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    history_id: int
    issue_id: int
    previous_status: str | None = None
    new_status: str | None = None
    action: str
    description: str | None = None
    performed_by: int
    created_at: datetime


# Complete issue details
class IssueDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    issue_id: int
    issue_number: str
    order_id: int | None = None
    customer_id: int
    merchant_id: int | None = None
    issue_type: str
    description: str
    status: str
    merchant_decision: str | None = None

    is_high_value: bool
    is_duplicate: bool
    is_repeated_complaint: bool
    is_escalated: bool

    evidence_photos: list[Any] | None = None

    created_at: datetime
    updated_at: datetime

    decisions: list[IssueDecisionResponse] = Field(
        default_factory=list
    )
    notes: list[IssueNoteResponse] = Field(
        default_factory=list
    )
    history: list[IssueHistoryResponse] = Field(
        default_factory=list
    )


class IssueDetailResponseWrapper(BaseModel):
    message: str = "Issue details retrieved successfully"
    data: IssueDetailResponse


# Direct admin decision request
class IssueDecisionRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    decision: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    amount: Decimal | None = Field(default=None, gt=0, alias="approvedAmount")

    @field_validator("decision")
    @classmethod
    def validate_decision(cls, value):
        normalized = value.strip().lower()
        if normalized not in {"approved", "rejected"}:
            raise ValueError("decision must be Approved or Rejected")
        return normalized

    @model_validator(mode="after")
    def require_amount_for_approval(self):
        if self.decision == "approved" and self.amount is None:
            raise ValueError("amount is required for an Approved decision")
        if self.decision == "rejected" and self.amount is not None:
            raise ValueError("amount must not be supplied for a Rejected decision")
        return self


class IssueDecisionResponseWrapper(BaseModel):
    message: str = "Issue decision submitted successfully"
    data: IssueDecisionResponse


# Administrative override request
class IssueOverrideRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    decision: str = Field(min_length=1)
    reason: str = Field(min_length=8)
    amount: Decimal | None = Field(default=None, gt=0, alias="approvedAmount")

    @field_validator("decision")
    @classmethod
    def validate_decision(cls, value):
        normalized = value.strip().lower()
        if normalized not in {"approved", "rejected"}:
            raise ValueError("decision must be Approved or Rejected")
        return normalized

    @model_validator(mode="after")
    def require_amount_for_approval(self):
        if self.decision == "approved" and self.amount is None:
            raise ValueError("amount is required for an Approved decision")
        if self.decision == "rejected" and self.amount is not None:
            raise ValueError("amount must not be supplied for a Rejected decision")
        return self


class IssueOverrideResponseWrapper(BaseModel):
    message: str = "Issue decision overridden successfully"
    data: IssueDecisionResponse


# Escalation request
class IssueEscalationRequest(BaseModel):
    reason: str = Field(min_length=8)


# Issue status update request
class IssueStatusUpdateRequest(BaseModel):
    status: str = Field(min_length=1)
    reason: str | None = None


# Add investigation note request
class IssueNoteCreateRequest(BaseModel):
    note: str = Field(min_length=1)


class IssueNoteResponseWrapper(BaseModel):
    message: str = "Investigation note added successfully"
    data: IssueNoteResponse


# Issue history list response
class IssueHistoryListResponse(BaseModel):
    message: str = "Issue history retrieved successfully"
    data: list[IssueHistoryResponse]


# Issue statistics response
class IssueStatisticsResponse(BaseModel):
    message: str = "Issue statistics retrieved successfully"
    data: dict[str, Any]
