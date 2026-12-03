"""FastAPI application: admin and inspection API. Routers stay thin and call module services."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..core.config import get_settings
from ..core.db import session_scope
from ..core.errors import NotFoundError, PermanentError
from ..core.jobs import db_ping
from ..core.logging import configure_logging, get_logger
from .auth import router as auth_router
from .routes import router

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging(get_settings())
    yield


app = FastAPI(title="BSEMC Flagship ONE", version="0.1.0", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],  # the admin UI in development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(NotFoundError)
async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": str(exc)})


@app.exception_handler(PermanentError)
async def _permanent(_: Request, exc: PermanentError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": str(exc)})


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. No dependencies checked."""
    return {"status": "ok"}


@app.get("/ready")
def ready() -> JSONResponse:
    """Readiness: Postgres and Redis answer."""
    checks: dict[str, str] = {}
    try:
        with session_scope() as s:
            checks["postgres"] = "ok" if db_ping(s) else "fail"
    except Exception as e:  # report, don't crash the probe
        checks["postgres"] = f"fail: {type(e).__name__}"
    try:
        redis.Redis.from_url(get_settings().redis_url, socket_timeout=2).ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"fail: {type(e).__name__}"
    ok = all(v == "ok" for v in checks.values())
    if not ok:
        log.warning("ready.fail", **checks)
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ok" if ok else "fail", **checks})
