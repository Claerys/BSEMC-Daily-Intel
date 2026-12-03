"""Gold events, feedback labels and evaluation runs (docs/09-evaluation.md)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class GoldEvent(Base):
    __tablename__ = "gold_event"

    id: Mapped[int] = pk()
    dataset: Mapped[str] = mapped_column(String(60), index=True)
    key: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text)
    entity_slugs: Mapped[list[str]] = mapped_column(JSONB)
    occurred_at: Mapped[datetime]
    primary_url: Mapped[str | None] = mapped_column(Text)
    materiality: Mapped[str] = mapped_column(String(8))  # high|medium|low
    labelled_by: Mapped[str] = mapped_column(String(60))
    match_terms: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = pk()
    event_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("event.id", ondelete="SET NULL"))
    digest_item_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("digest_item.id", ondelete="SET NULL")
    )
    label: Mapped[str] = mapped_column(String(16))  # useful|irrelevant|duplicate|misinterpreted|missed
    labelled_by: Mapped[str] = mapped_column(String(60))
    note: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class EvalRun(Base):
    __tablename__ = "eval_run"

    id: Mapped[int] = pk()
    dataset: Mapped[str] = mapped_column(String(60))
    profile_id: Mapped[int | None] = mapped_column(BigInteger)
    code_version: Mapped[str | None] = mapped_column(String(40))
    window_start: Mapped[datetime]
    window_end: Mapped[datetime]
    fidelity: Mapped[str] = mapped_column(String(8))  # live|backfill
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()
