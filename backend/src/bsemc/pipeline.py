"""Orchestration of the research pipeline (docs/02-architecture.md). Each step is idempotent and
callable from the CLI, the Celery tasks and the evaluation harness alike."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .core.logging import get_logger
from .delivery.models import WatchlistItem
from .documents.service import IngestResult, ingest_source, resolve_documents
from .knowledge.models import Entity, Security
from .llm.embed import Embedder, default_embedder
from .sources.http import PoliteClient
from .sources.models import Source

log = get_logger(__name__)


def watched_issuers(session: Session) -> dict[str, str]:
    """Issuer slug -> country code for every issuer on any watchlist (drives entity-led fetching)."""
    rows = session.execute(
        select(Entity.slug, Entity.country_code)
        .join(Security, Security.issuer_entity_id == Entity.id)
        .join(WatchlistItem, WatchlistItem.security_id == Security.id)
        .where(WatchlistItem.removed_at.is_(None), WatchlistItem.role != "benchmark")
    ).all()
    return {slug: cc or "default" for slug, cc in rows}


def watched_names(session: Session) -> dict[str, str]:
    """Issuer slug -> the name to search for, for every watched issuer."""
    rows = session.execute(
        select(Entity.slug, Entity.name, Entity.attrs)
        .join(Security, Security.issuer_entity_id == Entity.id)
        .join(WatchlistItem, WatchlistItem.security_id == Security.id)
        .where(WatchlistItem.removed_at.is_(None), WatchlistItem.role != "benchmark")
    ).all()
    return {slug: short_name(name, attrs) for slug, name, attrs in rows}


def collection_coverage(session: Session, start: datetime, end: datetime) -> float:
    """Share of the window's hours in which at least one source fetch ran (0 to 1). Zero means the
    engine was offline: an empty briefing would then say "quiet day" when nobody was looking."""
    from .sources.models import FetchRun  # noqa: PLC0415

    hours = max(1, int((end - start).total_seconds() // 3600))
    stamps = session.scalars(
        select(FetchRun.started_at).where(FetchRun.started_at >= start, FetchRun.started_at < end)
    )
    seen = {int((t - start).total_seconds() // 3600) for t in stamps}
    return round(min(1.0, len(seen) / hours), 3)


@dataclass
class IngestReport:
    results: list[IngestResult] = field(default_factory=list)
    resolved: int = 0


def ingest(
    session: Session,
    slugs: list[str] | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    http: PoliteClient | None = None,
    embedder: Embedder | None = None,
) -> IngestReport:
    http = http or PoliteClient()
    embedder = embedder or default_embedder()
    q = select(Source).where(Source.enabled.is_(True))
    if slugs:
        q = q.where(Source.slug.in_(slugs))
    watched = watched_issuers(session)
    names = watched_names(session)
    rep = IngestReport()
    for slug in [s.slug for s in session.scalars(q).all()]:
        src = session.scalars(select(Source).where(Source.slug == slug)).one()
        try:
            res = ingest_source(session, src, http, since=since, until=until, watched=watched, names=names)
            session.commit()
            rep.resolved += resolve_documents(session, res.document_ids, embedder=embedder)
            session.commit()
        except Exception as e:
            session.rollback()
            log.warning("ingest.source_failed", source=slug, error=f"{type(e).__name__}: {e}"[:300])
            res = IngestResult(slug, errors=[f"{type(e).__name__}: {e}"])
        rep.results.append(res)
    return rep


# ---------------------------------------------------------------- research and digest

from datetime import timedelta  # noqa: E402

from .analysis.portfolio_note import NoteInput, write_note  # noqa: E402
from .analysis.service import (  # noqa: E402
    InterpretationInput,
    build_implications,
    entity_names,
    interpret,
    short_name,
)
from .core.clock import utcnow  # noqa: E402
from .delivery.digest import (  # noqa: E402
    BADGES,
    Candidate,
    allocate,
    citable_links,
    classify_candidates,
    dedupe,
    previously_included,
    save_digest,
    threads,
)
from .delivery.models import Digest, Watchlist  # noqa: E402
from .delivery.naming import briefing_subject, club_tz  # noqa: E402
from .delivery.render import edition_date, render, sections_of  # noqa: E402
from .delivery.render import window_label as club_window_label  # noqa: E402
from .documents.models import Document  # noqa: E402
from .events.cluster import Clusterer, close_stale, merge_similar  # noqa: E402
from .events.models import Event, EventDocument, EventEntity  # noqa: E402
from .events.taxonomy import classify, type_label  # noqa: E402
from .evidence.service import EvidenceStats, build_evidence, event_facts  # noqa: E402
from .knowledge.graph import Graph, load_edges  # noqa: E402
from .llm.client import LLM  # noqa: E402
from .prices.performance import fetch_start, portfolio_performance  # noqa: E402
from .prices.service import fetch_closes  # noqa: E402
from .scoring.service import WatchlistContext, active_profile, score_event  # noqa: E402

MIN_LINK = 0.15  # weakest exposure path a briefing names a holding through
LLM_CLAIM_BUDGET = 8  # primary-source events per digest that get LLM claim extraction
BROAD_KINDS = {"country", "industry", "theme", "currency"}


def watchlist_context(session: Session, wl: Watchlist) -> WatchlistContext:
    rows = session.execute(
        select(Security.issuer_entity_id, WatchlistItem.weight)
        .join(WatchlistItem, WatchlistItem.security_id == Security.id)
        .where(
            WatchlistItem.watchlist_id == wl.id,
            WatchlistItem.removed_at.is_(None),
            WatchlistItem.role != "benchmark",
        )
    ).all()
    holders: dict[int, float] = {}
    for eid, w in rows:
        holders[eid] = max(holders.get(eid, 0.0), float(w) if w is not None else 1.0)
    scope_slugs = wl.preferences.get("macro_scope", [])
    scope = (
        set(session.scalars(select(Entity.id).where(Entity.slug.in_(scope_slugs)))) if scope_slugs else set()
    )
    return WatchlistContext(wl.id, holders, scope, entity_names(session, set(holders)))


def candidate_events(session: Session, start: datetime, end: datetime) -> list[Event]:
    ids = (
        select(EventDocument.event_id)
        .join(Document, Document.id == EventDocument.document_id)
        .where(Document.first_seen_at >= start, Document.first_seen_at < end)
    )
    return list(session.scalars(select(Event).where(Event.id.in_(ids), Event.status != "merged")))


@dataclass
class DigestResult:
    digest: Digest
    stats: dict[str, object]


def build_digest(
    session: Session,
    watchlist_slug: str,
    start: datetime,
    end: datetime,
    cadence: str = "daily",
    period_key: str | None = None,
    preview: bool = False,
    llm: LLM | None = None,
    with_prices: bool = True,
    window_label: str | None = None,
) -> DigestResult:
    wl = session.scalars(select(Watchlist).where(Watchlist.slug == watchlist_slug)).one()
    cl = Clusterer(session).run()
    merged = merge_similar(session, since=start - timedelta(days=3))
    session.commit()
    ctx = watchlist_context(session, wl)
    profile = active_profile(session)
    graph = Graph(load_edges(session, as_of=end.date()))
    holders = set(ctx.holders)
    seen_before = previously_included(session, wl.id, start)
    events = [e for e in candidate_events(session, start, end) if e.id not in seen_before]
    kinds = dict(session.execute(select(Entity.id, Entity.kind)).all())
    ev_stats = EvidenceStats()
    cands: list[Candidate] = []
    gated = 0
    for ev in events:
        et = classify(ev.title)
        if et.code != ev.event_type and (et.code != "gen.other" or ev.event_type == "gen.other"):
            ev.event_type = et.code  # the taxonomy may have changed since the event was formed
        raw = dict(
            session.execute(
                select(EventEntity.entity_id, EventEntity.weight).where(EventEntity.event_id == ev.id)
            ).all()
        )
        # broad subjects (a country, an industry) make weaker seeds than a named company or regulator
        company_news = any(
            kinds.get(i) in ("company", "fund", "group") for i in raw
        ) and not ev.event_type.startswith("mac.")
        broad = 0.2 if company_news else 0.5
        subj = {i: w * (broad if kinds.get(i) in BROAD_KINDS else 1.0) for i, w in raw.items()}
        paths = graph.best_paths(subj, holders)
        subject_kinds = {kinds.get(i, "") for i in subj}
        if not paths and not (set(subj) & ctx.macro_scope):
            continue  # relevance gate: no exposure path and outside the macro scope
        gated += 1
        ev.gated = True
        build_evidence(session, ev, None, ev_stats)  # rule claims first: cheap, deterministic
        build_implications(session, ev, graph, holders, seeds=subj)
        facts = event_facts(session, ev.id)
        sc = score_event(session, ev, ctx, paths, facts, profile, end, subject_kinds, set(subj))
        cands.append(
            Candidate(
                ev,
                sc,
                facts[0].status if facts else "unverified",
                content={"paths": paths, "subj": subj, "kinds": subject_kinds},
            )
        )
    session.commit()
    # LLM claim extraction only where it can change the outcome: primary-source events near or above
    # the include threshold (docs/08: LLM work per event, after the gate, within budget).
    if llm is not None:
        near = profile.thresholds["include"] - 0.1
        eligible = [
            c
            for c in sorted(cands, key=lambda c: -c.score.overall)
            if c.score.passed_gates and c.score.overall >= near and c.event.primary_source_present
        ]
        for c in eligible[:LLM_CLAIM_BUDGET]:
            if True:
                build_evidence(session, c.event, llm, ev_stats)
                facts = event_facts(session, c.event.id)
                subj = c.content["subj"]
                c.score = score_event(
                    session,
                    c.event,
                    ctx,
                    c.content["paths"],
                    facts,
                    profile,
                    end,
                    c.content["kinds"],
                    set(subj),
                )
                c.fact_status = facts[0].status if facts else "unverified"
                session.commit()
    for c in cands:
        c.content.pop("subj", None)
        c.content.pop("kinds", None)
    chosen = threads(session, dedupe(session, classify_candidates(cands, profile)), kinds, holders)
    selected, trimmed = allocate(chosen, wl.preferences)
    for c in selected:
        paths = c.content.pop("paths")
        c.content.pop("thread_key", None)
        facts = event_facts(session, c.event.id)
        from .analysis.models import Implication  # noqa: PLC0415

        imps = list(session.scalars(select(Implication).where(Implication.event_id == c.event.id)))
        # Only links strong enough to name: a 0.08 path is noise, and the write-up should not mention it.
        strong = [i for i in sorted(imps, key=lambda i: -i.path_weight) if i.path_weight >= MIN_LINK]
        strong = strong or sorted(imps, key=lambda i: -i.path_weight)[:1]
        names = entity_names(
            session, {i for p in paths.values() for e in p.edges for i in (e.holder, e.target)} | set(paths)
        )
        it = interpret(session, InterpretationInput(c.event, facts, strong, names), paths, llm)
        top = sorted(imps, key=lambda i: -i.path_weight)[:3]
        arrows = {"positive": " (+)", "negative": " (-)", "mixed": " (mixed)", "unclear": ""}
        contrib = sorted(c.score.explanation["contributions"].items(), key=lambda kv: -kv[1])[:3]
        c.content.update(
            {
                "related": [
                    {
                        "title": t.event.title,
                        "links": citable_links(session, t.event.id, 1),
                        "event_id": t.event.id,
                    }
                    for t in c.content.get("thread", [])
                ],
                "event_id": c.event.id,
                "what_happened": it.what_happened,
                "why_it_matters": it.why_it_matters,
                "uncertainty": it.uncertainty,
                "interpretation_method": it.method,
                "cited_fact_ids": it.cited_fact_ids,
                "badge": BADGES.get(c.fact_status, c.fact_status),
                "fact_status": c.fact_status,
                "links": citable_links(session, c.event.id),
                "sources": c.event.independent_source_count,
                "holders": [
                    f"{ctx.names.get(i.entity_id, names.get(i.entity_id, '?'))}{arrows[i.direction]}"
                    for i in top
                    if i.path_weight >= MIN_LINK
                ],
                "event_type": type_label(c.event.event_type),
                "why_ranked": ", ".join(f"{k.replace('_', ' ')} {v:.2f}" for k, v in contrib)
                + (f"; {c.score.explanation['relevance']}" if c.score.explanation.get("relevance") else ""),
            }
        )
    for c in selected:
        c.content.pop("thread", None)  # members are listed under "related"; the objects are not stored
    session.commit()
    performance: dict[str, object] | None = None
    if with_prices:
        rows = session.execute(
            select(Security, WatchlistItem.role, WatchlistItem.weight)
            .join(WatchlistItem, WatchlistItem.security_id == Security.id)
            .where(WatchlistItem.watchlist_id == wl.id, WatchlistItem.removed_at.is_(None))
        ).all()
        secs = [r[0] for r in rows]
        try:
            fetch_closes(session, secs, fetch_start(session, secs, end.date()), end.date())
            session.commit()
        except Exception as e:  # prices are a nice-to-have; never block the digest
            log.warning("prices.skipped", error=str(e)[:200])
            session.rollback()
        performance = portfolio_performance(session, [(r[0], r[1], r[2]) for r in rows], end.date())
    note = write_note(
        session,
        NoteInput(
            period=f"the day to {end.astimezone(club_tz()):%a} {end.astimezone(club_tz()).day} {end.astimezone(club_tz()):%b}",
            performance=performance,
            items=[c.content for c in sorted(selected, key=lambda c: -c.score.overall)],
        ),
        llm,
    )
    n_docs = (
        session.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.first_seen_at >= start, Document.first_seen_at < end)
        )
        or 0
    )
    label = window_label or club_window_label(start, end)
    pk = period_key or end.date().isoformat()
    day = "quiet" if not selected else "busy" if trimmed else "normal"
    subject = briefing_subject(cadence, pk, end, len(selected))
    render_ctx: dict[str, object] = {
        "subject": subject,
        "cadence": cadence,
        "watchlist_name": wl.name,
        "window_label": label,
        "preview": preview,
        "counts": {"selected": len(selected), "events": len(events), "documents": n_docs},
        "day_kind": day,
        "sections": sections_of(selected),
        "trimmed": trimmed,
        "performance": performance,
        "note": note,
        "profile": f"{profile.name} v{profile.version}",
        "edition_date": edition_date(end),
    }
    html, text = render(render_ctx)
    stats = {
        "documents": n_docs,
        "events": len(events),
        "gated": gated,
        "scored": len(cands),
        "above_threshold": len(chosen),
        "selected": len(selected),
        "trimmed": trimmed,
        "cluster": cl,
        "merged": merged,
        "closed": close_stale(session, end),
        "claims": ev_stats.claims,
        "llm_claims": ev_stats.llm_claims,
        "llm_claims_rejected": ev_stats.llm_rejected,
        "llm": llm.provider.model if llm else None,
        "generated_at": utcnow().isoformat(),
        "coverage": collection_coverage(session, start, end),
        "performance": performance,
        "note": note,
    }
    d = save_digest(
        session,
        wl.id,
        cadence,
        pk,
        start,
        end,
        profile,
        selected,
        trimmed,
        subject,
        html,
        text,
        stats,
        "preview" if preview else "assembled",
    )
    if d.status != "sent":  # the issue number is the briefing's id, known only once saved
        d.html, d.text = render({**render_ctx, "issue_no": d.id})
    session.commit()
    return DigestResult(d, stats)
