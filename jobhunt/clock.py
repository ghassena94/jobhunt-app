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


def stamp(at: datetime) -> str:
    """How a moment is stored and compared: `2026-11-28T12:00:00+00:00`."""
    return at.isoformat(timespec="seconds")


def local_day(at: datetime) -> date:
    """The user's calendar day at that moment."""
    return at.astimezone().date()
