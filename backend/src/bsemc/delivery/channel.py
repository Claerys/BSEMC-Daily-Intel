"""A plain-text post of a briefing for the BSEMC channel (club scope 3.1: "published on BSEMC
channel"). Plain text with short lines, so it pastes cleanly into LinkedIn, Telegram, WhatsApp or a
newsletter tool. Built only from stored, verified content; links are the briefing's own sources.
"""

from typing import Any

from .digest import BADGES
from .models import Digest, DigestItem
from .naming import briefing_title

DISCLAIMER = (
    "Prepared with BSEMC's research engine and reviewed by the club. Educational, not investment advice."
)


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:+.1f}%"


def channel_post(d: Digest, items: list[DigestItem], limit: int = 6) -> str:
    st: dict[str, Any] = d.stats or {}
    monthly = d.cadence == "monthly"
    title = briefing_title(d.cadence, d.period_key, d.window_end)
    lines = [f"BSEMC Flagship ONE · {'Monthly report' if monthly else 'Briefing'} · {title}", ""]
    note = (st.get("note") or {}).get("text")
    if note:
        lines += [note, ""]
    perf = st.get("performance")
    if isinstance(perf, dict) and perf.get("holdings"):
        k = "month" if monthly else "day"
        span = "this month" if monthly else "on the day"
        s = f"Portfolio {_pct(perf['portfolio'].get(k))} {span}"
        if perf.get("benchmark"):
            s += f", benchmark {perf['benchmark']['code']} {_pct(perf['benchmark'].get(k))}"
        lines += [s + f" ({perf['weighting']}, local-currency returns).", ""]
    top = sorted(items, key=lambda i: -float(i.score.get("overall", 0)))[:limit]
    if top:
        lines.append("Key developments:")
        for it in top:
            c = it.content
            head = str(c.get("what_happened", "")).rstrip(".")
            badge = BADGES.get(str(c.get("fact_status")), c.get("badge", ""))
            link = next((lk["url"] for lk in c.get("links", []) if lk.get("url")), "")
            lines.append(f"• {head} [{badge}]")
            if link:
                lines.append(f"  {link}")
        lines.append("")
    lines.append(DISCLAIMER)
    return "\n".join(lines)
