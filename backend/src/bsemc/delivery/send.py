"""Send an approved briefing to its recipients, exactly once per (briefing, recipient).

The delivery row is written ('sending') before the provider is called and completed after. With an
idempotent transport (Resend's Idempotency-Key, the outbox's fixed file name) a row stuck in
'sending' after a crash is simply retried with the same key; with SMTP it is left for a human,
because re-sending could duplicate the email.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.clock import utcnow
from ..core.config import get_settings
from ..core.errors import PermanentError, RetryableError
from .models import Delivery, Digest, Recipient, Subscription, Watchlist
from .transports import OutgoingEmail, Transport, choose_transport


def auto_send_enabled(session: Session, watchlist_id: int) -> bool:
    """Full auto: the watchlist's delivery mode (switched in the admin), or the global override
    BSEMC_REQUIRE_APPROVAL=false. Default is off: a human approves every briefing (club rule)."""
    wl = session.get(Watchlist, watchlist_id)
    on = bool(wl and (wl.preferences or {}).get("delivery", {}).get("auto_send"))
    return on or not get_settings().require_approval


def send_digest(
    session: Session, digest_id: int, auto: bool = False, transport: Transport | None = None
) -> dict[str, int]:
    """Send to every active subscriber once. `auto=True` is the scheduler sending under full auto:
    the briefing is recorded as approved by "auto" so the audit trail shows no human looked at it."""
    s = get_settings()
    d = session.get(Digest, digest_id)
    if d is None:
        raise PermanentError(f"no digest {digest_id}")
    if d.status == "preview":
        raise PermanentError(f"digest {digest_id} is a preview and is never sent")
    if d.status == "expired":
        raise PermanentError(f"briefing {digest_id} expired unsent: its news is too old to send")
    if auto:
        if not auto_send_enabled(session, d.watchlist_id):
            raise PermanentError("full auto is off for this watchlist")
        if d.status == "assembled":
            d.status, d.approved_by = "approved", "auto"
    elif d.status not in ("approved", "sent"):  # the club rule: a human signs off
        raise PermanentError(
            f"digest {digest_id} is {d.status}: a human must approve it first (bsemc approve {digest_id})"
        )
    recipients = session.scalars(
        select(Recipient)
        .join(Subscription, Subscription.recipient_id == Recipient.id)
        .where(
            Subscription.watchlist_id == d.watchlist_id,
            Subscription.cadence == d.cadence,
            Subscription.active.is_(True),
            Recipient.active.is_(True),
        )
    ).all()
    tx = transport or choose_transport(s)
    sent = skipped = failed = 0
    for r in recipients:
        existing = session.scalars(
            select(Delivery).where(Delivery.digest_id == d.id, Delivery.recipient_id == r.id)
        ).first()
        if existing is not None and (
            existing.status == "sent" or (existing.status == "sending" and not tx.idempotent)
        ):
            skipped += 1
            continue
        key = f"bsemc-briefing-{d.id}-recipient-{r.id}"
        dl = existing or Delivery(digest_id=d.id, recipient_id=r.id, transport=tx.name, status="sending")
        dl.status, dl.transport, dl.error = "sending", tx.name, None
        session.add(dl)
        session.commit()
        try:
            dl.message_id = tx.send(
                OutgoingEmail(
                    to=r.email,
                    subject=d.subject,
                    html=d.html,
                    text=d.text,
                    idempotency_key=key,
                    reply_to=s.mail_reply_to,
                )
            )[:300]
            dl.status, dl.sent_at = "sent", utcnow()
            sent += 1
        except RetryableError as e:
            dl.status, dl.error = "retry", str(e)[:500]  # safe to try again later
            failed += 1
        except Exception as e:
            dl.status, dl.error = "failed", str(e)[:500]
            failed += 1
        session.commit()
    if sent and d.status != "sent":
        d.status = "sent"
    return {"sent": sent, "skipped": skipped, "failed": failed, "recipients": len(recipients)}
