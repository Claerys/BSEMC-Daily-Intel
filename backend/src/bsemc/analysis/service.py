"""Portfolio impact and interpretation (docs/04, sections 8 to 10; ADR-0005).

- Implications are deterministic: exposure paths from the event's subjects to each holding, with
  direction = (direction of the event's move) x (sign of the path).
- Interpretations come from the LLM when one is configured, under two hard checks: it may cite
  only the event's fact IDs, and every number it writes must appear in those facts' text. A reply
  that fails either check is discarded and a deterministic template is used instead.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.logging import get_logger
from ..events.models import Event, EventEntity
from ..evidence.models import Fact
from ..knowledge.graph import Graph, Path
from ..knowledge.models import Entity
from ..llm.client import LLM
from .models import Implication, Interpretation

log = get_logger(__name__)

_UP = re.compile(
    r"\b(rise[sn]?|rising|rose|surg\w*|jump\w*|soar\w*|climb\w*|gain\w*|record high|rall\w*|beat\w*|raise[sd]?|hike[sd]?|boost\w*|wins?|won|approv\w*|grow\w*|grew|higher|strengthen\w*|expand\w*|upgrade[sd]?|tops?)\b",
    re.I,
)
_DOWN = re.compile(
    r"\b(fall\w*|fell|drop\w*|slump\w*|plung\w*|tumbl\w*|sink\w*|sank|decline\w*|cuts?|cutting|lower\w*|miss\w*|weaken\w*|ban\w*|probe|warning letter|strike|outage|halt\w*|loss\w*|downgrade[sd]?|shortage|curb\w*|restrict\w*|sanction\w*|tariff\w*|slow\w*|shrink\w*|contract\w*|deficit|recall\w*|delay\w*|resign\w*|steps? down)\b",
    re.I,
)
CHANNEL_WORDS = {
    "monetary_policy": "monetary policy",
    "asset_location": "operations and listing",
    "currency": "currency exposure",
    "revenue": "revenue exposure",
    "cost_input": "input-cost exposure",
    "customer": "customer relationship",
    "competitor": "competitor",
    "ownership": "ownership link",
    "industry": "industry",
    "demand": "demand driver",
    "regulatory": "regulatory exposure",
    "fund_holding": "fund holding",
    "logistics": "logistics dependency",
    "price_link": "price link",
    "supply": "supply source",
}


def event_move(title: str) -> int:
    up, down = len(_UP.findall(title)), len(_DOWN.findall(title))
    return 1 if up > down else -1 if down > up else 0


def path_sentence(path: Path, names: dict[int, str]) -> str:
    if not path.edges:
        return f"Directly about {names.get(path.holder, '?')}."
    hops = []
    for e in path.edges:
        hops.append(
            f"{names.get(e.holder, '?')} has {CHANNEL_WORDS.get(e.channel, e.channel)} to {names.get(e.target, '?')}"
        )
    return "; ".join(reversed(hops)) + "."


def build_implications(
    session: Session, event: Event, graph: Graph, holders: set[int], seeds: dict[int, float] | None = None
) -> list[Implication]:
    session.execute(delete(Implication).where(Implication.event_id == event.id))
    if seeds is None:
        seeds = dict(
            session.execute(
                select(EventEntity.entity_id, EventEntity.weight).where(EventEntity.event_id == event.id)
            ).all()
        )
    paths = graph.best_paths(seeds, holders)
    move = event_move(event.title)
    out = []
    for holder, p in paths.items():
        sign = move * p.sensitivity if p.edges else 0
        imp = Implication(
            event_id=event.id,
            entity_id=holder,
            direction="positive" if sign > 0 else "negative" if sign < 0 else "unclear",
            path=p.as_json(),
            path_weight=round(p.weight, 4),
        )
        session.add(imp)
        out.append(imp)
    session.flush()
    return out


class LLMInterpretation(BaseModel):
    what_happened: str = Field(max_length=400, description="one sentence, facts only")
    why_it_matters: str = Field(
        max_length=500, description="one or two sentences on the link to the holdings named"
    )
    uncertainty: str = Field(max_length=300, description="what is unknown or would change the view")
    cited_fact_ids: list[int] = Field(max_length=8)


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass
class InterpretationInput:
    event: Event
    facts: list[Fact]
    implications: list[Implication]
    names: dict[int, str]


def fingerprint(inp: InterpretationInput) -> str:
    key = [
        inp.event.title,
        [(f.id, f.status, f.statement) for f in inp.facts],
        sorted((i.entity_id, i.direction) for i in inp.implications),
    ]
    return hashlib.sha256(json.dumps(key, default=str).encode()).hexdigest()


def template_interpretation(inp: InterpretationInput, graph_paths: dict[int, Path]) -> tuple[str, str, str]:
    what = inp.event.title
    lines = []
    for imp in sorted(inp.implications, key=lambda i: -i.path_weight)[:3]:
        p = graph_paths.get(imp.entity_id)
        if p is not None:
            lines.append(path_sentence(p, inp.names))
    why = " ".join(lines) or "No exposure path to the holdings; included for macro context."
    hf = inp.facts[0] if inp.facts else None
    unc = (
        ""
        if hf is None
        else ("Single-source report: not yet confirmed." if hf.status == "unverified" else "")
    )
    return what, why, unc


def validate(out: LLMInterpretation, facts: list[Fact], extra_text: str) -> str | None:
    ids = {f.id for f in facts}
    if not out.cited_fact_ids or not set(out.cited_fact_ids) <= ids:
        return f"cites unknown fact ids {sorted(set(out.cited_fact_ids) - ids)}"
    allowed = " ".join(f"{f.statement} {f.value or ''}" for f in facts) + " " + extra_text
    allowed_nums = {n.replace(",", "") for n in _NUMBER.findall(allowed)}
    for field in (out.what_happened, out.why_it_matters, out.uncertainty):
        for n in _NUMBER.findall(field):
            if n.replace(",", "") not in allowed_nums:
                return f"number {n!r} not found in the facts"
    return None


def interpret(
    session: Session, inp: InterpretationInput, graph_paths: dict[int, Path], llm: LLM | None
) -> Interpretation:
    fp = fingerprint(inp)
    existing = session.scalars(
        select(Interpretation).where(
            Interpretation.event_id == inp.event.id, Interpretation.superseded.is_(False)
        )
    ).first()
    if existing is not None and existing.fingerprint == fp and (existing.method == "llm" or llm is None):
        return existing
    if existing is not None:
        existing.superseded = True
    paths_text = "\n".join(
        f"- {inp.names.get(i.entity_id, '?')}: {path_sentence(graph_paths[i.entity_id], inp.names)} (direction: {i.direction})"
        for i in sorted(inp.implications, key=lambda i: -i.path_weight)[:4]
        if i.entity_id in graph_paths
    )
    what, why, unc = template_interpretation(inp, graph_paths)
    method, call_id, cited = "template", None, [f.id for f in inp.facts[:1]]
    if llm is not None and inp.facts:
        facts_text = "\n".join(f"[{f.id}] ({f.status}) {f.statement}" for f in inp.facts[:8])
        try:
            out, call_id = llm.typed_call(
                session,
                "interpretation",
                LLMInterpretation,
                facts=facts_text,
                paths=paths_text or "(none)",
                event_type=inp.event.event_type,
            )
            problem = validate(out, inp.facts, paths_text)
            if problem is None:
                what, why, unc, method, cited = (
                    out.what_happened,
                    out.why_it_matters,
                    out.uncertainty,
                    "llm",
                    out.cited_fact_ids,
                )
            else:
                log.info("interpretation.rejected", event_id=inp.event.id, reason=problem)
        except Exception as e:
            log.warning("interpretation.llm_failed", event_id=inp.event.id, error=str(e)[:200])
    it = Interpretation(
        event_id=inp.event.id,
        kind=_kind(inp.event),
        what_happened=what,
        why_it_matters=why,
        uncertainty=unc or None,
        cited_fact_ids=cited,
        method=method,
        llm_call_id=call_id,
        fingerprint=fp,
    )
    session.add(it)
    session.flush()
    return it


def _kind(ev: Event) -> str:
    fam = ev.event_type.split(".")[0]
    return {"co": "company", "ind": "industry", "mac": "macro"}.get(fam, "company")


LEGAL_SUFFIXES = (
    " Holdings Ltd",
    " Co Ltd",
    " Co., Ltd.",
    " Ltd",
    " Inc",
    " Corp",
    " JSC",
    " PLC",
    " plc",
    " SA",
    " AG",
)


def short_name(name: str, attrs: dict[str, Any] | None = None) -> str:
    """The name a reader would use: the registry's `short`, else the legal name without its suffix."""
    if attrs and attrs.get("short"):
        return str(attrs["short"])
    for suf in LEGAL_SUFFIXES:
        if name.endswith(suf):
            return name[: -len(suf)]
    return name


def entity_names(session: Session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = session.execute(select(Entity.id, Entity.name, Entity.attrs).where(Entity.id.in_(ids)))
    return {i: short_name(n, a) for i, n, a in rows}
