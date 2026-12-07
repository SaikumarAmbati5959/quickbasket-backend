
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Numeric,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class IssueDecision(Base):
    __tablename__ = "issue_decisions"

    __table_args__ = (
        Index("ix_issue_decisions_issue_id", "issue_id"),
    )

    decision_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    issue_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("issues.issue_id", ondelete="CASCADE"),
        nullable=False,
    )

    decision_by: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    decision: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    amount: Mapped[float | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    decided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    issue = relationship(
        "Issue",
        back_populates="decisions",
    )
