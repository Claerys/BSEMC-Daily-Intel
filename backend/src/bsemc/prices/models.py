"""Daily closes from free sources (club scope 2.2: daily performance)."""

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class PriceBar(Base):
    __tablename__ = "price_bar"
    __table_args__ = (UniqueConstraint("security_id", "day", name="uq_price_bar"),)

    id: Mapped[int] = pk()
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("security.id", ondelete="CASCADE"), index=True
    )
    day: Mapped[date] = mapped_column(Date)
    close: Mapped[float] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(3))
    source: Mapped[str] = mapped_column(String(20))
    retrieved_at: Mapped[datetime] = created()
