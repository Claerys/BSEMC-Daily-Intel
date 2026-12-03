"""Load the curated registries (data/registry/*.yaml, data/private/watchlists.yaml) into Postgres.

Idempotent: run it as often as you like. Exposures are bitemporal: a changed exposure supersedes
the current row (superseded_at = now) and a new row is recorded; nothing is overwritten.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .core.clock import utcnow
from .core.logging import get_logger
from .core.paths import data_dir
from .delivery.models import Recipient, Subscription, Watchlist, WatchlistItem
from .knowledge.matcher import fold_alias
from .knowledge.models import Entity, EntityAlias, Exposure, Security
from .scoring.models import ScoringProfile
from .sources.models import Publisher, Source

log = get_logger(__name__)
REGISTRY = data_dir() / "registry"
PRIVATE = data_dir() / "private"


def _yaml(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@dataclass
class SyncReport:
    counts: dict[str, int] = field(default_factory=dict)

    def add(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n


def sync_all(session: Session, registry: Path = REGISTRY, private: Path = PRIVATE) -> SyncReport:
    r = SyncReport()
    sync_knowledge(session, _yaml(registry / "knowledge.yaml"), r)
    sync_publishers(session, _yaml(registry / "publishers.yaml"), r)
    sync_sources(session, _yaml(registry / "sources.yaml"), r)
    sync_scoring(session, _yaml(registry / "scoring.yaml"), r)
    wl = private / "watchlists.yaml"
    if wl.exists():
        sync_watchlists(session, _yaml(wl), r)
    else:
        log.warning("registry.no_private_watchlists", hint="copy data/registry/watchlists.example.yaml")
    log.info("registry.synced", **r.counts)
    return r


def _alias(a: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(a, str):
        return {"a": a}
    return a


def sync_knowledge(session: Session, data: dict[str, Any], r: SyncReport) -> None:
    by_slug: dict[str, Entity] = {e.slug: e for e in session.scalars(select(Entity))}
    for row in data["entities"]:
        e = by_slug.get(row["slug"])
        if e is None:
            e = Entity(slug=row["slug"], kind=row["kind"], name=row["name"], country_code=row.get("country"))
            session.add(e)
            session.flush()
            by_slug[e.slug] = e
            r.add("entities_new")
        else:
            e.kind, e.name, e.country_code = row["kind"], row["name"], row.get("country")
        attrs = {k: v for k, v in (e.attrs or {}).items() if k != "short"}
        if row.get("short"):
            attrs["short"] = row["short"]
        e.attrs = attrs  # reassign so SQLAlchemy sees the JSON change
        session.execute(delete(EntityAlias).where(EntityAlias.entity_id == e.id))
        seen: set[tuple[bool, str]] = set()
        for raw in [row["name"], *row.get("aliases", [])]:
            a = _alias(raw)
            cs = bool(a.get("cs", False))
            norm = fold_alias(a["a"], lower=not cs)
            if (cs, norm) in seen:
                continue
            seen.add((cs, norm))
            is_ticker = a["a"].isupper() and len(a["a"]) <= 6 and a["a"].isalpha()
            session.add(
                EntityAlias(
                    entity_id=e.id,
                    alias=a["a"],
                    normalized=norm,
                    lang=a.get("lang"),
                    alias_type="ticker" if is_ticker else "name",
                    requires_context=a.get("ctx"),
                    case_sensitive=cs,
                )
            )
            r.add("aliases")

    secs = {(s.mic, s.local_code): s for s in session.scalars(select(Security))}
    for row in data["securities"]:
        key = (row["mic"], str(row["code"]))
        s = secs.get(key)
        values = {
            "issuer_entity_id": by_slug[row["issuer"]].id,
            "kind": row["kind"],
            "name": row["name"],
            "currency": row.get("currency"),
            "is_primary_listing": row.get("primary", True),
            "price_symbol": row.get("price"),
        }
        if s is None:
            session.add(Security(mic=key[0], local_code=key[1], **values))
            r.add("securities_new")
        else:
            for k, v in values.items():
                setattr(s, k, v)

    now = utcnow()
    current = {
        x.source_key: x for x in session.scalars(select(Exposure).where(Exposure.superseded_at.is_(None)))
    }
    wanted: set[str] = set()
    for row in data["exposures"]:
        ekey = f"{row['from']}>{row['to']}>{row['channel']}"
        wanted.add(ekey)
        values = {
            "entity_id": by_slug[row["from"]].id,
            "target_entity_id": by_slug[row["to"]].id,
            "channel": row["channel"],
            "weight": float(row["w"]),
            "sensitivity": int(row.get("sens", 0)),
            "method": row.get("method", "curated_seed"),
            "confidence": float(row.get("confidence", 0.6)),
            "status": row.get("status", "active"),
            "evidence_url": row.get("evidence"),
            "note": row.get("note"),
        }
        old = current.get(ekey)
        if old is not None and all(_same(getattr(old, k), v) for k, v in values.items()):
            continue
        if old is not None:
            old.superseded_at = now
            r.add("exposures_superseded")
        session.add(Exposure(source_key=ekey, recorded_at=now, **values))
        r.add("exposures_recorded")
    for skey, old in current.items():  # removed from the registry: supersede, never delete
        if skey and skey not in wanted:
            old.superseded_at = now
            r.add("exposures_retired")


def _same(a: Any, b: Any) -> bool:
    if isinstance(b, float):
        return a is not None and abs(float(a) - b) < 1e-9
    return bool(a == b)


def sync_publishers(session: Session, data: dict[str, dict[str, list[str]]], r: SyncReport) -> None:
    existing = {p.domain: p for p in session.scalars(select(Publisher))}
    for role, tiers in data.items():
        for tier_name, domains in tiers.items():
            tier = int(tier_name.removeprefix("tier"))
            for d in domains:
                p = existing.get(d)
                if p is None:
                    p = Publisher(domain=d)
                    session.add(p)
                    existing[d] = p
                    r.add("publishers_new")
                p.role, p.tier, p.curated = role, tier, True


def sync_sources(session: Session, data: list[dict[str, Any]], r: SyncReport) -> None:
    existing = {s.slug: s for s in session.scalars(select(Source))}
    for row in data:
        s = existing.get(row["slug"])
        if s is None:
            s = Source(slug=row["slug"])
            session.add(s)
            r.add("sources_new")
        s.name, s.kind, s.fetcher = row["name"], row["kind"], row["fetcher"]
        s.config = row.get("config", {})
        s.schedule_minutes = int(row.get("schedule", 60))
        s.terms_note = row.get("terms")
        s.enabled = row.get("enabled", True)


def sync_scoring(session: Session, data: list[dict[str, Any]], r: SyncReport) -> None:
    for row in data:
        p = session.scalars(
            select(ScoringProfile).where(
                ScoringProfile.name == row["name"], ScoringProfile.version == row["version"]
            )
        ).first()
        if p is None:
            session.add(
                ScoringProfile(
                    name=row["name"],
                    version=row["version"],
                    weights=row["weights"],
                    gates=row["gates"],
                    thresholds=row["thresholds"],
                    status=row["status"],
                    notes=row.get("notes"),
                )
            )
            r.add("profiles_new")
        elif p.status != row["status"]:
            p.status = row["status"]  # weights of an existing version never change (ADR-0009)


def sync_watchlists(session: Session, data: dict[str, Any], r: SyncReport) -> None:
    for row in data.get("watchlists", []):
        wl = session.scalars(select(Watchlist).where(Watchlist.slug == row["slug"])).first()
        if wl is None:
            wl = Watchlist(slug=row["slug"], name=row["name"])
            session.add(wl)
            session.flush()
            r.add("watchlists_new")
        prefs = dict(row.get("preferences", {}))
        prefs["macro_scope"] = row.get("macro_scope", [])
        if "delivery" in (wl.preferences or {}):
            prefs["delivery"] = wl.preferences["delivery"]  # switched in the admin; a sync must not reset it
        wl.name, wl.preferences = row["name"], prefs
        items = {
            i.security_id: i
            for i in session.scalars(select(WatchlistItem).where(WatchlistItem.watchlist_id == wl.id))
        }
        wanted: set[int] = set()
        for it in row["items"]:
            sec = session.scalars(
                select(Security).where(Security.mic == it["mic"], Security.local_code == str(it["code"]))
            ).first()
            if sec is None:
                raise ValueError(f"watchlist {wl.slug}: unknown security {it['mic']}:{it['code']}")
            wanted.add(sec.id)
            cur = items.get(sec.id)
            if cur is None:
                session.add(
                    WatchlistItem(
                        watchlist_id=wl.id,
                        security_id=sec.id,
                        weight=it.get("weight"),
                        role=it.get("role", "holding"),
                    )
                )
                r.add("watchlist_items_new")
            else:
                cur.weight, cur.role, cur.removed_at = it.get("weight"), it.get("role", "holding"), None
        for sid, cur in items.items():
            if sid not in wanted and cur.removed_at is None:
                cur.removed_at = utcnow()
    for row in data.get("recipients", []):
        rec = session.scalars(select(Recipient).where(Recipient.email == row["email"])).first()
        if rec is None:
            rec = Recipient(email=row["email"], name=row.get("name"))
            session.add(rec)
            session.flush()
        wl = session.scalars(select(Watchlist).where(Watchlist.slug == row["watchlist"])).one()
        sub = session.scalars(
            select(Subscription).where(
                Subscription.recipient_id == rec.id,
                Subscription.watchlist_id == wl.id,
                Subscription.cadence == row["cadence"],
            )
        ).first()
        if sub is None:
            sub = Subscription(recipient_id=rec.id, watchlist_id=wl.id, cadence=row["cadence"])
            session.add(sub)
        sub.send_time, sub.timezone, sub.weekday = row["send_time"], row["timezone"], row.get("weekday")
