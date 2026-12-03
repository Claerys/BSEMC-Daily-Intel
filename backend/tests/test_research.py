"""Research-engine behaviour: anchoring, figures, fact status, interpretation guards, clustering,
gating and digest idempotency. Database tests use the real registry and HashEmbedder."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, select

from bsemc.analysis.service import LLMInterpretation, event_move, validate
from bsemc.core.db import session_scope
from bsemc.delivery.models import Digest
from bsemc.documents.dedup import minhash, similarity
from bsemc.documents.models import Document
from bsemc.documents.service import resolve_documents, store
from bsemc.events.models import Event
from bsemc.evidence.models import Fact
from bsemc.evidence.service import anchor, figures_in
from bsemc.llm.embed import HashEmbedder
from bsemc.pipeline import build_digest
from bsemc.registry import sync_all
from bsemc.sources.blobs import BlobStore
from bsemc.sources.fetchers.base import RawItem
from bsemc.sources.fetchers.feeds import filing_title
from bsemc.sources.models import Publisher, Source

T0 = datetime(2026, 11, 20, 2, 0, tzinfo=UTC)


# ---------- pure functions ----------


def test_anchor_finds_quotes_despite_spacing_and_quote_style() -> None:
    text = "HSINCHU – TSMC today announced net revenue for October 2026 of approximately NT$586.2 billion."
    span = anchor("TSMC  today announced net revenue for October 2026", text)
    assert span is not None and text[span[0] : span[1]].startswith("TSMC today")
    assert anchor("TSMC today announced record profit", text) is None  # paraphrase is rejected


def test_figures_need_a_unit_and_are_normalised() -> None:
    figs = {
        (f.unit, f.value)
        for f in figures_in("Revenue rose 40.5% to NT$586.2 billion in 2026; rates cut 25 basis points")
    }
    assert ("%", 40.5) in figs and ("TWD", 586.2e9) in figs and ("bps", 25.0) in figs
    assert all(f.value != 2026 for f in figures_in("in 2026"))


def test_syndicated_headlines_have_high_minhash_similarity() -> None:
    a = minhash("TSMC October revenue jumps 40% on AI demand - Reuters")
    b = minhash("TSMC October revenue jumps 40% on AI demand")
    c = minhash("Samsung to debut first humanoid robot at CES")
    assert similarity(a, b) >= 0.8 and similarity(a, c) < 0.3


def test_interpretation_validation_blocks_invented_numbers_and_ids() -> None:
    f = Fact(
        id=7,
        event_id=1,
        statement="TSMC October revenue rose 40%",
        predicate="x",
        status="well_sourced",
        status_reason="",
    )
    ok = LLMInterpretation(
        what_happened="TSMC's October revenue rose 40%.",
        why_it_matters="Direct.",
        uncertainty="",
        cited_fact_ids=[7],
    )
    assert validate(ok, [f], "") is None
    bad_num = ok.model_copy(update={"what_happened": "TSMC's October revenue rose 45%."})
    assert "45" in (validate(bad_num, [f], "") or "")
    bad_id = ok.model_copy(update={"cited_fact_ids": [99]})
    assert "unknown fact" in (validate(bad_id, [f], "") or "")


def test_event_move_reads_direction_words() -> None:
    assert event_move("Oil prices surge after OPEC cut talks collapse") in (1, 0)
    assert event_move("Copper slumps as China demand weakens") == -1
    assert event_move("TSMC revenue jumps to record") == 1


def test_filing_title_comes_from_the_filing_text() -> None:
    letter = (
        "Dear Sir/Madam, Sub: Allotment of Equity Shares on exercise of Stock Options under ESOPs "
        "This is to inform you that the Company has allotted 7,050 equity shares."
    )
    assert filing_title(letter) == "Allotment of Equity Shares on exercise of Stock Options under ESOPs"


# ---------- database ----------


def _doc(s, src, title, when, domain, text=None):  # type: ignore[no-untyped-def]
    item = RawItem(
        url=f"https://{domain}/{abs(hash(title))}",
        title=title,
        published_at=when,
        publisher_domain=domain,
        text=text,
    )
    outcome, doc_id = store(s, src, 0, item, when, BlobStore(), {}, backfill=True)
    return doc_id


@pytest.fixture
def world(engine: Engine, tmp_path):  # type: ignore[no-untyped-def]
    with session_scope(engine) as s:
        sync_all(s)
        src = s.scalars(select(Source).where(Source.slug == "gnews-holdings")).one()
        for d in ("reuters.com", "cnbc.com", "focustaiwan.tw"):
            assert s.scalars(select(Publisher).where(Publisher.domain == d)).first() is not None
        ids = [
            _doc(s, src, "TSMC October revenue jumps 40% on AI chip demand", T0, "reuters.com"),
            _doc(
                s,
                src,
                "TSMC October revenue jumps 40% on AI chip demand",
                T0 + timedelta(minutes=30),
                "msn.com",
            ),
            _doc(
                s,
                src,
                "TSMC's October sales up 40% as AI demand stays strong",
                T0 + timedelta(hours=2),
                "focustaiwan.tw",
            ),
            _doc(s, src, "Exxaro Tiles Share Price Target 2026 Analyst Forecast", T0, "univest.in"),
            _doc(
                s,
                src,
                "Peru central bank holds interest rate at 4.25%",
                T0 + timedelta(hours=3),
                "reuters.com",
            ),
            _doc(s, src, "Local football club wins derby", T0, "example-sports.com"),
        ]
        resolve_documents(s, [i for i in ids if i], embedder=HashEmbedder())
    return engine


@pytest.mark.db
def test_digest_end_to_end_without_llm(world: Engine) -> None:
    with session_scope(world) as s:
        res = build_digest(
            s, "flagship-one", T0 - timedelta(hours=1), T0 + timedelta(hours=23), llm=None, with_prices=False
        )
        d = res.digest
        texts = [it.content["what_happened"] for it in d_items(s, d)]
        tsmc = [e for e in s.scalars(select(Event)) if "TSMC" in e.title and e.status != "merged"]
        # the syndicated copy joins the original's event but adds no independent source
        assert any(e.document_count >= 2 and e.independent_source_count == e.document_count - 1 for e in tsmc)
        assert not any("Exxaro Tiles" in t for t in texts)  # not our Exxaro
        assert not any("football" in t for t in texts)
        assert res.stats["gated"] >= 2
        for it in d_items(s, d):
            for link in it.content["links"]:
                assert (
                    s.scalars(select(Document).where(Document.url == link["url"])).first() is not None
                )  # links only from stored documents


@pytest.mark.db
def test_digest_for_same_period_is_rebuilt_not_duplicated(world: Engine) -> None:
    with session_scope(world) as s:
        a = build_digest(
            s,
            "flagship-one",
            T0 - timedelta(hours=1),
            T0 + timedelta(hours=23),
            llm=None,
            with_prices=False,
            period_key="p1",
        )
        b = build_digest(
            s,
            "flagship-one",
            T0 - timedelta(hours=1),
            T0 + timedelta(hours=23),
            llm=None,
            with_prices=False,
            period_key="p1",
        )
        assert s.scalars(select(Digest).where(Digest.period_key == "p1")).all() == [b.digest]
        assert a.digest.id != b.digest.id or a.digest is b.digest


@pytest.mark.db
def test_quiet_window_says_so(world: Engine) -> None:
    with session_scope(world) as s:
        res = build_digest(
            s, "flagship-one", T0 + timedelta(days=5), T0 + timedelta(days=6), llm=None, with_prices=False
        )
        assert res.digest.day_kind == "quiet" and "Quiet period" in res.digest.html


def d_items(s, d):  # type: ignore[no-untyped-def]
    from bsemc.delivery.models import DigestItem

    return list(s.scalars(select(DigestItem).where(DigestItem.digest_id == d.id)))


@pytest.mark.db
def test_one_failing_item_does_not_break_the_batch(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (2026-11-29): an exception inside store() left the session in a failed transaction, so
    the rest of the run died with PendingRollbackError."""
    from sqlalchemy.exc import IntegrityError

    from bsemc.documents import service as docs
    from bsemc.sources.fetchers import feeds

    items = [
        RawItem(
            url=f"https://reuters.com/x{i}",
            title=f"TSMC headline number {i}",
            published_at=T0,
            publisher_domain="reuters.com",
        )
        for i in range(3)
    ]

    class Fake:
        def fetch(self, ctx):  # type: ignore[no-untyped-def]
            yield from items

    real_store = docs.store
    calls = {"n": 0}

    def flaky(session, *a, **kw):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            session.execute(select(Document).where(Document.id == -1))  # touch the DB inside the savepoint
            raise IntegrityError("insert", {}, Exception("duplicate key (race with another worker)"))
        if calls["n"] == 2:
            raise ValueError("unparseable item")
        return real_store(session, *a, **kw)

    monkeypatch.setitem(feeds.FETCHERS, "fake", Fake)
    monkeypatch.setattr(docs, "store", flaky)
    with session_scope(engine) as s:
        sync_all(s)
        src = s.scalars(select(Source).where(Source.slug == "gnews-holdings")).one()
        src.fetcher = "fake"
        res = docs.ingest_source(s, src, None, blobs=BlobStore())  # type: ignore[arg-type]
        s.commit()  # would raise PendingRollbackError before the fix
        assert (res.duplicates, len(res.errors), res.new) == (1, 1, 1)
        assert (
            s.scalars(select(Document).where(Document.title == "TSMC headline number 2")).first() is not None
        )
