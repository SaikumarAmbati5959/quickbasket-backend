
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def to_camel(string: str) -> str:
    parts = string.split("_")
    return parts[0] + "".join(
        word.capitalize() for word in parts[1:]
    )


class AuditEventBase(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        alias_generator=to_camel,
        populate_by_name=True,
    )


class AuditEventPagination(AuditEventBase):
    page: int
    page_size: int
    total_records: int
    total_pages: int


# Create audit event request
class AuditEventCreateRequest(AuditEventBase):
    action: str = Field(min_length=1, max_length=100)
    module: str = Field(min_length=1, max_length=100)
    target_id: str | None = Field(default=None, max_length=100)
    summary: str = Field(min_length=1, max_length=5000)
    metadata: dict[str, Any] | None = None


# Audit event response
class AuditEventResponse(AuditEventBase):
    id: int
    admin_user_id: int
    admin_name: str
    action: str
    module: str
    target_id: str | None = None
    summary: str
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime

    metadata: dict[str, Any] | None = Field(
        default=None,
        validation_alias="event_metadata",
    )


class AuditEventListResponse(AuditEventBase):
    message: str = "Audit events retrieved successfully"
    data: list[AuditEventResponse]
    pagination: AuditEventPagination


class AuditEventDetailResponse(AuditEventBase):
    message: str = "Audit event retrieved successfully"
    data: AuditEventResponse


class UserAuditHistoryResponse(AuditEventBase):
    message: str = "User audit history retrieved successfully"
    data: list[AuditEventResponse]
    pagination: AuditEventPagination


class AuditEventStatisticsResponse(AuditEventBase):
    message: str = "Audit statistics retrieved successfully"
    data: dict[str, Any]


class AuditEventCreateResponse(AuditEventBase):
    message: str = "Audit event recorded successfully"
    data: AuditEventResponse
