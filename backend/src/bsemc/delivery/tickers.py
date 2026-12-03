"""The club's ticker list format (`config/tickers.csv` in BSEMC-PM-AI-Project01), both ways.

    ticker,exchange,name,role
    EEM,NYSEARCA,iShares MSCI Emerging Markets ETF,benchmark

Exchanges may be written the way people say them (NYSEARCA, HOSE, JSE) or as ISO 10383 MICs. An
optional `weight` column is accepted, since live weights belong in the private file only.
"""

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.clock import utcnow
from ..knowledge.models import Security
from .models import Watchlist, WatchlistItem

# Exchange names people use, to ISO 10383 MICs.
EXCHANGE_MIC = {
    "NYSEARCA": "ARCX",
    "ARCA": "ARCX",
    "NYSE": "XNYS",
    "NASDAQ": "XNAS",
    "AMEX": "XASE",
    "HOSE": "XSTC",
    "HSX": "XSTC",
    "HNX": "XHNX",
    "JSE": "XJSE",
    "TWSE": "XTAI",
    "TPEX": "ROCO",
    "KRX": "XKRX",
    "KOSPI": "XKRX",
    "KOSDAQ": "XKOS",
    "BSE": "XBOM",
    "NSE": "XNSE",
    "ASX": "XASX",
    "HKEX": "XHKG",
    "SEHK": "XHKG",
    "SSE": "XSHG",
    "SZSE": "XSHE",
    "B3": "BVMF",
    "BOVESPA": "BVMF",
    "BMV": "XMEX",
    "BVL": "XLIM",
    "BCS": "XSGO",
    "IDX": "XIDX",
    "SET": "XBKK",
    "BURSA": "XKLS",
    "PSE": "XPHS",
    "LSE": "XLON",
    "TADAWUL": "XSAU",
    "QSE": "DSMD",
    "ADX": "XADS",
    "DFM": "XDFM",
}
MIC_EXCHANGE = {mic: name for name, mic in reversed(list(EXCHANGE_MIC.items()))}
ROLES = {
    "holding": "holding",
    "holdings": "holding",
    "watch": "watch",
    "watching": "watch",
    "benchmark": "benchmark",
}


def to_mic(exchange: str) -> str:
    e = exchange.strip().upper().replace(" ", "")
    return EXCHANGE_MIC.get(e, e)


@dataclass
class ImportReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)  # not in the knowledge base yet
    invalid: list[str] = field(default_factory=list)


def import_tickers(session: Session, wl: Watchlist, text: str, replace: bool = False) -> ImportReport:
    """Add or update every row; with `replace`, also remove listed securities that the file drops.
    Unknown securities are reported, never invented: each needs names and exposures first."""
    rep = ImportReport()
    seen: set[int] = set()
    rows = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    for n, row in enumerate(rows, start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        code, exch = r.get("ticker", "").upper(), r.get("exchange", "")
        role = ROLES.get(r.get("role", "holding").lower() or "holding")
        if not code or not exch or role is None:
            rep.invalid.append(f"line {n}: needs ticker, exchange and a role of holding, watch or benchmark")
            continue
        mic = to_mic(exch)
        sec = session.scalars(
            select(Security).where(Security.local_code == code, Security.mic == mic)
        ).first()
        if sec is None:
            rep.unknown.append(f"{code} on {exch} ({mic})" + (f": {r['name']}" if r.get("name") else ""))
            continue
        seen.add(sec.id)
        weight = float(r["weight"]) if r.get("weight") else None
        item = session.scalars(
            select(WatchlistItem).where(
                WatchlistItem.watchlist_id == wl.id, WatchlistItem.security_id == sec.id
            )
        ).first()
        label = f"{code} ({sec.name})"
        if item is None:
            session.add(WatchlistItem(watchlist_id=wl.id, security_id=sec.id, role=role, weight=weight))
            rep.added.append(label)
        else:
            if (
                item.removed_at is not None
                or item.role != role
                or (weight is not None and item.weight != weight)
            ):
                rep.updated.append(label)
            item.role, item.removed_at = role, None
            if weight is not None:
                item.weight = weight
    if replace and not rep.invalid:
        for item, sec in session.execute(
            select(WatchlistItem, Security)
            .join(Security, Security.id == WatchlistItem.security_id)
            .where(WatchlistItem.watchlist_id == wl.id, WatchlistItem.removed_at.is_(None))
        ).all():
            if sec.id not in seen:
                item.removed_at = utcnow()
                rep.removed.append(f"{sec.local_code} ({sec.name})")
    session.flush()
    return rep


def export_tickers(session: Session, wl: Watchlist) -> str:
    """The watchlist in the club's format. Weights are left out on purpose: the file gets shared."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["ticker", "exchange", "name", "role"])
    for item, sec in session.execute(
        select(WatchlistItem, Security)
        .join(Security, Security.id == WatchlistItem.security_id)
        .where(WatchlistItem.watchlist_id == wl.id, WatchlistItem.removed_at.is_(None))
        .order_by(WatchlistItem.role, Security.name)
    ).all():
        w.writerow([sec.local_code, MIC_EXCHANGE.get(sec.mic, sec.mic), sec.name, item.role])
    return out.getvalue()
