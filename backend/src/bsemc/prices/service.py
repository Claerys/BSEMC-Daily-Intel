"""Daily closes from free sources (Yahoo Finance via yfinance; unofficial, may lag or have gaps).

Stored per (security, day) with the source recorded. The digest shows the last daily change and
marks it as free data.
"""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..core.logging import get_logger
from ..knowledge.models import Security
from .models import PriceBar

log = get_logger(__name__)


def _siblings(session: Session, sec: Security) -> list[str]:
    rows = session.scalars(
        select(Security.price_symbol).where(
            Security.issuer_entity_id == sec.issuer_entity_id,
            Security.currency == sec.currency,
            Security.id != sec.id,
            Security.price_symbol.is_not(None),
        )
    )
    return [r for r in rows if r]


def fetch_closes(session: Session, securities: list[Security], start: date, end: date) -> int:
    import yfinance as yf  # noqa: PLC0415 (heavy import, only when prices are fetched)

    n = 0
    for sec in securities:
        if not sec.price_symbol:
            continue
        df, used = None, sec.price_symbol
        # A listing the free source has no data for (Dr. Reddy's on BSE) falls back to a sibling
        # listing of the same issuer in the same currency (NSE): same company, same money.
        for sym in [sec.price_symbol, *_siblings(session, sec)]:
            try:
                got = yf.Ticker(sym).history(
                    start=start.isoformat(), end=(end + timedelta(days=1)).isoformat(), auto_adjust=False
                )
            except Exception as e:
                log.warning("prices.failed", symbol=sym, error=str(e)[:200])
                continue
            if len(got):
                df, used = got, sym
                break
        if df is None:
            continue
        source = "yfinance" if used == sec.price_symbol else f"yfinance:{used}"[:20]
        for ts, row in df.iterrows():
            close = float(row["Close"])
            if close != close:  # NaN
                continue
            stmt = insert(PriceBar).values(
                security_id=sec.id, day=ts.date(), close=close, currency=sec.currency, source=source
            )
            session.execute(
                stmt.on_conflict_do_update(index_elements=["security_id", "day"], set_={"close": close})
            )
            n += 1
    return n


def last_changes(session: Session, securities: list[Security], as_of: date) -> list[dict[str, Any]]:
    out = []
    for sec in securities:
        bars = session.scalars(
            select(PriceBar)
            .where(PriceBar.security_id == sec.id, PriceBar.day <= as_of)
            .order_by(PriceBar.day.desc())
            .limit(2)
        ).all()
        if len(bars) == 2 and bars[1].close:
            out.append(
                {
                    "name": f"{sec.name} ({sec.local_code})",
                    "day": bars[0].day.isoformat(),
                    "change": (bars[0].close / bars[1].close - 1) * 100,
                    "source": bars[0].source,
                }
            )
    return out
