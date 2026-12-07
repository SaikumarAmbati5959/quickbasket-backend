
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


class Merchant(Base):
    __tablename__ = "merchants"

    merchant_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, index=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    merchant_code: Mapped[str] = mapped_column(
        String(30), unique=True, nullable=False, index=True
    )

    business_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    owner_name: Mapped[str] = mapped_column(
        String(150), nullable=False
    )

    city: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    user = relationship(
        "User", back_populates="merchant_profile"
    )

    categories = relationship(
        "Category", back_populates="merchant"
    )

    products = relationship(
        "Product", back_populates="merchant"
    )
