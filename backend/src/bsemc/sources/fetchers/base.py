"""Fetcher contract: a fetcher turns one source into RawItems. Storage is not its job."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from ..http import PoliteClient


@dataclass
class RawItem:
    url: str
    title: str
    published_at: datetime | None
    publisher_domain: str | None = None
    publisher_name: str | None = None
    summary: str | None = None
    text: str | None = None
    raw: bytes | None = None
    doc_type: str = "news"
    language: str | None = None
    published_precision: str = "minute"
    # entities the source itself vouches for (an issuer's own filing, a central bank's own feed)
    source_entities: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class FetchContext:
    http: PoliteClient
    config: dict[str, Any]
    # issuer slug -> country code, for every issuer on any watchlist
    watched_issuers: dict[str, str]
    since: datetime | None = None
    until: datetime | None = None  # for backfill windows
    # issuer slug -> the name people use, for issuers without hand-written queries (tracked from the screener)
    issuer_names: dict[str, str] = field(default_factory=dict)


class Fetcher(Protocol):
    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]: ...
