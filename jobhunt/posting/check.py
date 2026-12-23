"""The working-student check: what rules a job out — more hours a week than the Profile's (20 at most), full-time,
internship only. Deterministic and literal."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable



# ---- working-student check ----------------------------------------------------------------------

MAX_HOURS = 20                  # what a working student may work during the semester; the Profile may say fewer
_WS = re.compile(r"werkstudent|werkstudierende|working[\s-]*student|student\s+assistant|studentische[rs]?\s+\w+|"
                 r"student(?:en)?job|studentenjob|enrolled\s+(?:at|in)\b|immatrikuliert|eingeschrieben", re.IGNORECASE)
_FULL_TIME = re.compile(r"\bvollzeit|\bfull[\s-]?time\b", re.IGNORECASE)
# "intern" is also a German adjective ("intern und extern", "sowohl intern als auch …"): not an internship.
_INTERNSHIP = re.compile(r"prakti(?:kum|kant|ka)\w*|\binternships?\b|"
                         r"(?<!sowohl )(?<!arbeitest )(?<!arbeiten )\binterns?\b(?!\s+(?:und|oder|sowie|wie|als)\b)",
                         re.IGNORECASE)
_NUM = r"(\d{1,2}(?:[.,]\d)?)"
_HOURS = re.compile(
    _NUM + r"(?:\s*(?:-|–|—|bis|to)\s*" + _NUM + r")?[\s-]*"
    r"(?:(?P<weekly_unit>wochenstunden)|h|hrs?|hours?|std|stunden)\b\.?"
    r"(?P<week>\s*(?:/|-|per|pro|je|a|die|in der)?\s*(?:week|woche|wk)\b|\s*(?:wöchentlich|weekly)\b)?", re.IGNORECASE)
# A working student may work more between semesters: hours stated for the break are not the weekly limit.
_BREAK = re.compile(r"semesterferien|vorlesungsfrei|semester\s+break|lecture[\s-]free|term\s+break", re.IGNORECASE)
_CLAUSE_END = ",;.!?\n"


@dataclass(frozen=True)
class WsCheck:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    hours: str | None = None        # e.g. "16–20 h/week"

    def to_dict(self) -> dict:
        return {"ok": self.ok, "reasons": list(self.reasons), "hours": self.hours}


def number(text: str) -> float:
    return float(text.replace(",", "."))


def _fmt(value: float) -> str:
    return str(int(value)) if value == int(value) else str(value)


def _clause(text: str, start: int, end: int) -> str:
    """The clause around text[start:end]: back to and up to the nearest , ; . ! ? or line break."""
    left = max(text.rfind(ch, 0, start) for ch in _CLAUSE_END) + 1
    rights = [i for i in (text.find(ch, end) for ch in _CLAUSE_END) if i >= 0]
    return text[left:min(rights) if rights else len(text)]


def weekly_hours(text: str) -> tuple[float, float] | None:
    """(low, high) hours per week the posting states for the semester: the first weekly figure that
    is not about the semester break. A figure without "per week" only counts when it is a typical
    full-time week (35–42), so "24 Stunden am Tag" is not read as a week."""
    fallback = None
    for m in _HOURS.finditer(text):
        low = number(m.group(1))
        high = number(m.group(2)) if m.group(2) else low
        if m.group("week") or m.group("weekly_unit"):
            if _BREAK.search(_clause(text, m.start(), m.end())):
                continue
            return (min(low, high), max(low, high))
        if fallback is None and 35 <= high <= 42 and low == high:
            fallback = (low, high)
    return fallback


def _too_many(hours: str, max_hours: int) -> str:
    return f"Asks for {hours} — you can work at most {max_hours} h/week during the semester (your profile)." \
        if max_hours < MAX_HOURS else f"Asks for {hours} — a working student may work at most {MAX_HOURS} h/week during the semester."


def with_max_hours(check: dict, max_hours: int) -> dict:
    """A stored check (`WsCheck.to_dict`) under another Profile's max hours: the hours reason comes and goes, every
    other reason stays."""
    _, _, high = (check.get("hours") or "").partition("–")
    try:
        most = number((high or check.get("hours") or "").split(" h/week")[0])
    except ValueError:
        return check
    reasons = [r for r in check.get("reasons", []) if not r.startswith("Asks for ")]
    if most > max_hours:
        reasons.insert(0, _too_many(check["hours"], max_hours))
    return {**check, "ok": not reasons, "reasons": reasons}


def working_student_check(text: str, employment: Iterable[str] = (), max_hours: int = MAX_HOURS) -> WsCheck:
    """Deterministic: does the posting look like something a working student (≤ `max_hours` h/week, the Profile's)
    can take? `employment`: the employment types the site states as data (JSON-LD), e.g. ["FULL_TIME"]."""
    max_hours = min(max_hours, MAX_HOURS)
    reasons: list[str] = []
    is_ws = bool(_WS.search(text))
    week = weekly_hours(text)
    hours = None
    if week:
        low, high = week
        hours = (f"{_fmt(low)}–{_fmt(high)}" if low != high else _fmt(high)) + " h/week"
        if high > max_hours:
            reasons.append(_too_many(hours, max_hours))
    kinds = set(employment)
    if _FULL_TIME.search(text) and not is_ws:
        reasons.append("Looks like a full-time role: it says full-time / Vollzeit and never mentions working students.")
    elif "FULL_TIME" in kinds and not kinds & {"PART_TIME", "INTERN", "TEMPORARY", "PER_DIEM"} and not is_ws:
        reasons.append("The site lists it as a full-time job and the text never mentions working students.")
    if _INTERNSHIP.search(text) and not is_ws:
        reasons.append("Looks like an internship (Praktikum), not a working-student job.")
    return WsCheck(ok=not reasons, reasons=reasons, hours=hours)
