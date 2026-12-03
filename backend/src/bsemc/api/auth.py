"""Admin sign-in: one username and password from the environment, a signed HttpOnly session cookie.

Every /api route except /api/auth/* depends on `require_admin`. The browser reaches the API through
the admin UI's own origin (Next rewrites /api), so the cookie is first-party and SameSite=Lax.
"""

import hashlib
import hmac
import time
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from ..core.config import Settings, get_settings
from ..core.logging import get_logger
from ..core.passwords import sign_session, verify_password, verify_session

log = get_logger(__name__)
COOKIE = "bsemc_session"
MAX_FAILS, WINDOW = 5, 15 * 60
_fails: dict[str, list[float]] = defaultdict(list)  # fallback when Redis is unreachable (one process)


class FailCounter:
    """Failed sign-ins per IP in Redis, so every API process shares the count and a restart does not
    reset it. Falls back to this process's memory if Redis is down: sign-in keeps working."""

    def _redis(self) -> Any | None:
        try:
            import redis  # noqa: PLC0415

            r = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
            r.ping()
            return r
        except Exception:
            return None

    def count(self, ip: str) -> int:
        r = self._redis()
        if r is not None:
            return int(r.get(f"auth:fail:{ip}") or 0)
        now = time.time()
        _fails[ip] = [t for t in _fails[ip] if now - t < WINDOW]
        return len(_fails[ip])

    def add(self, ip: str) -> None:
        r = self._redis()
        if r is not None:
            key = f"auth:fail:{ip}"
            r.incr(key)
            r.expire(key, WINDOW)
            return
        _fails[ip].append(time.time())

    def clear(self, ip: str) -> None:
        r = self._redis()
        if r is not None:
            r.delete(f"auth:fail:{ip}")
        _fails.pop(ip, None)


fails = FailCounter()

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _configured(s: Settings) -> bool:
    return bool(s.admin_username and s.admin_password_hash)


def _key(s: Settings) -> bytes:
    # The password hash is part of the key, so changing the password ends every session.
    return hashlib.sha256(f"{s.session_secret or ''}|{s.admin_password_hash}".encode()).digest()


def current_user(request: Request) -> str | None:
    s = get_settings()
    token = request.cookies.get(COOKIE)
    if not _configured(s) or not token:
        return None
    user = verify_session(token, _key(s))
    return user if user is not None and hmac.compare_digest(user, s.admin_username or "") else None


def require_admin(request: Request) -> str:
    if not _configured(get_settings()):
        raise HTTPException(503, "Admin sign-in is not configured: run `uv run bsemc admin-user <name>`.")
    user = current_user(request)
    if user is None:
        raise HTTPException(401, "Sign in required.")
    return user


class Login(BaseModel):
    username: str
    password: str


@router.get("/me")
def me(request: Request) -> dict[str, object]:
    return {"configured": _configured(get_settings()), "user": current_user(request)}


@router.post("/login")
def login(body: Login, request: Request, response: Response) -> dict[str, str]:
    s = get_settings()
    if not _configured(s):
        raise HTTPException(503, "Admin sign-in is not configured: run `uv run bsemc admin-user <name>`.")
    ip = request.client.host if request.client else "?"
    if fails.count(ip) >= MAX_FAILS:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    # Always run scrypt, so a wrong username takes as long as a wrong password.
    ok_pw = verify_password(body.password, s.admin_password_hash or "")
    ok_user = hmac.compare_digest(body.username.strip().encode(), (s.admin_username or "").encode())
    if not (ok_pw and ok_user):
        fails.add(ip)
        log.warning("auth.failed", ip=ip)
        raise HTTPException(401, "Wrong username or password.")
    fails.clear(ip)
    ttl = s.session_days * 86400
    response.set_cookie(
        COOKIE,
        sign_session(s.admin_username or "", _key(s), ttl),
        max_age=ttl,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        path="/",
    )
    log.info("auth.login", user=s.admin_username)
    return {"user": s.admin_username or ""}


@router.post("/logout")
def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(COOKIE, path="/")
    return {"status": "signed out"}


admin = [Depends(require_admin)]
