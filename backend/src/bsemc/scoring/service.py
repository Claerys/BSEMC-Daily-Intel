"""Scoring (docs/06-scoring.md): eight separately computed dimensions, gates, a versioned profile.

Every dimension is a pure function of stored data, so a score can be recomputed and explained.
"""

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..events.models import Event, EventEntity
from ..events.taxonomy import by_code, type_label
from ..evidence.models import Fact
from ..knowledge.graph import Path
from .models import EventScore, ScoringProfile

TIER_WEIGHT = {1: 1.0, 2: 0.8, 3: 0.6, 4: 0.3, 5: 0.1}
STATUS_QUALITY = {
    "primary_confirmed": 1.0,
    "well_sourced": 0.75,
    "unverified": 0.3,
    "disputed": 0.0,
    "retracted": 0.0,
}
MACRO_KINDS = {"country", "currency", "commodity", "regulator"}
COMPANY_CHANNELS = {"customer", "competitor", "ownership", "fund_holding", "logistics"}


@dataclass
class WatchlistContext:
    watchlist_id: int
    holders: dict[int, float]  # issuer entity id -> position weight (1.0 if none given)
    macro_scope: set[int]
    names: dict[int, str] = field(default_factory=dict)


def active_profile(session: Session) -> ScoringProfile:
    return session.scalars(
        select(ScoringProfile)
        .where(ScoringProfile.status == "active")
        .order_by(ScoringProfile.version.desc())
    ).one()


def relevance(paths: dict[int, Path], ctx: WatchlistContext) -> tuple[float, int | None]:
    """Strongest path (x relative position weight) plus a small bonus for a second holding.
    Noisy-OR over all holdings was tried first and inflated diffuse news (2026-11-29)."""
    if not paths:
        return 0.0, None
    top = max(ctx.holders.values()) or 1.0
    ranked = sorted(((p.weight * (ctx.holders.get(h, 0.0) / top), h) for h, p in paths.items()), reverse=True)
    best_w, best_h = ranked[0]
    second = ranked[1][0] if len(ranked) > 1 else 0.0
    return min(1.0, best_w + 0.1 * second), best_h


STATUS_WORDS = {
    "primary_confirmed": "Confirmed by the primary source",
    "well_sourced": "Well-sourced",
    "unverified": "Unverified",
    "disputed": "Disputed",
}


def materiality(ev: Event, facts: list[Fact]) -> tuple[float, str]:
    et = by_code().get(ev.event_type) or by_code()["gen.other"]
    m, why = et.materiality, f"{type_label(ev.event_type).capitalize()} news starts at {et.materiality:g}"
    # Market attention, measured as independent publishers (syndicated copies excluded), not articles.
    if ev.independent_source_count >= 15:
        m, why = m + 0.2, why + f"; +0.2 for coverage by {ev.independent_source_count} independent sources"
    elif ev.independent_source_count >= 5:
        m, why = m + 0.1, why + f"; +0.1 for coverage by {ev.independent_source_count} independent sources"
    pct = [
        abs(float(f.value)) for f in facts if f.unit == "%" and f.value is not None and f.status != "disputed"
    ]
    if pct and max(pct) >= 20:
        m, why = m + 0.15, why + f"; +0.15 for a {max(pct):g}% move"
    elif pct and max(pct) >= 10:
        m, why = m + 0.08, why + f"; +0.08 for a {max(pct):g}% move"
    return min(m, 1.0), why


def novelty(session: Session, ev: Event, lookback: timedelta = timedelta(days=30)) -> float:
    """1 - max similarity to earlier events about the same subjects."""
    if ev.centroid is None:
        return 0.7
    subjects = select(EventEntity.entity_id).where(
        EventEntity.event_id == ev.id, EventEntity.role == "subject"
    )
    earlier_ids = select(EventEntity.event_id).where(EventEntity.entity_id.in_(subjects))
    rows = (
        session.execute(
            select(Event.centroid).where(
                Event.id.in_(earlier_ids),
                Event.id != ev.id,
                Event.status != "merged",
                Event.centroid.is_not(None),
                Event.first_seen_at < ev.first_seen_at,
                Event.first_seen_at >= ev.first_seen_at - lookback,
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return 1.0
    v = np.asarray(ev.centroid, dtype=float)
    m = np.asarray(rows, dtype=float)
    sims = m @ v / (np.linalg.norm(m, axis=1) * np.linalg.norm(v) + 1e-9)
    return float(max(0.0, min(1.0, 1 - max(0.0, float(sims.max()) - 0.5) * 2)))  # cosine <= 0.5 counts as new


def urgency(ev: Event, as_of: datetime) -> float:
    et = by_code().get(ev.event_type) or by_code()["gen.other"]
    age_h = max(0.0, (as_of - ev.first_reported_at).total_seconds() / 3600)
    return et.urgency * math.exp(-age_h / et.tau_hours)


def confirmation(ev: Event) -> float:
    c = math.log2(1 + max(ev.independent_source_count, 0)) / math.log2(1 + 5)
    return min(1.0, c + (0.3 if ev.primary_source_present else 0.0))


def section_for(ev: Event, best: Path | None, subject_kinds: set[str]) -> str:
    if best is not None and (not best.edges or all(e.channel in COMPANY_CHANNELS for e in best.edges)):
        return "holdings"
    if ev.event_type.startswith("mac.") or subject_kinds & MACRO_KINDS:
        return "macro"
    if best is not None and best.weight >= 0.25:
        return "holdings"
    return "opportunities"


def score_event(
    session: Session,
    ev: Event,
    ctx: WatchlistContext,
    paths: dict[int, Path],
    facts: list[Fact],
    profile: ScoringProfile,
    as_of: datetime,
    subject_kinds: set[str],
    subject_ids: set[int],
) -> EventScore:
    rel, best_h = relevance(paths, ctx)
    macro_hit = bool(subject_ids & ctx.macro_scope)
    rel_why = (
        f"Linked to {ctx.names.get(best_h, best_h)} (path strength {paths[best_h].weight:.2f})"
        if best_h
        else ""
    )
    if rel < 0.25 and macro_hit and (ev.event_type.startswith("mac.") or subject_kinds & MACRO_KINDS):
        rel, rel_why = 0.25, "Part of the watchlist's macro themes"
    mat, mat_why = materiality(ev, facts)
    head = facts[0] if facts else None
    eq = STATUS_QUALITY.get(head.status, 0.3) if head else 0.0
    if head and head.status == "unverified" and ev.best_tier <= 2:
        eq = 0.4
    dims = {
        "relevance": rel,
        "materiality": mat,
        "novelty": novelty(session, ev),
        "evidence_quality": eq,
        "source_credibility": TIER_WEIGHT.get(ev.best_tier, 0.1),
        "urgency": urgency(ev, as_of),
        "momentum": 0.0,  # topic statistics not built yet (docs/05); kept at zero, weight 0.03
        "confirmation": confirmation(ev),
    }
    w = profile.weights
    overall = sum(w.get(k, 0.0) * v for k, v in dims.items())
    gates = profile.gates
    passed = all(dims[k] >= v for k, v in gates.items() if k in dims)
    best = paths.get(best_h) if best_h else None
    explanation = {
        "contributions": {k: round(w.get(k, 0.0) * v, 4) for k, v in dims.items()},
        "relevance": rel_why,
        "materiality": mat_why,
        "evidence": f"{STATUS_WORDS.get(head.status, head.status)}: {head.status_reason}"
        if head
        else "No facts",
        "best_path": best.as_json() if best else [],
        "best_holder": best_h,
    }
    session.execute(
        delete(EventScore).where(
            EventScore.event_id == ev.id,
            EventScore.watchlist_id == ctx.watchlist_id,
            EventScore.profile_id == profile.id,
        )
    )
    sc = EventScore(
        event_id=ev.id,
        watchlist_id=ctx.watchlist_id,
        profile_id=profile.id,
        overall=round(overall, 4),
        passed_gates=passed,
        section=section_for(ev, best, subject_kinds),
        explanation=explanation,
        **{k: round(v, 4) for k, v in dims.items()},
    )
    session.add(sc)
    session.flush()
    return sc
