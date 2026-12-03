"""Knowledge model: entities, aliases, securities, exposures, fund holdings (bitemporal, ADR-0006).

v1 keeps relationships and exposures in one `exposure` table: a directed edge "holder is exposed
to target" with a channel (revenue, cost_input, customer, competitor, ownership, monetary_policy,
fund_holding, ...). Propagation walks edges from target back to holder.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base
from ..core.types import created, pk


class Entity(Base):
    __tablename__ = "entity"

    id: Mapped[int] = pk()
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(
        String(30)
    )  # company|fund|country|currency|commodity|industry|theme|regulator|person|group
    name: Mapped[str] = mapped_column(String(300))
    country_code: Mapped[str | None] = mapped_column(String(2))
    attrs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = created()


class EntityAlias(Base):
    __tablename__ = "entity_alias"
    __table_args__ = (
        UniqueConstraint("entity_id", "normalized", name="uq_entity_alias_entity_norm"),
        Index(
            "ix_entity_alias_trgm",
            "normalized",
            postgresql_using="gin",
            postgresql_ops={"normalized": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = pk()
    entity_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("entity.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(300))
    normalized: Mapped[str] = mapped_column(String(300), index=True)
    lang: Mapped[str | None] = mapped_column(String(10))
    alias_type: Mapped[str] = mapped_column(
        String(20), server_default="name"
    )  # name|ticker|abbrev|local_script
    # Ambiguous aliases count only with supporting context words nearby (see knowledge.matcher).
    requires_context: Mapped[list[str] | None] = mapped_column(JSONB)
    case_sensitive: Mapped[bool] = mapped_column(Boolean, server_default="false")


class Security(Base):
    __tablename__ = "security"
    __table_args__ = (UniqueConstraint("mic", "local_code", name="uq_security_mic_code"),)

    id: Mapped[int] = pk()
    issuer_entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # equity|etf|adr|pref|gdr
    name: Mapped[str] = mapped_column(String(300))
    mic: Mapped[str] = mapped_column(String(10))
    local_code: Mapped[str] = mapped_column(String(30))
    currency: Mapped[str | None] = mapped_column(String(3))
    is_primary_listing: Mapped[bool] = mapped_column(Boolean, server_default="true")
    price_symbol: Mapped[str | None] = mapped_column(String(40))  # free price source symbol (yfinance)
    attrs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="{}")


class SecurityIdentifier(Base):
    __tablename__ = "security_identifier"
    __table_args__ = (UniqueConstraint("scheme", "value", name="uq_security_identifier_scheme_value"),)

    id: Mapped[int] = pk()
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("security.id", ondelete="CASCADE"), index=True
    )
    scheme: Mapped[str] = mapped_column(String(20))  # isin|figi|cik|...
    value: Mapped[str] = mapped_column(String(40))
    source: Mapped[str | None] = mapped_column(String(200))


class Exposure(Base):
    __tablename__ = "exposure"
    __table_args__ = (Index("ix_exposure_target_active", "target_entity_id", "status"),)

    id: Mapped[int] = pk()
    entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"), index=True)
    target_entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"))
    channel: Mapped[str] = mapped_column(String(30))
    weight: Mapped[float] = mapped_column(Numeric(6, 4))  # 0..1 strength of the link
    sensitivity: Mapped[int] = mapped_column(
        SmallInteger, server_default="0"
    )  # +1 benefits when target rises, -1 hurt, 0 unknown
    valid_from: Mapped[date] = mapped_column(Date, server_default="1900-01-01")
    valid_to: Mapped[date | None] = mapped_column(Date)
    recorded_at: Mapped[datetime] = created()
    superseded_at: Mapped[datetime | None]
    method: Mapped[str] = mapped_column(
        String(20)
    )  # curated_seed|curated|extracted|llm_proposed|reference_data
    confidence: Mapped[float] = mapped_column(Numeric(4, 3))
    status: Mapped[str] = mapped_column(String(12))  # proposed|active|rejected
    evidence_url: Mapped[str | None] = mapped_column(Text)
    evidence_document_id: Mapped[int | None] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(Text)
    source_key: Mapped[str | None] = mapped_column(
        String(200), index=True
    )  # registry key; one current row per key


class FundHolding(Base):
    __tablename__ = "fund_holding"
    __table_args__ = (
        UniqueConstraint("fund_entity_id", "holding_entity_id", "as_of", name="uq_fund_holding"),
    )

    id: Mapped[int] = pk()
    fund_entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"), index=True)
    holding_entity_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("entity.id"))
    weight: Mapped[float] = mapped_column(Numeric(8, 6))
    as_of: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str | None] = mapped_column(Text)
    recorded_at: Mapped[datetime] = created()
