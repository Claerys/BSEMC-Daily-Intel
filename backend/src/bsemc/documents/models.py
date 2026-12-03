"""Documents (versioned, with all three timestamps), embeddings and entity mentions."""

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import pk

EMBED_DIM = 1024  # bge-m3


class Document(Base):
    __tablename__ = "document"
    __table_args__ = (
        UniqueConstraint("source_id", "canonical_url", "content_hash", name="uq_document_version"),
        Index("ix_document_first_seen", "first_seen_at"),
        Index("ix_document_published", "published_at"),
    )

    id: Mapped[int] = pk()
    source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("source.id"), index=True)
    fetch_run_id: Mapped[int | None] = mapped_column(BigInteger)
    url: Mapped[str] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text)
    publisher_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("publisher.id"), index=True)
    origin_publisher: Mapped[str | None] = mapped_column(
        String(200)
    )  # wire origin after syndication detection
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    doc_type: Mapped[str | None] = mapped_column(String(40))  # news|filing|press_release|statement
    published_at: Mapped[datetime | None]
    published_precision: Mapped[str] = mapped_column(String(8), server_default="minute")
    first_seen_at: Mapped[datetime]
    retrieved_at: Mapped[datetime]
    content_hash: Mapped[str] = mapped_column(String(64))
    title_minhash: Mapped[bytes | None] = mapped_column(LargeBinary)
    raw_blob_key: Mapped[str | None] = mapped_column(String(80))
    version_no: Mapped[int] = mapped_column(Integer, server_default="1")
    previous_version_id: Mapped[int | None] = mapped_column(BigInteger)
    stage: Mapped[str] = mapped_column(String(16), server_default="new")  # new|resolved|clustered|skipped
    flags: Mapped[str | None] = mapped_column(String(200))


class DocumentEmbedding(Base):
    __tablename__ = "document_embedding"
    __table_args__ = (
        Index(
            "ix_document_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    model: Mapped[str] = mapped_column(String(60))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBED_DIM))


class Mention(Base):
    __tablename__ = "mention"
    __table_args__ = (UniqueConstraint("document_id", "entity_id", "start", name="uq_mention"),)

    id: Mapped[int] = pk()
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"), index=True)
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
    surface: Mapped[str] = mapped_column(String(300))
    in_title: Mapped[bool] = mapped_column(server_default="false")
    method: Mapped[str] = mapped_column(String(12), server_default="alias")
    confidence: Mapped[float] = mapped_column(Float)
