
from sqlalchemy import Boolean, ForeignKey, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modules.admin.database import Base


class CustomerAddress(Base):
    __tablename__ = "addresses"

    id: Mapped[str] = mapped_column(
        String, primary_key=True
    )

    customer_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
    )

    label: Mapped[str | None] = mapped_column(String(10))
    recipient: Mapped[str | None] = mapped_column(String(60))
    phone: Mapped[str | None] = mapped_column(String(10))
    line1: Mapped[str | None] = mapped_column(String(255))
    line2: Mapped[str | None] = mapped_column(String(255))
    landmark: Mapped[str | None] = mapped_column(String(120))
    city: Mapped[str | None] = mapped_column(String(80))
    state: Mapped[str | None] = mapped_column(String(80))
    postal_code: Mapped[str | None] = mapped_column(String(6))
    lat: Mapped[float | None] = mapped_column(Numeric(10, 7))
    lng: Mapped[float | None] = mapped_column(Numeric(10, 7))
    place_id: Mapped[str | None] = mapped_column(String(255))

    is_default: Mapped[bool | None] = mapped_column(
        Boolean, server_default=text("false"), nullable=True
    )

    customer = relationship(
        "Customer",
        back_populates="addresses",
    )
