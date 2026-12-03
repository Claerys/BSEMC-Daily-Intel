"""Club scope 3.2: the EM universe from the free SPEM holdings file."""

import io

import pytest
from sqlalchemy import Engine, select

from bsemc.core.db import session_scope
from bsemc.universe.models import UniverseMember
from bsemc.universe.service import guess_symbols, load_members, metrics_of, parse_spem


def spem_file(rows: list[tuple[str, str, float, str]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Fund Name:", "SPDR Portfolio Emerging Markets ETF"])
    ws.append(["Ticker Symbol:", "SPEM"])
    ws.append(["Holdings:", "As of 01-Dec-2026"])
    ws.append([])
    ws.append(["Name", "Ticker", "Identifier", "SEDOL", "Weight", "Sector", "Shares Held", "Local Currency"])
    for name, code, w, cur in rows:
        ws.append([name, code, "x", "x", w, "-", 1, cur])
    ws.append(["NEW TAIWAN DOLLAR", "-", "", "", 0.0, "-", 0, "-"])  # cash lines are skipped
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_symbol_rules() -> None:
    assert guess_symbols("2330", "TWD") == ["2330.TW", "2330.TWO"]
    assert guess_symbols("700", "HKD") == ["0700.HK"]
    assert guess_symbols("600519", "CNY") == ["600519.SS"] and guess_symbols("300750", "CNY") == ["300750.SZ"]
    assert guess_symbols("GMEXICO B", "MXN") == ["GMEXICOB.MX"]
    assert guess_symbols("DELTA/F", "THB") == ["DELTA.BK"]
    assert guess_symbols("IBN", "USD") == ["IBN"]


def test_metrics() -> None:
    closes = [100.0] * 200 + [110.0] * 52
    m = metrics_of(closes)
    assert m["price"] == 110.0 and m["ret_12m"] == pytest.approx(10.0)
    assert m["ret_1m"] == pytest.approx(0.0) and m["from_high"] == pytest.approx(0.0)


@pytest.mark.db
def test_load_members_replaces_the_previous_file(engine: Engine) -> None:
    as_of, rows = parse_spem(
        spem_file([("TAIWAN SEMICONDUCTOR", "2330", 14.0, "TWD"), ("TENCENT", "700", 2.3, "HKD")])
    )
    assert str(as_of) == "2026-12-01" and [r.code for r in rows] == ["2330", "700"]
    with session_scope(engine) as s:
        rep = load_members(
            s, spem_file([("TAIWAN SEMICONDUCTOR", "2330", 14.0, "TWD"), ("TENCENT", "700", 2.3, "HKD")])
        )
        assert rep.members >= 2
        load_members(s, spem_file([("TAIWAN SEMICONDUCTOR", "2330", 13.5, "TWD")]))  # Tencent left the index
        spem = list(s.scalars(select(UniverseMember).where(UniverseMember.source == "spem")))
        assert [(m.local_code, m.index_weight, m.country) for m in spem] == [("2330", 13.5, "TW")]
        assert (
            s.scalars(select(UniverseMember).where(UniverseMember.source == "extra")).first() is not None
        )  # Korea


@pytest.mark.db
def test_tracking_a_member_creates_a_findable_company(engine: Engine) -> None:
    from datetime import date

    from bsemc.knowledge.models import Entity, EntityAlias, Security
    from bsemc.universe.service import ensure_security, mic_of

    assert mic_of("HDFCBANK.NS") == "XNSE" and mic_of("2330.TWO") == "ROCO" and mic_of("IBN") == "XNYS"
    with session_scope(engine) as s:
        m = UniverseMember(
            source="spem",
            as_of=date(2026, 12, 1),
            name="HDFC BANK LIMITED",
            local_code="HDFCB",
            currency="INR",
            country="IN",
            index_weight=0.99,
            yahoo_symbol="HDFCBANK.NS",
            symbol_status="ok",
            metrics={"long_name": "HDFC Bank Limited"},
        )
        s.add(m)
        s.flush()
        sec = ensure_security(s, m)
        assert (sec.mic, sec.local_code, sec.price_symbol, sec.name) == (
            "XNSE",
            "HDFCB",
            "HDFCBANK.NS",
            "HDFC Bank",
        )
        ent = s.get(Entity, sec.issuer_entity_id)
        assert ent is not None and ent.slug == "hdfc-bank-limited" and ent.country_code == "IN"
        aliases = set(s.scalars(select(EntityAlias.alias).where(EntityAlias.entity_id == ent.id)))
        assert aliases == {"HDFC Bank Limited", "HDFC Bank"}
        assert ensure_security(s, m).id == sec.id  # idempotent
        assert s.scalars(select(Security).where(Security.price_symbol == "HDFCBANK.NS")).one().id == sec.id
