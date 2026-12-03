"""Evaluation (docs/09-evaluation.md): gold events, item labels, metrics, and a naive baseline.

Files (YAML, versioned with the code):
- data/eval/gold-<dataset>.yaml: known material events per window, each with match terms (all must
  appear in one headline of the event) and/or a primary URL.
- data/eval/labels-<dataset>.yaml: a label for each digest item, keyed by the item's lead document
  canonical URL (stable across reruns): useful | irrelevant | duplicate | misinterpreted.

Labels written by Claude are marked `labelled_by: claude-provisional` and must be re-labelled by
the club before any scoring profile is tuned on them (ADR-0009).
"""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.paths import data_dir
from ..delivery.models import Digest, DigestItem
from ..documents.models import Document
from ..events.models import Event, EventDocument
from ..llm.models import LLMCall
from .models import EvalRun

EVAL_DIR = data_dir() / "eval"


def load_yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None


def lead_url(session: Session, event_id: int) -> str | None:
    rows = list(
        session.execute(
            select(Document.canonical_url, EventDocument.role, Document.published_at)
            .join(EventDocument, EventDocument.document_id == Document.id)
            .where(EventDocument.event_id == event_id)
        ).all()
    )
    rows.sort(key=lambda r: (0 if r[1] == "primary" else 1, r[2] or datetime.max.replace(tzinfo=UTC)))
    return rows[0][0] if rows else None


def event_titles(session: Session, event_id: int) -> list[str]:
    return list(
        session.scalars(
            select(Document.title)
            .join(EventDocument, EventDocument.document_id == Document.id)
            .where(EventDocument.event_id == event_id)
        )
    )


def event_urls(session: Session, event_id: int) -> set[str]:
    return set(
        session.scalars(
            select(Document.canonical_url)
            .join(EventDocument, EventDocument.document_id == Document.id)
            .where(EventDocument.event_id == event_id)
        )
    )


def gold_matches(session: Session, gold: dict[str, Any], event_id: int) -> bool:
    urls = event_urls(session, event_id)
    if gold.get("primary_url") and any(
        gold["primary_url"].rstrip("/").split("//")[-1].removeprefix("www.") in u for u in urls
    ):
        return True
    alts = gold.get("match_terms", [])
    if alts and isinstance(alts[0], str):
        alts = [alts]
    titles = [t.lower() for t in event_titles(session, event_id)]
    return any(
        all(re.search(rf"\b{re.escape(t.lower())}", title) for t in alt) for alt in alts for title in titles
    )


@dataclass
class DigestEval:
    digest_id: int
    window: str
    items: int
    day_kind: str
    labels: dict[str, int] = field(default_factory=dict)
    unlabelled: int = 0
    precision_at_5: float | None = None
    precision_all: float | None = None
    duplicate_rate: float | None = None
    gold_total: int = 0
    gold_high_medium: int = 0
    recall_high_medium: float | None = None
    recall_any_event: float | None = None  # found anywhere in the pipeline (events), even if not selected
    missed: list[str] = field(default_factory=list)
    caught: list[str] = field(default_factory=list)
    links_from_store: float = 1.0
    llm_interpretations: int = 0
    template_interpretations: int = 0
    llm_seconds: float = 0.0
    llm_tokens: int = 0


def evaluate_digest(
    session: Session, digest: Digest, gold: list[dict[str, Any]], labels: dict[str, dict[str, Any]]
) -> DigestEval:
    items = list(
        session.scalars(select(DigestItem).where(DigestItem.digest_id == digest.id).order_by(DigestItem.rank))
    )
    ev = DigestEval(
        digest.id,
        f"{digest.window_start:%Y-%m-%d %H:%M} to {digest.window_end:%Y-%m-%d %H:%M} UTC",
        len(items),
        digest.day_kind,
    )
    ordered = sorted(items, key=lambda i: -float(i.score.get("overall", 0)))
    verdicts = []
    for it in ordered:
        url = lead_url(session, it.event_id)
        lab = (labels.get(f"{digest.period_key}|{url}") or labels.get(url or "") or {}).get("label")
        if lab is None:
            ev.unlabelled += 1
        else:
            ev.labels[lab] = ev.labels.get(lab, 0) + 1
        verdicts.append(lab)
        links = it.content.get("links", [])
        for link in links:
            if session.scalars(select(Document.id).where(Document.url == link["url"])).first() is None:
                ev.links_from_store = 0.0
        if it.content.get("interpretation_method") == "llm":
            ev.llm_interpretations += 1
        else:
            ev.template_interpretations += 1
    labelled = [v for v in verdicts if v]
    if labelled:
        top5 = [v for v in verdicts[:5] if v]
        ev.precision_at_5 = round(sum(v == "useful" for v in top5) / len(top5), 3) if top5 else None
        ev.precision_all = round(sum(v == "useful" for v in labelled) / len(labelled), 3)
        ev.duplicate_rate = round(sum(v == "duplicate" for v in labelled) / len(labelled), 3)
    in_window = [g for g in gold if digest.window_start <= _dt(g["occurred_at"]) < digest.window_end]
    ev.gold_total = len(in_window)
    hm = [g for g in in_window if g["materiality"] in ("high", "medium")]
    ev.gold_high_medium = len(hm)
    item_events = [it.event_id for it in items] + [
        r.get("event_id") for it in items for r in it.content.get("related", [])
    ]
    all_events = list(
        session.scalars(
            select(Event.id).where(
                Event.status != "merged",
                Event.last_document_at >= digest.window_start,
                Event.first_reported_at < digest.window_end,
            )
        )
    )
    found_in_digest = found_anywhere = 0
    for g in hm:
        hit = any(gold_matches(session, g, e) for e in item_events if e)
        anywhere = hit or any(gold_matches(session, g, e) for e in all_events)
        found_in_digest += hit
        found_anywhere += anywhere
        (ev.caught if hit else ev.missed).append(
            f"{g['key']}{'' if hit else (' (event formed, not selected)' if anywhere else ' (not ingested)')}"
        )
    if hm:
        ev.recall_high_medium = round(found_in_digest / len(hm), 3)
        ev.recall_any_event = round(found_anywhere / len(hm), 3)
    calls = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(LLMCall.latency_ms), 0),
            func.coalesce(func.sum(LLMCall.input_tokens + LLMCall.output_tokens), 0),
        ).where(
            LLMCall.created_at >= digest.created_at - _minutes(60), LLMCall.created_at <= digest.created_at
        )
    ).one()
    ev.llm_seconds, ev.llm_tokens = round(calls[1] / 1000, 1), int(calls[2])
    return ev


def _dt(s: Any) -> datetime:
    if isinstance(s, datetime):
        return s
    from datetime import UTC  # noqa: PLC0415

    d = datetime.fromisoformat(str(s))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _minutes(n: int) -> Any:
    from datetime import timedelta  # noqa: PLC0415

    return timedelta(minutes=n)


def baseline_ranking(
    session: Session, start: datetime, end: datetime, holder_terms: list[str], k: int = 10
) -> list[dict[str, Any]]:
    """B0: what a plain news aggregator does. Latest headlines mentioning a holding's name, deduped
    only by exact URL, ranked by recency. No events, evidence, exposure paths or materiality."""
    pat = re.compile("|".join(re.escape(t) for t in holder_terms), re.I)
    docs = session.scalars(
        select(Document)
        .where(Document.first_seen_at >= start, Document.first_seen_at < end)
        .order_by(Document.published_at.desc().nulls_last())
    ).all()
    out, seen = [], set()
    for d in docs:
        if d.canonical_url in seen or not pat.search(d.title):
            continue
        seen.add(d.canonical_url)
        out.append(
            {"title": d.title, "url": d.url, "canonical_url": d.canonical_url, "published_at": d.published_at}
        )
        if len(out) >= k:
            break
    return out


def save_run(
    session: Session,
    dataset: str,
    start: datetime,
    end: datetime,
    fidelity: str,
    metrics: dict[str, Any],
    profile_id: int | None,
) -> EvalRun:
    run = EvalRun(
        dataset=dataset,
        profile_id=profile_id,
        window_start=start,
        window_end=end,
        fidelity=fidelity,
        metrics=metrics,
    )
    session.add(run)
    session.flush()
    return run
