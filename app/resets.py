"""Pure, timezone-safe reset logic. No scheduler, no background tasks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from .config import ResetConfig

# Anchor: weekly period starting Wed 2026-12-09 07:00:00Z is Pandaria.
NZOTH_ANCHOR_UTC = datetime(2026, 12, 9, 7, 0, 0, tzinfo=UTC)
NZOTH_PLACES = ("Pandaria", "Zulaman")


def as_utc(value: datetime) -> datetime:
    """Treat naive datetimes as UTC and convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp stored in the database (UTC)."""
    return as_utc(datetime.fromisoformat(value.strip()))


def utc_now() -> datetime:
    return datetime.now(UTC)


def period_start(
    now: datetime,
    periodicity: str,
    config: ResetConfig | None = None,
) -> datetime:
    """Return the beginning of the current daily/weekly period (UTC).

    The returned instant is always <= ``now``. Weekly periods are anchored to
    the configured weekday at the configured UTC hour.
    """
    cfg = config or ResetConfig.from_env()
    current = as_utc(now)

    if periodicity == "daily":
        start = current.replace(
            hour=cfg.daily_hour_utc, minute=0, second=0, microsecond=0
        )
        if start > current:
            start -= timedelta(days=1)
        return start

    if periodicity == "weekly":
        days_since_reset = (current.weekday() - cfg.weekly_weekday) % 7
        start = (current - timedelta(days=days_since_reset)).replace(
            hour=cfg.weekly_hour_utc, minute=0, second=0, microsecond=0
        )
        if start > current:
            start -= timedelta(days=7)
        return start

    raise ValueError(f"Unknown periodicity: {periodicity!r}")


def next_reset(
    now: datetime,
    periodicity: str,
    config: ResetConfig | None = None,
) -> datetime:
    """Return the next instant at which this periodicity resets (UTC)."""
    start = period_start(now, periodicity, config)
    return start + timedelta(days=7 if periodicity == "weekly" else 1)


def nzoth_place(now: datetime, config: ResetConfig | None = None) -> str:
    """Return the current N'Zoth location for the weekly period containing now."""
    cfg = config or ResetConfig.from_env()
    current_start = period_start(now, "weekly", cfg)
    # Anchor is aligned to default schedule; compute weeks from anchor period start.
    anchor_start = period_start(NZOTH_ANCHOR_UTC, "weekly", cfg)
    if current_start < anchor_start:
        # Before anchor: treat as anchor week (Pandaria) per epic anchor definition.
        return NZOTH_PLACES[0]
    delta_days = (current_start - anchor_start).days
    weeks = delta_days // 7
    return NZOTH_PLACES[weeks % 2]


def is_done(
    last_done_at: str | None,
    now: datetime,
    periodicity: str,
    config: ResetConfig | None = None,
) -> bool:
    """A progress record counts as done only inside the current period.

    One-time items stay done for as long as a completion is recorded.
    """
    if not last_done_at:
        return False
    if periodicity == "once":
        return True
    return parse_timestamp(last_done_at) >= period_start(now, periodicity, config)
