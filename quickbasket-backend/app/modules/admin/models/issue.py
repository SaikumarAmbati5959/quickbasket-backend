
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class Issue(Base):
    __tablename__ = "issues"

    __table_args__ = (
        Index("ix_issues_order_id", "order_id"),
        Index("ix_issues_customer_id", "customer_id"),
        Index("ix_issues_merchant_id", "merchant_id"),
        Index("ix_issues_status", "status"),
        Index("ix_issues_created_at", "created_at"),
    )

    issue_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    issue_number: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
        index=True,
    )

    order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    customer_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    merchant_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    issue_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="open",
        nullable=False,
    )

    merchant_decision: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    is_high_value: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    is_duplicate: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    is_repeated_complaint: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    evidence_photos: Mapped[list | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    is_escalated: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    decisions = relationship(
        "IssueDecision",
        back_populates="issue",
        cascade="all, delete-orphan",
        order_by="IssueDecision.created_at",
    )

    notes = relationship(
        "IssueNote",
        back_populates="issue",
        cascade="all, delete-orphan",
        order_by="IssueNote.created_at",
    )

    history = relationship(
        "IssueHistory",
        back_populates="issue",
        cascade="all, delete-orphan",
        order_by="IssueHistory.created_at",
    )
