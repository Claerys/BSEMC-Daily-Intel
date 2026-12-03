"""Digest assembly (docs/research-methodology.md).

Selection is by absolute thresholds, never top-N: a quiet day gives a short digest. The 70/20/10
allocation only trims when the digest is over its length limit, and never trims headline items.
Links come only from stored documents (never from model output); screening sources are never linked.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..documents.dedup import similarity as minhash_sim
from ..documents.models import Document
from ..events.models import Event, EventDocument
from ..scoring.models import EventScore, ScoringProfile
from ..sources.models import Publisher
from .models import Digest, DigestItem

BADGES = {
    "primary_confirmed": "Confirmed (primary source)",
    "well_sourced": "Well-sourced",
    "unverified": "Unverified",
    "disputed": "Disputed",
    "retracted": "Retracted",
}
SECTION_TITLES = {
    "holdings": "Holdings",
    "macro": "Macro and emerging markets",
    "opportunities": "Themes and opportunities",
    "watching": "Watching (not yet confirmed)",
}


@dataclass
class Candidate:
    event: Event
    score: EventScore
    fact_status: str
    content: dict[str, Any] = field(default_factory=dict)
    section: str = ""
    headline: bool = False


def publisher_label(name: str | None, domain: str | None) -> str:
    """The publisher's name if a club reader can read it, else its web address (아시아경제 -> asiae.co.kr)."""
    if name and any("a" <= ch.lower() <= "z" for ch in name):
        # Feed site names carry slogans ("ABC News - Breaking News, Latest News and Videos")
        short = re.split(r"\s[-|–—:]\s", name, maxsplit=1)[0].strip()
        return short if len(short) <= 40 else short[:39].rstrip() + "…"
    return domain or name or ""


def citable_links(session: Session, event_id: int, limit: int = 3) -> list[dict[str, Any]]:
    rows = list(
        session.execute(
            select(EventDocument.role, Document, Publisher)
            .join(Document, Document.id == EventDocument.document_id)
            .outerjoin(Publisher, Publisher.id == Document.publisher_id)
            .where(EventDocument.event_id == event_id, EventDocument.role.in_(["primary", "independent"]))
        ).all()
    )
    rows.sort(
        key=lambda r: (
            0 if r[0] == "primary" else 1,
            r[2].tier if r[2] else 5,
            r[1].published_at or r[1].first_seen_at,
        )
    )
    out, seen = [], set()
    for role, d, p in rows:
        dom = p.domain if p else d.canonical_url
        if dom in seen:
            continue
        seen.add(dom)
        out.append(
            {
                "url": d.url,
                "title": d.title,
                "publisher": publisher_label(p.name, p.domain) if p else "",
                "domain": p.domain if p else "",
                "role": role,
                "published_at": (d.published_at or d.first_seen_at).isoformat(),
                "document_id": d.id,
            }
        )
        if len(out) >= limit:
            break
    return out


def classify_candidates(cands: list[Candidate], profile: ScoringProfile) -> list[Candidate]:
    th = profile.thresholds
    chosen = []
    for c in cands:
        s = c.score
        if not s.passed_gates:
            continue
        if (
            c.fact_status == "unverified"
            and s.materiality >= th["watching_materiality"]
            and s.evidence_quality < th["watching_evidence"]
            and s.overall >= th["include"] - 0.05
        ):
            c.section = "watching"
        elif s.overall >= th["include"]:
            c.section = s.section
        else:
            continue
        c.headline = c.section != "watching" and s.overall >= th["headline"]
        chosen.append(c)
    return chosen


def dedupe(session: Session, cands: list[Candidate]) -> list[Candidate]:
    """Events the clusterer kept apart can still be the same story; keep the higher-scoring one."""
    import numpy as np  # noqa: PLC0415

    kept: list[Candidate] = []
    for c in sorted(cands, key=lambda x: -x.score.overall):
        mh = session.scalars(
            select(Document.title_minhash)
            .join(EventDocument, EventDocument.document_id == Document.id)
            .where(EventDocument.event_id == c.event.id)
        ).first()
        dup = False
        for k in kept:
            kmh = session.scalars(
                select(Document.title_minhash)
                .join(EventDocument, EventDocument.document_id == Document.id)
                .where(EventDocument.event_id == k.event.id)
            ).first()
            if mh and kmh and minhash_sim(mh, kmh) >= 0.6:
                dup = True
            elif c.event.centroid is not None and k.event.centroid is not None:
                a, b = np.asarray(c.event.centroid), np.asarray(k.event.centroid)
                dup = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))) >= 0.86
            if dup:
                k.content.setdefault("also", []).append(c.event.id)
                break
        if not dup:
            kept.append(c)
    return kept


THREAD_KINDS = (
    "theme",
    "company",
    "group",
    "commodity",
    "regulator",
    "currency",
    "industry",
)  # priority order


def threads(
    session: Session,
    cands: list[Candidate],
    kinds: dict[int, str],
    holders: set[int] | None = None,
    min_size: int = 2,
) -> list[Candidate]:
    """One story, one item. Events are grouped by their most specific shared subject that is not a
    holding (a theme such as export controls, or another company such as Nvidia), and a holding's
    own events by event type (three BHP CFO items become one). The strongest event leads; the
    others are listed under it."""
    from ..events.models import EventEntity  # noqa: PLC0415

    holders = holders or set()
    groups: dict[tuple[str, int, str], list[Candidate]] = {}
    for c in cands:
        subs = (
            session.execute(select(EventEntity.entity_id).where(EventEntity.event_id == c.event.id))
            .scalars()
            .all()
        )
        ranked = sorted(
            (THREAD_KINDS.index(kinds[i]), i)
            for i in subs
            if kinds.get(i) in THREAD_KINDS and i not in holders
        )
        own = [i for i in subs if i in holders]
        if ranked:
            groups.setdefault(("topic", ranked[0][1], ""), []).append(c)
        elif own and c.event.event_type not in ("gen.other",):
            groups.setdefault(("holding", own[0], c.event.event_type), []).append(c)
    absorbed: set[int] = set()
    for members in groups.values():
        members = [m for m in members if m.event.id not in absorbed]
        if len(members) < min_size:
            continue
        members.sort(key=lambda c: (c.section == "watching", -c.score.overall))
        lead = members[0]
        lead.content["thread"] = members[1:]
        absorbed |= {m.event.id for m in members[1:]}
    return [c for c in cands if c.event.id not in absorbed]


def allocate(cands: list[Candidate], prefs: dict[str, Any]) -> tuple[list[Candidate], int]:
    """Trim toward the 70/20/10 allocation only when over max_items; headline items are never trimmed."""
    max_items = int(prefs.get("max_items", 15))
    if len(cands) <= max_items:
        return cands, 0
    alloc = prefs.get("allocation", {"holdings": 0.7, "macro": 0.2, "opportunities": 0.1})
    keep = [c for c in cands if c.headline]
    rest = sorted([c for c in cands if not c.headline], key=lambda c: -c.score.overall)
    room = max(0, max_items - len(keep))
    quota = {s: max(1, round(room * a)) for s, a in alloc.items()}
    quota["watching"] = 2
    used: dict[str, int] = {}
    for c in rest:
        if len(keep) >= max_items:
            break
        if used.get(c.section, 0) < quota.get(c.section, 0):
            keep.append(c)
            used[c.section] = used.get(c.section, 0) + 1
    for c in rest:  # fill leftover room by score if some section had too few
        if len(keep) >= max_items:
            break
        if c not in keep:
            keep.append(c)
    return keep, len(cands) - len(keep)


def day_kind(n_selected: int, trimmed: int) -> str:
    return "quiet" if n_selected == 0 else "busy" if trimmed > 0 else "normal"


def save_digest(
    session: Session,
    watchlist_id: int,
    cadence: str,
    period_key: str,
    start: datetime,
    end: datetime,
    profile: ScoringProfile,
    items: list[Candidate],
    trimmed: int,
    subject: str,
    html: str,
    text: str,
    stats: dict[str, Any],
    status: str,
) -> Digest:
    existing = session.scalars(
        select(Digest).where(
            Digest.watchlist_id == watchlist_id, Digest.cadence == cadence, Digest.period_key == period_key
        )
    ).first()
    if existing is not None:
        if existing.status == "sent":
            return existing  # never rewrite what was sent
        session.delete(existing)
        session.flush()
    d = Digest(
        watchlist_id=watchlist_id,
        cadence=cadence,
        period_key=period_key,
        window_start=start,
        window_end=end,
        profile_id=profile.id,
        status=status,
        day_kind=day_kind(len(items), trimmed),
        subject=subject,
        html=html,
        text=text,
        stats=stats,
    )
    session.add(d)
    session.flush()
    order = {"holdings": 0, "macro": 1, "opportunities": 2, "watching": 3}
    for rank, c in enumerate(sorted(items, key=lambda c: (order[c.section], -c.score.overall)), 1):
        session.add(
            DigestItem(
                digest_id=d.id,
                event_id=c.event.id,
                section=c.section,
                rank=rank,
                score={
                    k: getattr(c.score, k)
                    for k in (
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
                },
                content=c.content,
            )
        )
    session.flush()
    return d


def previously_included(session: Session, watchlist_id: int, before: datetime) -> set[int]:
    return set(
        session.scalars(
            select(DigestItem.event_id)
            .join(Digest, Digest.id == DigestItem.digest_id)
            .where(
                Digest.watchlist_id == watchlist_id,
                Digest.window_end <= before,
                Digest.status.not_in(("preview", "expired")),  # nobody read those
            )
        )
    )


EXPIRE_AFTER = timedelta(hours=36)


def expire_unsent(session: Session, now: datetime, after: timedelta = EXPIRE_AFTER) -> int:
    """A briefing nobody sent within `after` of its window closing is stale news: mark it expired so
    it stops waiting for approval. Its HTML and items stay for inspection and evaluation."""
    stale = list(
        session.scalars(
            select(Digest).where(
                Digest.status.in_(("assembled", "approved")),
                Digest.window_end < now - after,
                Digest.cadence != "monthly",
            )
        )
    )
    stale += session.scalars(  # a monthly report is less time-sensitive: it waits a week
        select(Digest).where(
            Digest.status.in_(("assembled", "approved")),
            Digest.cadence == "monthly",
            Digest.window_end < now - timedelta(days=7),
        )
    ).all()
    for d in stale:
        d.status = "expired"
    return len(stale)
