"""Time helpers. Every timestamp we store is timezone-aware UTC."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_utc(dt: datetime) -> datetime:
    """Reject naive datetimes instead of guessing their zone."""
    if dt.tzinfo is None:
        raise ValueError(f"naive datetime {dt!r}: a timezone is required")
    return dt.astimezone(UTC)
