"""Event detection and incremental clustering (docs/04-research-pipeline.md, sections 5 and 6).

For each resolved document, in publication order:
1. Subjects: entities in the title (or vouched for by the source). No subject: not an event.
2. Type: rule taxonomy.
3. Syndication: a near-identical headline already in an open event (MinHash >= 0.8) joins as a
   syndicated copy and adds no independent confirmation.
4. Same event: candidates are open events sharing a subject, with a compatible type, active within
   the window. Similarity combines embedding cosine, subject overlap, shared figures and time.
5. Otherwise a new event.
Every link records how it was made, so evaluation can audit splits and merges.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.clock import utcnow
from ..core.logging import get_logger
from ..documents.dedup import similarity as minhash_sim
from ..documents.models import Document, DocumentEmbedding, Mention
from ..knowledge.models import Entity, Exposure
from ..sources.models import Publisher
from .models import Event, EventDocument, EventEntity
from .taxonomy import EventType, classify, compatible

log = get_logger(__name__)

SYNDICATION = 0.8
FILING_JOIN = 0.92  # measured 2026-11-29: TSMC's revenue 6-K and data-leak 6-K merged at 0.75
JOIN = 0.75  # calibrated 2026-11-29 on 86 TSMC headlines: same-story pairs 0.66-0.97, different stories up to 0.73
REVIEW = 0.80  # joins below this are flagged for the duplicate-pairs evaluation set
WINDOW = timedelta(hours=72)
CLOSE_AFTER = timedelta(days=7)
_FIG = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d+)?)\s?(%|percent|bps|basis points|billion|million|bn|mn|trillion)", re.I
)
# Kinds that make a document "about" something specific enough to become an event subject.
SUBJECT_KINDS = {
    "company",
    "fund",
    "regulator",
    "commodity",
    "currency",
    "group",
    "country",
    "industry",
    "theme",
}


def figures(text: str) -> set[str]:
    return {f"{a.replace(',', '')}{b.lower()[:3]}" for a, b in _FIG.findall(text or "")}


@dataclass
class DocView:
    doc: Document
    subjects: dict[int, float]  # entity id -> weight
    vec: np.ndarray | None
    etype: EventType
    pub: Publisher | None
    when: datetime


def _view(session: Session, d: Document, kinds: dict[int, str]) -> DocView | None:
    subjects: dict[int, float] = {}
    for m in session.scalars(select(Mention).where(Mention.document_id == d.id)):
        if kinds.get(m.entity_id) not in SUBJECT_KINDS:
            continue
        w = 1.0 if (m.in_title or m.method == "source") else 0.0
        if w:
            subjects[m.entity_id] = max(subjects.get(m.entity_id, 0), w * m.confidence)
    if not subjects:
        return None
    emb = session.get(DocumentEmbedding, d.id)
    vec = np.asarray(emb.embedding, dtype=float) if emb is not None else None
    pub = session.get(Publisher, d.publisher_id) if d.publisher_id else None
    return DocView(d, subjects, vec, classify(d.title, d.summary), pub, d.published_at or d.first_seen_at)


def _cos(a: np.ndarray | None, b: np.ndarray | None) -> float:
    if a is None or b is None:
        return 0.0
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float(a @ b / (na * nb)) if na and nb else 0.0


def families(s: Session) -> dict[int, set[int]]:
    """Entities linked by ownership (Samsung group <-> Samsung Electronics) count as the same subject
    when matching documents to events."""
    fam: dict[int, set[int]] = {}
    for a, b in s.execute(
        select(Exposure.entity_id, Exposure.target_entity_id).where(
            Exposure.channel == "ownership", Exposure.status == "active", Exposure.superseded_at.is_(None)
        )
    ):
        fam.setdefault(a, {a}).add(b)
        fam.setdefault(b, {b}).add(a)
    return fam


def expand(ids: set[int], fam: dict[int, set[int]]) -> set[int]:
    out = set(ids)
    for i in ids:
        out |= fam.get(i, set())
    return out


class Clusterer:
    def __init__(self, session: Session) -> None:
        self.s = session
        self.kinds = dict(session.execute(select(Entity.id, Entity.kind)).all())
        self.fam = families(session)

    def run(self, doc_ids: list[int] | None = None) -> dict[str, int]:
        q = select(Document).where(Document.stage == "resolved")
        if doc_ids is not None:
            q = q.where(Document.id.in_(doc_ids))
        docs = sorted(self.s.scalars(q), key=lambda d: (d.published_at or d.first_seen_at, d.id))
        stats = {"new_events": 0, "joined": 0, "syndicated": 0, "no_subject": 0, "review": 0}
        for d in docs:
            v = _view(self.s, d, self.kinds)
            if v is None:
                d.stage = "skipped"
                stats["no_subject"] += 1
                continue
            outcome = self.assign(v)
            stats[outcome] += 1
            d.stage = "clustered"
        self.s.flush()
        return stats

    def _candidates(self, v: DocView) -> list[Event]:
        ev_ids = select(EventEntity.event_id).where(
            EventEntity.entity_id.in_(list(expand(set(v.subjects), self.fam))), EventEntity.role == "subject"
        )
        return list(
            self.s.scalars(
                select(Event).where(
                    Event.id.in_(ev_ids),
                    Event.status == "open",
                    Event.last_document_at >= v.when - WINDOW,
                    Event.first_reported_at <= v.when + WINDOW,
                )
            )
        )

    def assign(self, v: DocView) -> str:
        best: tuple[float, Event | None, str] = (0.0, None, "")
        title_figs = figures(v.doc.title)
        for ev in self._candidates(v):
            if not compatible(ev.event_type, v.etype.code):
                continue
            members = self.s.execute(
                select(Document.title_minhash, Document.publisher_id)
                .join(EventDocument, EventDocument.document_id == Document.id)
                .where(EventDocument.event_id == ev.id)
            ).all()
            if v.doc.title_minhash and any(
                m and minhash_sim(m, v.doc.title_minhash) >= SYNDICATION for m, _ in members
            ):
                best = (1.0, ev, "syndicated")
                break
            ev_subj = {
                eid: w
                for eid, w in self.s.execute(
                    select(EventEntity.entity_id, EventEntity.weight).where(
                        EventEntity.event_id == ev.id, EventEntity.role == "subject"
                    )
                )
            }
            a, b = expand(set(ev_subj), self.fam), expand(set(v.subjects), self.fam)
            jacc = len(a & b) / len(a | b)
            cen = np.asarray(ev.centroid, dtype=float) if ev.centroid is not None else None
            ev_figs = figures(ev.title)
            fig = 1.0 if title_figs and ev_figs and title_figs & ev_figs else 0.0
            hours = abs((v.when - ev.last_document_at).total_seconds()) / 3600
            sim = _cos(v.vec, cen) + 0.06 * fig + 0.04 * (jacc - 0.5) - 0.03 * min(1.0, hours / 72)
            if v.doc.doc_type == "filing" and ev.primary_source_present and sim < FILING_JOIN:
                continue  # two filings by one issuer share boilerplate: a revenue report is not a data-leak statement
            if sim > best[0]:
                best = (sim, ev, "similarity")
        score, best_ev, how = best
        if best_ev is not None and (how == "syndicated" or score >= JOIN):
            review = how != "syndicated" and score < REVIEW
            self._link(best_ev, v, how, score, needs_review=review)
            return "syndicated" if how == "syndicated" else ("review" if review else "joined")
        self._new_event(v)
        return "new_events"

    def _role(self, v: DocView, how: str) -> str:
        if how == "syndicated":
            return "syndicated_copy"
        if v.pub and v.pub.role == "primary":
            return "primary"
        if v.pub and v.pub.role == "screening":
            return "screening"
        return "independent"

    def _new_event(self, v: DocView) -> None:
        ev = Event(
            event_type=v.etype.code,
            title=v.doc.title,
            first_reported_at=v.when,
            last_document_at=v.when,
            first_seen_at=v.doc.first_seen_at,
            centroid=v.vec.tolist() if v.vec is not None else None,
        )
        self.s.add(ev)
        self.s.flush()
        for eid, w in v.subjects.items():
            self.s.add(EventEntity(event_id=ev.id, entity_id=eid, role="subject", weight=w))
        self._link(ev, v, "new", 1.0, False)

    def _link(self, ev: Event, v: DocView, how: str, score: float, needs_review: bool) -> None:
        self.s.add(
            EventDocument(
                event_id=ev.id,
                document_id=v.doc.id,
                role=self._role(v, how),
                similarity=round(score, 4),
                linked_by=how,
                needs_review=needs_review,
            )
        )
        if how != "new":
            known = set(self.s.scalars(select(EventEntity.entity_id).where(EventEntity.event_id == ev.id)))
            for eid, w in v.subjects.items():
                if eid not in known:
                    self.s.add(EventEntity(event_id=ev.id, entity_id=eid, role="subject", weight=w * 0.7))
            if v.vec is not None and how != "syndicated":
                n = max(ev.document_count, 1)
                cen = np.asarray(ev.centroid, dtype=float) if ev.centroid is not None else v.vec
                ev.centroid = ((cen * n + v.vec) / (n + 1)).tolist()
        self.s.flush()
        refresh_event(self.s, ev)


def refresh_event(s: Session, ev: Event) -> None:
    """Recompute counts, source independence, best tier and the headline from members."""
    rows = s.execute(
        select(EventDocument.role, Document, Publisher)
        .join(Document, Document.id == EventDocument.document_id)
        .outerjoin(Publisher, Publisher.id == Document.publisher_id)
        .where(EventDocument.event_id == ev.id)
    ).all()
    ev.document_count = len(rows)
    independent = {(p.id if p else f"doc{d.id}") for role, d, p in rows if role != "syndicated_copy"}
    ev.independent_source_count = len(independent)
    ev.primary_source_present = any(role == "primary" for role, _, _ in rows)
    ev.best_tier = min((p.tier for _, _, p in rows if p and p.role != "screening"), default=5)
    times = [d.published_at or d.first_seen_at for _, d, _ in rows]
    ev.first_reported_at, ev.last_document_at = min(times), max(times)
    ev.first_seen_at = min(d.first_seen_at for _, d, _ in rows)

    def rank(r: tuple[str, Document, Publisher | None]) -> tuple[int, int, datetime]:
        role, d, p = r
        return (
            0 if role == "primary" else 1 if role == "independent" else 2,
            p.tier if p else 5,
            d.published_at or d.first_seen_at,
        )

    citable = [r for r in rows if r[0] != "screening"] or rows
    ev.title = clean_title(min(citable, key=rank)[1].title)


TRUNCATED_AT = 95
SEPARATORS = (": ", "; ", " | ", " - ", " – ", ", ")


def clean_title(title: str) -> str:
    """Feeds cut long headlines mid-word ("...: What we kno"). A long title that does not end like a
    sentence is cut back to its last clause break, or else to its last whole word with an ellipsis."""
    t = " ".join(title.split())
    if len(t) < TRUNCATED_AT or t[-1] in ".!?)\"'”’" or t[-1].isdigit():
        return t
    for sep in SEPARATORS:
        i = t.rfind(sep)
        if i >= len(t) // 2:
            return t[:i].rstrip(" ,;:-–|")
    return t[: t.rfind(" ")].rstrip(" ,;:-–|") + "…"


MERGE = 0.82


def merge_similar(s: Session, since: datetime | None = None) -> int:
    """Two open events that grew in parallel from the same story: merge the smaller into the
    larger when they share a subject, have compatible types and centroids within MERGE. Logged."""
    from .models import EventMergeLog  # noqa: PLC0415

    q = select(Event).where(Event.status == "open", Event.centroid.is_not(None))
    if since:
        q = q.where(Event.last_document_at >= since)
    events = sorted(s.scalars(q), key=lambda e: (-e.document_count, e.id))
    fam = families(s)
    subj = {
        e.id: expand(
            set(
                s.scalars(
                    select(EventEntity.entity_id).where(
                        EventEntity.event_id == e.id, EventEntity.role == "subject"
                    )
                )
            ),
            fam,
        )
        for e in events
    }
    vec = {e.id: np.asarray(e.centroid, dtype=float) for e in events}
    merged = 0
    alive = {e.id: e for e in events}
    for big in events:
        if big.id not in alive:
            continue
        for small in events:
            if small.id == big.id or small.id not in alive or small.document_count > big.document_count:
                continue
            if not (subj[big.id] & subj[small.id]) or not compatible(big.event_type, small.event_type):
                continue
            if (
                abs((big.first_reported_at - small.first_reported_at).total_seconds())
                > WINDOW.total_seconds()
            ):
                continue
            c = _cos(vec[big.id], vec[small.id])
            if c < MERGE:
                continue
            for ed in s.scalars(select(EventDocument).where(EventDocument.event_id == small.id)):
                ed.event_id, ed.linked_by = big.id, "merge"
            for ee in s.scalars(select(EventEntity).where(EventEntity.event_id == small.id)):
                if ee.entity_id in subj[big.id]:
                    s.delete(ee)
                else:
                    ee.event_id = big.id
            subj[big.id] |= subj[small.id]
            small.status, small.merged_into_id = "merged", big.id
            s.add(
                EventMergeLog(from_event_id=small.id, to_event_id=big.id, reason=f"centroid cosine {c:.3f}")
            )
            s.flush()
            if big.event_type == "gen.other" and small.event_type != "gen.other":
                big.event_type = small.event_type
            refresh_event(s, big)
            del alive[small.id]
            merged += 1
    return merged


def close_stale(s: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    stale = list(
        s.scalars(select(Event).where(Event.status == "open", Event.last_document_at < now - CLOSE_AFTER))
    )
    for ev in stale:
        ev.status = "closed"
    return len(stale)
