from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class OrderItem(Base):
    __tablename__ = "order_items"

    __table_args__ = (
        Index("ix_order_items_fulfillment_id", "fulfillment_id"),
        Index("ix_order_items_product_id", "product_id"),
    )

    order_item_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    fulfillment_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("order_fulfillments.fulfillment_id", ondelete="CASCADE"),
        nullable=False,
    )

    # External product ID. No local product foreign key.
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    product_name: Mapped[str] = mapped_column(
        String(250),
        nullable=False,
    )

    product_sku: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    total_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    product_snapshot: Mapped[dict | None] = mapped_column(
    JSONB,
    nullable=True,
)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    fulfillment = relationship(
        "OrderFulfillment",
        back_populates="items",
    )