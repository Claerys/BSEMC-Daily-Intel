from datetime import UTC, datetime, timedelta, timezone

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from bsemc import schema  # noqa: F401
from bsemc.api.main import app
from bsemc.core.clock import ensure_utc
from bsemc.core.config import Settings
from bsemc.core.db import Base


def test_settings_read_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BSEMC_ENV", "test")
    monkeypatch.setenv("BSEMC_JOB_LEASE_SECONDS", "120")
    s = Settings(_env_file=None)
    assert s.env == "test" and s.job_lease_seconds == 120


def test_ensure_utc_rejects_naive_and_converts_aware() -> None:
    with pytest.raises(ValueError):
        ensure_utc(datetime(2026, 12, 1, 7, 30))  # noqa: DTZ001
    hk = timezone(timedelta(hours=8))
    assert ensure_utc(datetime(2026, 12, 1, 7, 30, tzinfo=hk)) == datetime(2026, 11, 30, 23, 30, tzinfo=UTC)


def test_health_needs_no_dependencies() -> None:
    assert TestClient(app).get("/health").json() == {"status": "ok"}


@pytest.mark.db
def test_ready_reports_each_dependency(pg_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from bsemc.core import config, db

    monkeypatch.setenv("BSEMC_DATABASE_URL", pg_url)
    monkeypatch.setenv("BSEMC_REDIS_URL", "redis://127.0.0.1:1/0")  # nothing listens there
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    try:
        r = TestClient(app).get("/ready")
    finally:
        config.get_settings.cache_clear()
        db.get_engine.cache_clear()
    assert r.status_code == 503
    assert r.json()["postgres"] == "ok" and r.json()["redis"].startswith("fail")


@pytest.mark.db
def test_extensions_installed(engine: Engine) -> None:
    with engine.connect() as c:
        names = set(c.execute(text("select extname from pg_extension")).scalars())
    assert {"vector", "pg_trgm"} <= names


@pytest.mark.db
def test_models_match_migrations(engine: Engine) -> None:
    """Every model change needs a migration: autogenerate against head must find nothing."""
    with engine.connect() as c:
        diff = compare_metadata(MigrationContext.configure(c), Base.metadata)
    assert diff == []


def test_passwords_and_sessions() -> None:
    from bsemc.core.passwords import hash_password, sign_session, verify_password, verify_session

    h = hash_password("a long passphrase")
    assert "$" not in h and verify_password("a long passphrase", h)
    assert not verify_password("a long passphrase!", h) and not verify_password("x", "garbage")
    tok = sign_session("club", b"k", 60, now=1000)
    assert verify_session(tok, b"k", now=1050) == "club"
    assert verify_session(tok, b"k", now=1061) is None  # expired
    assert verify_session(tok, b"other", now=1050) is None  # wrong key
    assert verify_session(tok.replace("Y2x1Yg", "YWRtaW4"), b"k", now=1050) is None  # tampered user


def test_briefing_names_are_readable() -> None:
    from datetime import UTC, datetime

    from bsemc.delivery.naming import briefing_kind, briefing_subject, briefing_title

    end = datetime(2026, 11, 29, 7, 13, tzinfo=UTC)  # 08:13 in Milan
    assert briefing_title("daily", "daily-2026-11-30", end) == "Mon 30 Nov 2026"
    assert briefing_title("daily", "2026-11-29", end) == "Sun 29 Nov 2026"
    assert briefing_title("weekly", "weekly-2026-11-30", end) == "Week to Mon 30 Nov 2026"
    assert briefing_title("daily", "manual-20261129T0713", end) == "Manual run · Sun 29 Nov 2026, 08:13"
    assert briefing_title("daily", "replay-D-v2", end) == "Replay D (v2) · to Sun 29 Nov 2026"
    assert [briefing_kind(k) for k in ("daily-2026-11-30", "manual-x", "replay-A")] == [
        "scheduled",
        "manual",
        "replay",
    ]
    assert briefing_subject("daily", "daily-2026-11-30", end, 1).endswith("Mon 30 Nov 2026: 1 item")


def test_truncated_feed_titles_are_cut_back_cleanly() -> None:
    from bsemc.events.cluster import clean_title

    cut = "Samsung joins Tesla, China's Unitree in humanoid robot race; plans January debut of prototype: What we kno"
    assert clean_title(cut) == (
        "Samsung joins Tesla, China's Unitree in humanoid robot race; plans January debut of prototype"
    )
    assert clean_title("TSMC October revenue up 59.7%") == "TSMC October revenue up 59.7%"
    long_ok = "A" * 40 + " finished sentence that is long enough to pass the threshold for checks."
    assert clean_title(long_ok) == long_ok


def test_short_names() -> None:
    from bsemc.analysis.service import short_name

    assert short_name("Taiwan Semiconductor Manufacturing Co Ltd", {"short": "TSMC"}) == "TSMC"
    assert short_name("Samsung Electronics Co Ltd") == "Samsung Electronics"
    assert short_name("Nvidia Corp") == "Nvidia"


def test_publisher_labels_are_short_and_readable() -> None:
    from bsemc.delivery.digest import publisher_label

    assert publisher_label("ABC News - Breaking News, Latest News and Videos", "abcnews.com") == "ABC News"
    assert publisher_label("아시아경제", "asiae.co.kr") == "asiae.co.kr"
    assert publisher_label("Reuters", "reuters.com") == "Reuters"
