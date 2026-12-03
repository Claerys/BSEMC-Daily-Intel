from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import Engine, update

from bsemc.core.db import session_scope
from bsemc.core.jobs import JobRun, JobStatus, claim, get_job, run_once

pytestmark = pytest.mark.db


def test_same_key_claimed_by_exactly_one_of_many_concurrent_workers(engine: Engine) -> None:
    workers = 16
    barrier = Barrier(workers)

    def try_claim(_: int) -> bool:
        barrier.wait()  # release every claimer at the same moment
        with session_scope(engine) as s:
            return claim(s, "t", "digest:1:2026-12-01") is not None

    with ThreadPoolExecutor(workers) as pool:
        won = list(pool.map(try_claim, range(workers)))

    assert won.count(True) == 1
    with session_scope(engine) as s:
        job = get_job(s, "digest:1:2026-12-01")
        assert job is not None and job.attempts == 1


def test_run_once_runs_the_work_once_per_key(engine: Engine) -> None:
    calls: list[int] = []

    def work(_c: object) -> dict[str, int]:
        calls.append(1)
        return {"n": len(calls)}

    first = run_once("t", "k1", work, engine=engine)
    second = run_once("t", "k1", work, engine=engine)

    assert first.ran and first.result == {"n": 1}
    assert not second.ran
    assert len(calls) == 1


def test_failed_job_is_retried_with_attempt_count(engine: Engine) -> None:
    def boom(_c: object) -> None:
        raise RuntimeError("source down")

    with pytest.raises(RuntimeError):
        run_once("t", "k2", boom, engine=engine)
    with session_scope(engine) as s:
        job = get_job(s, "k2")
        assert job is not None and job.status == JobStatus.FAILED and "source down" in (job.error or "")

    retry = run_once("t", "k2", lambda c: {"attempt": c.attempt}, engine=engine)
    assert retry.ran and retry.result == {"attempt": 2}


def test_running_job_is_not_taken_over_until_its_lease_expires(engine: Engine) -> None:
    with session_scope(engine) as s:
        assert claim(s, "t", "k3", lease_seconds=600) is not None
    with session_scope(engine) as s:
        assert claim(s, "t", "k3") is None  # live lease: someone is on it

    with session_scope(engine) as s:  # simulate a worker that died long ago
        s.execute(
            update(JobRun).where(JobRun.idempotency_key == "k3").values(lease_expires_at=JobRun.created_at)
        )
    with session_scope(engine) as s:
        taken = claim(s, "t", "k3")
        assert taken is not None and taken.attempt == 2


def test_claim_rolls_back_with_the_callers_transaction(engine: Engine) -> None:
    with pytest.raises(ValueError), session_scope(engine) as s:
        claim(s, "t", "k4")
        raise ValueError("the job's own write failed")
    with session_scope(engine) as s:
        assert get_job(s, "k4") is None  # claim and writes commit together or not at all
