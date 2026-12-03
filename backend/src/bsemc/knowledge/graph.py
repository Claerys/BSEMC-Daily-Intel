"""Exposure graph: as-of edge loading and propagation from event entities to holdings.

Edges point holder -> target ("holder is exposed to target"). An event about a target reaches a
holder by walking edges backwards. Path weight = product of edge weights x 0.6^(hops-1); a direct
mention of the holder itself has weight 1 and no edges. Sensitivity = product of edge signs (0 if
any is unknown). The graph is small (hundreds of edges), so this runs in Python per scoring pass;
see ADR-0002 for when to move it into a recursive CTE.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..core.clock import utcnow
from .models import Exposure

HOP_DECAY = 0.6
MAX_HOPS = 3


@dataclass(frozen=True)
class Edge:
    id: int
    holder: int
    target: int
    channel: str
    weight: float
    sensitivity: int


@dataclass
class Path:
    holder: int
    seed: int
    edges: list[Edge] = field(default_factory=list)
    weight: float = 1.0

    @property
    def sensitivity(self) -> int:
        s = 1
        for e in self.edges:
            s *= e.sensitivity
        return s

    def as_json(self) -> list[dict[str, object]]:
        return [
            {
                "edge_id": e.id,
                "holder": e.holder,
                "target": e.target,
                "channel": e.channel,
                "weight": e.weight,
            }
            for e in self.edges
        ]


def load_edges(session: Session, as_of: date | None = None, known_at: datetime | None = None) -> list[Edge]:
    """Edges valid on `as_of` as we knew them at `known_at` (ADR-0006)."""
    as_of = as_of or utcnow().date()
    known_at = known_at or utcnow()
    rows = session.scalars(
        select(Exposure).where(
            Exposure.status == "active",
            Exposure.valid_from <= as_of,
            or_(Exposure.valid_to.is_(None), Exposure.valid_to > as_of),
            Exposure.recorded_at <= known_at,
            or_(Exposure.superseded_at.is_(None), Exposure.superseded_at > known_at),
        )
    )
    return [
        Edge(r.id, r.entity_id, r.target_entity_id, r.channel, float(r.weight), int(r.sensitivity))
        for r in rows
    ]


class Graph:
    def __init__(self, edges: list[Edge]) -> None:
        self.into: dict[int, list[Edge]] = defaultdict(list)  # target -> edges whose holder is exposed to it
        for e in edges:
            if e.weight > 0:
                self.into[e.target].append(e)

    def best_paths(self, seeds: dict[int, float], holders: set[int]) -> dict[int, Path]:
        """For each holder reachable from any seed (seed weight in 0..1), the strongest path."""
        best: dict[int, Path] = {}
        frontier: list[Path] = []
        for seed, w in seeds.items():
            p = Path(holder=seed, seed=seed, weight=w)
            frontier.append(p)
            if seed in holders:
                best[seed] = p
        for hop in range(1, MAX_HOPS + 1):
            nxt: list[Path] = []
            for p in frontier:
                for e in self.into.get(p.holder, []):
                    if any(x.holder == e.holder for x in p.edges) or e.holder == p.seed:
                        continue  # no cycles
                    edges = [*p.edges, e]
                    w = p.weight * e.weight * (HOP_DECAY if hop > 1 else 1.0)
                    np = Path(holder=e.holder, seed=p.seed, edges=edges, weight=w)
                    nxt.append(np)
                    if e.holder in holders and (e.holder not in best or w > best[e.holder].weight):
                        best[e.holder] = np
            frontier = sorted(nxt, key=lambda x: -x.weight)[:500]
        return best
