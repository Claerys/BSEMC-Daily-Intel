"""Feed fetchers: Google News RSS search, generic RSS, and SEC EDGAR filings."""

import calendar
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from html import unescape
from typing import Any
from urllib.parse import quote_plus, urlsplit

import feedparser  # type: ignore[import-untyped]
import trafilatura

from ...core.errors import PermanentError
from ...core.logging import get_logger
from .base import FetchContext, RawItem

log = get_logger(__name__)
_TAG = re.compile(r"<[^>]+>")


def domain_of(url: str | None) -> str | None:
    if not url:
        return None
    host = urlsplit(url if "//" in url else f"//{url}").netloc.lower()
    return host.removeprefix("www.") or None


def _ts(struct: Any) -> datetime | None:
    return datetime.fromtimestamp(calendar.timegm(struct), UTC) if struct else None


def strip_html(s: str | None) -> str:
    return re.sub(r"\s+", " ", unescape(_TAG.sub(" ", s or ""))).strip()


# ---------------- Google News RSS ----------------


def gnews_url(query: str, ed: dict[str, str]) -> str:
    return (
        f"https://news.google.com/rss/search?q={quote_plus(query)}"
        f"&hl={ed['hl']}&gl={ed['gl']}&ceid={quote_plus(ed['ceid'])}"
    )


def _with_window(query: str, ctx: FetchContext) -> str:
    if ctx.until:  # backfill: an explicit date window (Google honours after:/before: on dates)
        since = ctx.since or (ctx.until - timedelta(days=2))
        return f"{query} after:{since.date().isoformat()} before:{(ctx.until + timedelta(days=1)).date().isoformat()}"
    return f"{query} when:2d"


class GoogleNewsFetcher:
    """Headline, publisher, time and link only: Google News links redirect to the article."""

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        jobs: list[tuple[str, dict[str, str], list[str], list[str], str | None]] = []
        written = ctx.config.get("issuer_queries", {})
        auto = {
            slug: [f'"{name}"']
            for slug, name in ctx.issuer_names.items()
            if ctx.config.get("auto_issuer_queries") and slug not in written and slug in ctx.watched_issuers
        }
        for slug, terms in {**written, **auto}.items():
            if slug not in ctx.watched_issuers:
                continue
            eds = ctx.config["editions"].get(ctx.watched_issuers[slug]) or ctx.config["editions"]["default"]
            for term in terms:
                for ed in eds:
                    jobs.append((term, ed, [slug], [], None))
        for q in ctx.config.get("queries", []):
            # `entity`: a site: query of an official domain is that entity's own release, by construction
            own = [q["entity"]] if q.get("entity") else []
            jobs.append((q["q"], q["ed"], [], own, q.get("doc_type")))
        for term, ed, ents, own, doc_type in jobs:
            url = gnews_url(_with_window(term, ctx), ed)
            try:
                resp = ctx.http.get(url, feed=True)
            except PermanentError as e:
                log.warning("gnews.query_failed", query=term, error=str(e))
                continue
            feed = feedparser.parse(resp.content)
            for en in feed.entries:
                src = en.get("source") or {}
                pub_name = src.get("title")
                title = en.get("title", "")
                if pub_name and title.endswith(f" - {pub_name}"):
                    title = title[: -len(pub_name) - 3]
                published = _ts(en.get("published_parsed"))
                if (
                    ctx.until
                    and published
                    and not (ctx.since or published) <= published <= ctx.until + timedelta(days=1)
                ):
                    continue
                yield RawItem(
                    url=en.get("link", ""),
                    title=title.strip(),
                    published_at=published,
                    publisher_domain=domain_of(src.get("href")),
                    publisher_name=pub_name,
                    summary=None,  # the feed's description only repeats the headline
                    language=ed["hl"].split("-")[0],
                    meta={"query": term, "edition": ed["ceid"], "hint_entities": ents},
                    source_entities=own,
                    doc_type=doc_type or "news",
                )


# ---------------- Generic RSS (central banks, IR feeds) ----------------


class RssFetcher:
    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        resp = ctx.http.get(ctx.config["url"], feed=True)
        feed = feedparser.parse(resp.content)
        for en in feed.entries:
            published = _ts(en.get("published_parsed") or en.get("updated_parsed"))
            if ctx.since and published and published < ctx.since:
                continue
            if ctx.until and published and published > ctx.until + timedelta(days=1):
                continue
            link = en.get("link", "")
            yield RawItem(
                url=link,
                title=strip_html(en.get("title")),
                published_at=published,
                publisher_domain=domain_of(link),
                summary=strip_html(en.get("summary"))[:4000] or None,
                doc_type=ctx.config.get("doc_type", "news"),
                source_entities=[ctx.config["entity"]] if ctx.config.get("entity") else [],
            )


# ---------------- SEC EDGAR ----------------


class EdgarFetcher:
    """Filings of watched issuers' US listings (6-K press releases, 20-F). Primary sources, tier 1."""

    TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

    def __init__(self) -> None:
        self._ciks: dict[str, int] | None = None

    def ciks(self, ctx: FetchContext) -> dict[str, int]:
        if self._ciks is None:
            data = json.loads(ctx.http.get(self.TICKERS_URL, feed=True).content)
            self._ciks = {row["ticker"].upper(): int(row["cik_str"]) for row in data.values()}
        return self._ciks

    def fetch(self, ctx: FetchContext) -> Iterator[RawItem]:
        since = ctx.since or (datetime.now(UTC) - timedelta(days=3))
        until = ctx.until + timedelta(days=1) if ctx.until else None
        forms = set(ctx.config.get("forms", ["6-K"]))
        for ticker, slug in ctx.config["tickers"].items():
            if slug not in ctx.watched_issuers:
                continue
            cik = self.ciks(ctx).get(ticker)
            if cik is None:
                log.warning("edgar.no_cik", ticker=ticker)
                continue
            sub = json.loads(
                ctx.http.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", feed=True).content
            )
            recent = sub["filings"]["recent"]
            for i, form in enumerate(recent["form"]):
                if form not in forms:
                    continue
                accepted = datetime.fromisoformat(recent["acceptanceDateTime"][i].replace("Z", "+00:00"))
                if accepted < since or (until and accepted > until):
                    continue
                acc = recent["accessionNumber"][i]
                yield from self._filing(
                    ctx, cik, acc, form, accepted, recent["primaryDocument"][i], slug, ticker
                )

    def _filing(
        self,
        ctx: FetchContext,
        cik: int,
        acc: str,
        form: str,
        accepted: datetime,
        primary: str,
        slug: str,
        ticker: str,
    ) -> Iterator[RawItem]:
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}"
        try:
            index = json.loads(ctx.http.get(f"{base}/index.json", feed=True).content)
            names = [x["name"] for x in index["directory"]["item"]]
        except PermanentError:
            names = [primary]
        exhibits = [
            n
            for n in names
            if re.search(r"ex-?99", n, re.I) and n.lower().endswith((".htm", ".html", ".txt"))
        ]
        docs = exhibits or [primary]
        for name in docs[:4]:
            url = f"{base}/{name}"
            resp = ctx.http.get(url, feed=True)
            html = resp.text
            text = clean_filing_text(
                trafilatura.extract(html, include_tables=True, favor_recall=True) or strip_html(html)
            )
            title = filing_title(text) or f"{ticker} {form} filing"
            yield RawItem(
                url=url,
                title=f"{title.strip()[:280]}",
                published_at=accepted,
                publisher_domain="sec.gov",
                publisher_name="SEC EDGAR",
                text=text[:200_000],
                raw=resp.content,
                doc_type="filing",
                language="en",
                source_entities=[slug],
                meta={"form": form, "accession": acc, "ticker": ticker},
            )


_EDGAR_HEADER = re.compile(
    r"^\s*(?:EX-[\d.]+|6-K|20-F|6-K/A)\s+\d+\s+\S+\.html?\s+\S+(?:\s+Document)?\s*", re.I
)
_SUBJECT = re.compile(
    r"\b(?:Sub|Subject)\s*:\s*(.{8,220}?)(?=\s+(?:Dear|This is to|We wish|We hereby|Pursuant|With reference|"
    r"In continuation|Further to|Please find|We would like|Ref)\b|$)",
    re.I,
)
_COVER_END = re.compile(r"(?:12g3-2\(b\):\s*n/?a|101\(b\)\(7\):\s*(?:o|☐|☒|x)(?!\S))", re.I)
_SIGNATURE = re.compile(
    r"SIGNATURES?\s+Pursuant to the requirements.{0,500}?"
    r"(?:Officer|Secretary|Counsel|Director|Treasurer|President|Attorney)(?:\s+of\s+[A-Z][\w ]{0,40})?",
    re.S,
)
_EXHIBIT_LIST = re.compile(
    r"^Exhibits?\s+Exhibit\s+(?:Number|No\.?)\s+(?:Exhibit\s+)?Description\s+[\d.]+\s+", re.I
)
_RELEASE_HEAD = re.compile(
    r"^(?:[A-Z][\w&]{1,20}\s+)?(?:Exchange|Media|News)\s+release\s+\d{1,2}\s+\w+\s+\d{4}\s+", re.I
)
_SENTENCE = re.compile(r"(.{20,260}?[.!?])(?=\s+[A-Z(\"“]|$)", re.S)
_ABBREV = re.compile(
    r"\b(Dr|Mr|Ms|Mrs|No|Inc|Ltd|Co|Corp|vs|viz|Nov|Oct|Dec|Jan|Feb|Aug|Sept?|R\.O\.C|U\.S)\."
)
_OFFICER_TAIL = re.compile(
    r"^(?:and\s+)?(?:(?:Senior|Vice|Executive|Group|General|Chief|Financial|Operating|Officer|Secretary|Counsel|"
    r"Company|Director|Treasurer|President|and)\s+)+"
)
_REG30_REF = re.compile(
    r"^Ref\s*:\s*Disclosure under Regulation 30 of the SEBI \([^)]*\) Regulations, 2015\s*", re.I
)


def clean_filing_text(text: str) -> str:
    return _EDGAR_HEADER.sub("", text, count=1).strip()


def filing_body(text: str) -> str:
    """The filing without its Form 6-K cover page and signature block."""
    head = text[:6000]
    ends = list(_COVER_END.finditer(head))
    body = text[ends[-1].end() :] if ends else text
    body = _SIGNATURE.sub(" ", body, count=1)
    body = re.sub(r"\s+", " ", body).strip()
    body = _OFFICER_TAIL.sub("", body)
    body = _EXHIBIT_LIST.sub("", body)
    if (i := body.find("Dear Sir")) != -1:  # Indian exchange letters: drop the letterhead
        body = body[i:].split(",", 1)[-1].strip()
        body = _REG30_REF.sub("", body)
    return _RELEASE_HEAD.sub("", body)


def filing_title(text: str) -> str:
    """A filing's real subject: the 'Sub:' line of an exchange letter, else the first sentence of
    the body. Never invented: always a span of the filing's own text."""
    body = filing_body(text)
    m = _SUBJECT.search(body[:8000])
    if m:
        t = re.sub(r"\s+", " ", m.group(1)).strip(" .:-")
        if len(t) >= 8:
            return t[:280]
    body = re.sub(
        r"^(?:Please find enclosed[^.]*?(?:viz\.?|titled|captioned)\s*[\"“']?\s*|This is to inform you that\s+)",
        "",
        body,
        flags=re.I,
    )
    protected = _ABBREV.sub(
        lambda m: m.group(1) + "\u2024", body[:3000]
    )  # one-dot leader: not a sentence end
    m = _SENTENCE.match(protected)
    t = (m.group(1) if m else protected[:200]).replace("\u2024", ".").strip()
    t = re.sub(r"[\"”’']?\s*This is for your (kind )?information.*$", "", t, flags=re.I).strip(' “”"')
    if len(t) > 220:
        t = t[:220].rsplit(" ", 1)[0] + " ..."
    return t


FETCHERS: dict[str, Any] = {"google_news": GoogleNewsFetcher, "rss": RssFetcher, "edgar": EdgarFetcher}
