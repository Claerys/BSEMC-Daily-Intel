"""Club scope 2.2 and 2.3: performance against the benchmark, and the checked portfolio note."""

from datetime import date, timedelta

import pytest
from sqlalchemy import Engine, select

from bsemc.analysis.portfolio_note import NoteInput, check, template_note, write_note
from bsemc.core.db import session_scope
from bsemc.knowledge.models import Security
from bsemc.prices.models import PriceBar
from bsemc.prices.performance import portfolio_performance
from bsemc.registry import sync_all


def test_note_check_rejects_invented_numbers_and_advice() -> None:
    allowed = "Portfolio (equal weights): +1.2%\nTSMC: +3.4%"
    assert check("The portfolio rose 1.2%, led by TSMC at 3.4%.", allowed) is None
    assert "not in the inputs" in (check("The portfolio rose 1.5% this week.", allowed) or "")
    assert "recommendation" in (check("Investors may want to buy TSMC after a 3.4% gain.", allowed) or "")
    # November's real note: numbers were right, the reason was invented
    assert "unsupported reason" in (
        check("TSMC rose 3.4%, reflecting sector-specific pressures.", allowed) or ""
    )
    assert "unsupported reason" in (check("The portfolio rose 1.2%, driven by TSMC.", allowed) or "")


def test_template_note_without_model() -> None:
    perf = {
        "holdings": [{"name": "TSMC", "day": 2.0}, {"name": "BHP", "day": -1.0}],
        "portfolio": {"day": 0.5},
        "benchmark": {"code": "EEM", "day": 0.2},
        "excess": {"day": 0.3},
        "weighting": "equal weights",
    }
    note = template_note(
        NoteInput(
            "the day to Mon 30 Nov", perf, [{"what_happened": "TSMC raised prices.", "holders": ["TSMC (+)"]}]
        )
    )
    assert note.startswith("Over the day to Mon 30 Nov the portfolio moved +0.5%, against +0.2% for EEM.")
    assert "TSMC led (+2.0%) and BHP lagged (-1.0%)" in note and "TSMC raised prices" in note


@pytest.mark.db
def test_portfolio_against_benchmark(engine: Engine) -> None:
    with session_scope(engine) as s:
        sync_all(s)
        tsmc = s.scalars(select(Security).where(Security.mic == "XTAI", Security.local_code == "2330")).one()
        bhp = s.scalars(select(Security).where(Security.mic == "XASX", Security.local_code == "BHP")).one()
        eem = s.scalars(select(Security).where(Security.mic == "ARCX", Security.local_code == "EEM")).one()
        today = date(2026, 11, 30)
        # closes: year base (31 Dec), month base (31 Oct), week base (23 Nov), yesterday, today
        series = {
            tsmc: [
                (date(2025, 12, 31), 100),
                (date(2026, 10, 31), 110),
                (date(2026, 11, 23), 115),
                (date(2026, 11, 27), 120),
                (today, 126),
            ],
            bhp: [
                (date(2025, 12, 31), 50),
                (date(2026, 10, 31), 40),
                (date(2026, 11, 23), 42),
                (date(2026, 11, 27), 44),
                (today, 44),
            ],
            eem: [
                (date(2025, 12, 31), 40),
                (date(2026, 10, 31), 44),
                (date(2026, 11, 23), 44),
                (date(2026, 11, 27), 44),
                (today, 44.44),
            ],
        }
        for sec, bars in series.items():
            for d, c in bars:
                s.add(PriceBar(security_id=sec.id, day=d, close=c, currency="USD", source="test"))
        s.flush()
        perf = portfolio_performance(
            s, [(tsmc, "holding", None), (bhp, "holding", None), (eem, "benchmark", None)], today
        )
        t = next(h for h in perf["holdings"] if h["code"] == "2330")
        assert t["day"] == pytest.approx(5.0) and t["year"] == pytest.approx(26.0)
        assert t["month"] == pytest.approx(126 / 110 * 100 - 100) and t["week"] == pytest.approx(
            126 / 115 * 100 - 100
        )
        assert perf["weighting"] == "equal weights"
        assert perf["portfolio"]["day"] == pytest.approx(2.5)  # (5 + 0) / 2
        assert perf["benchmark"]["day"] == pytest.approx(1.0)
        assert perf["excess"]["day"] == pytest.approx(1.5)
        assert perf["best"]["code"] == "2330" and perf["worst"]["code"] == "BHP"
        weighted = portfolio_performance(
            s, [(tsmc, "holding", 3.0), (bhp, "holding", 1.0), (eem, "benchmark", None)], today
        )
        assert weighted["weighting"] == "portfolio weights" and weighted["portfolio"]["day"] == pytest.approx(
            3.75
        )
        assert write_note(s, NoteInput("the day", perf, []), llm=None)["method"] == "template"
        _ = timedelta


@pytest.mark.db
def test_monthly_report_dedupes_events_and_makes_a_channel_post(engine: Engine) -> None:
    from datetime import UTC, datetime

    from bsemc.delivery.channel import channel_post
    from bsemc.delivery.models import Digest, DigestItem, Watchlist
    from bsemc.events.models import Event
    from bsemc.monthly import build_monthly
    from bsemc.scoring.service import active_profile

    with session_scope(engine) as s:
        sync_all(s)
        wl = s.scalars(select(Watchlist)).first()
        assert wl is not None
        prof = active_profile(s)
        t = datetime(2026, 11, 10, tzinfo=UTC)
        evs = [
            Event(
                event_type="gen.other",
                title=f"e{i}",
                first_reported_at=t,
                last_document_at=t,
                first_seen_at=t,
            )
            for i in range(3)
        ]
        s.add_all(evs)
        s.flush()

        def content(i: int) -> dict[str, object]:
            return {
                "what_happened": f"Story {i}.",
                "badge": "Well-sourced",
                "fact_status": "well_sourced",
                "holders": ["TSMC (+)"],
                "links": [
                    {
                        "url": f"https://example.org/{i}",
                        "publisher": "Reuters",
                        "domain": "reuters.com",
                        "role": "independent",
                        "published_at": "2026-11-10T08:00:00+00:00",
                        "title": "t",
                    }
                ],
            }

        for day, pk, scores in (
            (10, "daily-2026-11-10", (0.6, 0.7)),
            (11, "daily-2026-11-11", (0.8, 0.5)),
            (12, "replay-A", (0.99, 0.99)),
        ):
            end = datetime(2026, 11, day, 23, 30, tzinfo=UTC)
            d = Digest(
                watchlist_id=wl.id,
                cadence="daily",
                period_key=pk,
                window_start=end - timedelta(days=1),
                window_end=end,
                profile_id=prof.id,
                status="expired",
                day_kind="normal",
                subject=pk,
                html="",
                text="",
                stats={},
            )
            s.add(d)
            s.flush()
            for rank, (ev, sc) in enumerate(zip(evs, scores, strict=False), 1):
                s.add(
                    DigestItem(
                        digest_id=d.id,
                        event_id=ev.id,
                        section="holdings",
                        rank=rank,
                        score={"overall": sc},
                        content=content(ev.id),
                    )
                )
        s.flush()
        res = build_monthly(s, wl.slug, date(2026, 11, 1), llm=None, with_prices=False)
        d = res.digest
        assert d.cadence == "monthly" and d.period_key == "monthly-2026-11" and d.status == "assembled"
        assert d.subject == "BSEMC monthly report · November 2026: 2 items"  # replay excluded, events once
        items = list(
            s.scalars(select(DigestItem).where(DigestItem.digest_id == d.id).order_by(DigestItem.rank))
        )
        assert [round(i.score["overall"], 2) for i in items] == [0.8, 0.7]  # each event at its best score
        assert "November 2026 for the portfolio" in d.html
        post = channel_post(d, items)
        assert post.startswith("BSEMC Flagship ONE · Monthly report · November 2026")
        assert "• Story" in post and "https://example.org/" in post and "not investment advice" in post


@pytest.mark.db
def test_monthly_balances_holdings_and_includes_unbriefed_events(engine: Engine) -> None:
    from datetime import UTC, datetime

    from bsemc.delivery.models import Digest, DigestItem, Watchlist
    from bsemc.events.models import Event
    from bsemc.monthly import month_items, month_window
    from bsemc.scoring.models import EventScore
    from bsemc.scoring.service import active_profile

    with session_scope(engine) as s:
        sync_all(s)
        wl = s.scalars(select(Watchlist)).first()
        assert wl is not None
        prof = active_profile(s)
        t = datetime(2026, 11, 10, tzinfo=UTC)
        evs = [
            Event(
                event_type="gen.other",
                title=f"e{i}",
                first_reported_at=t,
                last_document_at=t,
                first_seen_at=t,
            )
            for i in range(6)
        ]
        s.add_all(evs)
        s.flush()
        d = Digest(
            watchlist_id=wl.id,
            cadence="daily",
            period_key="daily-2026-11-10",
            window_start=t,
            window_end=t + timedelta(hours=20),
            profile_id=prof.id,
            status="sent",
            day_kind="normal",
            subject="s",
            html="",
            text="",
            stats={},
        )
        s.add(d)
        s.flush()
        holders = ["TSMC (+)", "TSMC (+)", "TSMC (-)", "TSMC (+)", "BHP (+)"]
        for i, (ev, h) in enumerate(zip(evs[:5], holders, strict=True)):
            s.add(
                DigestItem(
                    digest_id=d.id,
                    event_id=ev.id,
                    section="holdings",
                    rank=i + 1,
                    score={"overall": 0.9 - i * 0.05},
                    content={"what_happened": f"Story {i}.", "holders": [h], "links": []},
                )
            )
        dims = dict(
            relevance=0.5,
            materiality=0.5,
            novelty=0.5,
            evidence_quality=0.5,
            source_credibility=0.5,
            urgency=0.5,
            momentum=0.0,
            confirmation=0.5,
        )
        s.add(
            EventScore(
                event_id=evs[5].id,
                watchlist_id=wl.id,
                profile_id=prof.id,
                overall=0.62,
                passed_gates=True,
                section="macro",
                explanation={},
                **dims,
            )
        )
        s.flush()
        start, end = month_window(date(2026, 11, 1))
        got = month_items(s, wl, start, end)
        leads = [
            str((m.content.get("holders") or ["-"])[0]).split(" (")[0] for m in got if m.section == "holdings"
        ]  # type: ignore[index]
        assert leads.count("TSMC") == 2 and "BHP" in leads  # at most two stories per holding
        macro = [m for m in got if m.section == "macro"]
        assert [m.event_id for m in macro] == [evs[5].id] and macro[0].content[
            "what_happened"
        ] == "e5"  # scored, never briefed


@pytest.mark.db
def test_collection_coverage_tells_offline_from_quiet(engine: Engine) -> None:
    from datetime import UTC, datetime

    from bsemc.pipeline import collection_coverage
    from bsemc.sources.models import FetchRun, Source

    with session_scope(engine) as s:
        sync_all(s)
        src = s.scalars(select(Source)).first()
        assert src is not None
        start = datetime(2026, 12, 1, 6, 30, tzinfo=UTC)
        end = start + timedelta(hours=24)
        assert collection_coverage(s, start, end) == 0  # engine off all day: skip, do not call it quiet
        for h in range(6):
            s.add(FetchRun(source_id=src.id, started_at=start + timedelta(hours=h, minutes=5)))
        s.flush()
        assert collection_coverage(s, start, end) == 0.25
