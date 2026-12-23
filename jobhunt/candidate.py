"""The candidate's **Profile** (GLOSSARY): where they look for a working-student job, how many hours a week they can
work, and the languages they work in — set in Settings, read by the AI prompts, the alert filter and Today.

Not the bullet bank's `profile.Profile` (what the CV says): this is what the candidate looks for. The role is always
a working-student job for now. Pure: no I/O.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

DEFAULT_PLACES = ("Berlin", "Potsdam", "Teltow")
DEFAULT_COUNTRY = "Germany"
DEFAULT_MAX_HOURS = 20                  # what a working student may work during the semester in Germany
DEFAULT_LANGUAGES = ("German", "English")
MAX_HOURS_LIMIT = 20

# How a location names a country, so "Deutschland" is Germany too.
_COUNTRY_NAMES = {
    "germany": ("germany", "deutschland"),
    "austria": ("austria", "österreich", "oesterreich"),
    "switzerland": ("switzerland", "schweiz", "suisse", "svizzera"),
    "netherlands": ("netherlands", "nederland", "niederlande"),
}
_REMOTE_WORDS = re.compile(r"\bremote\b|\bhome[\s-]?office\b|\bortsunabhängig\b|\bmobiles\s+arbeiten\b|\bdeutschlandweit\b",
                           re.IGNORECASE)
_NOT_REMOTE = re.compile(r"\b(?:no|not|kein\w*|ohne|without)\s+(?:\w+\s+)?(?:remote|home[\s-]?office)", re.IGNORECASE)


def _words(place: str) -> re.Pattern:
    return re.compile(rf"(?<![^\W\d_]){re.escape(place.strip())}(?![^\W\d_])", re.IGNORECASE)


def _joined(items: Iterable[str], last: str) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {last} {items[-1]}" if items else ""


@dataclass(frozen=True)
class CandidateProfile:
    places: tuple[str, ...] = DEFAULT_PLACES
    remote: bool = True                       # remote jobs in `remote_country` count too
    remote_country: str = DEFAULT_COUNTRY
    max_hours: int = DEFAULT_MAX_HOURS
    languages: tuple[str, ...] = DEFAULT_LANGUAGES

    @classmethod
    def of(cls, config: Any) -> "CandidateProfile":
        """The Profile of a `config.Config` (its defaults when there is none)."""
        if config is None:
            return cls()
        return cls(places=tuple(config.alert_places), remote=config.alert_remote, remote_country=config.remote_country,
                   max_hours=config.max_hours, languages=tuple(config.languages))

    # ---- in words, for the prompts and the pages ----------------------------------------------------------------

    def where(self) -> str:
        """"in Berlin, Potsdam or Teltow, or remote in Germany"."""
        places = f"in {_joined(self.places, 'or')}" if self.places else ""
        remote = f"remote in {self.remote_country}" if self.remote else ""
        return f"{places}, or {remote}" if places and remote else places or remote or "anywhere"

    def languages_text(self) -> str:
        return _joined(self.languages, "and")

    def looking_for(self) -> str:
        """The sentence the AI prompts start from."""
        text = (f"The candidate is a Master student looking for a working-student job (at most {self.max_hours} hours per "
                f"week during the semester) {self.where()}.")
        return text + (f" They work in {self.languages_text()}." if self.languages else "")

    def applying(self) -> str:
        """The sentence the cover letter's prompt starts from. What the letter may state about hours stays the
        application facts' (Settings) — this only says what the candidate looks for."""
        text = (f"The candidate is a Master student applying for a working-student job; they look for one {self.where()}, "
                f"at most {self.max_hours} hours per week.")
        return text + (f" They work in {self.languages_text()}." if self.languages else "")

    def view(self) -> dict[str, Any]:
        return {"places": list(self.places), "remote": self.remote, "remote_country": self.remote_country,
                "max_hours": self.max_hours, "languages": list(self.languages), "where": self.where()}

    # ---- which jobs fit ------------------------------------------------------------------------------------------

    def place_in(self, location: str) -> str | None:
        """The first of the places the location names (whole words, any case) — None when it names none."""
        return next((p for p in self.places if p.strip() and _words(p).search(location or "")), None)

    def country_names(self) -> tuple[str, ...]:
        country = self.remote_country.strip().casefold()
        return _COUNTRY_NAMES.get(country, (country,))

    def remote_location(self, location: str) -> bool:
        """Does an alert's location say the job is remote in the country? (No location at all counts, as before.)"""
        low = (location or "").casefold().strip()
        return "remote" in low or "homeoffice" in low or low in ("", *self.country_names())

    def fits_location(self, location: str, scopes: Iterable[str] = ()) -> bool:
        """For Today: the job is in one of the places, or remote (the job's "remote" list or its location says so)
        — unless the location says it is not remote."""
        if self.place_in(location):
            return True
        if not self.remote or _NOT_REMOTE.search(location or ""):
            return False
        return bool(_REMOTE_WORDS.search(location or "") or "remote" in tuple(scopes or ()))

    def too_many_hours(self) -> str:
        """A regex alternative of the weekly hours above `max_hours` (up to 49) a title may name."""
        return "|".join(str(n) for n in range(49, self.max_hours, -1))
