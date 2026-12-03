from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from bsemc.core import config, db
from bsemc.core.db import session_scope
from bsemc.core.passwords import hash_password
from bsemc.registry import sync_all

pytestmark = pytest.mark.db
PW = "correct horse battery"
PW_HASH = hash_password(PW)


@pytest.fixture
def client(engine: Engine, pg_url: str, monkeypatch: pytest.MonkeyPatch, tmp_path) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    with session_scope(engine) as s:
        sync_all(s)
    monkeypatch.setenv("BSEMC_DATABASE_URL", pg_url)
    monkeypatch.setenv("BSEMC_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("BSEMC_ADMIN_USERNAME", "club")
    monkeypatch.setenv("BSEMC_ADMIN_PASSWORD_HASH", PW_HASH)
    monkeypatch.setenv("BSEMC_SESSION_SECRET", "test-secret")
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    from bsemc.api.main import app

    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "club", "password": PW}).status_code == 200
    yield c
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()


def test_ambiguous_ticker_needs_an_exchange(client: TestClient) -> None:
    assert len(client.get("/api/securities/resolve", params={"code": "HVN"}).json()) == 2
    wl = client.get("/api/watchlists").json()[0]["id"]
    r = client.post(f"/api/watchlists/{wl}/items", json={"code": "HVN"})
    assert r.status_code == 409 and len(r.json()["detail"]["candidates"]) == 2
    ok = client.post(f"/api/watchlists/{wl}/items", json={"code": "HVN", "mic": "XASX", "role": "watch"})
    assert ok.status_code == 200 and ok.json()["name"] == "Harvey Norman"
    item = next(
        i
        for i in client.get("/api/watchlists").json()[0]["items"]
        if i["code"] == "HVN" and i["mic"] == "XASX"
    )
    assert client.delete(f"/api/watchlists/{wl}/items/{item['id']}").json() == {"status": "removed"}


def test_missed_report_needs_a_url(client: TestClient) -> None:
    assert client.post("/api/feedback", json={"label": "missed", "by": "tester"}).status_code == 422
    assert (
        client.post(
            "/api/feedback", json={"label": "missed", "by": "tester", "url": "https://example.org/x"}
        ).status_code
        == 200
    )


def test_subscription_rejects_unknown_timezone(client: TestClient) -> None:
    body = {"email": "a@example.org", "watchlist_id": 1, "timezone": "Mars/Olympus"}
    assert client.post("/api/subscriptions", json=body).status_code == 422
    body["timezone"] = "Asia/Hong_Kong"
    assert client.post("/api/subscriptions", json=body).status_code == 200


def test_digest_must_be_approved_before_sending(client: TestClient, engine: Engine) -> None:
    from bsemc.core.clock import utcnow
    from bsemc.pipeline import build_digest

    with session_scope(engine) as s:
        end = utcnow()
        d = build_digest(
            s,
            "flagship-one",
            end - timedelta(hours=1),
            end,
            llm=None,
            with_prices=False,
            period_key="api-test",
        ).digest
        did = d.id
    client.post("/api/subscriptions", json={"email": "club@example.org", "watchlist_id": 1})
    assert client.post(f"/api/digests/{did}/send").status_code == 409  # not approved
    assert client.post(f"/api/digests/{did}/approve", json={"by": "Alex"}).json() == {"status": "approved"}
    first = client.post(f"/api/digests/{did}/send").json()
    again = client.post(f"/api/digests/{did}/send").json()
    assert first["sent"] >= 1 and again["sent"] == 0 and again["skipped"] >= 1  # exactly once per recipient
    assert "Quiet period" in client.get(f"/api/digests/{did}/html").text


def test_full_auto_toggle_sends_without_a_human_and_survives_a_sync(
    client: TestClient, engine: Engine
) -> None:
    from bsemc.core.clock import utcnow
    from bsemc.delivery.send import send_digest
    from bsemc.pipeline import build_digest

    wl = client.get("/api/watchlists").json()[0]["id"]
    assert client.get(f"/api/watchlists/{wl}/delivery").json()["auto_send"] is False  # default: approval
    client.post("/api/subscriptions", json={"email": "club@example.org", "watchlist_id": wl})
    with session_scope(engine) as s:
        end = utcnow()
        did = build_digest(
            s, "flagship-one", end - timedelta(hours=1), end, llm=None, with_prices=False, period_key="auto-1"
        ).digest.id
    with session_scope(engine) as s, pytest.raises(Exception, match="full auto is off"):
        send_digest(s, did, auto=True)

    on = client.put(f"/api/watchlists/{wl}/delivery", json={"auto_send": True, "by": "Alex"}).json()
    assert on["auto_send"] is True and on["changed_by"] == "Alex"
    with session_scope(engine) as s:
        sync_all(s)  # registry sync must keep the switch
    assert client.get(f"/api/watchlists/{wl}/delivery").json()["auto_send"] is True
    with session_scope(engine) as s:
        assert send_digest(s, did, auto=True)["sent"] >= 1
    d = client.get(f"/api/digests/{did}").json()
    assert d["status"] == "sent" and d["approved_by"] == "auto"  # audit trail: no human approved it


def test_admin_api_needs_a_signed_in_admin(client: TestClient) -> None:
    from bsemc.api import auth

    assert client.get("/api/overview").status_code == 200
    assert client.get("/api/auth/me").json() == {"configured": True, "user": "club"}
    client.post("/api/auth/logout")
    client.cookies.clear()
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/digests/1/html").status_code == 401
    client.cookies.set(auth.COOKIE, "Y2x1Yg.9999999999.forged")
    assert client.get("/api/overview").status_code == 401
    client.cookies.clear()
    auth.fails.clear("testclient")
    assert client.post("/api/auth/login", json={"username": "club", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "nobody", "password": PW}).status_code == 401
    for _ in range(3):
        client.post("/api/auth/login", json={"username": "club", "password": "wrong"})
    # five failures lock the address out, even for the right password
    assert client.post("/api/auth/login", json={"username": "club", "password": PW}).status_code == 429
    auth.fails.clear("testclient")
    assert client.post("/api/auth/login", json={"username": "club", "password": PW}).status_code == 200
    assert client.get("/health").status_code == 200


def test_saved_labels_come_back_with_the_briefing(client: TestClient) -> None:
    from datetime import UTC, datetime

    from bsemc.core.db import session_scope as scope
    from bsemc.delivery.models import Digest, DigestItem
    from bsemc.scoring.models import ScoringProfile

    with scope() as s:
        prof = s.query(ScoringProfile).first()
        assert prof is not None
        end = datetime(2026, 11, 30, 23, 30, tzinfo=UTC)
        d = Digest(
            watchlist_id=1,
            cadence="daily",
            period_key="daily-2026-12-01",
            window_start=end - timedelta(days=1),
            window_end=end,
            profile_id=prof.id,
            status="assembled",
            day_kind="normal",
            subject="s",
            html="",
            text="",
            stats={},
        )
        from bsemc.events.models import Event

        ev = Event(
            event_type="gen.other", title="t", first_reported_at=end, last_document_at=end, first_seen_at=end
        )
        s.add_all([d, ev])
        s.flush()
        it = DigestItem(digest_id=d.id, event_id=ev.id, section="holdings", rank=1, score={}, content={})
        s.add(it)
        s.flush()
        did, iid = d.id, it.id
    body = {"digest_item_id": iid, "label": "useful", "by": "tester"}
    assert client.post("/api/feedback", json=body).status_code == 200
    assert client.post("/api/feedback", json={**body, "label": "duplicate"}).status_code == 200
    got = client.get(f"/api/digests/{did}").json()
    assert got["title"] == "Tue 1 Dec 2026" and got["kind"] == "scheduled"
    assert got["items"][0]["label"] == "duplicate" and got["items"][0]["labelled_by"] == "tester"


def test_unsent_briefings_expire_and_setup_reports_progress(client: TestClient) -> None:
    from datetime import UTC, datetime

    from bsemc.core.db import session_scope as scope
    from bsemc.delivery.digest import expire_unsent
    from bsemc.delivery.models import Digest
    from bsemc.scoring.models import ScoringProfile

    with scope() as s:
        prof = s.query(ScoringProfile).first()
        assert prof is not None
        end = datetime(2026, 11, 1, tzinfo=UTC)
        for pk, status in (
            ("daily-2026-11-01", "assembled"),
            ("daily-2026-11-02", "sent"),
            ("manual-x", "preview"),
        ):
            s.add(
                Digest(
                    watchlist_id=1,
                    cadence="daily",
                    period_key=pk,
                    window_start=end - timedelta(days=1),
                    window_end=end,
                    profile_id=prof.id,
                    status=status,
                    day_kind="normal",
                    subject=pk,
                    html="",
                    text="",
                    stats={},
                )
            )
        s.flush()
        assert expire_unsent(s, end + timedelta(hours=35)) == 0  # still fresh
        assert expire_unsent(s, end + timedelta(hours=37)) == 1  # only the unsent scheduled one
        assert {d.period_key: d.status for d in s.query(Digest)}["daily-2026-11-02"] == "sent"
    setup = client.get("/api/setup").json()
    steps = {x["key"]: x["done"] for x in setup["steps"]}
    assert steps["admin"] and steps["briefing"] and not steps["email"]  # tests write to the outbox


def test_quality_counts_the_latest_label_per_item(client: TestClient) -> None:
    from datetime import UTC, datetime

    from bsemc.core.db import session_scope as scope
    from bsemc.delivery.models import Digest, DigestItem
    from bsemc.events.models import Event
    from bsemc.scoring.models import ScoringProfile

    with scope() as s:
        prof = s.query(ScoringProfile).first()
        assert prof is not None
        end = datetime(2026, 12, 2, 6, 30, tzinfo=UTC)
        d = Digest(
            watchlist_id=1,
            cadence="daily",
            period_key="daily-2026-12-02",
            window_start=end - timedelta(days=1),
            window_end=end,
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
        ids = []
        for rank in range(1, 8):
            ev = Event(
                event_type="gen.other",
                title=f"e{rank}",
                first_reported_at=end,
                last_document_at=end,
                first_seen_at=end,
            )
            s.add(ev)
            s.flush()
            it = DigestItem(
                digest_id=d.id,
                event_id=ev.id,
                section="holdings" if rank < 6 else "macro",
                rank=rank,
                score={},
                content={},
            )
            s.add(it)
            s.flush()
            ids.append(it.id)
    for item_id, lab in zip(
        ids, ["irrelevant", "useful", "useful", "duplicate", "useful", "irrelevant"], strict=False
    ):
        assert (
            client.post(
                "/api/feedback", json={"digest_item_id": item_id, "label": lab, "by": "ana"}
            ).status_code
            == 200
        )
    client.post(
        "/api/feedback", json={"digest_item_id": ids[0], "label": "useful", "by": "ben"}
    )  # relabel: latest wins
    client.post("/api/feedback", json={"label": "missed", "url": "https://example.org/m", "by": "ben"})
    q = client.get("/api/quality").json()
    b = q["briefings"][0]
    assert (b["items"], b["labelled"], b["useful"]) == (7, 6, 4)
    assert b["precision"] == pytest.approx(4 / 6) and b["p_at_5"] == pytest.approx(4 / 5)
    assert q["sections"]["macro"]["labelled"] == 1 and q["people"]["ben"]["labelled"] == 1
    assert q["missed"][0]["url"] == "https://example.org/m"
