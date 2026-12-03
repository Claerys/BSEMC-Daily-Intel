"""Claims (quote-anchored) and facts (verified status). See docs/07-evidence-verification.md."""

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class Claim(Base):
    __tablename__ = "claim"

    id: Mapped[int] = pk()
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event.id", ondelete="CASCADE"), index=True)
    subject_entity_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("entity.id"))
    subject_text: Mapped[str] = mapped_column(String(300))
    predicate: Mapped[str] = mapped_column(String(60))
    object_text: Mapped[str | None] = mapped_column(Text)
    value: Mapped[float | None] = mapped_column(Numeric(24, 6))
    unit: Mapped[str | None] = mapped_column(String(30))
    period: Mapped[str | None] = mapped_column(String(40))
    quote: Mapped[str] = mapped_column(Text)
    quote_start: Mapped[int] = mapped_column(Integer)
    quote_end: Mapped[int] = mapped_column(Integer)
    extractor: Mapped[str] = mapped_column(String(10))  # rule|llm
    llm_call_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created()


class Fact(Base):
    __tablename__ = "fact"

    id: Mapped[int] = pk()
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event.id", ondelete="CASCADE"), index=True)
    statement: Mapped[str] = mapped_column(Text)
    predicate: Mapped[str] = mapped_column(String(60))
    value: Mapped[float | None] = mapped_column(Numeric(24, 6))
    unit: Mapped[str | None] = mapped_column(String(30))
    period: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(
        String(20)
    )  # primary_confirmed|well_sourced|unverified|disputed|retracted
    status_reason: Mapped[str] = mapped_column(Text)
    support_count: Mapped[int] = mapped_column(Integer, server_default="0")
    verified_at: Mapped[datetime] = created()


class FactClaim(Base):
    __tablename__ = "fact_claim"
    __table_args__ = (UniqueConstraint("fact_id", "claim_id", name="uq_fact_claim"),)

    id: Mapped[int] = pk()
    fact_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("fact.id", ondelete="CASCADE"), index=True)
    claim_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("claim.id", ondelete="CASCADE"))
    stance: Mapped[str] = mapped_column(String(12))  # supports|contradicts
