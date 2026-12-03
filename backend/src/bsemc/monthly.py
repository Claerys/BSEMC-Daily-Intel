"""The monthly portfolio report (club scope 3.1).

Built from what the month's daily briefings already verified: each event once, at its best score,
grouped like a daily briefing. On top: the month's performance against the benchmark and a checked
portfolio note. It is stored as a briefing with cadence "monthly", so it is approved and sent the
same way, and the admin offers a channel post for the BSEMC channel.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from .analysis.models import Implication, Interpretation
from .analysis.portfolio_note import NoteInput, write_note
from .analysis.service import entity_names
from .core.logging import get_logger
from .delivery.digest import BADGES, Candidate, citable_links, save_digest
from .delivery.models import Digest, DigestItem, Watchlist, WatchlistItem
from .delivery.naming import briefing_subject, club_tz
from .delivery.render import month_label, render, sections_of
from .events.models import Event
from .events.taxonomy import type_label
from .evidence.models import Fact
from .knowledge.models import Security
from .llm.client import LLM
from .prices.performance import fetch_start, portfolio_performance
from .prices.service import fetch_closes
from .scoring.models import EventScore
from .scoring.service import active_profile

MIN_LINK = 0.15  # same bar as the daily briefing's holder list

log = get_logger(__name__)
MAX_ITEMS = 12
SCORE_KEYS = (
    "overall",
    "relevance",
    "materiality",
    "novelty",
    "evidence_quality",
    "source_credibility",
    "urgency",
    "momentum",
    "confirmation",
)
PER_HOLDING = 2  # stories per holding in the month, so one busy name cannot fill the report
PER_SECTION = {"holdings": 7, "macro": 3, "opportunities": 1, "watching": 1}


@dataclass
class MonthItem:
    event_id: int
    section: str
    score: dict[str, float]
    content: dict[str, object]

    @property
    def overall(self) -> float:
        return float(self.score.get("overall", 0))


@dataclass
class MonthlyResult:
    digest: Digest
    items: int


def month_window(month: date) -> tuple[datetime, datetime]:
    """The calendar month in the club's time zone (Milan by default)."""
    first = month.replace(day=1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    tz = club_tz()
    return datetime.combine(first, time(0), tz), datetime.combine(nxt, time(0), tz)


def _content_for(session: Session, ev: Event, names: dict[int, str]) -> dict[str, object]:
    """Item content for an event that was scored but never briefed (a missed day, or below the daily
    cut): its current interpretation, head fact, links and the holdings it reaches."""
    interp = session.scalars(
        select(Interpretation).where(Interpretation.event_id == ev.id, Interpretation.superseded.is_(False))
    ).first()
    head = session.scalars(select(Fact).where(Fact.event_id == ev.id).order_by(Fact.id)).first()
    status = head.status if head else "unverified"
    arrows = {"positive": " (+)", "negative": " (-)", "mixed": " (mixed)", "unclear": ""}
    imps = sorted(
        session.scalars(select(Implication).where(Implication.event_id == ev.id)),
        key=lambda i: -i.path_weight,
    )
    return {
        "event_id": ev.id,
        "what_happened": interp.what_happened if interp else ev.title,
        "why_it_matters": interp.why_it_matters if interp else None,
        "uncertainty": interp.uncertainty if interp else None,
        "interpretation_method": interp.method if interp else "template",
        "badge": BADGES.get(status, status),
        "fact_status": status,
        "links": citable_links(session, ev.id),
        "sources": ev.independent_source_count,
        "holders": [
            f"{names.get(i.entity_id, '?')}{arrows.get(i.direction, '')}"
            for i in imps[:3]
            if i.path_weight >= MIN_LINK
        ],
        "event_type": type_label(ev.event_type),
        "related": [],
    }


def month_items(session: Session, wl: Watchlist, start: datetime, end: datetime) -> list[MonthItem]:
    """The month's strongest stories, balanced across holdings.

    Candidates are every event scored for this watchlist during the month that passed the gates,
    whether or not a daily briefing carried it (missed days still count), plus anything the daily
    briefings did carry. Each event appears once at its best score; at most PER_HOLDING stories per
    holding, so one busy name cannot fill the report."""
    best: dict[int, MonthItem] = {}
    for it in session.scalars(
        select(DigestItem)
        .join(Digest, Digest.id == DigestItem.digest_id)
        .where(
            Digest.watchlist_id == wl.id,
            Digest.cadence.in_(("daily", "weekly")),
            Digest.window_end > start,
            Digest.window_end <= end,
            ~Digest.period_key.startswith("replay"),
        )
    ):
        overall = float(it.score.get("overall", 0))
        if it.event_id not in best or overall > best[it.event_id].overall:
            best[it.event_id] = MonthItem(it.event_id, it.section, dict(it.score), dict(it.content))
    scored = session.execute(
        select(EventScore, Event)
        .join(Event, Event.id == EventScore.event_id)
        .where(
            EventScore.watchlist_id == wl.id,
            EventScore.passed_gates.is_(True),
            Event.status != "merged",
            Event.first_seen_at >= start,
            Event.first_seen_at < end,
        )
        .order_by(EventScore.id)
    ).all()
    latest: dict[int, tuple[EventScore, Event]] = {e.id: (sc, e) for sc, e in scored}  # last score wins
    names = entity_names(
        session,
        set(
            session.scalars(
                select(Implication.entity_id).where(Implication.event_id.in_(list(latest) or [-1]))
            )
        ),
    )
    for eid, (sc, ev) in latest.items():
        if eid in best and best[eid].overall >= sc.overall:
            continue
        content = best[eid].content if eid in best else _content_for(session, ev, names)
        score = {k: float(getattr(sc, k)) for k in SCORE_KEYS}
        best[eid] = MonthItem(eid, sc.section, score, content)
    out: list[MonthItem] = []
    used = dict.fromkeys(PER_SECTION, 0)
    per_holder: dict[str, int] = {}
    for m in sorted(best.values(), key=lambda m: -m.overall):
        if len(out) >= MAX_ITEMS or used.get(m.section, 0) >= PER_SECTION.get(m.section, 0):
            continue
        raw = m.content.get("holders")
        holders = [str(h).split(" (")[0] for h in raw] if isinstance(raw, list) else []
        lead = holders[0] if holders and m.section == "holdings" else None
        if lead and per_holder.get(lead, 0) >= PER_HOLDING:
            continue
        out.append(m)
        used[m.section] = used.get(m.section, 0) + 1
        if lead:
            per_holder[lead] = per_holder.get(lead, 0) + 1
    return out


def build_monthly(
    session: Session,
    watchlist_slug: str,
    month: date,
    llm: LLM | None = None,
    preview: bool = False,
    with_prices: bool = True,
) -> MonthlyResult:
    wl = session.scalars(select(Watchlist).where(Watchlist.slug == watchlist_slug)).one()
    start, end = month_window(month)
    label = f"{start:%B %Y}"
    picked = month_items(session, wl, start, end)
    cands = [
        Candidate(
            event=SimpleNamespace(id=i.event_id),  # type: ignore[arg-type]
            score=SimpleNamespace(**{k: float(i.score.get(k, 0) or 0) for k in SCORE_KEYS}),  # type: ignore[arg-type]
            fact_status=str(i.content.get("fact_status", "unverified")),
            content=dict(i.content),
            section=i.section,
            headline=i.overall >= 0.70 and i.section != "watching",
        )
        for i in picked
    ]
    performance = None
    if with_prices:
        rows = session.execute(
            select(Security, WatchlistItem.role, WatchlistItem.weight)
            .join(WatchlistItem, WatchlistItem.security_id == Security.id)
            .where(WatchlistItem.watchlist_id == wl.id, WatchlistItem.removed_at.is_(None))
        ).all()
        secs = [r[0] for r in rows]
        last_day = (end - timedelta(days=1)).date()
        try:
            fetch_closes(session, secs, fetch_start(session, secs, last_day), last_day)
            session.commit()
        except Exception as e:  # prices never block the report
            log.warning("prices.skipped", error=str(e)[:200])
            session.rollback()
        performance = portfolio_performance(session, [(r[0], r[1], r[2]) for r in rows], last_day)
    note = write_note(
        session,
        NoteInput(period=label, performance=performance, items=[c.content for c in cands], horizon="month"),
        llm,
    )
    period_key = f"monthly-{start:%Y-%m}"
    subject = briefing_subject("monthly", period_key, end, len(cands))
    ctx: dict[str, object] = {
        "subject": subject,
        "cadence": "monthly",
        "watchlist_name": wl.name,
        "window_label": month_label(start, end),
        "preview": preview,
        "counts": {"selected": len(cands), "events": len({i.event_id for i in picked}), "documents": 0},
        "day_kind": "quiet" if not cands else "normal",
        "sections": sections_of(cands),
        "trimmed": 0,
        "performance": performance,
        "note": note,
        "profile": "",
        "edition_date": label,
        "monthly": True,
    }
    html, text = render(ctx)
    stats = {
        "selected": len(cands),
        "events": len(picked),
        "performance": performance,
        "note": note,
        "monthly": True,
    }
    d = save_digest(
        session,
        wl.id,
        "monthly",
        period_key,
        start,
        end,
        active_profile(session),
        cands,
        0,
        subject,
        html,
        text,
        stats,
        "preview" if preview else "assembled",
    )
    if d.status != "sent":
        d.html, d.text = render({**ctx, "issue_no": d.id})
    session.commit()
    return MonthlyResult(d, len(cands))
