
from datetime import datetime
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


def to_camel(string: str) -> str:
    parts = string.split("_")
    return parts[0] + "".join(
        word.capitalize() for word in parts[1:]
    )


class NotificationBase(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        alias_generator=to_camel,
        populate_by_name=True,
    )


class NotificationPagination(NotificationBase):
    page: int
    page_size: int
    total_records: int
    total_pages: int


class NotificationReadRequest(NotificationBase):
    # IDs are strings as specified in the frontend contract.
    ids: list[str] = Field(default_factory=list)
    all: bool = False

    @model_validator(mode="after")
    def validate_read_request(self):
        if not self.all and not self.ids:
            raise ValueError(
                "Provide notification IDs or set all to true"
            )

        if self.all and self.ids:
            raise ValueError(
                "Provide either IDs or all=true, not both"
            )

        for notification_id in self.ids:
            if not notification_id.isdigit() or int(notification_id) <= 0:
                raise ValueError(
                    "Notification IDs must be positive numeric strings"
                )

        return self


class NotificationResponse(NotificationBase):
    notification_id: int
    title: str
    message: str
    notification_type: str
    recipient_id: int | None = None
    target_url: str | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(NotificationBase):
    message: str = "Notifications retrieved successfully"
    data: list[NotificationResponse]
    pagination: NotificationPagination


class NotificationDetailResponse(NotificationBase):
    message: str = "Notification details retrieved successfully"
    data: NotificationResponse


class NotificationReadResponse(NotificationBase):
    message: str
    data: dict[str, Any]


class NotificationUnreadCountResponse(NotificationBase):
    message: str = "Unread notification count retrieved successfully"
    data: dict[str, int]
