"""Ingestion: run a source's fetcher, store documents with provenance, resolve entities, embed.

Pipeline stages 1 to 3 (docs/04-research-pipeline.md). Everything here is deterministic.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.clock import utcnow
from ..core.logging import get_logger
from ..knowledge.matcher import Matcher
from ..knowledge.models import Entity
from ..knowledge.service import build_matcher
from ..llm.embed import Embedder
from ..sources.blobs import BlobStore
from ..sources.fetchers.base import FetchContext, RawItem
from ..sources.fetchers.feeds import FETCHERS
from ..sources.http import PoliteClient
from ..sources.models import FetchRun, Publisher, Source
from .dedup import minhash
from .models import Document, DocumentEmbedding, Mention

log = get_logger(__name__)
TRACKING = ("utm_", "ref", "fbclid", "gclid", "cmpid", "mc_", "oc")
FUTURE_TOLERANCE = timedelta(hours=2)
ARCHIVE_AGE = timedelta(days=7)


def canonical_url(url: str) -> str:
    p = urlsplit(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith(TRACKING)]
    return urlunsplit(
        (p.scheme.lower(), p.netloc.lower().removeprefix("www."), p.path.rstrip("/") or "/", urlencode(q), "")
    )


def publisher_for(
    session: Session, domain: str | None, name: str | None, cache: dict[str, Publisher]
) -> Publisher | None:
    """Exact domain, else the nearest curated parent domain, else a new `unknown` tier-5 row."""
    if not domain:
        return None
    if domain in cache:
        return cache[domain]
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        cand = ".".join(parts[i:])
        p = session.scalars(select(Publisher).where(Publisher.domain == cand)).first()
        if p is not None and (i == 0 or p.curated):
            cache[domain] = p
            return p
    p = Publisher(domain=domain, name=name, role="unknown", tier=5, curated=False)
    session.add(p)
    session.flush()
    cache[domain] = p
    return p


@dataclass
class IngestResult:
    source: str
    fetched: int = 0
    new: int = 0
    versions: int = 0
    duplicates: int = 0
    errors: list[str] = field(default_factory=list)
    document_ids: list[int] = field(default_factory=list)


def ingest_source(
    session: Session,
    source: Source,
    http: PoliteClient,
    since: datetime | None = None,
    until: datetime | None = None,
    blobs: BlobStore | None = None,
    watched: dict[str, str] | None = None,
    names: dict[str, str] | None = None,
) -> IngestResult:
    blobs = blobs or BlobStore()
    run = FetchRun(source_id=source.id)
    session.add(run)
    session.flush()
    res = IngestResult(source.slug)
    ctx = FetchContext(
        http=http,
        config=source.config,
        watched_issuers=watched or {},
        since=since,
        until=until,
        issuer_names=names or {},
    )
    fetcher = FETCHERS[source.fetcher]()
    pubs: dict[str, Publisher] = {}
    now = utcnow()
    try:
        for item in fetcher.fetch(ctx):
            res.fetched += 1
            try:
                with session.begin_nested():  # a savepoint: a failed item rolls back alone
                    outcome, doc_id = store(
                        session, source, run.id, item, now, blobs, pubs, backfill=until is not None
                    )
            except IntegrityError:
                res.duplicates += 1  # another worker stored the same document first
                pubs.clear()  # cached publisher rows may belong to the rolled-back savepoint
                continue
            except Exception as e:  # one bad item must not lose the batch
                res.errors.append(f"{item.url}: {type(e).__name__}: {e}")
                pubs.clear()
                continue
            if outcome == "new":
                res.new += 1
            elif outcome == "version":
                res.versions += 1
            else:
                res.duplicates += 1
            if doc_id and outcome != "duplicate":
                res.document_ids.append(doc_id)
        run.status = "ok" if not res.errors else "partial"
    except Exception as e:
        run.status = "failed"
        res.errors.append(f"fetch: {type(e).__name__}: {e}")
        log.warning("ingest.failed", source=source.slug, error=str(e))
    run.finished_at = utcnow()
    run.fetched, run.new, run.errors = res.fetched, res.new + res.versions, len(res.errors)
    run.detail = {
        "errors": res.errors[:20],
        "since": since.isoformat() if since else None,
        "until": until.isoformat() if until else None,
    }
    source.last_fetch_at = run.finished_at
    log.info(
        "ingest.done",
        source=source.slug,
        fetched=res.fetched,
        new=res.new,
        versions=res.versions,
        dup=res.duplicates,
        errors=len(res.errors),
    )
    return res


def store(
    session: Session,
    source: Source,
    run_id: int,
    item: RawItem,
    now: datetime,
    blobs: BlobStore,
    pubs: dict[str, Publisher],
    backfill: bool = False,
) -> tuple[str, int | None]:
    if not item.title or not item.url:
        return "duplicate", None
    curl = canonical_url(item.url)
    pub = publisher_for(session, item.publisher_domain, item.publisher_name, pubs)
    body = item.text or item.summary or ""
    basis = (
        f"{item.title}\n{body}" if body else f"{item.title}|{pub.domain if pub else ''}|{item.published_at}"
    )
    content_hash = hashlib.sha256(basis.encode()).hexdigest()
    same = session.scalars(
        select(Document).where(Document.canonical_url == curl).order_by(Document.version_no.desc())
    ).first()
    if same is not None and same.content_hash == content_hash:
        return "duplicate", same.id
    if same is None:  # the same story found by another query or edition
        dup = session.scalars(
            select(Document.id).where(
                Document.title == item.title,
                Document.publisher_id == (pub.id if pub else None),
                Document.published_at == item.published_at,
            )
        ).first()
        if dup is not None:
            return "duplicate", dup
    flags = []
    published = item.published_at
    if published and published > now + FUTURE_TOLERANCE:
        flags.append("published_in_future")
    archive = not backfill and published is not None and published < now - ARCHIVE_AGE
    # In live runs first_seen is now. In a backfill we cannot know when the story was first
    # visible, so first_seen = published and the run is marked low fidelity (docs/09).
    first_seen = (published or now) if backfill else now
    if backfill:
        flags.append("backfill")
    if archive:
        flags.append("archive")  # old item seen for the first time (a feed's back catalogue): not news
    doc = Document(
        source_id=source.id,
        fetch_run_id=run_id,
        url=item.url,
        canonical_url=curl,
        publisher_id=pub.id if pub else None,
        origin_publisher=pub.domain if pub else None,
        title=item.title[:1000],
        summary=item.summary,
        text=item.text,
        language=item.language,
        doc_type=item.doc_type,
        published_at=published,
        published_precision=item.published_precision,
        first_seen_at=first_seen,
        retrieved_at=now,
        content_hash=content_hash,
        title_minhash=minhash(item.title),
        raw_blob_key=blobs.put(item.raw) if item.raw else None,
        version_no=(same.version_no + 1) if same else 1,
        previous_version_id=same.id if same else None,
        flags=",".join(flags) or None,
        stage="skipped" if archive else "new",
    )
    session.add(doc)
    session.flush()
    _source_mentions(session, doc, item)
    return ("version" if same else "new"), doc.id


def _source_mentions(session: Session, doc: Document, item: RawItem) -> None:
    """An issuer's own filing, or a central bank's own feed, is about that entity by construction."""
    for slug in item.source_entities:
        ent = session.scalars(select(Entity).where(Entity.slug == slug)).first()
        if ent:
            session.add(
                Mention(
                    document_id=doc.id,
                    entity_id=ent.id,
                    start=-1,
                    end=-1,
                    surface=slug,
                    method="source",
                    confidence=1.0,
                )
            )


def resolve_documents(
    session: Session, doc_ids: list[int], matcher: Matcher | None = None, embedder: Embedder | None = None
) -> int:
    """Entity mentions (alias matcher) and embeddings for stored documents."""
    if not doc_ids:
        return 0
    matcher = matcher or build_matcher(session)
    docs = list(session.scalars(select(Document).where(Document.id.in_(doc_ids), Document.stage == "new")))
    for d in docs:
        title = d.title
        rest = "\n".join(x for x in (d.summary, (d.text or "")[:20000]) if x)
        for m in matcher.find(title):
            session.add(
                Mention(
                    document_id=d.id,
                    entity_id=m.entity_id,
                    start=m.start,
                    end=m.end,
                    surface=m.surface,
                    in_title=True,
                    confidence=m.confidence,
                )
            )
        seen_title = {m.entity_id for m in matcher.find(title)}
        offset = len(title) + 1
        for m in matcher.find(rest):
            if m.entity_id in seen_title:
                continue
            session.add(
                Mention(
                    document_id=d.id,
                    entity_id=m.entity_id,
                    start=offset + m.start,
                    end=offset + m.end,
                    surface=m.surface[:300],
                    confidence=m.confidence * 0.9,
                )
            )
            seen_title.add(m.entity_id)
        d.stage = "resolved"
    session.flush()
    if embedder is not None:
        texts = [f"{d.title}\n{(d.summary or d.text or '')[:600]}" for d in docs]
        for i in range(0, len(docs), 32):
            vecs = embedder.embed(texts[i : i + 32])
            for d, v in zip(docs[i : i + 32], vecs, strict=True):
                session.merge(DocumentEmbedding(document_id=d.id, model=embedder.model, embedding=v))
    return len(docs)


def doc_entities(session: Session, doc_id: int) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for m in session.scalars(select(Mention).where(Mention.document_id == doc_id)):
        cur = out.setdefault(m.entity_id, {"in_title": False, "count": 0, "conf": 0.0, "source": False})
        cur["in_title"] |= m.in_title or m.method == "source"
        cur["source"] |= m.method == "source"
        cur["count"] += 1
        cur["conf"] = max(cur["conf"], m.confidence)
    return out
