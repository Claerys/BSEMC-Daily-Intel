"""Job runs and idempotency (ADR-0008).

Celery delivers at least once, so any task can run twice, or concurrently on two workers. Every
task therefore has a natural idempotency key, and runs only after winning a claim on that key in
Postgres:

- no row yet                                 -> insert it as `running`: claimed
- row `succeeded`                            -> not claimed (the work is done)
- row `running` with a live lease            -> not claimed (someone else is on it)
- row `failed`, or `running` past its lease  -> taken over, attempts + 1: claimed

The claim is one INSERT ... ON CONFLICT DO UPDATE ... WHERE statement, so two concurrent claimers
cannot both win: Postgres makes the second wait for the first and then re-checks the WHERE.

`claim` can run inside the caller's own transaction, so a job's database writes and its claim
commit together. `run_once` wraps the common case of claim, run, then record the outcome.
"""

import enum
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Engine,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from .clock import utcnow
from .config import get_settings
from .db import Base, session_scope
from .logging import get_logger

log = get_logger(__name__)


class JobStatus(enum.StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class JobRun(Base):
    __tablename__ = "job_run"
    __table_args__ = (
        CheckConstraint("status in ('running','succeeded','failed')", name="status"),
        Index("ix_job_run_task_status", "task", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    task: Mapped[str] = mapped_column(String(200))
    idempotency_key: Mapped[str] = mapped_column(String(500), unique=True)
    status: Mapped[str] = mapped_column(String(20))
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    lease_expires_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


@dataclass(frozen=True)
class Claim:
    job_id: int
    attempt: int


def claim(
    session: Session,
    task: str,
    key: str,
    payload: dict[str, Any] | None = None,
    lease_seconds: int | None = None,
) -> Claim | None:
    """Try to claim `key`. Returns the claim, or None if the work is done or in progress elsewhere."""
    now = utcnow()
    lease = now + timedelta(seconds=lease_seconds or get_settings().job_lease_seconds)
    base = insert(JobRun).values(
        task=task,
        idempotency_key=key,
        status=JobStatus.RUNNING,
        attempts=1,
        payload=payload,
        started_at=now,
        lease_expires_at=lease,
    )
    t = JobRun.__table__.c
    stmt = base.on_conflict_do_update(
        index_elements=[t.idempotency_key],
        set_={
            "status": JobStatus.RUNNING,
            "attempts": t.attempts + 1,
            "started_at": now,
            "lease_expires_at": lease,
            "finished_at": None,
            "error": None,
        },
        where=(t.status == JobStatus.FAILED) | ((t.status == JobStatus.RUNNING) & (t.lease_expires_at < now)),
    ).returning(t.id, t.attempts)
    row = session.execute(stmt).first()
    return Claim(job_id=row.id, attempt=row.attempts) if row else None


def mark_succeeded(session: Session, job_id: int, result: dict[str, Any] | None = None) -> None:
    session.execute(
        update(JobRun)
        .where(JobRun.id == job_id)
        .values(status=JobStatus.SUCCEEDED, result=result, finished_at=utcnow(), lease_expires_at=None)
    )


def mark_failed(session: Session, job_id: int, error: str) -> None:
    session.execute(
        update(JobRun)
        .where(JobRun.id == job_id)
        .values(status=JobStatus.FAILED, error=error[:4000], finished_at=utcnow(), lease_expires_at=None)
    )


@dataclass(frozen=True)
class RunOutcome:
    ran: bool
    job_id: int | None = None
    result: dict[str, Any] | None = None


def run_once(
    task: str,
    key: str,
    fn: Callable[[Claim], dict[str, Any] | None],
    payload: dict[str, Any] | None = None,
    engine: Engine | None = None,
) -> RunOutcome:
    """Claim `key`, run `fn`, record the outcome. Skips quietly if the claim is not won.

    Use this when `fn` has its own transactions or external side effects. When the job's writes
    belong in one transaction with the claim, call `claim` inside that transaction instead.
    """
    with session_scope(engine) as s:
        c = claim(s, task, key, payload)
    if c is None:
        log.info("job.skipped", task=task, key=key)
        return RunOutcome(ran=False)
    try:
        result = fn(c)
    except Exception as e:
        with session_scope(engine) as s:
            mark_failed(s, c.job_id, f"{type(e).__name__}: {e}")
        log.warning("job.failed", task=task, key=key, attempt=c.attempt, error=str(e))
        raise
    with session_scope(engine) as s:
        mark_succeeded(s, c.job_id, result)
    log.info("job.succeeded", task=task, key=key, attempt=c.attempt)
    return RunOutcome(ran=True, job_id=c.job_id, result=result)


def get_job(session: Session, key: str) -> JobRun | None:
    return session.scalars(select(JobRun).where(JobRun.idempotency_key == key)).first()


def db_ping(session: Session) -> bool:
    return bool(session.execute(text("select 1")).scalar_one() == 1)
