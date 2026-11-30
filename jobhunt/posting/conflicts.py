"""Where a posting and the user's application facts disagree (T182) — one line each in the Apply checklist: the
posting starts on 1 January and the facts say 1 February; the posting says 20 h a week and the facts say 10. Read
from the posting's text and the facts as the user typed them; where either names no day or no number there is
nothing to compare and nothing is said. A line is a hint to look — nothing is changed, hidden or sent because of it."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Mapping

from .check import weekly_hours
from .facts import _DATE, _START_NOW, _day, _start_match

RIGHT_AWAY_DAYS = 31            # a start within a month is still "right away"
_FACT_DAY = re.compile(r"(?<![\w.-])(?:(?P<iy>20\d\d)-(?P<im>\d\d)-(?P<id>\d\d)(?![\w-])|" + _DATE + ")", re.IGNORECASE)
_FACT_NOW = re.compile(r"\b(?:sofort|immediately|asap|as\s+soon\s+as\s+possible|right\s+away|now|jederzeit|any\s*time)\b", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\d.,])\d{1,2}(?:[.,]\d)?(?![\d.]*\d)")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _fact_day(text: str) -> tuple[date, bool] | None:
    """(the day a fact names, does it name only a month) — None when it names none."""
    m = _FACT_DAY.search(text)
    if not m:
        return None
    try:
        if m.group("iy"):
            return date(int(m.group("iy")), int(m.group("im")), int(m.group("id"))), False
    except ValueError:
        return None
    day, month = _day(m)
    return (date.fromisoformat(day), bool(month)) if day else None


def _written(day: date, month_only: bool) -> str:
    return f"in {_MONTHS[day.month - 1]} {day.year}" if month_only else f"on {day.day} {_MONTHS[day.month - 1]} {day.year}"


_AT_LEAST = r"(?:\bmindestens|\bmind\.|\bmin\.|\bat\s+least|\bab)"
_AT_MOST = r"(?:\bmaximal|\bmax\.?|\bbis\s+zu|\bup\s+to|\bhöchstens|\bat\s+most)"
_DAYS = re.compile(r"(?<![\d.,])\d{1,2}(?:[.,]\d)?\s*(?:days?|tage?n?)\b", re.IGNORECASE)


def _fact_hours(text: str) -> tuple[float, float] | None:
    """(the fewest, the most) hours a week the fact names — "up to 20" is 0–20, "mindestens 16" is sixteen or more,
    "2 days a week" names no hours. None: no number."""
    text = _DAYS.sub(" ", text)
    numbers = [float(n.replace(",", ".")) for n in _NUMBER.findall(text)]
    if not numbers:
        return None
    low, high = min(numbers), max(numbers)
    if len(numbers) == 1 and re.search(_AT_MOST, text, re.IGNORECASE):
        low = 0.0
    elif len(numbers) == 1 and re.search(_AT_LEAST, text, re.IGNORECASE):
        high = float("inf")
    return low, high


def _hours(n: float) -> str:
    return str(int(n)) if n == int(n) else str(n)


def fact_conflicts(posting_text: str | None, facts: Mapping[str, str] | None, today: date) -> list[dict[str, Any]]:
    """`[{key: "start" | "hours", text}]` — the start the posting names is before the day the user can start (or it
    wants a start right away and the user's is more than a month off); the hours a week the posting names and the
    user's do not overlap. Empty without a posting, without the fact, or when one of the two can not be read."""
    text, facts, out = posting_text or "", facts or {}, []
    mine = (facts.get("earliest_start") or "").strip()
    can = _fact_day(mine) if mine and not _FACT_NOW.search(mine) else None
    if can:
        my_day, my_month_only = can
        starts, now = _start_match(text), _START_NOW.search(text)
        if starts:                                             # a dated start is what counts — "bewirb dich ab sofort" beside it is none
            iso, month = _day(starts)
            theirs = date.fromisoformat(iso)
            # a posting that names a month fits any day of that month; so does a fact that names the posting's month
            late = (my_day.year, my_day.month) > (theirs.year, theirs.month) if (month or my_month_only) else my_day > theirs
            if late:
                out.append({"key": "start", "text": f"The posting starts {_written(theirs, bool(month))} — your facts say you can start “{mine}”."})
        elif now and (my_day - today).days > RIGHT_AWAY_DAYS:
            out.append({"key": "start", "text": f"The posting wants a start right away — your facts say you can start “{mine}”."})
    wanted = (facts.get("hours_per_week") or "").strip()
    week, mine_hours = weekly_hours(text), _fact_hours(wanted)
    if week and mine_hours:
        low, high = week
        if low == high and re.search(rf"{_AT_LEAST}\D{{0,12}}{_hours(low)}\b", text, re.IGNORECASE):
            high = float("inf")                                # "mindestens 16 Stunden": sixteen or more
        elif low == high and re.search(rf"{_AT_MOST}\D{{0,12}}{_hours(high)}\b", text, re.IGNORECASE):
            low = 0.0                                          # "maximal 10 Stunden": ten or fewer
        if mine_hours[1] < low or mine_hours[0] > high:
            said = _hours(week[0]) if week[0] == week[1] else f"{_hours(week[0])}–{_hours(week[1])}"
            out.append({"key": "hours", "text": f"The posting says {said} h a week — your facts say “{wanted}”."})
    return out
