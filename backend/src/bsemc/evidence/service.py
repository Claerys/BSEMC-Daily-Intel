"""Claims and facts (docs/07-evidence-verification.md).

Claims:
- Headline claims (rule): every non-syndicated document's headline is a claim about the event,
  quoted verbatim, so the quote is anchored by construction.
- Figure claims (rule): numbers with units found inside an anchored quote.
- LLM claims: only for primary documents with a body (filings, central bank releases). The model
  must return a verbatim quote; code finds it in the stored text or rejects the claim, and any
  value must appear inside that quote.
Facts:
- One headline fact per event, plus one fact per distinct (predicate, unit, value) figure.
- Status from publisher roles and independence: primary_confirmed > well_sourced > unverified;
  conflicting figures for the same predicate and unit from comparable tiers: disputed.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.logging import get_logger
from ..documents.models import Document
from ..events.cluster import clean_title
from ..events.models import Event, EventDocument, EventEntity
from ..knowledge.matcher import fold
from ..llm.client import LLM
from ..sources.models import Publisher
from .models import Claim, Fact, FactClaim

log = get_logger(__name__)

_NUM = re.compile(
    r"(?P<cur>US\$|NT\$|\$|₹|R|₩|S/\.?|A\$|Rs\.?|USD|INR|ZAR|KRW|TWD|AUD)?\s?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?"
    r"(?P<unit>%|percent|per cent|bps|basis points?|billion|bn|million|mn|trillion|crore|lakh|tonnes|tons)?",
    re.I,
)
_CURRENCY = {
    "US$": "USD",
    "$": "USD",
    "NT$": "TWD",
    "₹": "INR",
    "R": "ZAR",
    "₩": "KRW",
    "S/": "PEN",
    "S/.": "PEN",
    "A$": "AUD",
    "RS": "INR",
    "RS.": "INR",
}
_SCALE = {"billion": 1e9, "bn": 1e9, "million": 1e6, "mn": 1e6, "trillion": 1e12, "crore": 1e7, "lakh": 1e5}


@dataclass(frozen=True)
class Figure:
    value: float
    unit: str
    text: str


def headline_quote(title: str) -> str:
    """The title, cut back to a clean break if a feed truncated it. Always a prefix of `title`."""
    t = clean_title(title).removesuffix("…")
    return t if title.startswith(t) else title


def figures_in(quote: str) -> list[Figure]:
    """Numbers with a unit or currency, normalised; bare numbers (years, days) are ignored."""
    out = []
    for m in _NUM.finditer(quote):
        cur, num, unit = m.group("cur"), m.group("num"), (m.group("unit") or "").lower()
        if not cur and not unit:
            continue
        try:
            v = float(Decimal(num.replace(",", "")))
        except InvalidOperation:
            continue
        if unit in ("percent", "per cent"):
            unit = "%"
        if unit.startswith("basis point"):
            unit = "bps"
        code = _CURRENCY.get((cur or "").upper(), (cur or "").upper()) if cur else ""
        if unit in _SCALE:
            v *= _SCALE[unit]
            unit = code or "amount"
        elif cur and not unit:
            unit = code
        out.append(Figure(v, unit or "amount", m.group(0).strip()))
    return out


def anchor(quote: str, text: str) -> tuple[int, int] | None:
    """Find `quote` in `text` ignoring case, spacing, dots and quote styles. Offsets into `text`."""
    fq, _ = fold(quote, lower=True)
    ft, idx = fold(text, lower=True)
    fq = fq.strip()
    if len(fq) < 12:
        return None
    i = ft.find(fq)
    if i < 0:
        return None
    return idx[i], idx[i + len(fq) - 1] + 1


class LLMClaim(BaseModel):
    subject: str = Field(max_length=200)
    predicate: str = Field(
        max_length=60, description="short verb phrase, e.g. reported_revenue, appointed_cfo, cut_rate"
    )
    object: str | None = Field(default=None, max_length=300)
    value: float | None = None
    unit: str | None = Field(default=None, max_length=30)
    period: str | None = Field(default=None, max_length=40)
    quote: str = Field(
        description="one sentence copied character for character from the document", max_length=600
    )


class LLMClaims(BaseModel):
    claims: list[LLMClaim] = Field(default_factory=list, max_length=6)


@dataclass
class EvidenceStats:
    claims: int = 0
    llm_claims: int = 0
    llm_rejected: int = 0
    facts: int = 0


def build_evidence(
    session: Session, event: Event, llm: LLM | None = None, stats: EvidenceStats | None = None
) -> EvidenceStats:
    """(Re)build claims and facts for one event. Idempotent: replaces this event's rule claims and facts."""
    st = stats or EvidenceStats()
    session.execute(delete(Fact).where(Fact.event_id == event.id))
    session.execute(delete(Claim).where(Claim.event_id == event.id, Claim.extractor == "rule"))
    rows = session.execute(
        select(EventDocument.role, Document, Publisher)
        .join(Document, Document.id == EventDocument.document_id)
        .outerjoin(Publisher, Publisher.id == Document.publisher_id)
        .where(EventDocument.event_id == event.id)
    ).all()
    subject_id = session.scalars(
        select(EventEntity.entity_id)
        .where(EventEntity.event_id == event.id, EventEntity.role == "subject")
        .order_by(EventEntity.weight.desc())
    ).first()
    headline_claims: list[tuple[Claim, str, Publisher | None]] = []
    figure_claims: list[tuple[Claim, str, Publisher | None]] = []
    for role, doc, pub in rows:
        if role == "syndicated_copy":
            continue
        # A feed-truncated title ("...: What we kno") is quoted up to its last clean break: still a
        # verbatim prefix of the stored title, so the quote check holds.
        head = headline_quote(doc.title)
        c = Claim(
            document_id=doc.id,
            event_id=event.id,
            subject_entity_id=subject_id,
            subject_text=head[:300],
            predicate=event.event_type,
            quote=head,
            quote_start=0,
            quote_end=len(head),
            extractor="rule",
        )
        session.add(c)
        headline_claims.append((c, role, pub))
        for f in figures_in(head):
            fc = Claim(
                document_id=doc.id,
                event_id=event.id,
                subject_entity_id=subject_id,
                subject_text=head[:300],
                predicate="figure",
                object_text=f.text,
                value=f.value,
                unit=f.unit,
                quote=head,
                quote_start=0,
                quote_end=len(head),
                extractor="rule",
            )
            session.add(fc)
            figure_claims.append((fc, role, pub))
        st.claims += 1
    if llm is not None:
        for role, doc, pub in rows:
            if role == "primary" and (doc.text or doc.summary):
                for c in _llm_claims(session, llm, event, doc, subject_id, st):
                    figure_claims.append((c, role, pub))
    session.flush()

    hf = Fact(
        event_id=event.id,
        statement=event.title,
        predicate=event.event_type,
        status="unverified",
        status_reason="",
    )
    hf.status, hf.status_reason = _status(headline_claims)
    hf.support_count = len(headline_claims)
    session.add(hf)
    session.flush()
    for c, _, _ in headline_claims:
        session.add(FactClaim(fact_id=hf.id, claim_id=c.id, stance="supports"))
    st.facts += 1

    groups: dict[tuple[str, str], list[tuple[Claim, str, Publisher | None]]] = {}
    for c, role, fpub in figure_claims:
        groups.setdefault((c.predicate if c.extractor == "llm" else "figure", c.unit or ""), []).append(
            (c, role, fpub)
        )
    for (pred, unit), cl in groups.items():
        by_value: dict[float, list[tuple[Claim, str, Publisher | None]]] = {}
        for item in cl:
            v = float(item[0].value or 0)
            key = next((k for k in by_value if abs(k - v) <= max(abs(k), 1e-9) * 0.005), v)
            by_value.setdefault(key, []).append(item)
        contested = pred != "figure" and len(by_value) > 1
        for v, support in by_value.items():
            first = support[0][0]
            fct = Fact(
                event_id=event.id,
                statement=first.object_text or first.quote[:300],
                predicate=pred,
                value=v,
                unit=unit,
                period=first.period,
                status="disputed" if contested else "unverified",
                status_reason="",
            )
            if not contested:
                fct.status, fct.status_reason = _status(support)
            else:
                fct.status_reason = f"{len(by_value)} different values reported for {pred} ({unit})"
            fct.support_count = len(support)
            session.add(fct)
            session.flush()
            for c, _, _ in support:
                session.add(FactClaim(fact_id=fct.id, claim_id=c.id, stance="supports"))
            st.facts += 1
    session.flush()
    return st


def _status(support: list[tuple[Claim, str, Publisher | None]]) -> tuple[str, str]:
    primary = [p for _, role, p in support if role == "primary"]
    if primary:
        return (
            "primary_confirmed",
            f"stated by a primary source ({primary[0].domain if primary[0] else 'issuer'})",
        )
    independent = {p.id for _, role, p in support if p is not None and role in ("independent", "screening")}
    if len(independent) >= 2:
        return "well_sourced", f"{len(independent)} independent publishers"
    return "unverified", "single source"


def _llm_claims(
    session: Session, llm: LLM, event: Event, doc: Document, subject_id: int | None, st: EvidenceStats
) -> list[Claim]:
    session.execute(
        delete(Claim).where(Claim.event_id == event.id, Claim.document_id == doc.id, Claim.extractor == "llm")
    )
    text = (doc.text or doc.summary or "")[:7000]  # fits an 8K-context local model with the prompt
    try:
        out, call_id = llm.typed_call(session, "claim_extraction", LLMClaims, title=doc.title, text=text)
    except Exception as e:  # the pipeline degrades to rule claims, never fails on the model
        log.warning("claims.llm_failed", event_id=event.id, doc=doc.id, error=str(e)[:200])
        return []
    kept = []
    full = f"{doc.title}\n{doc.text or doc.summary or ''}"
    for c in out.claims:
        span = anchor(c.quote, full)
        if span is None:
            st.llm_rejected += 1
            continue
        quote = full[span[0] : span[1]]
        value, unit = c.value, c.unit
        if value is not None and not any(
            abs(f.value - value) <= max(abs(value), 1e-9) * 0.005 or _plain(value, f)
            for f in figures_in(quote)
        ):
            if not re.search(re.escape(_fmt(value)), quote.replace(",", "")):
                value, unit = None, None  # value not in the quote: keep the claim, drop the number
        claim = Claim(
            document_id=doc.id,
            event_id=event.id,
            subject_entity_id=subject_id,
            subject_text=c.subject[:300],
            predicate=re.sub(r"\W+", "_", c.predicate.lower())[:60],
            object_text=c.object,
            value=value,
            unit=unit,
            period=c.period,
            quote=quote,
            quote_start=span[0],
            quote_end=span[1],
            extractor="llm",
            llm_call_id=call_id,
        )
        session.add(claim)
        kept.append(claim)
        st.llm_claims += 1
    return kept


def _plain(value: float, f: Figure) -> bool:
    return any(abs(f.value / s - value) <= max(abs(value), 1e-9) * 0.005 for s in (1e9, 1e6, 1e12, 1e7))


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def event_facts(session: Session, event_id: int) -> list[Fact]:
    return list(session.scalars(select(Fact).where(Fact.event_id == event_id).order_by(Fact.id)))
