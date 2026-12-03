"""Celery application: queues, the one-minute tick, and task defaults.

Schedules live in Postgres (ADR-0008). Beat runs only `core.tick`, which will read due work from
the database and enqueue it. Run exactly one beat process.
"""

from typing import Any

from celery import Celery
from celery.signals import worker_process_init

from .core.config import get_settings
from .core.errors import PermanentError, RetryableError
from .core.jobs import run_once
from .core.logging import configure_logging, get_logger

settings = get_settings()
app = Celery("bsemc", broker=settings.redis_url, backend=None)
app.conf.update(
    task_acks_late=True,  # a crashed worker's task is redelivered; idempotency keys make that safe
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="process",
    task_routes={
        "bsemc.ingest.*": {"queue": "ingest"},
        "bsemc.llm.*": {"queue": "llm"},
        "bsemc.deliver.*": {"queue": "deliver"},
    },
    timezone="UTC",
    enable_utc=True,
    beat_schedule={"tick": {"task": "bsemc.core.tick", "schedule": 60.0}},
    broker_connection_retry_on_startup=True,
    # Our structlog output goes straight to stdout; Celery would otherwise re-log it as WARNING.
    worker_hijack_root_logger=False,
    worker_redirect_stdouts=False,
)

log = get_logger(__name__)


@worker_process_init.connect  # type: ignore[untyped-decorator]
def _init_worker(**_: Any) -> None:
    configure_logging(settings)


@app.task(name="bsemc.core.tick")  # type: ignore[untyped-decorator]
def tick() -> int:
    """Enqueue due work every minute: source ingestion and scheduled digests. Both are keyed, so a
    duplicate tick changes nothing."""
    ingest_due.delay()
    scheduled_digests.delay()
    universe_weekly.delay()
    return 3


@app.task(  # type: ignore[untyped-decorator]
    name="bsemc.core.ping",
    autoretry_for=(RetryableError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
)
def ping(key: str) -> bool:
    """Smoke task: runs at most once per key, however often it is enqueued."""
    return run_once("core.ping", key, lambda _c: {"pong": True}).ran


@app.task(name="bsemc.ingest.all", autoretry_for=(RetryableError,), retry_backoff=True, max_retries=3)  # type: ignore[untyped-decorator]
def ingest_due() -> dict[str, int]:
    """Ingest every source whose schedule is due (called by tick)."""
    from datetime import timedelta

    from sqlalchemy import select

    from .core.clock import utcnow
    from .core.db import session_scope
    from .pipeline import ingest
    from .sources.models import Source

    now = utcnow()
    # Claim due sources under row locks (SKIP LOCKED): two ticks or two workers can never fetch the
    # same source at once. Marking last_fetch_at in the same transaction makes the claim visible.
    with session_scope() as s:
        rows = s.scalars(
            select(Source).where(Source.enabled.is_(True)).with_for_update(skip_locked=True)
        ).all()
        due = [
            src.slug
            for src in rows
            if src.last_fetch_at is None or src.last_fetch_at <= now - timedelta(minutes=src.schedule_minutes)
        ]
        for src in rows:
            if src.slug in due:
                src.last_fetch_at = now
    if not due:
        return {"sources": 0}
    with session_scope() as s:
        rep = ingest(s, due)
        return {"sources": len(due), "documents": sum(r.new for r in rep.results)}


@app.task(name="bsemc.llm.research_run")  # type: ignore[untyped-decorator]
def research_run(watchlist: str, hours: int, do_ingest: bool, key: str) -> dict[str, object]:
    """Manual run from the admin UI: optional ingest, then a preview digest for the last `hours`."""
    from datetime import timedelta

    from .core.clock import utcnow
    from .core.db import session_scope
    from .llm.client import default_llm
    from .pipeline import build_digest, ingest

    def work(_c: object) -> dict[str, object]:
        end = utcnow()
        with session_scope() as s:
            if do_ingest:
                ingest(s)
            res = build_digest(
                s,
                watchlist,
                end - timedelta(hours=hours),
                end,
                period_key=f"manual-{key}",
                preview=True,
                llm=default_llm(),
            )
            return {"digest_id": res.digest.id, "selected": res.stats["selected"]}

    out = run_once("research_run", f"research:{watchlist}:{key}", work)
    return out.result or {}


@app.task(name="bsemc.llm.scheduled_digests")  # type: ignore[untyped-decorator]
def scheduled_digests() -> int:
    """Assemble each subscription's digest when its local send time has passed (period-keyed, so
    re-running is harmless). Assembled digests wait for human approval (club rule)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from sqlalchemy import select

    from .core.clock import utcnow
    from .core.db import session_scope
    from .delivery.digest import expire_unsent
    from .delivery.models import Subscription, Watchlist
    from .delivery.send import auto_send_enabled, send_digest
    from .llm.client import default_llm
    from .pipeline import build_digest, collection_coverage

    made = 0
    now = utcnow()
    with session_scope() as s:
        if n := expire_unsent(s, now):
            log.info("digest.expired", count=n)
        for sub in s.scalars(select(Subscription).where(Subscription.active.is_(True))).all():
            tz = ZoneInfo(sub.timezone)
            local = now.astimezone(tz)
            hh, mm = map(int, sub.send_time.split(":"))
            due_local = local.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if local < due_local or (sub.cadence == "weekly" and local.weekday() != (sub.weekday or 0)):
                continue
            if sub.cadence == "monthly":
                # The report for last month, built on the 1st (up to the 3rd if the worker was down).
                if local.day > 3:
                    continue
                last_month = (due_local.replace(day=1) - timedelta(days=1)).date()
                mperiod = f"monthly-{last_month:%Y-%m}"

                def monthly_work(
                    _c: object, wl_id: int = sub.watchlist_id, month: object = last_month
                ) -> dict[str, object]:
                    from .monthly import build_monthly

                    w = s.get(Watchlist, wl_id)
                    if w is None:
                        raise PermanentError(f"monthly report for {month}: watchlist missing")
                    res = build_monthly(s, w.slug, month, llm=default_llm())  # type: ignore[arg-type]
                    out: dict[str, object] = {"digest_id": res.digest.id}
                    if res.digest.status == "assembled" and auto_send_enabled(s, w.id):
                        s.commit()
                        out["sent"] = send_digest(s, res.digest.id, auto=True)
                    return out

                made += int(run_once("digest", f"digest:{sub.watchlist_id}:{mperiod}", monthly_work).ran)
                continue
            span = timedelta(days=7 if sub.cadence == "weekly" else 1)
            end = due_local.astimezone(ZoneInfo("UTC"))
            wl = s.get(Watchlist, sub.watchlist_id)
            period = f"{sub.cadence}-{due_local.date().isoformat()}"
            key = f"digest:{sub.watchlist_id}:{period}"

            def work(
                _c: object,
                wl: Watchlist | None = wl,
                end: datetime = end,
                span: timedelta = span,
                period: str = period,
                cadence: str = sub.cadence,
            ) -> dict[str, object]:
                if wl is None:
                    raise PermanentError(f"digest period {period}: watchlist missing")
                if collection_coverage(s, end - span, end) == 0:
                    # The engine was off for the whole window: no briefing rather than a false "quiet day".
                    # Overview lists the day under missed briefings.
                    log.warning("digest.skipped_no_collection", period=period)
                    return {"skipped": "no source collection in the window"}
                res = build_digest(
                    s, wl.slug, end - span, end, cadence=cadence, period_key=period, llm=default_llm()
                )
                out: dict[str, object] = {"digest_id": res.digest.id}
                if res.digest.status == "assembled" and auto_send_enabled(s, wl.id):
                    s.commit()
                    out["sent"] = send_digest(
                        s, res.digest.id, auto=True
                    )  # full auto, switched on in the admin
                return out

            made += int(run_once("digest", key, work).ran)
    return made


@app.task(name="bsemc.ingest.universe_weekly")  # type: ignore[untyped-decorator]
def universe_weekly() -> bool:
    """Rebuild the EM universe once a week (club scope 3.2). Keyed by ISO week, so the minute tick
    starts it at most once; a failed week is retried on the next tick."""
    from .core.clock import utcnow
    from .core.db import session_scope
    from .universe.service import refresh

    year, week, _ = utcnow().isocalendar()

    def work(_c: object) -> dict[str, object]:
        with session_scope() as s:
            r = refresh(s, user_agent=settings.user_agent)
            return {"members": r.members, "priced": r.with_metrics, "as_of": r.as_of}

    return bool(run_once("universe", f"universe:{year}-W{week:02d}", work).ran)
