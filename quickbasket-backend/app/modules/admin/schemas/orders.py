from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

OrderStatus = Literal["placed", "pending", "confirmed", "accepted", "processing", "preparing", "ready", "shipped", "out_for_delivery", "delivered", "cancelled", "refunded"]
InterventionAction = Literal["investigate", "cancel_review", "refund_review"]

class Pagination(BaseModel):
    page: int
    page_size: int
    total_records: int
    total_pages: int

class OrderListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    order_number: str
    customer_id: str
    store_id: str | None = None
    status: str | None = None
    created_at: datetime | None = None
    total: Decimal | None = None
    subtotal: Decimal | None = None
    delivery_fee: Decimal | None = None
    discount: Decimal | None = None
    payment_method: str | None = None

class OrderListResponse(BaseModel):
    message: str = "Orders retrieved successfully"
    data: list[OrderListItem]
    items: list[dict[str, Any]]
    pagination: Pagination

class OrderItemResponse(BaseModel):
    id: str | int | None = None
    product_id: str | int | None = None
    product_name: str | None = None
    name: str | None = None
    sku: str | None = None
    quantity: int | float | None = None
    unit_price: Decimal | None = None
    price: Decimal | None = None
    total_price: Decimal | None = None
    subtotal: Decimal | None = None
    product_snapshot: dict | None = None

class OrderTimelineItem(BaseModel):
    previous_status: str | None = None
    new_status: str | None = None
    status: str | None = None
    changed_by: str | int | None = None
    change_reason: str | None = None
    changed_at: datetime | None = None
    created_at: datetime | None = None

class OrderTimelineResponse(BaseModel):
    message: str = "Order timeline retrieved successfully"
    data: list[OrderTimelineItem]

class OrderInterventionRequest(BaseModel):
    action: InterventionAction
    reason: str = Field(min_length=8)
    amount: Decimal | None = None

class OrderInterventionResponse(BaseModel):
    intervention_id: int
    order_id: str
    action: str
    reason: str
    amount: Decimal | None = None
    admin_id: int
    created_at: datetime

class OrderStatusUpdateRequest(BaseModel):
    status: OrderStatus
    reason: str | None = None

class OrderDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    order_number: str
    customer_id: str
    store_id: str | None = None
    status: str | None = None
    created_at: datetime | None = None
    total: Decimal | None = None
    subtotal: Decimal | None = None
    delivery_fee: Decimal | None = None
    discount: Decimal | None = None
    coupon_code: str | None = None
    currency: str | None = None
    items_snapshot: Any = None
    delivery_address_snapshot: Any = None
    payment_session_id: str | None = None
    payment_method: str | None = None
    status_history: Any = None
    cancellable_until: datetime | None = None
    tracking_available: bool | None = None
    delivery_instructions: Any = None
    tip_amount: Decimal | None = None
    rated: bool | None = None
    partner_id: str | None = None
    partner_snapshot: Any = None
    is_demo: bool | None = None

class OrderDetailResponseWrapper(BaseModel):
    message: str = "Order details retrieved successfully"
    data: OrderDetailResponse

class OrderInterventionResponseWrapper(BaseModel):
    message: str
    data: dict
