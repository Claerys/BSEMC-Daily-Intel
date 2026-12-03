"""Admin and inspection API (FR1 to FR8). Thin: each route calls services or reads tables."""

import re
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..analysis.models import Implication, Interpretation
from ..analysis.service import short_name
from ..core.clock import utcnow
from ..core.db import session_factory
from ..core.errors import NotFoundError, PermanentError
from ..delivery.models import Delivery, Digest, DigestItem, Recipient, Subscription, Watchlist, WatchlistItem
from ..delivery.naming import briefing_kind, briefing_title
from ..documents.models import Document
from ..evaluation.models import Feedback
from ..events.cluster import clean_title
from ..events.models import Event, EventDocument, EventEntity
from ..events.taxonomy import type_label
from ..evidence.models import Claim, Fact, FactClaim
from ..knowledge.models import Entity, Exposure, Security
from ..knowledge.service import resolve_security
from ..llm.models import LLMCall
from ..scoring.models import EventScore, ScoringProfile
from ..sources.models import FetchRun, Publisher, Source
from .auth import admin

router = APIRouter(prefix="/api", dependencies=admin)  # every route needs a signed-in admin


def db() -> Iterator[Session]:
    s = session_factory()()
    try:
        yield s
        s.commit()
    except BaseException:
        s.rollback()
        raise
    finally:
        s.close()


# ---------------- overview ----------------


@router.get("/overview")
def overview(s: Session = Depends(db)) -> dict[str, Any]:
    day = utcnow() - timedelta(days=1)
    return {
        "documents_24h": s.scalar(
            select(func.count()).select_from(Document).where(Document.first_seen_at >= day)
        ),
        "events_open": s.scalar(select(func.count()).select_from(Event).where(Event.status == "open")),
        "digests": s.scalar(select(func.count()).select_from(Digest)),
        "llm_calls_24h": s.scalar(select(func.count()).select_from(LLMCall).where(LLMCall.created_at >= day)),
        "llm_cost_usd_24h": float(
            s.scalar(select(func.coalesce(func.sum(LLMCall.cost_usd), 0)).where(LLMCall.created_at >= day))
            or 0
        ),
        "active_profile": s.scalars(
            select(ScoringProfile)
            .where(ScoringProfile.status == "active")
            .order_by(desc(ScoringProfile.version))
        )
        .first()
        .version  # type: ignore[union-attr]
        if s.scalars(select(ScoringProfile).where(ScoringProfile.status == "active")).first()
        else None,
    }


@router.get("/setup")
def setup(s: Session = Depends(db)) -> dict[str, Any]:
    """What a new install still needs, in the order a person would do it."""
    from ..core.config import get_settings
    from ..delivery.send import auto_send_enabled
    from ..delivery.transports import choose_transport

    cfg = get_settings()
    subs = s.execute(
        select(Subscription, Recipient)
        .join(Recipient, Recipient.id == Subscription.recipient_id)
        .where(Subscription.active.is_(True))
    ).all()
    real = [r for _, r in subs if not r.email.endswith(("@example.org", "@example.com"))]
    placeholder = [r.email for _, r in subs if r.email.endswith(("@example.org", "@example.com"))]
    transport = choose_transport(cfg).name
    ingested = s.scalar(select(func.count()).select_from(FetchRun)) or 0
    holding_weights = list(
        s.scalars(
            select(WatchlistItem.weight).where(
                WatchlistItem.removed_at.is_(None), WatchlistItem.role == "holding"
            )
        )
    )
    weighted = bool(holding_weights) and all(w for w in holding_weights)
    built = s.scalar(select(func.count()).select_from(Digest)) or 0
    ua = cfg.user_agent
    steps = [
        {
            "key": "admin",
            "label": "Admin sign-in set",
            "done": True,
            "hint": "Change it any time: uv run bsemc admin-user <name> in backend/.",
        },
        {
            "key": "contact",
            "label": "SEC contact email set",
            "done": "@" in ua and "example." not in ua,
            "hint": "SEC EDGAR needs a contact. Set BSEMC_USER_AGENT in backend/.env to a club address.",
        },
        {
            "key": "email",
            "label": "Email sending set up",
            "done": transport != "outbox",
            "hint": "Set BSEMC_RESEND_API_KEY and BSEMC_MAIL_FROM in backend/.env. Until then, sent "
            "briefings are saved as .eml files in var/outbox.",
        },
        {
            "key": "recipients",
            "label": "Real recipients added",
            "done": bool(real) and not placeholder,
            "hint": (f"Pause the placeholder {', '.join(placeholder)} on Recipients. " if placeholder else "")
            + "Add the people who should receive briefings.",
        },
        {
            "key": "weights",
            "label": "Portfolio weights aligned with FactSet",
            "done": weighted,
            "hint": "The portfolio return uses equal weights for now, so it will not match the club's "
            "portfolio on FactSet. Add each holding's weight to data/private/watchlists.yaml (never "
            "committed) and the return switches to weighted.",
        },
        {
            "key": "ingest",
            "label": "Sources collected at least once",
            "done": ingested > 0,
            "hint": "The worker collects on its own schedule; Run research now starts one immediately.",
        },
        {
            "key": "briefing",
            "label": "First briefing built",
            "done": built > 0,
            "hint": "Run research now builds a preview briefing in a few minutes.",
        },
    ]
    return {
        "steps": steps,
        "done": all(x["done"] for x in steps),
        "next": _next_briefing(s, auto_send_enabled),
        "missed": _missed_briefings(s),
    }


def _missed_briefings(s: Session, days: int = 7) -> list[dict[str, str]]:
    """Scheduled days in the last week with no briefing: the worker was not running at send time
    (laptop asleep, Docker stopped). Only days after the first scheduled briefing count."""
    from zoneinfo import ZoneInfo

    now = utcnow()
    out: dict[str, dict[str, str]] = {}
    for sub in s.scalars(
        select(Subscription).where(Subscription.active.is_(True), Subscription.cadence == "daily")
    ):
        keys = set(
            s.scalars(
                select(Digest.period_key).where(
                    Digest.watchlist_id == sub.watchlist_id, Digest.cadence == "daily"
                )
            )
        )
        firsts = sorted(k for k in keys if k.startswith("daily-"))
        if not firsts:
            continue
        local = now.astimezone(ZoneInfo(sub.timezone))
        hh, mm = map(int, sub.send_time.split(":"))
        for back in range(days, -1, -1):
            day = (local - timedelta(days=back)).date()
            due = datetime.combine(day, datetime.min.time(), ZoneInfo(sub.timezone)).replace(
                hour=hh, minute=mm
            )
            key = f"daily-{day.isoformat()}"
            if due > local or key <= firsts[0] or key in keys:
                continue
            out[key] = {"day": f"{day:%a} {day.day} {day:%b}", "at": f"{sub.send_time} {sub.timezone}"}
    return [out[k] for k in sorted(out)]


def _next_briefing(s: Session, auto_send_enabled: Any) -> dict[str, Any] | None:
    """The soonest scheduled briefing across active subscriptions, with what will happen to it."""
    from zoneinfo import ZoneInfo

    now = utcnow()
    best: tuple[datetime, Subscription] | None = None
    for sub in s.scalars(select(Subscription).where(Subscription.active.is_(True))):
        tz = ZoneInfo(sub.timezone)
        local = now.astimezone(tz)
        hh, mm = map(int, sub.send_time.split(":"))
        for add in range(8):
            cand = (local + timedelta(days=add)).replace(hour=hh, minute=mm, second=0, microsecond=0)
            if cand <= local or (sub.cadence == "weekly" and cand.weekday() != (sub.weekday or 0)):
                continue
            if best is None or cand < best[0]:
                best = (cand, sub)
            break
    if best is None:
        return None
    at, sub = best
    return {
        "at": at.isoformat(),
        "local": f"{at:%a} {at.day} {at:%b}, {at:%H:%M}",
        "timezone": sub.timezone,
        "cadence": sub.cadence,
        "auto_send": auto_send_enabled(s, sub.watchlist_id),
    }


@router.get("/securities/exchanges")
def exchanges(s: Session = Depends(db)) -> list[dict[str, Any]]:
    """Exchanges that have at least one security in the knowledge base."""
    rows = s.execute(select(Security.mic, func.count()).group_by(Security.mic).order_by(Security.mic))
    return [{"mic": m, "securities": n} for m, n in rows]


@router.get("/sources")
def sources(s: Session = Depends(db)) -> list[dict[str, Any]]:
    out = []
    for src in s.scalars(select(Source).order_by(Source.slug)):
        last = s.scalars(
            select(FetchRun).where(FetchRun.source_id == src.id).order_by(desc(FetchRun.id))
        ).first()
        week = utcnow() - timedelta(days=7)
        n7 = s.scalar(
            select(func.count())
            .select_from(Document)
            .where(Document.source_id == src.id, Document.first_seen_at >= week)
        )
        out.append(
            {
                "slug": src.slug,
                "name": src.name,
                "fetcher": src.fetcher,
                "enabled": src.enabled,
                "schedule_minutes": src.schedule_minutes,
                "last_fetch_at": src.last_fetch_at,
                "last_status": last.status if last else None,
                "last_new": last.new if last else None,
                "last_errors": (last.detail or {}).get("errors", [])[:3] if last else [],
                "documents_7d": n7,
            }
        )
    return out


# ---------------- watchlists (FR1) ----------------


class AddSecurity(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    mic: str | None = Field(default=None, max_length=10)
    weight: float | None = Field(default=None, ge=0)
    role: str = Field(default="holding", pattern="^(holding|watch|benchmark)$")


@router.get("/watchlists")
def watchlists(s: Session = Depends(db)) -> list[dict[str, Any]]:
    out = []
    for wl in s.scalars(select(Watchlist).order_by(Watchlist.id)):
        items = s.execute(
            select(WatchlistItem, Security)
            .join(Security, Security.id == WatchlistItem.security_id)
            .where(WatchlistItem.watchlist_id == wl.id, WatchlistItem.removed_at.is_(None))
        ).all()
        issuers = dict(
            s.execute(
                select(Entity.id, Entity.slug).where(
                    Entity.id.in_([sec.issuer_entity_id for _, sec in items] or [-1])
                )
            ).all()
        )
        out.append(
            {
                "id": wl.id,
                "slug": wl.slug,
                "name": wl.name,
                "preferences": wl.preferences,
                "items": [
                    {
                        "id": i.id,
                        "security_id": sec.id,
                        "name": sec.name,
                        "mic": sec.mic,
                        "code": sec.local_code,
                        "kind": sec.kind,
                        "role": i.role,
                        "weight": i.weight,
                        "issuer": issuers.get(sec.issuer_entity_id),
                    }
                    for i, sec in items
                ],
            }
        )
    return out


@router.get("/securities/resolve")
def resolve(code: str, mic: str | None = None, s: Session = Depends(db)) -> list[dict[str, Any]]:
    """Ticker -> candidate listings. More than one result means the admin must pick an exchange."""
    try:
        found = resolve_security(s, code, mic)
    except NotFoundError:
        found = []
    return [
        {
            "id": x.id,
            "name": x.name,
            "mic": x.mic,
            "code": x.local_code,
            "currency": x.currency,
            "kind": x.kind,
        }
        for x in found
    ]


@router.post("/watchlists/{watchlist_id}/items")
def add_item(watchlist_id: int, body: AddSecurity, s: Session = Depends(db)) -> dict[str, Any]:
    found = resolve_security(s, body.code, body.mic) if body.mic else resolve_security(s, body.code)
    if not found:
        raise HTTPException(
            404,
            f"unknown security {body.code}; add it to data/registry/knowledge.yaml with its exchange first",
        )
    if len(found) > 1:
        raise HTTPException(
            409,
            {
                "error": "ambiguous ticker: choose an exchange",
                "candidates": [f"{x.mic}:{x.local_code} {x.name}" for x in found],
            },
        )
    sec = found[0]
    item = s.scalars(
        select(WatchlistItem).where(
            WatchlistItem.watchlist_id == watchlist_id, WatchlistItem.security_id == sec.id
        )
    ).first()
    if item is None:
        item = WatchlistItem(watchlist_id=watchlist_id, security_id=sec.id)
        s.add(item)
    item.weight, item.role, item.removed_at = body.weight, body.role, None
    s.flush()
    return {"id": item.id, "security": f"{sec.mic}:{sec.local_code}", "name": sec.name}


class TickersIn(BaseModel):
    csv: str = Field(min_length=1, max_length=200_000)
    replace: bool = False


@router.post("/watchlists/{watchlist_id}/import")
def import_csv(watchlist_id: int, body: TickersIn, s: Session = Depends(db)) -> dict[str, list[str]]:
    """The club's tickers.csv (ticker,exchange,name,role). Unknown securities are listed, not added."""
    from dataclasses import asdict

    from ..delivery.tickers import import_tickers

    wl = s.get(Watchlist, watchlist_id)
    if wl is None:
        raise HTTPException(404, "no such watchlist")
    return asdict(import_tickers(s, wl, body.csv, body.replace))


@router.get("/watchlists/{watchlist_id}/export.csv", response_class=PlainTextResponse)
def export_csv(watchlist_id: int, s: Session = Depends(db)) -> PlainTextResponse:
    from ..delivery.tickers import export_tickers

    wl = s.get(Watchlist, watchlist_id)
    if wl is None:
        raise HTTPException(404, "no such watchlist")
    return PlainTextResponse(
        export_tickers(s, wl),
        media_type="text/csv",
        headers={"content-disposition": f'attachment; filename="tickers-{wl.slug}.csv"'},
    )


@router.delete("/watchlists/{watchlist_id}/items/{item_id}")
def remove_item(watchlist_id: int, item_id: int, s: Session = Depends(db)) -> dict[str, str]:
    item = s.get(WatchlistItem, item_id)
    if item is None or item.watchlist_id != watchlist_id:
        raise HTTPException(404, "no such item")
    item.removed_at = utcnow()  # soft delete: past digests stay explainable
    return {"status": "removed"}


# ---------------- delivery mode: approval or full auto ----------------


class DeliveryModeIn(BaseModel):
    auto_send: bool
    by: str = Field(min_length=1, max_length=200)


def _delivery(s: Session, wl: Watchlist) -> dict[str, Any]:
    from ..core.config import get_settings
    from ..delivery.send import auto_send_enabled

    mode = (wl.preferences or {}).get("delivery", {})
    settings = get_settings()
    return {
        "watchlist_id": wl.id,
        "auto_send": auto_send_enabled(s, wl.id),
        "forced_by_env": not settings.require_approval,
        "changed_by": mode.get("changed_by"),
        "changed_at": mode.get("changed_at"),
        "transport": "resend" if settings.resend_api_key else "smtp" if settings.smtp_host else "outbox",
        "mail_from": settings.mail_from,
        "active_recipients": s.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.watchlist_id == wl.id, Subscription.active.is_(True))
        ),
    }


@router.get("/watchlists/{watchlist_id}/delivery")
def get_delivery(watchlist_id: int, s: Session = Depends(db)) -> dict[str, Any]:
    wl = s.get(Watchlist, watchlist_id)
    if wl is None:
        raise HTTPException(404, "no such watchlist")
    return _delivery(s, wl)


@router.put("/watchlists/{watchlist_id}/delivery")
def set_delivery(watchlist_id: int, body: DeliveryModeIn, s: Session = Depends(db)) -> dict[str, Any]:
    wl = s.get(Watchlist, watchlist_id)
    if wl is None:
        raise HTTPException(404, "no such watchlist")
    prefs = dict(wl.preferences or {})
    prefs["delivery"] = {
        "auto_send": body.auto_send,
        "changed_by": body.by,
        "changed_at": utcnow().isoformat(),
    }
    wl.preferences = prefs  # reassign so SQLAlchemy sees the JSON change
    s.flush()
    return _delivery(s, wl)


# ---------------- recipients and schedules (FR2) ----------------


class SubscriptionIn(BaseModel):
    email: EmailStr
    name: str | None = None
    watchlist_id: int
    cadence: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")
    send_time: str = Field(default="07:30", pattern=r"^\d{2}:\d{2}$")
    timezone: str = "Europe/Rome"  # Milan, the club's home
    weekday: int | None = Field(default=None, ge=0, le=6)


@router.get("/subscriptions")
def subscriptions(s: Session = Depends(db)) -> list[dict[str, Any]]:
    rows = s.execute(
        select(Subscription, Recipient).join(Recipient, Recipient.id == Subscription.recipient_id)
    ).all()
    return [
        {
            "id": sub.id,
            "email": r.email,
            "name": r.name,
            "watchlist_id": sub.watchlist_id,
            "cadence": sub.cadence,
            "send_time": sub.send_time,
            "timezone": sub.timezone,
            "weekday": sub.weekday,
            "active": sub.active,
        }
        for sub, r in rows
    ]


@router.post("/subscriptions")
def add_subscription(body: SubscriptionIn, s: Session = Depends(db)) -> dict[str, Any]:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        ZoneInfo(body.timezone)
    except ZoneInfoNotFoundError as e:
        raise HTTPException(422, f"unknown timezone {body.timezone}") from e
    r = s.scalars(select(Recipient).where(Recipient.email == body.email)).first() or Recipient(
        email=body.email, name=body.name
    )
    s.add(r)
    s.flush()
    sub = s.scalars(
        select(Subscription).where(
            Subscription.recipient_id == r.id,
            Subscription.watchlist_id == body.watchlist_id,
            Subscription.cadence == body.cadence,
        )
    ).first()
    if sub is None:
        sub = Subscription(recipient_id=r.id, watchlist_id=body.watchlist_id, cadence=body.cadence)
        s.add(sub)
    sub.send_time, sub.timezone, sub.weekday, sub.active = body.send_time, body.timezone, body.weekday, True
    s.flush()
    return {"id": sub.id}


@router.delete("/subscriptions/{sub_id}")
def remove_subscription(sub_id: int, s: Session = Depends(db)) -> dict[str, str]:
    sub = s.get(Subscription, sub_id)
    if sub is None:
        raise HTTPException(404, "no such subscription")
    sub.active = False
    return {"status": "deactivated"}


# ---------------- runs (FR4, FR5) ----------------


class RunIn(BaseModel):
    watchlist: str = "flagship-one"
    hours: int = Field(default=24, ge=1, le=24 * 14)
    ingest: bool = True


@router.post("/runs")
def trigger_run(body: RunIn) -> dict[str, str]:
    from ..worker import research_run

    task = research_run.delay(body.watchlist, body.hours, body.ingest, utcnow().strftime("%Y%m%dT%H%M"))
    return {"task_id": task.id, "status": "queued"}


@router.get("/runs")
def runs(s: Session = Depends(db)) -> list[dict[str, Any]]:
    from ..core.jobs import JobRun

    rows = s.scalars(select(JobRun).order_by(desc(JobRun.id)).limit(50))
    return [
        {
            "id": r.id,
            "task": r.task,
            "key": r.idempotency_key,
            "status": r.status,
            "attempts": r.attempts,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
            "error": r.error,
            "result": r.result,
        }
        for r in rows
    ]


# ---------------- digests ----------------


@router.get("/digests")
def digests(s: Session = Depends(db)) -> list[dict[str, Any]]:
    rows = s.scalars(select(Digest).order_by(desc(Digest.id)).limit(60))
    return [
        {
            "id": d.id,
            "watchlist_id": d.watchlist_id,
            "cadence": d.cadence,
            "period_key": d.period_key,
            "status": d.status,
            "day_kind": d.day_kind,
            "subject": d.subject,
            "title": briefing_title(d.cadence, d.period_key, d.window_end),
            "kind": briefing_kind(d.period_key),
            "window_start": d.window_start,
            "window_end": d.window_end,
            "created_at": d.created_at,
            "stats": d.stats,
            "approved_by": d.approved_by,
        }
        for d in rows
    ]


@router.get("/digests/{digest_id}")
def digest(digest_id: int, s: Session = Depends(db)) -> dict[str, Any]:
    d = s.get(Digest, digest_id)
    if d is None:
        raise HTTPException(404, "no such digest")
    items = list(s.scalars(select(DigestItem).where(DigestItem.digest_id == d.id).order_by(DigestItem.rank)))
    labels: dict[int, Feedback] = {}  # the latest label per item, so a reload shows what was saved
    for f in s.scalars(
        select(Feedback)
        .where(Feedback.digest_item_id.in_([i.id for i in items] or [-1]))
        .order_by(Feedback.id)
    ):
        if f.digest_item_id is not None:
            labels[f.digest_item_id] = f
    deliveries = s.scalars(select(Delivery).where(Delivery.digest_id == d.id))
    return {
        "id": d.id,
        "subject": d.subject,
        "title": briefing_title(d.cadence, d.period_key, d.window_end),
        "kind": briefing_kind(d.period_key),
        "cadence": d.cadence,
        "window_start": d.window_start,
        "window_end": d.window_end,
        "status": d.status,
        "day_kind": d.day_kind,
        "stats": d.stats,
        "approved_by": d.approved_by,
        "items": [
            {
                "id": i.id,
                "event_id": i.event_id,
                "section": i.section,
                "rank": i.rank,
                "score": i.score,
                "content": i.content,
                "label": labels[i.id].label if i.id in labels else None,
                "labelled_by": labels[i.id].labelled_by if i.id in labels else None,
            }
            for i in items
        ],
        "deliveries": [
            {
                "recipient_id": x.recipient_id,
                "status": x.status,
                "transport": x.transport,
                "sent_at": x.sent_at,
                "error": x.error,
            }
            for x in deliveries
        ],
    }


@router.get("/digests/{digest_id}/html", response_class=HTMLResponse)
def digest_html(digest_id: int, s: Session = Depends(db)) -> str:
    d = s.get(Digest, digest_id)
    if d is None:
        raise HTTPException(404, "no such digest")
    return d.html


@router.get("/digests/{digest_id}/post", response_class=PlainTextResponse)
def digest_post(digest_id: int, s: Session = Depends(db)) -> str:
    """The briefing as a plain-text post for the BSEMC channel."""
    from ..delivery.channel import channel_post

    d = s.get(Digest, digest_id)
    if d is None:
        raise HTTPException(404, "no such digest")
    items = list(s.scalars(select(DigestItem).where(DigestItem.digest_id == d.id).order_by(DigestItem.rank)))
    return channel_post(d, items)


class ApproveIn(BaseModel):
    by: str = Field(min_length=1, max_length=200)


@router.post("/digests/{digest_id}/approve")
def approve(digest_id: int, body: ApproveIn, s: Session = Depends(db)) -> dict[str, str]:
    d = s.get(Digest, digest_id)
    if d is None or d.status not in ("assembled", "approved"):
        raise HTTPException(409, "only an assembled digest can be approved")
    d.status, d.approved_by = "approved", body.by
    return {"status": "approved"}


@router.post("/digests/{digest_id}/send")
def send(digest_id: int, s: Session = Depends(db)) -> dict[str, int]:
    from ..delivery.send import send_digest

    try:
        return send_digest(s, digest_id)
    except PermanentError as e:
        raise HTTPException(409, str(e)) from e


# ---------------- findings: the evidence chain (FR6) ----------------

_OLD_REL = re.compile(r"^path to (.+) weight ([\d.]+)$")
_OLD_MAT = re.compile(r"^([a-z]+(?:\.[a-z_]+)+) prior ([\d.]+)(.*)$")
_STATUS_WORDS = {
    "primary_confirmed": "Confirmed by the primary source",
    "well_sourced": "Well-sourced",
    "unverified": "Unverified",
    "disputed": "Disputed",
}


def plain_explanation(x: dict[str, Any], s: Session) -> dict[str, Any]:
    """Scores stored before the wording change read "path to X weight 0.95"; say it in plain words."""
    out = dict(x)
    rel = str(x.get("relevance") or "")
    if m := _OLD_REL.match(rel):
        ent = s.scalars(select(Entity).where(Entity.name == m.group(1))).first()
        name = short_name(ent.name, ent.attrs) if ent else m.group(1)
        out["relevance"] = f"Linked to {name} (path strength {float(m.group(2)):.2f})"
    elif rel == "in the watchlist's macro scope":
        out["relevance"] = "Part of the watchlist's macro themes"
    if m := _OLD_MAT.match(str(x.get("materiality") or "")):
        rest = re.sub(
            r", (\d+) independent sources", r"; more for coverage by \1 independent sources", m.group(3)
        )
        rest = re.sub(r", move of ([\d.]+%)", r"; more for a \1 move", rest)
        out["materiality"] = (
            f"{type_label(m.group(1)).capitalize()} news starts at {float(m.group(2)):g}{rest}"
        )
    ev = str(x.get("evidence") or "")
    status, _, reason = ev.partition(": ")
    if status in _STATUS_WORDS:
        out["evidence"] = f"{_STATUS_WORDS[status]}: {reason}" if reason else _STATUS_WORDS[status]
    return out


@router.get("/events/{event_id}")
def event_detail(event_id: int, s: Session = Depends(db)) -> dict[str, Any]:
    ev = s.get(Event, event_id)
    if ev is None:
        raise HTTPException(404, "no such event")
    docs = s.execute(
        select(EventDocument, Document, Publisher)
        .join(Document, Document.id == EventDocument.document_id)
        .outerjoin(Publisher, Publisher.id == Document.publisher_id)
        .where(EventDocument.event_id == ev.id)
    ).all()
    ents = s.execute(
        select(EventEntity, Entity)
        .join(Entity, Entity.id == EventEntity.entity_id)
        .where(EventEntity.event_id == ev.id)
    ).all()
    facts = list(s.scalars(select(Fact).where(Fact.event_id == ev.id).order_by(Fact.id)))
    claims = {c.id: c for c in s.scalars(select(Claim).where(Claim.event_id == ev.id))}
    links = (
        s.scalars(select(FactClaim).where(FactClaim.fact_id.in_([f.id for f in facts]))).all()
        if facts
        else []
    )
    interp = s.scalars(
        select(Interpretation).where(Interpretation.event_id == ev.id, Interpretation.superseded.is_(False))
    ).first()
    imps = s.execute(
        select(Implication, Entity)
        .join(Entity, Entity.id == Implication.entity_id)
        .where(Implication.event_id == ev.id)
    ).all()
    scores = s.scalars(
        select(EventScore).where(EventScore.event_id == ev.id).order_by(desc(EventScore.id))
    ).all()
    labels = s.scalars(select(Feedback).where(Feedback.event_id == ev.id)).all()
    return {
        "event": {
            "id": ev.id,
            "title": ev.title,
            "type": ev.event_type,
            "status": ev.status,
            "first_reported_at": ev.first_reported_at,
            "last_document_at": ev.last_document_at,
            "documents": ev.document_count,
            "independent_sources": ev.independent_source_count,
            "primary_source": ev.primary_source_present,
            "best_tier": ev.best_tier,
        },
        "entities": [
            {
                "slug": e.slug,
                "name": short_name(e.name, e.attrs),
                "kind": e.kind,
                "role": ee.role,
                "weight": ee.weight,
            }
            for ee, e in ents
        ],
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "url": d.url,
                "publisher": p.domain if p else None,
                "role_of_publisher": p.role if p else None,
                "tier": p.tier if p else None,
                "link_role": ed.role,
                "linked_by": ed.linked_by,
                "similarity": ed.similarity,
                "needs_review": ed.needs_review,
                "published_at": d.published_at,
                "first_seen_at": d.first_seen_at,
                "flags": d.flags,
            }
            for ed, d, p in sorted(docs, key=lambda r: r[1].published_at or r[1].first_seen_at)
        ],
        "facts": [
            {
                "id": f.id,
                "statement": clean_title(f.statement),
                "predicate": f.predicate,
                "value": float(f.value) if f.value is not None else None,
                "unit": f.unit,
                "status": f.status,
                "reason": f.status_reason,
                "claims": [
                    {
                        "id": c.id,
                        "document_id": c.document_id,
                        "quote": c.quote,
                        "extractor": c.extractor,
                        "stance": fc.stance,
                    }
                    for fc in links
                    if fc.fact_id == f.id
                    for c in [claims.get(fc.claim_id)]
                    if c
                ],
            }
            for f in facts
        ],
        "interpretation": None
        if interp is None
        else {
            "what_happened": interp.what_happened,
            "why_it_matters": interp.why_it_matters,
            "uncertainty": interp.uncertainty,
            "method": interp.method,
            "cited_fact_ids": interp.cited_fact_ids,
        },
        "implications": [
            {
                "entity": short_name(e.name, e.attrs),
                "slug": e.slug,
                "direction": i.direction,
                "path_weight": i.path_weight,
                "path": i.path,
            }
            for i, e in imps
        ],
        "scores": [
            {
                "watchlist_id": x.watchlist_id,
                "profile_id": x.profile_id,
                "overall": x.overall,
                "passed_gates": x.passed_gates,
                "section": x.section,
                "dimensions": {
                    k: getattr(x, k)
                    for k in (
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
                "explanation": plain_explanation(x.explanation, s),
            }
            for x in scores[:3]
        ],
        "feedback": [
            {"label": f.label, "by": f.labelled_by, "note": f.note, "at": f.created_at} for f in labels
        ],
    }


# ---------------- feedback (FR7) ----------------


class FeedbackIn(BaseModel):
    event_id: int | None = None
    digest_item_id: int | None = None
    label: str = Field(pattern="^(useful|irrelevant|duplicate|misinterpreted|missed)$")
    by: str = Field(min_length=1, max_length=60)
    note: str | None = Field(default=None, max_length=2000)
    url: str | None = Field(default=None, max_length=2000)


@router.post("/feedback")
def feedback(body: FeedbackIn, s: Session = Depends(db)) -> dict[str, int]:
    if body.label == "missed" and not body.url:
        raise HTTPException(422, "a missed-event report needs a URL")
    f = Feedback(
        event_id=body.event_id,
        digest_item_id=body.digest_item_id,
        label=body.label,
        labelled_by=body.by,
        note=body.note,
        url=body.url,
    )
    s.add(f)
    s.flush()
    return {"id": f.id}


@router.get("/quality")
def quality(s: Session = Depends(db)) -> dict[str, Any]:
    """Briefing quality from the club's labels: the latest label per item, per briefing, per section
    and per person, plus reported misses. Precision = useful / labelled."""
    labels: dict[int, Feedback] = {}
    missed = []
    for f in s.scalars(select(Feedback).order_by(Feedback.id)):
        if f.label == "missed":
            missed.append(f)
        elif f.digest_item_id is not None:
            labels[f.digest_item_id] = f
    items = s.execute(
        select(DigestItem, Digest)
        .join(Digest, Digest.id == DigestItem.digest_id)
        .where(~Digest.period_key.startswith("replay"))
    ).all()
    kinds = ("useful", "irrelevant", "duplicate", "misinterpreted")

    def blank() -> dict[str, Any]:
        return {"items": 0, "labelled": 0, **dict.fromkeys(kinds, 0), "top5_labelled": 0, "top5_useful": 0}

    per: dict[int, dict[str, Any]] = {}
    sections: dict[str, dict[str, Any]] = {}
    people: dict[str, dict[str, Any]] = {}
    total = blank()
    for it, d in items:
        row = per.setdefault(d.id, {**blank(), "digest": d})
        # a monthly report repeats daily items: its own row, but not counted twice in the totals
        agg = d.cadence != "monthly"
        for bucket in (row, sections.setdefault(it.section, blank()), total) if agg else (row,):
            bucket["items"] += 1
        lab = labels.get(it.id)
        if lab is None:
            continue
        who = people.setdefault(lab.labelled_by, blank())
        for bucket in (row, sections[it.section], total, who) if agg else (row,):
            bucket["labelled"] += 1
            bucket[lab.label] = bucket.get(lab.label, 0) + 1
            if it.rank <= 5:
                bucket["top5_labelled"] += 1
                bucket["top5_useful"] += int(lab.label == "useful")

    def rates(b: dict[str, Any]) -> dict[str, Any]:
        out = {k: v for k, v in b.items() if k != "digest"}
        out["precision"] = b["useful"] / b["labelled"] if b["labelled"] else None
        out["p_at_5"] = b["top5_useful"] / b["top5_labelled"] if b["top5_labelled"] else None
        return out

    briefings = []
    for row in sorted(per.values(), key=lambda r: r["digest"].window_end):
        d = row["digest"]
        briefings.append(
            {
                "id": d.id,
                "title": briefing_title(d.cadence, d.period_key, d.window_end),
                "kind": briefing_kind(d.period_key),
                "cadence": d.cadence,
                "status": d.status,
                "window_end": d.window_end,
                **rates(row),
            }
        )
    return {
        "total": rates(total),
        "briefings": briefings,
        "sections": {k: rates(v) for k, v in sections.items()},
        "people": {k: rates(v) for k, v in people.items()},
        "missed": [
            {"url": f.url, "by": f.labelled_by, "note": f.note, "at": f.created_at}
            for f in reversed(missed[-30:])
        ],
    }


@router.get("/feedback")
def feedback_list(s: Session = Depends(db)) -> list[dict[str, Any]]:
    return [
        {
            "id": f.id,
            "event_id": f.event_id,
            "label": f.label,
            "by": f.labelled_by,
            "note": f.note,
            "url": f.url,
            "at": f.created_at,
        }
        for f in s.scalars(select(Feedback).order_by(desc(Feedback.id)).limit(200))
    ]


@router.get("/companies/{slug}")
def company(slug: str, days: int = 90, s: Session = Depends(db)) -> dict[str, Any]:
    """One company's timeline (club scope 1.2): every event that names it or reaches it through a
    strong exposure path, with its evidence status, score and the briefings it appeared in."""
    from ..prices.models import PriceBar

    ent = s.scalars(select(Entity).where(Entity.slug == slug)).first()
    if ent is None:
        raise HTTPException(404, "no such company")
    since = utcnow() - timedelta(days=days)
    direct = set(s.scalars(select(EventEntity.event_id).where(EventEntity.entity_id == ent.id)))
    linked = {
        i.event_id: i
        for i in s.scalars(
            select(Implication).where(Implication.entity_id == ent.id, Implication.path_weight >= 0.15)
        )
    }
    ids = direct | set(linked)
    evs = list(
        s.scalars(
            select(Event)
            .where(Event.id.in_(ids or {-1}), Event.status != "merged", Event.first_reported_at >= since)
            .order_by(desc(Event.first_reported_at))
            .limit(300)
        )
    )
    ev_ids = [e.id for e in evs] or [-1]
    head: dict[int, Fact] = {}
    for f in s.scalars(select(Fact).where(Fact.event_id.in_(ev_ids)).order_by(Fact.id)):
        head.setdefault(f.event_id, f)
    score: dict[int, EventScore] = {}
    for sc in s.scalars(select(EventScore).where(EventScore.event_id.in_(ev_ids)).order_by(EventScore.id)):
        score[sc.event_id] = sc
    briefed: dict[int, list[dict[str, Any]]] = {}
    for item, dg in s.execute(
        select(DigestItem, Digest)
        .join(Digest, Digest.id == DigestItem.digest_id)
        .where(DigestItem.event_id.in_(ev_ids), ~Digest.period_key.startswith("replay"))
    ).all():
        briefed.setdefault(item.event_id, []).append(
            {
                "id": dg.id,
                "title": briefing_title(dg.cadence, dg.period_key, dg.window_end),
                "status": dg.status,
            }
        )
    sec = s.scalars(select(Security).where(Security.issuer_entity_id == ent.id).order_by(Security.id)).first()
    # what moves this company: its current exposure links from the registry (read-only)
    links = s.execute(
        select(Exposure, Entity)
        .join(Entity, Entity.id == Exposure.target_entity_id)
        .where(Exposure.entity_id == ent.id, Exposure.status == "active", Exposure.superseded_at.is_(None))
        .order_by(Exposure.weight.desc())
    ).all()
    moved_by = [
        {
            "name": short_name(t.name, t.attrs),
            "slug": t.slug,
            "kind": t.kind,
            "channel": x.channel,
            "weight": float(x.weight),
            "sensitivity": int(x.sensitivity),
        }
        for x, t in links
    ]
    prices = []
    if sec is not None:
        prices = [
            {"day": b.day.isoformat(), "close": b.close}
            for b in s.scalars(
                select(PriceBar)
                .where(PriceBar.security_id == sec.id, PriceBar.day >= since.date())
                .order_by(PriceBar.day)
            )
        ]
    return {
        "entity": {
            "slug": ent.slug,
            "name": short_name(ent.name, ent.attrs),
            "legal_name": ent.name,
            "kind": ent.kind,
            "country": ent.country_code,
        },
        "listing": {"mic": sec.mic, "code": sec.local_code, "currency": sec.currency} if sec else None,
        "prices": prices,
        "moved_by": moved_by,
        "events": [
            {
                "id": e.id,
                "title": e.title,
                "type": type_label(e.event_type),
                "first_reported_at": e.first_reported_at,
                "sources": e.independent_source_count,
                "primary": e.primary_source_present,
                "fact_status": head[e.id].status if e.id in head else None,
                "score": round(score[e.id].overall, 3) if e.id in score else None,
                "passed": score[e.id].passed_gates if e.id in score else None,
                "direct": e.id in direct,
                "direction": linked[e.id].direction if e.id in linked else None,
                "path_weight": round(linked[e.id].path_weight, 2) if e.id in linked else None,
                "briefings": briefed.get(e.id, []),
            }
            for e in evs
        ],
    }


SORTS = {
    "weight",
    "ret_1m",
    "ret_3m",
    "ret_6m",
    "ret_12m",
    "from_high",
    "vol_3m",
    "pe",
    "pb",
    "div_yield",
    "market_cap",
}


@router.get("/universe")
def universe(
    q: str | None = None,
    country: str | None = None,
    sector: str | None = None,
    sort: str = "weight",
    desc_order: bool = True,
    priced: bool = False,
    focus: bool = False,
    limit: int = 100,
    offset: int = 0,
    s: Session = Depends(db),
) -> dict[str, Any]:
    """The EM universe screener (club scope 3.2). Sorting by a metric puts names without it last."""
    from ..universe.models import UniverseMember
    from ..universe.service import display_name

    if sort not in SORTS:
        raise HTTPException(422, f"sort must be one of {sorted(SORTS)}")
    stmt = select(UniverseMember)
    if q:
        stmt = stmt.where(UniverseMember.name.ilike(f"%{q}%") | UniverseMember.local_code.ilike(f"{q}%"))
    if country:
        stmt = stmt.where(UniverseMember.country == country)
    if sector:
        stmt = stmt.where(UniverseMember.sector == sector)
    if priced:
        stmt = stmt.where(UniverseMember.symbol_status == "ok")
    if focus:
        stmt = stmt.where(UniverseMember.country.in_(_focus_markets(s) or ["--"]))
    rows = list(s.scalars(stmt))
    if sort == "weight":
        rows.sort(key=lambda m: m.index_weight, reverse=desc_order)
    else:
        have = [m for m in rows if (m.metrics or {}).get(sort) is not None]
        miss = [m for m in rows if (m.metrics or {}).get(sort) is None]
        have.sort(key=lambda m: float(m.metrics[sort]), reverse=desc_order)
        rows = have + miss
    watched = set(s.scalars(select(WatchlistItem.security_id).where(WatchlistItem.removed_at.is_(None))))
    page = rows[offset : offset + min(limit, 500)]
    issuer = dict(
        s.execute(
            select(Security.id, Entity.slug)
            .join(Entity, Entity.id == Security.issuer_entity_id)
            .where(Security.id.in_([m.security_id for m in page if m.security_id] or [-1]))
        ).all()
    )
    return {
        "total": len(rows),
        "items": [
            {
                "id": m.id,
                "name": display_name(m),
                "code": m.local_code,
                "symbol": m.yahoo_symbol,
                "symbol_status": m.symbol_status,
                "country": m.country,
                "currency": m.currency,
                "weight": m.index_weight,
                "source": m.source,
                "sector": m.sector,
                "industry": m.industry,
                "metrics": m.metrics or {},
                "metrics_at": m.metrics_at,
                "in_kb": m.security_id is not None,
                "issuer": issuer.get(m.security_id) if m.security_id else None,
                "watched": m.security_id in watched if m.security_id else False,
            }
            for m in page
        ],
    }


def _focus_markets(s: Session) -> list[str]:
    """The club's focus markets: the countries of the portfolio's holdings."""
    rows = s.scalars(
        select(Entity.country_code)
        .join(Security, Security.issuer_entity_id == Entity.id)
        .join(WatchlistItem, WatchlistItem.security_id == Security.id)
        .where(WatchlistItem.removed_at.is_(None), WatchlistItem.role == "holding", Entity.kind == "company")
    )
    return sorted({c for c in rows if c})


@router.get("/universe/meta")
def universe_meta(s: Session = Depends(db)) -> dict[str, Any]:
    from ..universe.models import UniverseMember

    total = s.scalar(select(func.count()).select_from(UniverseMember)) or 0
    as_of = s.scalar(select(func.max(UniverseMember.as_of)))
    priced = (
        s.scalar(select(func.count()).select_from(UniverseMember).where(UniverseMember.symbol_status == "ok"))
        or 0
    )
    countries = s.execute(
        select(UniverseMember.country, func.count(), func.sum(UniverseMember.index_weight))
        .group_by(UniverseMember.country)
        .order_by(func.sum(UniverseMember.index_weight).desc())
    ).all()
    sectors = s.execute(
        select(UniverseMember.sector, func.count())
        .where(UniverseMember.sector.is_not(None))
        .group_by(UniverseMember.sector)
        .order_by(func.count().desc())
    ).all()
    refreshed = s.scalar(select(func.max(UniverseMember.metrics_at)))
    return {
        "total": total,
        "priced": priced,
        "as_of": as_of,
        "refreshed_at": refreshed,
        "countries": [{"code": c, "members": n, "weight": round(w or 0, 2)} for c, n, w in countries if c],
        "sectors": [{"name": x, "members": n} for x, n in sectors],
        "focus": _focus_markets(s),
    }


class TrackIn(BaseModel):
    watchlist_id: int = 1
    role: str = Field(default="watch", pattern="^(holding|watch|benchmark)$")


@router.post("/universe/{member_id}/track")
def track(member_id: int, body: TrackIn, s: Session = Depends(db)) -> dict[str, Any]:
    """Put a universe member on a watchlist, creating its knowledge-base entry if needed."""
    from ..universe.models import UniverseMember
    from ..universe.service import ensure_security

    m = s.get(UniverseMember, member_id)
    if m is None:
        raise HTTPException(404, "no such member")
    try:
        sec = ensure_security(s, m)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    item = s.scalars(
        select(WatchlistItem).where(
            WatchlistItem.watchlist_id == body.watchlist_id, WatchlistItem.security_id == sec.id
        )
    ).first()
    if item is None:
        item = WatchlistItem(watchlist_id=body.watchlist_id, security_id=sec.id)
        s.add(item)
    item.role, item.removed_at = body.role, None
    s.flush()
    ent = s.get(Entity, sec.issuer_entity_id)
    return {"security": f"{sec.mic}:{sec.local_code}", "name": sec.name, "issuer": ent.slug if ent else None}


@router.get("/events")
def events(q: str | None = None, since_hours: int = 72, s: Session = Depends(db)) -> list[dict[str, Any]]:
    since: datetime = utcnow() - timedelta(hours=since_hours)
    stmt = select(Event).where(Event.status != "merged", Event.last_document_at >= since)
    if q:
        stmt = stmt.where(Event.title.ilike(f"%{q}%"))
    rows = s.scalars(stmt.order_by(desc(Event.independent_source_count)).limit(200))
    return [
        {
            "id": e.id,
            "title": e.title,
            "type": e.event_type,
            "documents": e.document_count,
            "independent_sources": e.independent_source_count,
            "primary": e.primary_source_present,
            "last_document_at": e.last_document_at,
        }
        for e in rows
    ]
