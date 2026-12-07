
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class RiderComplaint(Base):
    __tablename__ = "rider_complaints"

    __table_args__ = (
        Index("ix_rider_complaints_rider_id", "rider_id"),
        Index("ix_rider_complaints_status", "status"),
        Index("ix_rider_complaints_created_at", "created_at"),
    )

    complaint_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )

    complaint_number: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )

    complaint_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="rider"
    )

    rider_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("riders.rider_id", ondelete="RESTRICT"),
        nullable=False,
    )

    order_id: Mapped[str | None] = mapped_column(
        String,
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )

    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Pending"
    )

    evidence: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    resolution_action: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    history = relationship(
        "RiderComplaintHistory",
        back_populates="complaint",
        cascade="all, delete-orphan",
        order_by="RiderComplaintHistory.created_at",
    )


class RiderComplaintHistory(Base):
    __tablename__ = "rider_complaint_history"

    __table_args__ = (
        Index("ix_rider_complaint_history_complaint_id", "complaint_id"),
        Index("ix_rider_complaint_history_created_at", "created_at"),
    )

    history_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )

    complaint_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("rider_complaints.complaint_id", ondelete="CASCADE"),
        nullable=False,
    )

    action: Mapped[str] = mapped_column(String(255), nullable=False)

    actor_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
    )

    actor_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    reason: Mapped[str] = mapped_column(Text, nullable=False)

    previous_rider_status: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )

    new_rider_status: Mapped[str | None] = mapped_column(
        String(30), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    complaint = relationship(
        "RiderComplaint",
        back_populates="history",
    )
