"""Members of the emerging-markets universe, from a free index-fund holdings file (club scope 3.2)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, Date, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class UniverseMember(Base):
    __tablename__ = "universe_member"
    __table_args__ = (UniqueConstraint("source", "local_code", "currency", name="uq_universe_member"),)

    id: Mapped[int] = pk()
    source: Mapped[str] = mapped_column(String(20))  # spem: S&P Emerging BMI, via the SPDR SPEM fund
    as_of: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(300))
    local_code: Mapped[str] = mapped_column(String(30))
    currency: Mapped[str] = mapped_column(String(3))
    country: Mapped[str | None] = mapped_column(String(2))
    index_weight: Mapped[float] = mapped_column(Float)  # percent of the fund
    yahoo_symbol: Mapped[str | None] = mapped_column(String(30))
    symbol_status: Mapped[str] = mapped_column(String(12), server_default="pending")  # pending|ok|missing
    security_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("security.id", ondelete="SET NULL")
    )
    sector: Mapped[str | None] = mapped_column(String(80))
    industry: Mapped[str | None] = mapped_column(String(120))
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    metrics_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()
