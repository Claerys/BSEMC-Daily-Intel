"""Events: what happened, with the documents that evidence it (ADR-0003)."""

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk
from ..documents.models import EMBED_DIM


class Event(Base):
    __tablename__ = "event"
    __table_args__ = (
        Index("ix_event_open", "status", "last_document_at"),
        Index(
            "ix_event_centroid_hnsw",
            "centroid",
            postgresql_using="hnsw",
            postgresql_ops={"centroid": "vector_cosine_ops"},
        ),
    )

    id: Mapped[int] = pk()
    event_type: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), server_default="open")  # open|closed|merged
    merged_into_id: Mapped[int | None] = mapped_column(BigInteger)
    follows_event_id: Mapped[int | None] = mapped_column(BigInteger)
    first_reported_at: Mapped[datetime]
    last_document_at: Mapped[datetime]
    first_seen_at: Mapped[datetime]
    centroid: Mapped[list[float] | None] = mapped_column(Vector(EMBED_DIM))
    document_count: Mapped[int] = mapped_column(Integer, server_default="0")
    independent_source_count: Mapped[int] = mapped_column(Integer, server_default="0")
    primary_source_present: Mapped[bool] = mapped_column(Boolean, server_default="false")
    best_tier: Mapped[int] = mapped_column(Integer, server_default="5")
    gated: Mapped[bool] = mapped_column(Boolean, server_default="false")
    analysed_fingerprint: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created()


class EventDocument(Base):
    __tablename__ = "event_document"

    event_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("event.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20))  # primary|independent|syndicated_copy|screening
    similarity: Mapped[float | None] = mapped_column(Float)
    linked_by: Mapped[str] = mapped_column(String(12))  # new|minhash|similarity|manual
    needs_review: Mapped[bool] = mapped_column(Boolean, server_default="false")
    linked_at: Mapped[datetime] = created()


class EventEntity(Base):
    __tablename__ = "event_entity"

    event_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("event.id", ondelete="CASCADE"), primary_key=True
    )
    entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(20), server_default="subject")
    weight: Mapped[float] = mapped_column(Float, server_default="1")


class EventMergeLog(Base):
    __tablename__ = "event_merge_log"

    id: Mapped[int] = pk()
    from_event_id: Mapped[int] = mapped_column(BigInteger)
    to_event_id: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = created()
