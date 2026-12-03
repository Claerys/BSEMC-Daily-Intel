"""Interpretations (cite fact IDs) and implications (cite an exposure path)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class Interpretation(Base):
    __tablename__ = "interpretation"

    id: Mapped[int] = pk()
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # company|industry|macro
    what_happened: Mapped[str] = mapped_column(Text)
    why_it_matters: Mapped[str | None] = mapped_column(Text)
    uncertainty: Mapped[str | None] = mapped_column(Text)
    cited_fact_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))
    method: Mapped[str] = mapped_column(String(12))  # llm|template
    llm_call_id: Mapped[int | None] = mapped_column(BigInteger)
    fingerprint: Mapped[str] = mapped_column(String(64))
    superseded: Mapped[bool] = mapped_column(server_default="false")
    created_at: Mapped[datetime] = created()


class Implication(Base):
    __tablename__ = "implication"

    id: Mapped[int] = pk()
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event.id", ondelete="CASCADE"), index=True)
    interpretation_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("interpretation.id", ondelete="CASCADE")
    )
    entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"))
    direction: Mapped[str] = mapped_column(String(10))  # positive|negative|mixed|unclear
    path: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)  # [{edge_id, from, to, channel, weight}]
    path_weight: Mapped[float] = mapped_column(Float)
    rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
