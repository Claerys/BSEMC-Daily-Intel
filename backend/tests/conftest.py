"""Test fixtures. Database tests run against a real Postgres with pgvector (testcontainers),
migrated with Alembic, because ON CONFLICT and extension behaviour can't be faked."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text

BACKEND = Path(__file__).resolve().parents[1]
PG_IMAGE = "pgvector/pgvector:pg17"


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.attributes["url"] = url
    return cfg


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    """A migrated database. BSEMC_TEST_DATABASE_URL reuses an existing one (CI service)."""
    if url := os.environ.get("BSEMC_TEST_DATABASE_URL"):
        command.upgrade(alembic_config(url), "head")
        yield url
        return
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer(PG_IMAGE, driver="psycopg") as pg:
        url = pg.get_connection_url()
        command.upgrade(alembic_config(url), "head")
        yield url


@pytest.fixture(scope="session")
def engine(pg_url: str) -> Iterator[Engine]:
    eng = create_engine(pg_url, pool_size=20, max_overflow=0)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def _clean_tables(request: pytest.FixtureRequest) -> Iterator[None]:
    yield
    if "engine" in request.fixturenames:
        with request.getfixturevalue("engine").begin() as conn:
            tables = conn.execute(
                text(
                    "select tablename from pg_tables where schemaname='public' and tablename <> 'alembic_version'"
                )
            ).scalars()
            conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
