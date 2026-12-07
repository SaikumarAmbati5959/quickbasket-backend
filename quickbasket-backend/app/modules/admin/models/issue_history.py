
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class IssueHistory(Base):
    __tablename__ = "issue_history"

    __table_args__ = (
        Index("ix_issue_history_issue_id", "issue_id"),
        Index("ix_issue_history_created_at", "created_at"),
    )

    history_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    issue_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("issues.issue_id", ondelete="CASCADE"),
        nullable=False,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    new_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    action: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    performed_by: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    issue = relationship(
        "Issue",
        back_populates="history",
    )
