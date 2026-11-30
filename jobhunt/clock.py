"""The clock, written once (REVIEW STD-10).

The app gets its time from one injected callable (`Deps.clock`, a `Clock`); tests pass a fixed one.
Two things are derived from a reading everywhere: the stamp that is stored (ISO-8601, UTC, to the
second) and the user's calendar day (local time — a deadline or a follow-up is a day on the wall).
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def clock_from_env(env) -> Clock:
    """The process's clock: the real one — or, with `JOBHUNT_NOW` (an ISO moment with its zone), one that stands at
    that moment (T170: the smoke script and the screenshots show a Friday on any day). Raises ValueError for a value
    that is no moment or has no zone."""
    fixed = (env.get("JOBHUNT_NOW") or "").strip()
    if not fixed:
        return utc_now
    at = datetime.fromisoformat(fixed)
    if at.tzinfo is None:
        raise ValueError("JOBHUNT_NOW needs a time zone, e.g. 2026-12-04T10:00:00+00:00")
    return lambda: at


def stamp(at: datetime) -> str:
    """How a moment is stored and compared: `2026-11-28T12:00:00+00:00`."""
    return at.isoformat(timespec="seconds")


def local_day(at: datetime) -> date:
    """The user's calendar day at that moment."""
    return at.astimezone().date()
