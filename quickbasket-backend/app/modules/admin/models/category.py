
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


class Category(Base):
    __tablename__ = "categories"

    __table_args__ = (
        UniqueConstraint(
            "merchant_id",
            "category_id",
            name="uq_categories_merchant_category",
        ),
    )

    category_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )
    merchant_id: Mapped[int] = mapped_column(
        ForeignKey("merchants.merchant_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.category_id"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    merchant = relationship(
        "Merchant",
        back_populates="categories",
    )

    products = relationship(
    "Product",
    back_populates="category",
    primaryjoin=(
        "and_("
        "Product.merchant_id == Category.merchant_id, "
        "foreign(Product.category_id) == Category.category_id"
        ")"
    ),
)

    parent = relationship(
        "Category",
        remote_side="Category.category_id",
        back_populates="children",
    )

    children = relationship(
        "Category",
        back_populates="parent",
    )
