
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


class Product(Base):
    __tablename__ = "products"

    __table_args__ = (
        UniqueConstraint(
            "merchant_id",
            "sku",
            name="uq_products_merchant_sku"
        ),
        ForeignKeyConstraint(
            ["merchant_id", "category_id"],
            ["categories.merchant_id", "categories.category_id"],
            name="fk_products_merchant_category"
        ),
    )

    product_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )
    merchant_id: Mapped[int] = mapped_column(
        ForeignKey("merchants.merchant_id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    category_id: Mapped[int] = mapped_column(
        Integer, nullable=False, index=True
    )
    product_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    description: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    sku: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False
    )
    unit: Mapped[str] = mapped_column(
        String(30), default="piece", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    merchant = relationship(
    "Merchant",
    back_populates="products",
)
    category = relationship(
    "Category",
    back_populates="products",
    primaryjoin=(
        "and_("
        "Product.merchant_id == Category.merchant_id, "
        "foreign(Product.category_id) == Category.category_id"
        ")"
    ),
)