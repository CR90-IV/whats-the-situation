"""Time helpers. All stored times are UTC. UK sources often give local time."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")


def utcnow() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def london_to_utc(d: date, t: time) -> datetime:
    """Convert a UK local date and wall-clock time to UTC (handles GMT and BST)."""
    return datetime.combine(d, t, tzinfo=LONDON).astimezone(UTC)


def parse_local_naive(s: str, fmt: str) -> datetime:
    """Parse a naive UK local timestamp string and return UTC."""
    return datetime.strptime(s, fmt).replace(tzinfo=LONDON).astimezone(UTC)


def as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt: datetime) -> str:
    return as_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")
