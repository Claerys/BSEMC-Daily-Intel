"""Build and refresh the EM universe (club scope 3.2).

Source: the daily holdings file of the SPDR Portfolio Emerging Markets ETF (SPEM, tracking the S&P
Emerging BMI), published openly by State Street: about 2,800 names with index weights, a free proxy
for MSCI EM. S&P treats South Korea as developed, so Korea's largest listings come from
data/registry/universe_extra.yaml. Prices and fundamentals come from Yahoo Finance (free, unofficial).

Symbols: the file gives local codes in Bloomberg style (HDFCB, GMEXICO B), not Yahoo symbols. A rule
per currency is tried first, then Yahoo's own search by company name, checked against the exchange
the currency implies. Unresolved names stay in the universe without metrics, marked "missing".
"""

import io
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import httpx
import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.clock import utcnow
from ..core.logging import get_logger
from ..core.paths import data_dir
from ..knowledge.models import Security
from .models import UniverseMember

log = get_logger(__name__)
SPEM_URL = "https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spem.xlsx"

# currency -> (country, Yahoo suffixes to try in order)
MARKETS: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "CNY": ("CN", (".SS", ".SZ")),
    "HKD": ("HK", (".HK",)),
    "TWD": ("TW", (".TW", ".TWO")),
    "INR": ("IN", (".NS", ".BO")),
    "KRW": ("KR", (".KS", ".KQ")),
    "SAR": ("SA", (".SR",)),
    "MYR": ("MY", (".KL",)),
    "TRY": ("TR", (".IS",)),
    "IDR": ("ID", (".JK",)),
    "ZAR": ("ZA", (".JO",)),
    "THB": ("TH", (".BK",)),
    "BRL": ("BR", (".SA",)),
    "AED": ("AE", (".AD", ".DU")),
    "MXN": ("MX", (".MX",)),
    "QAR": ("QA", (".QA",)),
    "KWD": ("KW", (".KW",)),
    "PLN": ("PL", (".WA",)),
    "PHP": ("PH", (".PS",)),
    "CLP": ("CL", (".SN",)),
    "COP": ("CO", (".CL",)),
    "EGP": ("EG", (".CA",)),
    "HUF": ("HU", (".BD",)),
    "CZK": ("CZ", (".PR",)),
    "SGD": ("SG", (".SI",)),
    "GBP": (None, (".L",)),
    "USD": (None, ("",)),
    "EUR": (None, (".AS",)),
    "PEN": ("PE", (".LM",)),
}


def guess_symbols(code: str, currency: str) -> list[str]:
    """Yahoo symbols to try for a local code, most likely first."""
    _, sufs = MARKETS.get(currency, (None, ()))
    c = code.strip().upper().replace("/F", "").replace("/", "-")
    if currency == "HKD" and c.isdigit():
        c = c.zfill(4)
    if currency == "KRW" and c.isdigit():
        c = c.zfill(6)
    if currency == "MXN":
        c = c.replace(" ", "")
    c = c.replace(" ", "-")
    if currency == "CNY" and c.isdigit():
        c = c.zfill(6)
        sufs = (
            (".SS",) if c.startswith(("6", "9")) else (".SZ",) if c.startswith(("0", "2", "3")) else (".BJ",)
        )
    return [f"{c}{s}" for s in sufs]


@dataclass
class Holding:
    name: str
    code: str
    currency: str
    weight: float


def parse_spem(xlsx: bytes) -> tuple[date | None, list[Holding]]:
    import openpyxl  # type: ignore[import-untyped]  # noqa: PLC0415

    ws = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True).active
    if ws is None:
        return None, []
    as_of: date | None = None
    out: list[Holding] = []
    header = False
    for row in ws.iter_rows(values_only=True):
        if not header:
            if row and str(row[0] or "").startswith("Holdings:") and row[1]:
                m = re.search(r"(\d{2}-[A-Za-z]{3}-\d{4})", str(row[1]))
                if m:
                    as_of = datetime.strptime(m.group(1), "%d-%b-%Y").replace(tzinfo=UTC).date()
            header = bool(row and row[0] == "Name" and row[1] == "Ticker")
            continue
        name, code, _, _, weight, _, _, cur = (list(row) + [None] * 8)[:8]
        if not name or code in (None, "-") or not cur or cur == "-" or weight is None:
            continue
        out.append(Holding(str(name).strip(), str(code).strip(), str(cur).strip(), float(weight)))
    return as_of, out


def extras() -> list[Holding]:
    p = data_dir() / "registry" / "universe_extra.yaml"
    if not p.exists():
        return []
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return [Holding(r["name"], str(r["code"]), "KRW", 0.0) for r in raw.get("korea", [])]


@dataclass
class RefreshReport:
    as_of: str | None = None
    members: int = 0
    resolved: int = 0
    missing: int = 0
    with_metrics: int = 0
    with_fundamentals: int = 0
    errors: list[str] = field(default_factory=list)


def load_members(session: Session, xlsx: bytes) -> RefreshReport:
    rep = RefreshReport()
    as_of, rows = parse_spem(xlsx)
    as_of = as_of or utcnow().date()
    rep.as_of = as_of.isoformat()
    existing = {(m.source, m.local_code, m.currency): m for m in session.scalars(select(UniverseMember))}
    keep: set[int] = set()
    for src, holdings in (("spem", rows), ("extra", extras())):
        for h in holdings:
            m = existing.get((src, h.code, h.currency))
            if m is None:
                m = UniverseMember(
                    source=src,
                    as_of=as_of,
                    name=h.name,
                    local_code=h.code,
                    currency=h.currency,
                    country=MARKETS.get(h.currency, (None, ()))[0],
                    index_weight=h.weight,
                )
                session.add(m)
                existing[(src, h.code, h.currency)] = m
            m.as_of, m.name, m.index_weight = as_of, h.name, h.weight
            session.flush()
            keep.add(m.id)
    session.execute(delete(UniverseMember).where(UniverseMember.id.not_in(keep or {-1})))  # left the index
    rep.members = len(keep)
    return rep


def _closes(symbols: list[str]) -> dict[str, list[float]]:
    """One year of daily closes per symbol, in batches (Yahoo's bulk download)."""
    import yfinance as yf  # noqa: PLC0415

    out: dict[str, list[float]] = {}
    for i in range(0, len(symbols), 80):
        batch = symbols[i : i + 80]
        try:
            df = yf.download(
                batch,
                period="1y",
                interval="1d",
                auto_adjust=True,
                group_by="ticker",
                threads=True,
                progress=False,
            )
        except Exception as e:
            log.warning("universe.download_failed", error=str(e)[:200])
            continue
        for sym in batch:
            try:
                col = df[sym]["Close"] if len(batch) > 1 else df["Close"]
                vals = [float(v) for v in col.dropna().tolist()]
            except (KeyError, TypeError, ValueError):  # no data for this symbol in the batch
                vals = []
            if len(vals) >= 30:
                out[sym] = vals
    return out


def _search(name: str, suffixes: tuple[str, ...]) -> str | None:
    import yfinance as yf  # noqa: PLC0415

    q = re.sub(
        r"\b(LTD|LIMITED|PLC|SA|SAB DE CV|SER [A-Z]|CO|CORP|INC|PJSC|TBK PT|PT|BERHAD|BHD|AS|ADR|SPON|CLASS [A-Z]|-[A-Z]|A|H)\b\.?",
        " ",
        name.upper(),
    )
    q = " ".join(q.split())[:60]
    try:
        quotes = yf.Search(q, max_results=10).quotes
    except Exception:
        return None
    for qt in quotes:
        sym = str(qt.get("symbol", ""))
        if qt.get("quoteType") == "EQUITY" and any(sym.endswith(s) for s in suffixes if s):
            return sym
        if "" in suffixes and qt.get("quoteType") == "EQUITY" and "." not in sym:
            return sym
    return None


def metrics_of(closes: list[float]) -> dict[str, float | None]:
    last = closes[-1]

    def ret(n: int) -> float | None:
        return (last / closes[-n - 1] - 1) * 100 if len(closes) > n and closes[-n - 1] else None

    rets = [
        closes[i] / closes[i - 1] - 1 for i in range(max(1, len(closes) - 63), len(closes)) if closes[i - 1]
    ]
    mean = sum(rets) / len(rets) if rets else 0.0
    vol = (
        math.sqrt(sum((r - mean) ** 2 for r in rets) / max(1, len(rets) - 1)) * math.sqrt(252) * 100
        if rets
        else None
    )
    return {
        "price": last,
        "ret_1m": ret(21),
        "ret_3m": ret(63),
        "ret_6m": ret(126),
        "ret_12m": (last / closes[0] - 1) * 100 if closes[0] else None,
        "from_high": (last / max(closes) - 1) * 100,
        "vol_3m": vol,
    }


def resolve_and_measure(session: Session, top: int = 400) -> RefreshReport:
    """For the `top` members by index weight (plus every hand-added one): find a working Yahoo
    symbol, then compute price metrics. Names whose symbol cannot be confirmed are marked missing."""
    rep = RefreshReport()
    members = list(
        session.scalars(select(UniverseMember).order_by(UniverseMember.index_weight.desc()).limit(top))
    ) + list(session.scalars(select(UniverseMember).where(UniverseMember.source == "extra")))
    members = list({m.id: m for m in members}.values())
    tries = {
        m.id: ([m.yahoo_symbol] if m.yahoo_symbol else []) + guess_symbols(m.local_code, m.currency)
        for m in members
    }
    closes = _closes(sorted({s for v in tries.values() for s in v}))
    pending: list[UniverseMember] = []
    for m in members:
        sym = next((s for s in tries[m.id] if s in closes), None)
        if sym:
            m.yahoo_symbol, m.symbol_status = sym, "ok"
        else:
            pending.append(m)
    found: dict[int, str] = {}
    for m in pending:  # Yahoo's search by name, limited to the exchange the currency implies
        sym = _search(m.name, MARKETS.get(m.currency, (None, ("",)))[1])
        if sym:
            found[m.id] = sym
    more = _closes(sorted(set(found.values())))
    closes.update(more)
    for m in pending:
        sym = found.get(m.id)
        if sym and sym in more:
            m.yahoo_symbol, m.symbol_status = sym, "ok"
        else:
            m.symbol_status = "missing"
    linked = dict(
        session.execute(
            select(Security.price_symbol, Security.id).where(Security.price_symbol.is_not(None))
        ).all()
    )
    now = utcnow()
    for m in members:
        if m.symbol_status == "ok" and m.yahoo_symbol in closes:
            m.metrics = {**(m.metrics or {}), **metrics_of(closes[m.yahoo_symbol])}
            m.metrics_at = now
            m.security_id = linked.get(m.yahoo_symbol)
            rep.with_metrics += 1
    rep.resolved = sum(1 for m in members if m.symbol_status == "ok")
    rep.missing = sum(1 for m in members if m.symbol_status == "missing")
    session.flush()
    return rep


def fundamentals(session: Session, top: int = 150) -> int:
    """Valuation and sector from Yahoo's quote summary, one request per name (slow, so limited)."""
    import yfinance as yf  # noqa: PLC0415

    n = 0
    members = session.scalars(
        select(UniverseMember)
        .where(UniverseMember.symbol_status == "ok")
        .order_by(UniverseMember.index_weight.desc())
        .limit(top)
    ).all()
    for m in members:
        try:
            info: dict[str, Any] = yf.Ticker(m.yahoo_symbol).info or {}
        except Exception as e:
            log.info("universe.info_failed", symbol=m.yahoo_symbol, error=str(e)[:120])
            continue
        # dividendYield is a percent in current Yahoo data (0.69 means 0.69%). The trailing field is a
        # fraction but mixes units for dual listings (Alibaba's US dividend over its HK price), so it
        # is only the fallback.
        tdy, dy = info.get("trailingAnnualDividendYield"), info.get("dividendYield")
        yield_pct = dy if isinstance(dy, int | float) else tdy * 100 if isinstance(tdy, int | float) else None
        m.metrics = {
            **(m.metrics or {}),
            "pe": info.get("trailingPE"),
            "pb": info.get("priceToBook"),
            "div_yield": yield_pct,
            "market_cap": info.get("marketCap"),
            "market_cap_currency": info.get("currency"),
            "long_name": info.get("longName") or info.get("shortName"),
        }
        m.sector = info.get("sector") or m.sector
        m.industry = info.get("industry") or m.industry
        n += 1
        if n % 25 == 0:
            session.commit()
    return n


def refresh(
    session: Session,
    top: int = 400,
    fundamentals_top: int = 150,
    xlsx: bytes | None = None,
    user_agent: str = "bsemc-research",
) -> RefreshReport:
    if xlsx is None:
        r = httpx.get(SPEM_URL, headers={"User-Agent": user_agent}, follow_redirects=True, timeout=60)
        r.raise_for_status()
        xlsx = r.content
    rep = load_members(session, xlsx)
    session.commit()
    got = resolve_and_measure(session, top)
    session.commit()
    rep.resolved, rep.missing, rep.with_metrics = got.resolved, got.missing, got.with_metrics
    rep.with_fundamentals = fundamentals(session, fundamentals_top)
    session.commit()
    log.info("universe.refreshed", **{k: v for k, v in rep.__dict__.items() if k != "errors"})
    return rep


# Yahoo suffix -> ISO 10383 MIC, for securities created when a member is tracked
SUFFIX_MIC = {
    ".SS": "XSHG",
    ".SZ": "XSHE",
    ".BJ": "BJSE",
    ".HK": "XHKG",
    ".TW": "XTAI",
    ".TWO": "ROCO",
    ".NS": "XNSE",
    ".BO": "XBOM",
    ".KS": "XKRX",
    ".KQ": "XKOS",
    ".SR": "XSAU",
    ".KL": "XKLS",
    ".IS": "XIST",
    ".JK": "XIDX",
    ".JO": "XJSE",
    ".BK": "XBKK",
    ".SA": "BVMF",
    ".AD": "XADS",
    ".DU": "XDFM",
    ".MX": "XMEX",
    ".QA": "DSMD",
    ".KW": "XKUW",
    ".WA": "XWAR",
    ".PS": "XPHS",
    ".SN": "XSGO",
    ".CL": "XBOG",
    ".CA": "XCAI",
    ".BD": "XBUD",
    ".PR": "XPRA",
    ".SI": "XSES",
    ".L": "XLON",
    ".AS": "XAMS",
    ".LM": "XLIM",
}


def mic_of(symbol: str) -> str:
    for suf in sorted(SUFFIX_MIC, key=len, reverse=True):
        if symbol.endswith(suf):
            return SUFFIX_MIC[suf]
    return "XNYS"  # a plain symbol is US-listed (ADRs); close enough for display


def display_name(m: UniverseMember) -> str:
    """Yahoo's long name when known (the holdings file truncates and upper-cases names)."""
    long = (m.metrics or {}).get("long_name")
    if long:
        return str(long)
    return " ".join(
        w if len(w) <= 3 and w.isupper() and w not in ("LTD", "INC", "CO") else w.title()
        for w in m.name.split()
    )


def ensure_security(session: Session, m: UniverseMember) -> Security:
    """The knowledge-base security for a member, created if needed (an entity with its names, and a
    listing priced by its Yahoo symbol). It has no exposures yet, so news reaches it by name only."""
    from ..knowledge.matcher import fold_alias  # noqa: PLC0415
    from ..knowledge.models import Entity, EntityAlias  # noqa: PLC0415

    if m.security_id:
        sec = session.get(Security, m.security_id)
        if sec is not None:
            return sec
    if not m.yahoo_symbol:
        raise ValueError("no confirmed price symbol for this member yet")
    existing = session.scalars(select(Security).where(Security.price_symbol == m.yahoo_symbol)).first()
    if existing is not None:
        m.security_id = existing.id
        return existing
    name = display_name(m)
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:100] or f"member-{m.id}"
    slug = base
    n = 2
    while session.scalars(select(Entity.id).where(Entity.slug == slug)).first() is not None:
        slug, n = f"{base}-{n}", n + 1
    ent = Entity(slug=slug, kind="company", name=name, country_code=m.country, attrs={"origin": "universe"})
    session.add(ent)
    session.flush()
    short = re.sub(
        r"\s+(Co\.?,? Ltd\.?|Limited|Ltd\.?|Inc\.?|Corporation|Corp\.?|PLC|S\.A\.(B\. de C\.V\.)?|Tbk|Berhad|Bhd)$",
        "",
        name,
        flags=re.I,
    )
    for alias in {name, short}:
        if len(alias) >= 3:
            session.add(EntityAlias(entity_id=ent.id, alias=alias, normalized=fold_alias(alias, lower=True)))
    sec = Security(
        issuer_entity_id=ent.id,
        kind="equity",
        name=short,
        mic=mic_of(m.yahoo_symbol),
        local_code=m.local_code.upper()[:20],
        currency=m.currency,
        price_symbol=m.yahoo_symbol,
    )
    session.add(sec)
    session.flush()
    m.security_id = sec.id
    return sec
