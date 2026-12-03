"""How a briefing is named for people: its kind (scheduled, manual run, replay) and a readable title.

Period keys stay machine-shaped (`daily-2026-11-30`, `manual-20261129T1513`, `replay-D-v2`) because
they are idempotency keys; these helpers are the only place they are turned into words.
"""

import re
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from ..core.config import get_settings


def club_tz() -> ZoneInfo:
    """The club's home time zone (Europe/Rome by default: Milan)."""
    return ZoneInfo(get_settings().club_timezone)


Kind = Literal["scheduled", "manual", "replay"]


def briefing_kind(period_key: str) -> Kind:
    if period_key.startswith("replay"):
        return "replay"
    if period_key.startswith("manual"):
        return "manual"
    return "scheduled"


def _day(d: date | datetime) -> str:
    return f"{d:%a} {d.day} {d:%b %Y}"


def briefing_title(cadence: str, period_key: str, window_end: datetime) -> str:
    """`Mon 30 Nov 2026`, `Week to Mon 30 Nov 2026`, `Manual run · Sun 29 Nov 2026, 15:13`, `Replay D (v2) · to Sun 29 Nov 2026`."""
    kind = briefing_kind(period_key)
    end = window_end.astimezone(club_tz())
    if kind == "manual":
        return f"Manual run · {_day(end)}, {end:%H:%M}"
    if kind == "replay":
        m = re.match(r"replay-([A-Za-z0-9]+)(?:-(v\d+))?", period_key)
        name = f"{m.group(1)}{f' ({m.group(2)})' if m.group(2) else ''}" if m else period_key
        return f"Replay {name} · to {_day(end)}"
    if cadence == "monthly" and (mm := re.search(r"(\d{4})-(\d{2})$", period_key)):
        return f"{date(int(mm.group(1)), int(mm.group(2)), 1):%B %Y}"
    m = re.search(r"(\d{4}-\d{2}-\d{2})", period_key)
    day = date.fromisoformat(m.group(1)) if m else end.date()
    return f"Week to {_day(day)}" if cadence == "weekly" else _day(day)


def briefing_subject(cadence: str, period_key: str, window_end: datetime, n_items: int) -> str:
    count = f"{n_items} item{'s' if n_items != 1 else ''}" if n_items else "quiet period"
    if cadence == "monthly":
        return f"BSEMC monthly report · {briefing_title(cadence, period_key, window_end)}: {count}"
    return f"BSEMC {cadence} briefing · {briefing_title(cadence, period_key, window_end)}: {count}"
