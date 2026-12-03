"""Event taxonomy (data/registry/event_types.yaml): rule-based event typing, first match wins."""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from ..core.paths import data_dir


def taxonomy_path() -> Path:
    return data_dir() / "registry" / "event_types.yaml"


@dataclass(frozen=True)
class EventType:
    code: str
    materiality: float
    urgency: float
    tau_hours: float
    verification: int
    patterns: tuple[re.Pattern[str], ...]

    @property
    def family(self) -> str:
        return self.code.split(".")[0]


@lru_cache
def load_taxonomy(path: Path | None = None) -> tuple[EventType, ...]:
    rows = yaml.safe_load((path or taxonomy_path()).read_text(encoding="utf-8"))
    return tuple(
        EventType(r["code"], r["m"], r["u"], r["tau"], r["v"], tuple(re.compile(p, re.I) for p in r["p"]))
        for r in rows
    )


def by_code() -> dict[str, EventType]:
    return {t.code: t for t in load_taxonomy()}


def classify(title: str, summary: str | None = None) -> EventType:
    """Title first (it says what happened); the summary only if the title matched nothing."""
    types = load_taxonomy()
    for text in (title, f"{title} {summary or ''}"):
        for t in types:
            if any(p.search(text) for p in t.patterns):
                return t
    return by_code()["gen.other"]


def compatible(a: str, b: str) -> bool:
    """Two documents can describe one event if their types are equal, share a family (co./mac./ind.),
    or either is untyped."""
    if a == b:
        return True
    if ".admin." in a or ".admin." in b or ".analysis." in a or ".analysis." in b:
        return False  # routine filings and commentary never absorb, or are absorbed by, news
    if "gen.other" in (a, b):
        return True
    return a.split(".")[0] == b.split(".")[0] and "admin" not in (a.split(".")[1], b.split(".")[1])


TYPE_LABELS = {
    "co.earnings.release": "results",
    "co.earnings.guidance_change": "guidance",
    "co.operating.monthly_metrics": "operating data",
    "co.mgmt.change": "management",
    "co.corp.mna": "M&A",
    "co.capital.dividend": "dividend",
    "co.contract.major": "contract",
    "co.ops.disruption": "disruption",
    "co.reg.action": "regulatory",
    "co.legal.litigation": "legal",
    "co.ops.capacity": "capacity",
    "mac.cb.rate_decision": "rate decision",
    "mac.cb.guidance": "central bank",
    "mac.trade.restriction": "trade restriction",
    "mac.sanctions": "sanctions",
    "mac.data.release": "data release",
    "mac.fx.move": "currency",
    "mac.commodity.move": "commodity",
    "mac.geo.conflict": "geopolitics",
    "ind.price.move": "industry prices",
    "ind.supply.change": "supply chain",
    "ind.demand.shift": "demand",
    "ind.tech.development": "technology",
    "gen.other": "news",
}


def type_label(code: str) -> str:
    """A reader's name for an event type: `mac.cb.rate_decision` -> `rate decision`."""
    return TYPE_LABELS.get(code, code.split(".")[-1].replace("_", " "))
