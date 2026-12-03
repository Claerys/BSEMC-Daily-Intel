"""Polite HTTP (pattern from FlatJai's fetch tool, made synchronous for Celery workers).

- One request at a time per host, at least `min_interval_s` apart.
- Page fetches obey robots.txt (unreadable robots counts as "no"). Declared feeds and APIs
  (RSS, EDGAR JSON) are syndication interfaces and skip the robots check: see ADR-0011.
- Bot challenges and 401/403/429 raise Blocked; we never retry around them.
- 5xx and timeouts raise RetryableError.
"""

import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from ..core.config import get_settings
from ..core.errors import PermanentError, RetryableError

CHALLENGE_MARKERS = ("just a moment...", "attention required", "cf-chl", "captcha")


class Blocked(PermanentError):
    pass


@dataclass
class Response:
    url: str
    final_url: str
    status: int
    content: bytes
    content_type: str
    text: str


class PoliteClient:
    def __init__(
        self, user_agent: str | None = None, min_interval_s: float = 2.0, timeout_s: float = 20.0
    ) -> None:
        self.user_agent = user_agent or get_settings().user_agent
        self.min_interval_s = min_interval_s
        self._http = httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=timeout_s,
            follow_redirects=True,
        )
        self._lock = threading.Lock()
        self._last: dict[str, float] = {}
        self._host_locks: dict[str, threading.Lock] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self.intervals: dict[str, float] = {"www.sec.gov": 0.15, "data.sec.gov": 0.15}

    def close(self) -> None:
        self._http.close()

    def get(self, url: str, *, feed: bool = False, params: dict[str, str] | None = None) -> Response:
        host = urlsplit(url).netloc
        with self._lock:
            hl = self._host_locks.setdefault(host, threading.Lock())
        with hl:
            if not feed and not self._allowed(url):
                raise Blocked(f"robots.txt disallows {url}")
            wait = self._last.get(host, 0) + self.intervals.get(host, self.min_interval_s) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                r = self._http.get(url, params=params)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise RetryableError(f"{type(e).__name__} fetching {url}") from e
            finally:
                self._last[host] = time.monotonic()
        if r.status_code in (401, 403, 429):
            raise Blocked(f"{url} answered HTTP {r.status_code}")
        if r.status_code >= 500:
            raise RetryableError(f"{url} answered HTTP {r.status_code}")
        if r.status_code >= 400:
            raise PermanentError(f"{url} answered HTTP {r.status_code}")
        text = r.text
        if "html" in r.headers.get("content-type", "") and any(
            m in text[:3000].lower() for m in CHALLENGE_MARKERS
        ):
            raise Blocked(f"{url} answered with a bot challenge")
        return Response(url, str(r.url), r.status_code, r.content, r.headers.get("content-type", ""), text)

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp: RobotFileParser | None = RobotFileParser()
            try:
                r = self._http.get(f"{origin}/robots.txt")
                if r.status_code == 404:
                    rp.parse([])  # type: ignore[union-attr]
                elif r.status_code >= 400:
                    rp = None
                else:
                    rp.parse(r.text.splitlines())  # type: ignore[union-attr]
            except httpx.HTTPError:
                rp = None
            self._robots[origin] = rp
        rp = self._robots[origin]
        return bool(rp and rp.can_fetch(self.user_agent, url))
