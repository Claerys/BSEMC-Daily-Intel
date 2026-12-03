"""The portfolio note (club scope 2.3): a few sentences on what the period meant for the portfolio.

Written by the local model from the computed performance and the briefing's items, then checked by
code: every number must appear in the inputs and no recommendation words are allowed. If the check
fails, or there is no model, a template note is used. Same rule as everywhere: the model never
supplies a figure.
"""

import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.logging import get_logger
from ..llm.client import LLM

log = get_logger(__name__)
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# Reasons the inputs never give: the note may report moves and news side by side, not link them.
_CAUSAL = re.compile(
    r"\b(driven by|due to|because( of)?|reflecting|reflects|as a result|on the back of|thanks to|"
    r"attributed to|caused|contributed to|weighed on|boosted by|fuell?ed by|amid|pressures?)\b",
    re.I,
)
_ADVICE = re.compile(r"\b(buy|sell|overweight|underweight|price target|accumulate|recommend)\w*", re.I)


class LLMNote(BaseModel):
    note: str = Field(description="Two to four plain sentences.")


@dataclass
class NoteInput:
    period: str  # "the day to Mon 30 Nov" or "November 2026"
    performance: dict[str, Any] | None
    items: list[dict[str, Any]]  # what_happened, holders, section, badge
    horizon: str = "day"  # which performance column the note leads with: day or month


def pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:+.1f}%"


def performance_text(perf: dict[str, Any] | None, horizon: str) -> str:
    if not perf or not perf.get("holdings"):
        return "(no price data)"
    lines = [f"Portfolio ({perf['weighting']}): {pct(perf['portfolio'].get(horizon))}"]
    if perf.get("benchmark"):
        b = perf["benchmark"]
        lines.append(f"Benchmark {b['name']} ({b['code']}): {pct(b.get(horizon))}")
        lines.append(f"Portfolio minus benchmark: {pct(perf['excess'].get(horizon))}")
    for h in sorted(perf["holdings"], key=lambda h: -(h.get(horizon) or -999)):
        lines.append(f"{h['name']}: {pct(h.get(horizon))}")
    return "\n".join(lines)


def items_text(items: list[dict[str, Any]]) -> str:
    out = []
    for i, it in enumerate(items[:6], 1):
        holders = ", ".join(it.get("holders") or []) or "no holding named"
        out.append(f"{i}. [{it.get('badge', '')}] {it.get('what_happened', '')} (holdings: {holders})")
    return "\n".join(out) or "(no items: a quiet period)"


def template_note(inp: NoteInput) -> str:
    perf, h = inp.performance, inp.horizon
    parts = []
    if perf and perf.get("holdings") and perf["portfolio"].get(h) is not None:
        s = f"Over {inp.period} the portfolio moved {pct(perf['portfolio'][h])}"
        if perf.get("benchmark") and perf["benchmark"].get(h) is not None:
            s += f", against {pct(perf['benchmark'][h])} for {perf['benchmark']['code']}"
        parts.append(s + ".")
        movers = sorted((x for x in perf["holdings"] if x.get(h) is not None), key=lambda x: -(x[h]))
        if len(movers) >= 2:
            parts.append(
                f"{movers[0]['name']} led ({pct(movers[0][h])}) and {movers[-1]['name']} lagged ({pct(movers[-1][h])})."
            )
    if inp.items:
        top = inp.items[0]
        who = ", ".join(top.get("holders") or [])
        parts.append(
            f"The main development: {top.get('what_happened', '').rstrip('.')}"
            + (f" ({who})." if who else ".")
        )
    else:
        parts.append("Nothing material passed the evidence and relevance thresholds.")
    return " ".join(parts)


def check(note: str, allowed_text: str) -> str | None:
    allowed = {n.replace(",", "") for n in _NUMBER.findall(allowed_text)}
    for n in _NUMBER.findall(note):
        if n.replace(",", "") not in allowed:
            return f"number {n!r} not in the inputs"
    if m := _ADVICE.search(note):
        return f"recommendation word {m.group(0)!r}"
    if m := _CAUSAL.search(note):
        return f"unsupported reason {m.group(0)!r}"
    if not 20 <= len(note) <= 900:
        return "length"
    return None


def write_note(session: Session, inp: NoteInput, llm: LLM | None) -> dict[str, str]:
    """{"text": ..., "method": "llm" | "template"}."""
    perf_text, its_text = performance_text(inp.performance, inp.horizon), items_text(inp.items)
    if llm is not None:
        try:
            out, _ = llm.typed_call(
                session,
                "portfolio_note",
                LLMNote,
                period=inp.period,
                basis="returns in each listing's currency",
                performance=perf_text,
                items=its_text,
            )
            problem = check(out.note.strip(), f"{perf_text}\n{its_text}\n{inp.period}")
            if problem is None:
                return {"text": out.note.strip(), "method": "llm"}
            log.info("portfolio_note.rejected", reason=problem)
        except Exception as e:
            log.warning("portfolio_note.llm_failed", error=str(e)[:200])
    return {"text": template_note(inp), "method": "template"}
