"""Versioned scoring profiles and per (event, watchlist, profile) scores (ADR-0009)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class ScoringProfile(Base):
    __tablename__ = "scoring_profile"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_scoring_profile_name_version"),)

    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(60))
    version: Mapped[int] = mapped_column(Integer)
    weights: Mapped[dict[str, float]] = mapped_column(JSONB)
    gates: Mapped[dict[str, float]] = mapped_column(JSONB)
    thresholds: Mapped[dict[str, float]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10))  # draft|shadow|active|retired
    notes: Mapped[str | None] = mapped_column(Text)
    eval_run_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created()


class EventScore(Base):
    __tablename__ = "event_score"
    __table_args__ = (UniqueConstraint("event_id", "watchlist_id", "profile_id", name="uq_event_score"),)

    id: Mapped[int] = pk()
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event.id", ondelete="CASCADE"), index=True)
    watchlist_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("watchlist.id", ondelete="CASCADE"), index=True
    )
    profile_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("scoring_profile.id"))
    relevance: Mapped[float] = mapped_column(Float)
    materiality: Mapped[float] = mapped_column(Float)
    novelty: Mapped[float] = mapped_column(Float)
    evidence_quality: Mapped[float] = mapped_column(Float)
    source_credibility: Mapped[float] = mapped_column(Float)
    urgency: Mapped[float] = mapped_column(Float)
    momentum: Mapped[float] = mapped_column(Float)
    confirmation: Mapped[float] = mapped_column(Float)
    overall: Mapped[float] = mapped_column(Float)
    passed_gates: Mapped[bool] = mapped_column(Boolean)
    section: Mapped[str] = mapped_column(String(20))  # holdings|macro|opportunities
    explanation: Mapped[dict[str, Any]] = mapped_column(JSONB)
    computed_at: Mapped[datetime] = created()
