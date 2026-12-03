from datetime import timedelta

import pytest
import yaml
from sqlalchemy import Engine, select

from bsemc.core.clock import utcnow
from bsemc.core.db import session_scope
from bsemc.core.errors import PermanentError
from bsemc.knowledge.graph import Graph, load_edges
from bsemc.knowledge.matcher import AliasSpec, Matcher
from bsemc.knowledge.models import Exposure
from bsemc.knowledge.service import build_matcher, entity_by_slug, resolve_one, resolve_security
from bsemc.registry import REGISTRY, SyncReport, sync_all, sync_knowledge


def slugs(session, text):  # type: ignore[no-untyped-def]
    m = build_matcher(session)
    from bsemc.knowledge.service import entities_by_id

    found = m.find(text)
    ents = entities_by_id(session, {x.entity_id for x in found})
    return [ents[x.entity_id].slug for x in found]


# ---- matcher without a database ----


def test_longest_alias_wins_and_offsets_point_into_original() -> None:
    m = Matcher([AliasSpec(1, "Samsung"), AliasSpec(2, "Samsung Electronics")])
    text = "Shares of Samsung  Electronics rose; Samsung group firms fell."
    found = m.find(text)
    assert [(f.entity_id, text[f.start : f.end]) for f in found] == [
        (2, "Samsung  Electronics"),
        (1, "Samsung"),
    ]


def test_folding_matches_dots_and_curly_quotes() -> None:
    m = Matcher([AliasSpec(7, "Dr Reddy's")])
    assert [f.surface for f in m.find("Dr. Reddy’s Laboratories said")] == ["Dr. Reddy’s"]


def test_context_alias_needs_a_context_word() -> None:
    m = Matcher([AliasSpec(3, "HVN", case_sensitive=True, requires_context=("Vietnam", "airline"))])
    assert m.find("HVN shares rose on the ASX after Harvey Norman results") == []
    assert len(m.find("Vietnam Airlines (HVN) shares rose")) == 1


def test_case_sensitive_ticker_does_not_match_words() -> None:
    m = Matcher([AliasSpec(4, "BHP", case_sensitive=True)])
    assert m.find("bhp is lowercase here") == []
    assert len(m.find("BHP cut iron ore guidance")) == 1


def test_cjk_alias_matches_inside_text() -> None:
    m = Matcher([AliasSpec(5, "台積電")])
    assert len(m.find("台積電10月營收創新高")) == 1


# ---- with the real registry ----


@pytest.fixture
def synced(engine: Engine) -> Engine:
    with session_scope(engine) as s:
        sync_all(s)
    return engine


@pytest.mark.db
def test_registry_resolves_real_collisions(synced: Engine) -> None:
    with session_scope(synced) as s:
        assert slugs(s, "Samsung Electronics and SK Hynix lead memory chip rally") == [
            "samsung-electronics",
            "sk-hynix",
            "memory-chips",
        ]
        assert slugs(s, "Exxaro Tiles Share Price Target 2026") == ["exxaro-tiles"]
        assert slugs(s, "Exxaro posts higher coal export volumes via Richards Bay") == [
            "exxaro",
            "thermal-coal",
        ]
        assert "vietnam-airlines" not in slugs(s, "HVN up 3% as Harvey Norman lifts sales")


@pytest.mark.db
def test_ticker_without_exchange_is_ambiguous(synced: Engine) -> None:
    with session_scope(synced) as s:
        assert {(x.mic, x.name) for x in resolve_security(s, "HVN")} == {
            ("XSTC", "Vietnam Airlines"),
            ("XASX", "Harvey Norman"),
        }
        with pytest.raises(PermanentError, match="ambiguous"):
            resolve_one(s, "HVN")
        assert resolve_one(s, "HVN", "XSTC").name == "Vietnam Airlines"
        assert {x.mic for x in resolve_security(s, "BHP")} == {"XASX", "XNYS"}


@pytest.mark.db
def test_macro_reaches_holdings_through_exposure_paths(synced: Engine) -> None:
    with session_scope(synced) as s:
        e = {
            slug: entity_by_slug(s, slug).id
            for slug in ["bcrp", "ishares-epu", "crude-oil", "vietnam-airlines", "china", "bhp", "tsmc"]
        }
        g = Graph(load_edges(s))
        holders = {e["ishares-epu"], e["vietnam-airlines"], e["bhp"], e["tsmc"]}

        epu = g.best_paths({e["bcrp"]: 1.0}, holders)[e["ishares-epu"]]
        assert [x.channel for x in epu.edges] == ["monetary_policy", "asset_location"]

        hvn = g.best_paths({e["crude-oil"]: 1.0}, holders)[e["vietnam-airlines"]]
        assert [x.channel for x in hvn.edges] == ["price_link", "cost_input"]
        assert hvn.sensitivity == -1  # oil up hurts the airline

        china = g.best_paths({e["china"]: 1.0}, holders)
        assert china[e["bhp"]].edges[0].channel == "demand" and china[e["bhp"]].weight == pytest.approx(0.6)
        assert e["tsmc"] not in china or china[e["tsmc"]].weight < china[e["bhp"]].weight


@pytest.mark.db
def test_changed_exposure_supersedes_and_history_stays_queryable(synced: Engine) -> None:
    data = yaml.safe_load((REGISTRY / "knowledge.yaml").read_text())
    for x in data["exposures"]:
        if x["from"] == "bhp" and x["to"] == "iron-ore":
            x["w"] = 0.8
    before = utcnow()
    with session_scope(synced) as s:
        sync_knowledge(s, data, SyncReport())
    with session_scope(synced) as s:
        rows = list(
            s.scalars(
                select(Exposure).where(Exposure.source_key == "bhp>iron-ore>revenue").order_by(Exposure.id)
            )
        )
        assert [float(r.weight) for r in rows] == [0.7, 0.8]
        assert rows[0].superseded_at is not None and rows[1].superseded_at is None
        then = {x.id: x.weight for x in load_edges(s, known_at=before - timedelta(microseconds=1))}
        now = {x.id: x.weight for x in load_edges(s)}
        assert then.get(rows[0].id) == 0.7 and rows[0].id not in now and now[rows[1].id] == 0.8


@pytest.mark.db
def test_sync_is_idempotent(synced: Engine) -> None:
    with session_scope(synced) as s:
        r = sync_all(s)
    assert "exposures_recorded" not in r.counts and "entities_new" not in r.counts


@pytest.mark.db
def test_club_tickers_csv_round_trip(engine: Engine) -> None:
    from sqlalchemy import select

    from bsemc.delivery.models import Watchlist
    from bsemc.delivery.tickers import export_tickers, import_tickers, to_mic

    assert to_mic("NYSEARCA") == "ARCX" and to_mic("hose") == "XSTC" and to_mic("XTAI") == "XTAI"
    with session_scope(engine) as session:
        sync_all(session)
        wl = session.scalars(select(Watchlist)).first()
        _check_round_trip(session, wl, import_tickers, export_tickers)


def _check_round_trip(session, wl, import_tickers, export_tickers) -> None:  # type: ignore[no-untyped-def]
    csv_text = (
        "ticker,exchange,name,role\n"
        "EEM,NYSEARCA,iShares MSCI Emerging Markets ETF,benchmark\n"
        "HVN,ASX,Harvey Norman,watch\n"
        "ZZZZ,NYSE,Not in the knowledge base,holding\n"
        ",NYSE,,holding\n"
    )
    rep = import_tickers(session, wl, csv_text)
    assert any(x.startswith("HVN") for x in rep.added + rep.updated)
    assert rep.unknown == ["ZZZZ on NYSE (XNYS): Not in the knowledge base"] and len(rep.invalid) == 1
    out = export_tickers(session, wl)
    assert out.startswith("ticker,exchange,name,role\n") and "HVN,ASX,Harvey Norman,watch" in out
    assert "EEM,NYSEARCA" in out
