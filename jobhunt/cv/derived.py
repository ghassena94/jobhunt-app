"""Derived facts — what the Bank's dates and entries give without stating it (T64).

"In the last two years", "two working-student roles", "three years of work experience" are true when the
entries' dates say so, although no bullet has the number. `derive` reads spans and counts from a
Profile; `mask` blanks, in a free text, every number that such a span or count covers — so the number
rules of `guard.check_text` do not see it. Only numbers with a unit that says what is counted (years,
months, roles, companies, degrees, projects) and a value the Bank gives are covered; everything else
stays a number the Bank must state. The CV guard (`guard.check`) does not use this: a CV bullet keeps the
meaning of its source bullet.

This module knows nothing of the guard (the guard imports it) and has no clock: the day is given.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Mapping

from ..profile import Profile

_MONTHS = {name: n for n, names in enumerate((
    ("jan", "january", "januar"), ("feb", "february", "februar"), ("mar", "march", "mär", "märz", "maerz"), ("apr", "april"),
    ("may", "mai"), ("jun", "june", "juni"), ("jul", "july", "juli"), ("aug", "august"), ("sep", "sept", "september"),
    ("oct", "october", "okt", "oktober"), ("nov", "november"), ("dec", "december", "dez", "dezember")), start=1)
    for name in names}
_DATE = re.compile(r"(?:\b([^\W\d_]{3,9})\.?\s+)?\b((?:19|20)\d\d)\b|\b(present|today|now|current|ongoing|heute|aktuell|laufend)\b",
                   re.IGNORECASE)
_STUDENT_ROLE = re.compile(r"working[\s-]*student|werkstudent|student\s+assistant|studentische", re.IGNORECASE)


_LANGUAGE_GROUPS = ("languages", "sprachen")
_NATIVE = re.compile(r"native|mother|muttersprach", re.IGNORECASE)
_MASTER = re.compile(r"\bm\.?\s?sc\b|master", re.IGNORECASE)
_BACHELOR = re.compile(r"\bb\.?\s?sc\b|bachelor", re.IGNORECASE)


def _degree_kind(text: str) -> str:
    return "master" if _MASTER.search(text) else "bachelor" if _BACHELOR.search(text) else ""


@dataclass(frozen=True)
class Derived:
    months_overall: int     # from the first date of the Bank to the end of its last entry (today if it is running)
    months_work: int        # the same over the work entries
    roles: int              # work entries
    student_roles: int      # … whose title says working student / Werkstudent
    employers: int          # different organisations of the work entries
    degrees: int            # education entries
    projects: int           # project entries
    languages: int = 0      # items of the skills list's language group (T75)
    foreign_languages: int = 0                       # … that are not marked as native
    semesters: tuple[tuple[str, int], ...] = ()      # (degree kind, semesters begun) per education entry (T75)


def _span(right: str, today: date | None) -> tuple[int, int | None] | None:
    """(start, end) of an entry's date field as month numbers (year × 12 + month); end None = running.
    A year without a month counts as its July, so that "2021 – 2025" is four years."""
    points: list[int | None] = []
    for m in _DATE.finditer(right or ""):
        if m.group(3):
            points.append(None)
        else:
            month = _MONTHS.get((m.group(1) or "").casefold().rstrip("."), 7)
            points.append(int(m.group(2)) * 12 + month)
    if not points or points[0] is None:
        return None
    return points[0], (points[1] if len(points) > 1 else points[0])


def derive(profile: Profile, today: date | None = None) -> Derived:
    """`today` None: a running entry counts only to the last month the Bank itself names — less than
    the truth, never more."""
    spans = {e.id: _span(e.right, today) for e in profile.entries}
    named = [p for s in spans.values() if s for p in s if p is not None]
    now = today.year * 12 + today.month if today else max(named, default=0)

    def months(section: str | None) -> int:
        own = [s for e in profile.entries if (s := spans[e.id]) and (section is None or e.section == section)]
        if not own:
            return 0
        return max(0, max(now if end is None else end for _, end in own) - min(start for start, _ in own))

    work = [e for e in profile.entries if e.section == "work"]
    spoken = [item for g in profile.skill_groups if g.id in _LANGUAGE_GROUPS for item in g.items]
    semesters = []
    for e in profile.entries:
        if e.section == "education" and (span := spans[e.id]):
            begun = (now if span[1] is None else span[1]) - span[0] + 1          # months, both ends counted
            semesters.append((_degree_kind(f"{e.line2_left} {e.title}"), max(1, -(-begun // 6))))
    return Derived(
        languages=len(spoken), foreign_languages=sum(not _NATIVE.search(item) for item in spoken),
        semesters=tuple(semesters),
        months_overall=months(None), months_work=months("work"), roles=len(work),
        student_roles=sum(bool(_STUDENT_ROLE.search(e.title)) for e in work),
        employers=len({e.line2_left.casefold().strip() for e in work if e.line2_left.strip()}),
        degrees=sum(e.section == "education" for e in profile.entries),
        projects=sum(e.section == "projects" for e in profile.entries))


# ---- which numbers of a text the derived facts cover ------------------------------------------------

_GAP_WORD = r"[^\W\d_][\w-]*"
_YEARS = r"(?P<years>years?|yrs?|jahre[ns]?)"
_MONTHS_UNIT = r"(?P<months>months?|monate[n]?)"
_ROLES = (r"(?P<roles>(?:werkstudenten?[\s-]?)?(?:roles?|positions?|jobs?|stellen|positionen|tätigkeiten|stationen|rollen|"
          r"anstellungen))")
_EMPLOYERS = r"(?P<employers>companies|employers|firms|organisations|organizations|firmen|unternehmen|arbeitgebern?)"
_DEGREES = r"(?P<degrees>degrees|abschlüsse[n]?|studiengänge[n]?)"
_PROJECTS = r"(?P<projects>projects|projekte[n]?)"
_LANGUAGES = r"(?P<foreign>foreign\s+languages|fremdsprachen)|(?P<languages>languages|sprachen)"
# "in my 1st semester", "im 3. Fachsemester", "third semester of my Bachelor's": true up to the semesters the
# degree in question has begun (T75). An ordinal written as a word is no number for the guard — one beyond the
# Bank's dates is reported by `semesters_beyond`.
_ORDINALS = {word: n for n, words in enumerate((
    ("first", "erste"), ("second", "zweite"), ("third", "dritte"), ("fourth", "vierte"), ("fifth", "fünfte"),
    ("sixth", "sechste"), ("seventh", "siebte"), ("eighth", "achte"), ("ninth", "neunte"), ("tenth", "zehnte"),
    ("eleventh", "elfte"), ("twelfth", "zwölfte")), start=1) for word in words}
_SEMESTER = re.compile(
    r"(?<![\w.,])(?:(?P<digits>\d{1,2})(?P<mark>st|nd|rd|th|\.)|(?P<word>" + "|".join(sorted(_ORDINALS, key=len, reverse=True))
    + r")(?:[nrms])?)(?:[\s-]+|(?<=\.))(?:(?:master|bachelor)(?:'s)?[\s-]+)?(?:master|bachelor|fach|studien)?semesters?\b", re.IGNORECASE)
_MORE = re.compile(r"(?:\bover|\bmore\s+than|\bmehr\s+als|\büber|\bwell\s+over|\bgut)\s+$", re.IGNORECASE)
_ALMOST = re.compile(r"(?:\balmost|\bnearly|\bclose\s+to|\bfast|\bknapp|\bbeinahe|\bnahezu)\s+$", re.IGNORECASE)
_STUDY = re.compile(r"\bstud(?:y|ies|ying|ied|ium|iums|iere|ierte|iert)\b|\buniversit|\bhochschul|\bdegree|\bsemester", re.IGNORECASE)
_WORK = re.compile(r"experience|erfahrung|\bwork|arbeit|beruf|professional|tätig|\brole|\bposition|\bjob|praxis|practical|"
                   r"employ|career|laufbahn", re.IGNORECASE)
CONTEXT = 90            # characters around a number that say whether its years are years of work
TOLERANCE = 1           # months a plain "two years" may be short ("Nov 2024 – Oct 2026")


def _pattern(number_words: Mapping[str, str]) -> re.Pattern:
    words = "|".join(sorted((re.escape(w) for w, v in number_words.items() if v.isdigit()), key=len, reverse=True))
    number = rf"(?<![\w.,%])(?P<num>\d{{1,2}}|{words})(?P<plus>\+)?(?![\w%]|[.,]\d)"
    # the unit is looked ahead for, so that every number of "two teams over three years" is judged on its own
    span = rf"(?:[\s-]+{_GAP_WORD}){{0,1}}?[\s-]+(?:{_YEARS}|{_MONTHS_UNIT})\b"
    count = rf"(?:[\s-]+{_GAP_WORD}){{0,3}}?[\s-]+(?:{_ROLES}|{_EMPLOYERS}|{_DEGREES}|{_PROJECTS}|{_LANGUAGES})\b"
    return re.compile(rf"{number}(?=(?P<tail>{span}|{count}))", re.IGNORECASE)


def covered(text: str, derived: Derived, number_words: Mapping[str, str]) -> list[tuple[int, int]]:
    """(start, end) of every number in `text` that a span or a count of the Bank covers."""
    out = []
    for m in _pattern(number_words).finditer(text):
        raw = m.group("num").casefold()
        n = int(raw) if raw.isdigit() else int(number_words[raw])
        tail = m.group("tail")
        gap = re.split(r"[\s-]+", tail.strip())[:-1]
        if any(w.casefold() in number_words or w[:1].isdigit() for w in gap):
            continue                                            # another number stands nearer to the unit
        before = text[:m.start()]
        if m.group("years") or m.group("months"):
            near = text[max(0, m.start() - CONTEXT): m.end() + len(tail) + CONTEXT]
            limit = derived.months_overall if _STUDY.search(near) or not _WORK.search(near) else derived.months_work
            asked = n * 12 if m.group("years") else n
            ok = (asked < limit if _MORE.search(before)
                  else asked - 6 <= limit if _ALMOST.search(before) and m.group("years")
                  else asked <= limit + TOLERANCE)
            ok = ok and n >= 1
        else:
            unit = next(name for name in ("roles", "employers", "degrees", "projects", "foreign", "languages") if m.group(name))
            have = {"roles": derived.roles, "employers": derived.employers, "degrees": derived.degrees,
                    "projects": derived.projects, "languages": derived.languages, "foreign": derived.foreign_languages}[unit]
            if unit == "roles" and _STUDENT_ROLE.search(tail):
                have = derived.student_roles
            ok = 2 <= n <= have and not _MORE.search(before)
        if ok:
            out.append((m.start("num"), m.end("num") + (1 if m.group("plus") else 0)))
    for m, n, limit in _semesters(text, derived):
        if m.group("digits") and 1 <= n <= limit:
            out.append((m.start("digits"), m.end("mark")))
    return out


def _semesters(text: str, derived: Derived):
    """(match, the semester it names, the semesters the Bank's dates give for the degree it speaks of)."""
    for m in _SEMESTER.finditer(text):
        near = text[max(0, m.start() - CONTEXT): m.end() + CONTEXT]
        kinds = {kind for kind, pattern in (("master", _MASTER), ("bachelor", _BACHELOR)) if pattern.search(near)}
        own = [count for kind, count in derived.semesters if len(kinds) != 1 or kind in kinds]
        n = int(m.group("digits")) if m.group("digits") else _ORDINALS[m.group("word").casefold()]
        yield m, n, max(own or [count for _, count in derived.semesters], default=0)


def semesters_beyond(text: str, derived: Derived) -> list[str]:
    """The semesters a text names in words ("in my third semester") that the degree's dates do not reach."""
    return [re.sub(r"\s+", " ", m.group(0)) for m, n, limit in _semesters(text, derived) if m.group("word") and n > limit]


def mask(text: str, derived: Derived, number_words: Mapping[str, str]) -> str:
    """`text` with the covered numbers blanked (same length): what is left is what the Bank must state."""
    chars = list(text)
    for start, end in covered(text, derived, number_words):
        chars[start:end] = " " * (end - start)
    return "".join(chars)
