
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


def utc_now():
    return datetime.now(timezone.utc)


class NotificationRead(Base):
    __tablename__ = "notification_reads"

    __table_args__ = (
        UniqueConstraint(
            "notification_id",
            "admin_user_id",
            name="uq_notification_read_admin",
        ),
        Index(
            "ix_notification_reads_admin_user_id",
            "admin_user_id",
        ),
    )

    read_id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
    )

    notification_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("notifications.notification_id", ondelete="CASCADE"),
        nullable=False,
    )

    admin_user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )

    read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    notification = relationship(
        "Notification",
        back_populates="reads",
    )
