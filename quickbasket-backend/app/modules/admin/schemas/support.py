
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------
# Common pagination
# ---------------------------------------------------------

class SupportPagination(BaseModel):
    page: int
    page_size: int
    total_records: int
    total_pages: int


# ---------------------------------------------------------
# Ticket creation
# ---------------------------------------------------------

class SupportTicketCreateRequest(BaseModel):
    customer_id: int = Field(gt=0)
    order_id: int | None = Field(default=None, gt=0)
    subject: str = Field(min_length=3, max_length=255)
    category: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1)
    priority: str = Field(default="medium")


# ---------------------------------------------------------
# Ticket update
# PATCH /support/tickets/{ticket_id}
# ---------------------------------------------------------

class SupportTicketUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: str | None = None

    resolution_note: str | None = Field(
        default=None,
        alias="resolutionNote",
    )

    priority: str | None = None

    assignee: str | None = None


# ---------------------------------------------------------
# Ticket assignment
# ---------------------------------------------------------

class SupportTicketAssignRequest(BaseModel):
    assignee: int = Field(gt=0)


# ---------------------------------------------------------
# Internal administrative note
# ---------------------------------------------------------

class SupportNoteCreateRequest(BaseModel):
    comment: str = Field(min_length=1)


# ---------------------------------------------------------
# Comment response
# ---------------------------------------------------------

class SupportCommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    comment_id: int
    ticket_id: int
    comment: str
    is_internal: bool
    created_by: int | None = None
    created_at: datetime


# ---------------------------------------------------------
# Ticket history response
# ---------------------------------------------------------

class SupportHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    history_id: int
    ticket_id: int
    previous_status: str | None = None
    new_status: str | None = None
    previous_assignee: int | None = None
    new_assignee: int | None = None
    action: str
    description: str | None = None
    performed_by: int
    created_at: datetime


# ---------------------------------------------------------
# Ticket list item
# ---------------------------------------------------------

class SupportTicketListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticket_id: int
    ticket_number: str
    customer_id: int
    order_id: int | None = None
    subject: str
    category: str
    description: str
    status: str
    priority: str
    assignee_id: int | None = None
    resolution_note: str | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


# ---------------------------------------------------------
# Ticket list response
# ---------------------------------------------------------

class SupportTicketListResponse(BaseModel):
    message: str = "Support tickets retrieved successfully"
    data: list[SupportTicketListItem]
    pagination: SupportPagination


# ---------------------------------------------------------
# Ticket details
# ---------------------------------------------------------

class SupportTicketDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticket_id: int
    ticket_number: str
    customer_id: int
    order_id: int | None = None
    subject: str
    category: str
    description: str
    status: str
    priority: str
    assignee_id: int | None = None
    resolution_note: str | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None

    comments: list[SupportCommentResponse] = Field(
        default_factory=list
    )

    history: list[SupportHistoryResponse] = Field(
        default_factory=list
    )


class SupportTicketDetailResponse(BaseModel):
    message: str = "Support ticket details retrieved successfully"
    data: SupportTicketDetail


# ---------------------------------------------------------
# Comment list response
# ---------------------------------------------------------

class SupportCommentsResponse(BaseModel):
    message: str = "Support comments retrieved successfully"
    data: list[SupportCommentResponse]


# ---------------------------------------------------------
# Statistics response
# ---------------------------------------------------------

class SupportStatisticsResponse(BaseModel):
    message: str = "Support statistics retrieved successfully"
    data: dict[str, Any]
