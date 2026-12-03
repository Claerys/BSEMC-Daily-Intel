"""Render a digest to HTML and plain text from frozen item content."""

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .digest import BADGES, SECTION_TITLES, Candidate, publisher_label
from .naming import club_tz

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=select_autoescape(["html", "j2"])
)
BADGE_COLORS = {  # matched to the admin's light theme and the brand greens
    "primary_confirmed": ("#e2f2e8", "#17784a"),
    "well_sourced": ("#e5ecfb", "#2a55b8"),
    "unverified": ("#fbefd8", "#9a5b07"),
    "disputed": ("#fbe4e3", "#b4232c"),
}


def window_label(start: Any, end: Any) -> str:
    """The briefing's time window in the club's time zone, e.g. "1 Dec 08:30 to 2 Dec 08:30, Milan time"."""
    tz = club_tz()
    a, b = start.astimezone(tz), end.astimezone(tz)
    place = str(tz.key).split("/")[-1].replace("_", " ")
    place = "Milan" if tz.key == "Europe/Rome" else place
    return f"{a.day} {a:%b %H:%M} to {b.day} {b:%b %H:%M}, {place} time"


def month_label(start: Any, end: Any) -> str:
    """A monthly report's range without clock times: "1 Nov to 30 Nov 2026"."""
    from datetime import timedelta  # noqa: PLC0415

    a, b = start.astimezone(club_tz()), (end - timedelta(seconds=1)).astimezone(club_tz())
    return f"{a.day} {a:%b} to {b.day} {b:%b %Y}"


def edition_date(end: Any) -> str:
    """The edition's date as the club reads it (its home time zone, Milan by default)."""
    return str(end.astimezone(club_tz()).strftime("%A, %-d %B %Y"))


def item_view(c: Candidate) -> dict[str, Any]:
    bg, fg = BADGE_COLORS.get(c.fact_status, ("#e5e7eb", "#374151"))
    links = [
        {**lk, "publisher": publisher_label(lk.get("publisher"), lk.get("domain"))}
        for lk in c.content.get("links", [])
    ]
    related = [
        {
            **r,
            "links": [
                {**lk, "publisher": publisher_label(lk.get("publisher"), lk.get("domain"))}
                for lk in r.get("links", [])
            ],
        }
        for r in c.content.get("related", [])
    ]
    return {
        **c.content,
        # the label comes from the status, so stored briefings pick up renamed labels when re-rendered
        "badge": BADGES.get(str(c.content.get("fact_status")), c.content.get("badge", "")),
        "links": links,
        "related": related,
        "headline": c.headline,
        "badge_bg": bg,
        "badge_fg": fg,
        "score": c.score.overall,
    }


def sections_of(items: list[Candidate]) -> list[dict[str, Any]]:
    out = []
    for key in ("holdings", "macro", "opportunities", "watching"):
        its = sorted([c for c in items if c.section == key], key=lambda c: (not c.headline, -c.score.overall))
        if its:
            out.append({"key": key, "title": SECTION_TITLES[key], "entries": [item_view(c) for c in its]})
    return out


def render(ctx: dict[str, Any]) -> tuple[str, str]:
    from ..core.config import get_settings  # noqa: PLC0415

    ctx = {"logo_url": get_settings().mail_logo_url, **ctx}
    html = _env.get_template("digest.html.j2").render(**ctx)
    lines = [ctx["subject"], ctx["window_label"], ""]
    if ctx["day_kind"] == "quiet":
        lines.append(
            "Quiet period: nothing material passed the evidence and relevance thresholds. No filler added."
        )
    if ctx.get("note"):
        lines += ["FOR THE PORTFOLIO", ctx["note"]["text"], ""]
    perf = ctx.get("performance")
    if isinstance(perf, dict) and perf.get("holdings"):

        def f(v: float | None) -> str:
            return "  –  " if v is None else f"{v:+.1f}%"

        lines.append("PERFORMANCE (day / week / month / year)")
        rows = [("Portfolio", perf["portfolio"])] + (
            [(perf["benchmark"]["code"], perf["benchmark"])] if perf.get("benchmark") else []
        )
        for name, r in rows + [(h["name"], h) for h in perf["holdings"]]:
            lines.append(f"  {name}: " + " / ".join(f(r.get(k)) for k in ("day", "week", "month", "year")))
    for s in ctx["sections"]:
        lines += ["", s["title"].upper()]
        for it in s["entries"]:
            lines.append(f"- [{it['badge']}] {it['what_happened']}")
            if it.get("why_it_matters"):
                lines.append(f"  Why it may matter: {it['why_it_matters']}")
            for link in it["links"]:
                lines.append(f"  {link['publisher'] or link['domain']}: {link['url']}")
    lines += ["", "A learning club's research tool, not investment advice."]
    return html, "\n".join(lines)


def rerender(session: Any, digest: Any) -> str:
    """Render a stored briefing with the current template, for previewing design changes. The stored
    HTML (what was or will be sent) is not touched."""
    from types import SimpleNamespace

    from sqlalchemy import select

    from ..scoring.models import ScoringProfile
    from .models import DigestItem, Watchlist

    items = list(
        session.scalars(select(DigestItem).where(DigestItem.digest_id == digest.id).order_by(DigestItem.rank))
    )
    cands = [
        Candidate(
            event=SimpleNamespace(id=i.event_id),  # type: ignore[arg-type]
            score=SimpleNamespace(overall=float(i.score.get("overall", 0))),  # type: ignore[arg-type]
            fact_status=i.content.get("fact_status", "unverified"),
            content=dict(i.content),
            section=i.section,
            headline=float(i.score.get("overall", 0)) >= 0.70 and i.section != "watching",
        )
        for i in items
    ]
    wl = session.get(Watchlist, digest.watchlist_id)
    prof = session.get(ScoringProfile, digest.profile_id)
    st = digest.stats or {}
    html, _ = render(
        {
            "subject": digest.subject,
            "cadence": digest.cadence,
            "watchlist_name": wl.name if wl else "",
            "window_label": month_label(digest.window_start, digest.window_end)
            if digest.cadence == "monthly"
            else window_label(digest.window_start, digest.window_end),
            "preview": digest.status == "preview",
            "day_kind": digest.day_kind,
            "counts": {
                "selected": len(items),
                "events": st.get("events", 0),
                "documents": st.get("documents", 0),
            },
            "sections": sections_of(cands),
            "trimmed": st.get("trimmed", 0),
            "performance": st.get("performance") if isinstance(st.get("performance"), dict) else None,
            "note": st.get("note"),
            "profile": f"{prof.name} v{prof.version}" if prof else "",
            "issue_no": digest.id,
            "edition_date": f"{digest.window_start.astimezone(club_tz()):%B %Y}"
            if digest.cadence == "monthly"
            else edition_date(digest.window_end),
            "monthly": digest.cadence == "monthly",
        }
    )
    return html
