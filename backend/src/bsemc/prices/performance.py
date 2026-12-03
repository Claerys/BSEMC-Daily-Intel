"""Portfolio performance against the benchmark (club scope 2.2), from stored daily closes.

Returns are in each listing's own currency (free FX history is not stored), so the email says so.
The portfolio line is weighted by the private watchlist weights when every holding has one, and
equal-weighted otherwise. Nothing here is advice; it is arithmetic on public prices.
"""

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..knowledge.models import Security
from .models import PriceBar

PERIODS = ("day", "week", "month", "year")


@dataclass
class Line:
    name: str
    code: str
    role: str
    last_day: str | None
    day: float | None = None
    week: float | None = None
    month: float | None = None
    year: float | None = None


def _ret(now: float | None, then: float | None) -> float | None:
    if now is None or not then:
        return None
    return (now / then - 1) * 100


def _close_on_or_before(bars: list[PriceBar], day: date) -> float | None:
    """`bars` sorted newest first."""
    for b in bars:
        if b.day <= day:
            return b.close
    return None


def line_for(session: Session, sec: Security, role: str, as_of: date) -> Line:
    bars = list(
        session.scalars(
            select(PriceBar)
            .where(
                PriceBar.security_id == sec.id,
                PriceBar.day <= as_of,
                PriceBar.day >= date(as_of.year - 1, 12, 1),
            )
            .order_by(PriceBar.day.desc())
        )
    )
    ln = Line(
        name=sec.name, code=sec.local_code, role=role, last_day=bars[0].day.isoformat() if bars else None
    )
    if len(bars) < 2:
        return ln
    last = bars[0]
    ln.day = _ret(last.close, bars[1].close)
    ln.week = _ret(last.close, _close_on_or_before(bars, last.day - timedelta(days=7)))
    ln.month = _ret(last.close, _close_on_or_before(bars, last.day.replace(day=1) - timedelta(days=1)))
    ln.year = _ret(last.close, _close_on_or_before(bars, date(last.day.year - 1, 12, 31)))
    return ln


def portfolio_performance(
    session: Session, items: list[tuple[Security, str, float | None]], as_of: date
) -> dict[str, Any]:
    """Per holding, the portfolio and the benchmark, for day, week, month and year to date."""
    lines = [
        line_for(session, sec, role, as_of) for sec, role, _ in items if role in ("holding", "benchmark")
    ]
    holdings = [
        (ln, w)
        for ln, (_, role, w) in zip(
            lines, [i for i in items if i[1] in ("holding", "benchmark")], strict=True
        )
        if role == "holding"
    ]
    weighted = bool(holdings) and all(w for _, w in holdings)
    portfolio: dict[str, float | None] = {}
    for p in PERIODS:
        vals = [
            (getattr(ln, p), (w if weighted else 1.0) or 0.0)
            for ln, w in holdings
            if getattr(ln, p) is not None
        ]
        total = sum(w for _, w in vals)
        portfolio[p] = sum(v * w for v, w in vals) / total if total else None
    bench = next((ln for ln in lines if ln.role == "benchmark"), None)
    excess = {
        p: (portfolio[p] - getattr(bench, p))
        if bench and portfolio[p] is not None and getattr(bench, p) is not None
        else None
        for p in PERIODS
    }
    ranked = sorted((ln for ln, _ in holdings if ln.day is not None), key=lambda ln: -(ln.day or 0))
    as_of_day = max((ln.last_day for ln in lines if ln.last_day), default=None)
    stale = [ln.name for ln, _ in holdings if ln.last_day and as_of_day and ln.last_day < as_of_day]
    return {
        "as_of": as_of_day,
        "stale": stale,  # holdings whose latest close is older than the others (holiday or data lag)
        "weighting": "portfolio weights" if weighted else "equal weights",
        "holdings": [asdict(ln) for ln, _ in holdings],
        "portfolio": portfolio,
        "benchmark": asdict(bench) if bench else None,
        "excess": excess,
        "best": asdict(ranked[0]) if ranked else None,
        "worst": asdict(ranked[-1]) if len(ranked) > 1 else None,
    }


def fetch_start(session: Session, securities: list[Security], end: date) -> date:
    """Fetch from the last stored close (a week back, to fill gaps), or from the start of last
    December the first time, so year-to-date has its base."""
    last = [
        session.scalar(
            select(PriceBar.day).where(PriceBar.security_id == s.id).order_by(PriceBar.day.desc()).limit(1)
        )
        for s in securities
    ]
    if any(d is None for d in last) or not last:
        return date(end.year - 1, 12, 1)
    return min(d for d in last if d is not None) - timedelta(days=7)
