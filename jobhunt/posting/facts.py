"""Posting facts — what a card can show without opening the posting (T28, T31): weekly hours, hourly
pay, start, deadline and the site's structured fields. Each one only if the posting states it."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .check import number, weekly_hours, working_student_check
from .extract import money
from .sentences import spans


# ---- posting facts: what a card can show without opening the posting (T28) ---------------------------

_AMOUNT = r"\d{1,3}(?:[.,]\d{1,2})?"
_CUR = r"(?:€|EUR\b|Euro\b)"
_RANGE = rf"(?P<a>{_AMOUNT})\s*(?:{_CUR}\s*)?(?:(?:-|–|—|bis|to)\s*(?P<b>{_AMOUNT})\s*)?"
_PER_HOUR = r"(?:(?:/|pro|per|je|die|an|a)\s*)(?:Stunde|Std\b\.?|hour|hr|h)\b"
_PAY = [re.compile(p, re.IGNORECASE) for p in (
    rf"(?<![\d.,]){_RANGE}{_CUR}\s*{_PER_HOUR}",                                   # 15 € pro Stunde · 13-15 EUR/hour
    rf"(?:€|EUR)\s*(?P<a>{_AMOUNT})(?:\s*(?:-|–|—|to|bis)\s*(?:€\s*)?(?P<b>{_AMOUNT}))?\s*{_PER_HOUR}",   # €18 per hour
    rf"(?:Stundenlohn|Stundensatz|Stundenvergütung|hourly\s+(?:rate|wage|pay|salary))\D{{0,25}}?{_RANGE}{_CUR}",
)]
_MONTHS = {name: n for n, names in enumerate((
    ("january", "januar", "jan"), ("february", "februar", "feb"), ("march", "märz", "maerz", "mar"), ("april", "apr"),
    ("may", "mai"), ("june", "juni", "jun"), ("july", "juli", "jul"), ("august", "aug"), ("september", "sep", "sept"),
    ("october", "oktober", "oct", "okt"), ("november", "nov"), ("december", "dezember", "dec", "dez")), start=1)
    for name in names}
_MONTH = "(?:" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\b\.?"
_BARE_AB = re.compile(                                           # "ab 01.03.2027", "ab dem 1. März 2027" — without a start word
    rf"\bab(?:\s+dem)?\s+(?:(?P<d>\d{{1,2}})\.\s?(?P<m>\d{{1,2}})\.\s?(?P<y>20\d\d)"
    rf"|(?P<d2>\d{{1,2}})\.?\s+(?P<mon>{_MONTH})\s+(?P<y2>20\d\d)"
    rf"|(?P<mon3>{_MONTH})\s+(?P<y3>20\d\d))", re.IGNORECASE)
_START_NOW = re.compile(
    r"\bab\s+sofort\b|\bzum\s+nächstmöglichen\s+(?:zeitpunkt|termin|eintritt)\w*|\bimmediate\s+start\b|"
    r"\b(?:start\w*|beginn\w*|eintritt\w*|available|verfügbar)\b\W{0,3}(?:date\W{0,3})?(?:from\s+)?"
    r"(?:sofort\b|immediately\b|as\s+soon\s+as\s+possible\b|asap\b|now\b)", re.IGNORECASE)


def _hourly_pay(text: str) -> str | None:
    """An hourly wage the text states with currency and "per hour" (or after "Stundenlohn"/"hourly rate")."""
    for pattern in _PAY:
        for m in pattern.finditer(text):
            low = number(m.group("a"))
            high = number(m.group("b")) if m.group("b") else low
            if 5 <= low <= high <= 150:
                return money(low, high, "EUR", "h")
    return None


def _day(m: re.Match) -> tuple[str | None, str | None]:
    """(the ISO day a date match names — a month alone is its first day; "<month> <year>" as written when it names no
    day). (None, None): no day of the calendar."""
    g = m.groupdict()
    try:
        if g.get("d"):
            return date(int(g["y"]), int(g["m"]), int(g["d"])).isoformat(), None
        if g.get("d2"):
            return date(int(g["y2"]), _MONTHS[g["mon"].rstrip(".").casefold()], int(g["d2"])).isoformat(), None
        if g.get("d4"):
            return date(int(g["y4"]), _MONTHS[g["mon4"].rstrip(".").casefold()], int(g["d4"])).isoformat(), None
        return date(int(g["y3"]), _MONTHS[g["mon3"].rstrip(".").casefold()], 1).isoformat(), f"{g['mon3'].rstrip('.')} {g['y3']}"
    except ValueError:
        return None, None


def _start(text: str) -> str | None:
    """When the job starts, if the text says so next to a start word: "now" ("ab sofort", "zum nächstmöglichen
    Zeitpunkt"), an ISO day, or "<month> <year>" as written. Whichever the posting says first."""
    now = _START_NOW.search(text)
    dated = min((m for m in (_BARE_AB.search(text), _start_match(text)) if m), key=lambda m: m.start(), default=None)
    if dated and (now is None or dated.start() < now.start()):
        day, month = _day(dated)
        return month or day or ("now" if now else None)
    return "now" if now else None


# T163: the day the job starts, as a day — "zum 1. Juli 2026", "ab 01.03.2027", "Beginn ab Oktober 2026" (the first of
# the month), "starting July 1, 2026", "as of March 2027". A year is needed; a date after "bis" / "by" is a deadline,
# one after "seit" / "gegründet" is history.
_AS_OF = r"(?:(?:ab(?:\s+dem)?|zum|am|per|on|from(?:\s+the)?|in|im|as\s+of|as\s+from)\s+)?"
_START_WORD = (r"\b(?:start(?:ing)?(?:[\s-]*date|datum|termin)?|beginn(?:end)?|eintritt(?:s(?:termin|datum))?|einstieg(?:s(?:termin|datum))?)\b"
               r"\s*[:–-]?\s*" + _AS_OF)
# … or the sentence is about looking for somebody: "wir suchen dich zum …", "we are hiring … as of …" (review 18: a bare
# "zum 1. Januar 2025" or "as of December 2023" is the company's history). T175: within the sentence — an
# abbreviation ("z.B.") does not end it (`sentences.spans`).
_LOOKING = r"\b(?:such\w*|gesucht|hiring|looking\s+for|verstärk\w*|unterstütz\w*)\b[^\n]{0,80}?\b(?:zum|ab(?:\s+dem)?|per|as\s+of|as\s+from|from)\s+"
_DATE = (rf"(?:(?P<d>\d{{1,2}})\.\s?(?P<m>\d{{1,2}})\.\s?(?P<y>20\d\d)"
         rf"|(?P<d2>\d{{1,2}})(?:\.|st|nd|rd|th)?\s+(?:of\s+)?(?P<mon>{_MONTH})\s+(?P<y2>20\d\d)"
         rf"|(?P<mon4>{_MONTH})\s+(?P<d4>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y4>20\d\d)"
         rf"|(?P<mon3>{_MONTH})\s+(?P<y3>20\d\d))")
_START_WORD_DATE, _LOOKING_DATE = re.compile(_START_WORD + _DATE, re.IGNORECASE), re.compile(_LOOKING + _DATE, re.IGNORECASE)
_NO_START_BEFORE = re.compile(r"(?:\bnach(?:\s+\w+)?|\bafter(?:\s+\w+)?|\bunser\w*|\bour|\bbis|\buntil|\bby|\bspätestens|\bseit(?:\s+dem)?|\bsince(?:\s+the)?|\bgegründet|\bfounded|\bbefristet|\bfrist|\bdeadline)\W*$",
                              re.IGNORECASE)


def _start_match(text: str) -> re.Match | None:
    """The first date that is a start date: after a start word — else in a sentence about looking for somebody."""
    def looking():
        for a, b in spans(text):
            yield from _LOOKING_DATE.finditer(text, a, b)
    for m in (*_START_WORD_DATE.finditer(text), *looking()):
        if not _NO_START_BEFORE.search(text[max(0, m.start() - 20):m.start()]) and _day(m)[0]:
            return m
    return None


def start_day(text: str) -> str | None:
    """The day the posting says the job starts (ISO), or None: no such date, "ab sofort", a date that is none."""
    m = _start_match(text)
    return _day(m)[0] if m else None


_DEADLINE_KEY = (r"(?:bewerbungsfrist|bewerbungsschluss|bewerbungsende|bew[ei]rb\w*(?:\s+(?:dich|sie\s+sich|euch|bitte))*\s+bis"
                 r"|apply\s+(?:by|until|before)|application\s+deadline|applications?\s+close[sd]?|closing\s+date)")
_DEADLINE = re.compile(
    _DEADLINE_KEY + r"[^\d\n.!?]{0,25}?"
    rf"(?:(?P<iso>20\d\d-\d\d-\d\d)|(?P<d>\d{{1,2}})\.\s?(?P<m>\d{{1,2}})\.\s?(?P<y>20\d\d)"
    rf"|(?P<d2>\d{{1,2}})\.?\s+(?P<mon>{_MONTH})\s+(?P<y2>20\d\d)"
    rf"|(?P<mon3>{_MONTH})\s+(?P<d3>\d{{1,2}}),?\s+(?P<y3>20\d\d))", re.IGNORECASE)


def text_deadline(text: str) -> str | None:
    """The day applications close, when the text names it right after a deadline word
    ("Bewerbungsfrist: 15.12.2026", "apply by December 4, 2026"). A date anywhere else is no deadline."""
    for m in _DEADLINE.finditer(text):
        try:
            if m.group("iso"):
                return date.fromisoformat(m.group("iso")).isoformat()
            if m.group("d"):
                return date(int(m.group("y")), int(m.group("m")), int(m.group("d"))).isoformat()
            if m.group("d2"):
                return date(int(m.group("y2")), _MONTHS[m.group("mon").rstrip(".").casefold()], int(m.group("d2"))).isoformat()
            return date(int(m.group("y3")), _MONTHS[m.group("mon3").rstrip(".").casefold()], int(m.group("d3"))).isoformat()
        except ValueError:                                        # 31.02.: not a day
            continue
    return None


def posting_facts(text: str, meta: dict | None = None) -> dict[str, Any]:
    """Hours, pay, start and the site's structured fields — each one only if the posting states it.
    Always the same keys; a missing fact is None."""
    meta = meta or {}
    week = weekly_hours(text)
    high = week[1] if week else None
    return {
        "hours": working_student_check(text).hours,
        "max_hours": (int(high) if high == int(high) else high) if high is not None else None,
        "pay": meta.get("pay") or _hourly_pay(text),
        "start": _start(text),
        "employment": meta.get("employment"),
        "posted": meta.get("posted"),
        "valid_through": meta.get("valid_through"),
        "remote": meta.get("remote"),
        "deadline": text_deadline(text),
        "start_date": start_day(text),
    }
