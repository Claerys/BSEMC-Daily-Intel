"""Watchlists, recipients, subscriptions, digests and deliveries (ADR-0007)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class Watchlist(Base):
    __tablename__ = "watchlist"

    id: Mapped[int] = pk()
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = created()


class WatchlistItem(Base):
    __tablename__ = "watchlist_item"
    __table_args__ = (UniqueConstraint("watchlist_id", "security_id", name="uq_watchlist_item"),)

    id: Mapped[int] = pk()
    watchlist_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("watchlist.id", ondelete="CASCADE"), index=True
    )
    security_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("security.id"))
    weight: Mapped[float | None] = mapped_column(Float)
    role: Mapped[str] = mapped_column(String(12), server_default="holding")  # holding|watch|benchmark
    added_at: Mapped[datetime] = created()
    removed_at: Mapped[datetime | None]


class Recipient(Base):
    __tablename__ = "recipient"

    id: Mapped[int] = pk()
    email: Mapped[str] = mapped_column(String(300), unique=True)
    name: Mapped[str | None] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class Subscription(Base):
    __tablename__ = "subscription"
    __table_args__ = (UniqueConstraint("recipient_id", "watchlist_id", "cadence", name="uq_subscription"),)

    id: Mapped[int] = pk()
    recipient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("recipient.id", ondelete="CASCADE"))
    watchlist_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("watchlist.id", ondelete="CASCADE"))
    cadence: Mapped[str] = mapped_column(String(10))  # daily|weekly
    send_time: Mapped[str] = mapped_column(String(5))  # HH:MM local
    weekday: Mapped[int | None] = mapped_column(Integer)  # 0=Mon, weekly only
    timezone: Mapped[str] = mapped_column(String(60))
    active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class Digest(Base):
    """One digest per watchlist and period; every recipient of that period gets the same frozen content."""

    __tablename__ = "digest"
    __table_args__ = (UniqueConstraint("watchlist_id", "cadence", "period_key", name="uq_digest_period"),)

    id: Mapped[int] = pk()
    watchlist_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("watchlist.id", ondelete="CASCADE"))
    cadence: Mapped[str] = mapped_column(String(10))
    period_key: Mapped[str] = mapped_column(String(40))
    window_start: Mapped[datetime]
    window_end: Mapped[datetime]
    profile_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("scoring_profile.id"))
    status: Mapped[str] = mapped_column(String(12))  # assembled|approved|sent|preview|expired
    day_kind: Mapped[str] = mapped_column(String(8))  # quiet|normal|busy
    subject: Mapped[str] = mapped_column(Text)
    html: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    approved_by: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class DigestItem(Base):
    __tablename__ = "digest_item"

    id: Mapped[int] = pk()
    digest_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("digest.id", ondelete="CASCADE"), index=True
    )
    event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("event.id"))
    section: Mapped[str] = mapped_column(String(20))
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)  # frozen text, links, badges as sent


class Delivery(Base):
    __tablename__ = "delivery"
    __table_args__ = (UniqueConstraint("digest_id", "recipient_id", name="uq_delivery"),)

    id: Mapped[int] = pk()
    digest_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("digest.id", ondelete="CASCADE"))
    recipient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("recipient.id"))
    transport: Mapped[str] = mapped_column(String(12))  # smtp|outbox
    message_id: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(12))
    error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None]
