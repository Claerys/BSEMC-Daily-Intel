import json
from datetime import timedelta

import httpx
import pytest
import respx
from sqlalchemy import Engine, select

from bsemc.core.clock import utcnow
from bsemc.core.db import session_scope
from bsemc.delivery.models import Delivery, Digest, Recipient, Subscription
from bsemc.delivery.send import send_digest
from bsemc.delivery.transports import ResendTransport
from bsemc.pipeline import build_digest
from bsemc.registry import sync_all

pytestmark = pytest.mark.db
URL = "https://api.resend.com/emails"


@pytest.fixture
def approved(engine: Engine) -> int:
    with session_scope(engine) as s:
        sync_all(s)
        for sub in s.scalars(select(Subscription)):
            sub.active = False
        r = Recipient(email="club@example.org")
        s.add(r)
        s.flush()
        s.add(
            Subscription(
                recipient_id=r.id,
                watchlist_id=1,
                cadence="daily",
                send_time="07:30",
                timezone="Asia/Hong_Kong",
            )
        )
        end = utcnow()
        d = build_digest(
            s, "flagship-one", end - timedelta(hours=1), end, llm=None, with_prices=False, period_key="mail-1"
        ).digest
        d.status, d.approved_by = "approved", "tester"
        return d.id


@respx.mock
def test_resend_sends_once_with_an_idempotency_key(engine: Engine, approved: int) -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"id": "re_123"}))
    tx = ResendTransport("re_test_key", "BSEMC <briefings@bsemc.example>")
    with session_scope(engine) as s:
        assert send_digest(s, approved, transport=tx)["sent"] == 1
        assert send_digest(s, approved, transport=tx)["sent"] == 0  # already sent: skipped
    assert route.call_count == 1
    req = route.calls[0].request
    body = json.loads(req.content)
    assert req.headers["Authorization"] == "Bearer re_test_key"
    assert req.headers["Idempotency-Key"] == f"bsemc-briefing-{approved}-recipient-{_rid(engine)}"
    assert (
        body["to"] == ["club@example.org"]
        and body["from"].startswith("BSEMC")
        and "<html" in body["html"]
        and body["text"]
    )
    with session_scope(engine) as s:
        dl = s.scalars(select(Delivery)).one()
        assert (dl.transport, dl.status, dl.message_id) == ("resend", "sent", "re_123")
        assert s.get(Digest, approved).status == "sent"  # type: ignore[union-attr]


@respx.mock
def test_resend_errors_are_classified_and_retries_reuse_the_key(engine: Engine, approved: int) -> None:
    tx = ResendTransport("re_test_key", "BSEMC <briefings@bsemc.example>")
    route = respx.post(URL).mock(
        side_effect=[httpx.Response(503, text="busy"), httpx.Response(200, json={"id": "re_9"})]
    )
    with session_scope(engine) as s:
        assert send_digest(s, approved, transport=tx)["failed"] == 1
        assert s.scalars(select(Delivery)).one().status == "retry"  # transient: try again later
        assert send_digest(s, approved, transport=tx)["sent"] == 1
    keys = {c.request.headers["Idempotency-Key"] for c in route.calls}
    assert len(keys) == 1  # the retry carries the same key, so Resend can never deliver twice


@respx.mock
def test_bad_key_or_unverified_domain_is_a_permanent_failure(engine: Engine, approved: int) -> None:
    respx.post(URL).mock(return_value=httpx.Response(403, json={"message": "The domain is not verified"}))
    tx = ResendTransport("re_bad", "BSEMC <briefings@unverified.example>")
    with session_scope(engine) as s:
        assert send_digest(s, approved, transport=tx)["failed"] == 1
        dl = s.scalars(select(Delivery)).one()
        assert dl.status == "failed" and "not verified" in (dl.error or "")


def _rid(engine: Engine) -> int:
    with session_scope(engine) as s:
        return s.scalars(select(Recipient.id).where(Recipient.email == "club@example.org")).one()
