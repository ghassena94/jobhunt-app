"""The candidate's **Profile** (GLOSSARY): where they look for a working-student job, how many hours a week they can
work, and the languages they work in — set in Settings, read by the AI prompts, the alert filter and Today.

Not the bullet bank's `profile.Profile` (what the CV says): this is what the candidate looks for. The role is always
a working-student job for now. Pure: no I/O.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable

DEFAULT_PLACES = ()                     # a new candidate names their own; until then every job is kept
DEFAULT_COUNTRY = "Germany"
DEFAULT_MAX_HOURS = 20                  # what a working student may work during the semester in Germany
DEFAULT_LANGUAGES = ("German", "English")
DEFAULT_LEVEL = "Master"                # Bachelor or Master: what the AI prompts call the candidate
MAX_HOURS_LIMIT = 20

# How a location names a country, so "Deutschland" is Germany too (written as `_fold` writes them).
# "deutschlandweit" and "bundesweit" are Germany's own words: they count for Germany only.
_COUNTRY_NAMES = {
    "germany": ("germany", "deutschland", "deutschlandweit", "bundesweit"),
    "austria": ("austria", "oesterreich", "osterreich", "oesterreichweit"),
    "switzerland": ("switzerland", "schweiz", "suisse", "svizzera"),
    "netherlands": ("netherlands", "nederland", "niederlande"),
    "france": ("france", "frankreich"),
    "poland": ("poland", "polen", "polska"),
    "spain": ("spain", "spanien", "espana"),
    "italy": ("italy", "italien", "italia"),
    "united kingdom": ("united kingdom", "uk", "england", "grossbritannien"),
    "luxembourg": ("luxembourg", "luxemburg"),
}
_COUNTRY_OF = {name: country for country, names in _COUNTRY_NAMES.items() for name in names}
# A city (or region) under its other names — English, German, then local ones. Each is also matched in the other two ways
# job sites write umlauts: "München", "Muenchen", "Munchen".
_CITY_NAMES = (
    ("munich", "münchen"), ("cologne", "köln"), ("nuremberg", "nürnberg"), ("vienna", "wien"),
    ("zurich", "zürich"), ("hanover", "hannover"), ("brunswick", "braunschweig"), ("geneva", "genf", "geneve"),
    ("prague", "prag", "praha"), ("warsaw", "warschau", "warszawa"), ("copenhagen", "kopenhagen"),
    ("the hague", "den haag"), ("lucerne", "luzern"), ("milan", "mailand", "milano"), ("rome", "rom", "roma"),
    ("brussels", "brüssel", "bruxelles"), ("lisbon", "lissabon", "lisboa"),
    ("hesse", "hessen"), ("bavaria", "bayern"), ("saxony", "sachsen"), ("lower saxony", "niedersachsen"),
    ("north rhine-westphalia", "nordrhein-westfalen", "nrw"),
)
_REMOTE_WORDS = re.compile(r"\bremote\b|\bhome[\s-]?office\b|\bortsunabhaengig\b|\bmobiles\s+arbeiten\b")
_NOT_REMOTE = re.compile(r"\b(?:no|not|kein\w*|ohne|without)\s+(?:\w+\s+)?(?:remote|home[\s-]?office)", re.IGNORECASE)


def _fold(text: str, umlaut: str = "e") -> str:
    """Lower case, accents dropped, umlauts written out ("München" → "muenchen"), or with `umlaut=""` only their dots
    dropped ("munchen"): job sites write a city all three ways."""
    text = (text or "").casefold().replace("ß", "ss")
    for vowel, plain in (("ä", "a"), ("ö", "o"), ("ü", "u")):
        text = text.replace(vowel, plain + umlaut)
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _both(name: str) -> set[str]:
    return {_fold(name.strip()), _fold(name.strip(), "")}


_OTHER_NAMES = {spelling: set().union(*map(_both, names)) for names in _CITY_NAMES for name in names for spelling in _both(name)}


def german_name(place: str) -> str:
    """The German name of a city the table knows ("Munich" → "münchen"), else the place as it is: StepStone's
    addresses use it."""
    return next((names[1] for names in _CITY_NAMES if _both(place) & set().union(*map(_both, names))), place)


def _spellings(place: str) -> set[str]:
    """Every way a location may write the place: "Munich" → munich, muenchen, munchen."""
    names = _both(place)
    return names.union(*(_OTHER_NAMES.get(name, set()) for name in names)) - {""}


def _names(folded: str, name: str) -> bool:
    """Does the (folded) location name `name` as whole words? "essen" is not in "hessen", "ulm" not in "ulmer"."""
    return re.search(rf"(?<![^\W_]){re.escape(name)}(?![^\W_])", folded) is not None


def _countries(folded: str) -> set[str]:
    """The countries a (folded) location names."""
    return {country for name, country in _COUNTRY_OF.items() if _names(folded, name)}


def _joined(items: Iterable[str], last: str) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {last} {items[-1]}" if items else ""


@dataclass(frozen=True)
class CandidateProfile:
    places: tuple[str, ...] = DEFAULT_PLACES
    remote: bool = False                      # remote jobs in `remote_country` count too
    remote_country: str = DEFAULT_COUNTRY
    max_hours: int = DEFAULT_MAX_HOURS
    languages: tuple[str, ...] = DEFAULT_LANGUAGES
    student_level: str = DEFAULT_LEVEL

    @classmethod
    def of(cls, config: Any) -> "CandidateProfile":
        """The Profile of a `config.Config` (its defaults when there is none)."""
        if config is None:
            return cls()
        return cls(places=tuple(config.alert_places), remote=config.alert_remote, remote_country=config.remote_country,
                   max_hours=config.max_hours, languages=tuple(config.languages), student_level=config.student_level)

    # ---- in words, for the prompts and the pages ----------------------------------------------------------------

    def where(self) -> str:
        """"in Berlin, Potsdam or Teltow, or remote in Germany"."""
        places = f"in {_joined(self.places, 'or')}" if self.places else ""
        remote = f"remote in {self.remote_country}" if self.remote else ""
        return f"{places}, or {remote}" if places and remote else places or remote or "anywhere"

    def languages_text(self) -> str:
        return _joined(self.languages, "and")

    def student(self) -> str:
        """"a Master student" / "a Bachelor student", for the prompts."""
        return f"a {self.student_level} student"

    def in_prompt(self, system: str) -> str:
        """A prompt written for "a Master student", said of this candidate."""
        return system.replace("a Master student", self.student())

    def looking_for(self) -> str:
        """The sentence the AI prompts start from."""
        text = (f"The candidate is {self.student()} looking for a working-student job (at most {self.max_hours} hours per "
                f"week during the semester) {self.where()}.")
        return text + (f" They work in {self.languages_text()}." if self.languages else "")

    def applying(self) -> str:
        """The sentence the cover letter's prompt starts from. What the letter may state about hours stays the
        application facts' (Settings) — this only says what the candidate looks for."""
        text = (f"The candidate is {self.student()} applying for a working-student job; they look for one {self.where()}, "
                f"at most {self.max_hours} hours per week.")
        return text + (f" They work in {self.languages_text()}." if self.languages else "")

    def view(self) -> dict[str, Any]:
        return {"places": list(self.places), "remote": self.remote, "remote_country": self.remote_country,
                "max_hours": self.max_hours, "languages": list(self.languages), "where": self.where(),
                "student_level": self.student_level}

    # ---- which jobs fit ------------------------------------------------------------------------------------------

    def place_in(self, location: str) -> str | None:
        """The first of the places the location names — under any of its spellings ("Munich" in "München, Bayern"),
        as whole words — None when it names none."""
        folds = (_fold(location), _fold(location, ""))
        return next((p for p in self.places if p.strip() and any(_names(f, n) for n in _spellings(p) for f in folds)), None)

    def country_names(self) -> tuple[str, ...]:
        country = _fold(self.remote_country.strip())
        return _COUNTRY_NAMES.get(_COUNTRY_OF.get(country, country), (country,))

    def _country(self) -> str:
        country = _fold(self.remote_country.strip())
        return _COUNTRY_OF.get(country, country)

    def _elsewhere(self, folded: str) -> bool:
        """Does the location name another country and not the Profile's?"""
        named = _countries(folded)
        return bool(named) and self._country() not in named

    def remote_location(self, location: str) -> bool:
        """Does a location say the job is remote in the Profile's country? "Remote" or "Homeoffice" naming no other
        country, or only the country itself ("Deutschland", "deutschlandweit" — for Germany only). Not a location
        that says it is not remote. No location at all counts too: an alert that names none."""
        if _NOT_REMOTE.search(location or ""):
            return False
        low = _fold(location)
        if self._elsewhere(low):
            return False                                          # "Remote, Netherlands" for a Profile in Germany
        bare = re.sub(r"[\W_]+", " ", low).strip()
        return bare == "" or bare in self.country_names() or _REMOTE_WORDS.search(low) is not None

    def fits_location(self, location: str, scopes: Iterable[str] = ()) -> bool:
        """The one place rule, for the alert filter and Today: the job is in one of the places, or — when remote jobs
        count — remote in the Profile's country (its location says so, or the job's "remote" list does). No places
        and no remote: anywhere, as the Profile says."""
        if not self.places and not self.remote:
            return True
        if self.place_in(location):
            return True
        if not self.remote or _NOT_REMOTE.search(location or ""):
            return False
        if "remote" in tuple(scopes or ()) and not self._elsewhere(_fold(location)):
            return True
        return self.remote_location(location)

    def too_many_hours(self) -> str:
        """A regex alternative of the weekly hours above `max_hours` (up to 49) a title may name."""
        return "|".join(str(n) for n in range(49, self.max_hours, -1))
