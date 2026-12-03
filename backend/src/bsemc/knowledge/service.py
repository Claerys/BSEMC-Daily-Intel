"""Knowledge service: lookups used by other modules."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import NotFoundError, PermanentError
from .matcher import AliasSpec, Matcher
from .models import Entity, EntityAlias, Security


def build_matcher(session: Session) -> Matcher:
    rows = session.execute(select(EntityAlias)).scalars()
    return Matcher(
        [
            AliasSpec(
                entity_id=a.entity_id,
                alias=a.alias,
                case_sensitive=a.case_sensitive,
                requires_context=tuple(a.requires_context) if a.requires_context is not None else None,
                alias_type=a.alias_type,
            )
            for a in rows
        ]
    )


def entity_by_slug(session: Session, slug: str) -> Entity:
    e = session.scalars(select(Entity).where(Entity.slug == slug)).first()
    if e is None:
        raise NotFoundError(f"unknown entity {slug!r}")
    return e


def entities_by_id(session: Session, ids: set[int]) -> dict[int, Entity]:
    if not ids:
        return {}
    return {e.id: e for e in session.scalars(select(Entity).where(Entity.id.in_(ids)))}


def resolve_security(session: Session, code: str, mic: str | None = None) -> list[Security]:
    """Ticker resolution (ADR-0010). Without an exchange, every listing with that code comes back:
    the caller must confirm when there is more than one."""
    q = select(Security).where(Security.local_code == code.upper().strip())
    if mic:
        q = q.where(Security.mic == mic.upper().strip())
    found = list(session.scalars(q))
    if mic and not found:
        raise NotFoundError(f"no security {code} on {mic}")
    return found


def resolve_one(session: Session, code: str, mic: str | None = None) -> Security:
    found = resolve_security(session, code, mic)
    if not found:
        raise NotFoundError(f"no security with code {code}")
    if len(found) > 1:
        options = ", ".join(f"{s.mic}:{s.local_code} ({s.name})" for s in found)
        raise PermanentError(f"ticker {code} is ambiguous; give an exchange: {options}")
    return found[0]
