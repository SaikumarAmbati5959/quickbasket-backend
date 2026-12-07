from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, DateTime, Index, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.modules.admin.database import Base

class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_customer_id", "customer_id"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    order_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    customer_id: Mapped[str] = mapped_column(String, nullable=False)
    store_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=True)
    total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    delivery_fee: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    discount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    coupon_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), server_default=text("'INR'"), nullable=True)
    items_snapshot: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    delivery_address_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    payment_session_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status_history: Mapped[list | dict | None] = mapped_column(JSON, nullable=True)
    cancellable_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tracking_available: Mapped[bool | None] = mapped_column(Boolean, server_default=text("false"), nullable=True)
    delivery_instructions: Mapped[dict | list | str | None] = mapped_column(JSON, nullable=True)
    tip_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), server_default=text("0"), nullable=True)
    rated: Mapped[bool | None] = mapped_column(Boolean, server_default=text("false"), nullable=True)
    partner_id: Mapped[str | None] = mapped_column(String, nullable=True)
    partner_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_demo: Mapped[bool | None] = mapped_column(Boolean, server_default=text("false"), nullable=True)
