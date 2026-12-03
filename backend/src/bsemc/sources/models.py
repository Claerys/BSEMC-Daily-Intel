"""Source registry and fetch runs."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class Source(Base):
    __tablename__ = "source"

    id: Mapped[int] = pk()
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(
        String(30)
    )  # exchange|regulator|central_bank|company_ir|news_search|search|...
    fetcher: Mapped[str] = mapped_column(String(40))  # google_news|edgar|rss|searxng
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    schedule_minutes: Mapped[int] = mapped_column(Integer, server_default="60")
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true")
    terms_note: Mapped[str | None] = mapped_column(Text)
    last_fetch_at: Mapped[datetime | None]


class Publisher(Base):
    """An outlet, keyed by domain. Role and tier drive credibility (ADR-0011)."""

    __tablename__ = "publisher"

    id: Mapped[int] = pk()
    domain: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(
        String(12), server_default="citation"
    )  # primary|citation|screening|unknown
    tier: Mapped[int] = mapped_column(SmallInteger, server_default="4")
    country: Mapped[str | None] = mapped_column(String(2))
    curated: Mapped[bool] = mapped_column(Boolean, server_default="false")


class FetchRun(Base):
    __tablename__ = "fetch_run"

    id: Mapped[int] = pk()
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("source.id"), index=True)
    started_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(12), server_default="running")
    fetched: Mapped[int] = mapped_column(Integer, server_default="0")
    new: Mapped[int] = mapped_column(Integer, server_default="0")
    errors: Mapped[int] = mapped_column(Integer, server_default="0")
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
