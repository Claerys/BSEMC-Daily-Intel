"""How a briefing email leaves the building: Resend (HTTP API), SMTP, or the outbox folder.

Chosen from settings, in that order: BSEMC_RESEND_API_KEY, else BSEMC_SMTP_HOST, else the outbox
(writes .eml files, so everything works and is testable without credentials).
"""

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Protocol

import httpx

from ..core.config import Settings
from ..core.errors import PermanentError, RetryableError


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    html: str
    text: str
    idempotency_key: str  # stable per (briefing, recipient): a retry can never send twice
    reply_to: str | None = None


class Transport(Protocol):
    name: str
    #: True when re-sending with the same idempotency key is safe (the provider deduplicates).
    idempotent: bool

    def send(self, mail: OutgoingEmail) -> str:
        """Send; return the provider's message id."""
        ...


class ResendTransport:
    """https://resend.com: POST /emails with an Idempotency-Key header. The `from` address must be on
    a domain verified in Resend (or onboarding@resend.dev, which only delivers to the account owner)."""

    name = "resend"
    idempotent = True
    URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, sender: str, http: httpx.Client | None = None) -> None:
        self.sender = sender
        self._http = http or httpx.Client(timeout=30)
        self._headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def send(self, mail: OutgoingEmail) -> str:
        body: dict[str, object] = {
            "from": self.sender,
            "to": [mail.to],
            "subject": mail.subject,
            "html": mail.html,
            "text": mail.text,
        }
        if mail.reply_to:
            body["reply_to"] = mail.reply_to
        try:
            r = self._http.post(
                self.URL, json=body, headers={**self._headers, "Idempotency-Key": mail.idempotency_key}
            )
        except httpx.HTTPError as e:
            raise RetryableError(f"Resend unreachable: {e}") from e
        if r.status_code == 429 or r.status_code >= 500:
            raise RetryableError(f"Resend HTTP {r.status_code}: {r.text[:200]}")
        if r.status_code >= 400:
            # 401/403 bad key, 422 unverified domain or bad address: fixing it needs a human
            raise PermanentError(f"Resend HTTP {r.status_code}: {r.text[:300]}")
        return str(r.json().get("id", ""))


class SmtpTransport:
    name = "smtp"
    idempotent = False

    def __init__(self, s: Settings) -> None:
        self.s = s

    def send(self, mail: OutgoingEmail) -> str:
        msg = _mime(mail, self.s.mail_from)
        with smtplib.SMTP(self.s.smtp_host or "", self.s.smtp_port, timeout=30) as smtp:
            smtp.starttls()
            if self.s.smtp_user and self.s.smtp_password:
                smtp.login(self.s.smtp_user, self.s.smtp_password)
            smtp.send_message(msg)
        return str(msg["Message-ID"])


class OutboxTransport:
    name = "outbox"
    idempotent = True  # same key, same file name: writing twice changes nothing

    def __init__(self, s: Settings) -> None:
        self.s = s

    def send(self, mail: OutgoingEmail) -> str:
        msg = _mime(mail, self.s.mail_from)
        self.s.outbox_dir.mkdir(parents=True, exist_ok=True)
        (self.s.outbox_dir / f"{mail.idempotency_key}.eml").write_bytes(bytes(msg))
        return str(msg["Message-ID"])


def _mime(mail: OutgoingEmail, sender: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = mail.subject, sender, mail.to
    msg["Message-ID"] = make_msgid(domain="bsemc.local")
    if mail.reply_to:
        msg["Reply-To"] = mail.reply_to
    msg.set_content(mail.text)
    msg.add_alternative(mail.html, subtype="html")
    return msg


def choose_transport(s: Settings) -> Transport:
    if s.resend_api_key:
        return ResendTransport(s.resend_api_key, s.mail_from)
    if s.smtp_host:
        return SmtpTransport(s)
    return OutboxTransport(s)
