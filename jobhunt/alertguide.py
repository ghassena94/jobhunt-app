"""The job-alert guide of the first-run setup (step 5). JobHunt cannot create an Alert (ADR 0001): the candidate
creates them on each Platform. This gives them a link to the Platform's job search prefilled from the Profile —
"Werkstudent" and each city, and remote in the Profile's country; the same once more per Target with its search
words — where the Platform takes the search in its address, and says how to turn that search into an alert. Pure: no I/O.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Sequence
from urllib.parse import quote, urlencode

from .candidate import CandidateProfile, german_name
from .mailalerts.imap import LABEL
from .targets import Target

GERMAN_SPEAKING = {"germany": "de", "deutschland": "de", "austria": "at", "österreich": "at", "switzerland": "ch", "schweiz": "ch"}
_UMLAUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _keyword(candidate: CandidateProfile) -> str:
    return "Werkstudent" if candidate.remote_country.casefold() in GERMAN_SPEAKING else "working student"


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold().translate(_UMLAUT)).encode("ascii", "ignore").decode()      # é → e
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def _linkedin(keyword: str, place: str, remote: bool = False) -> str:
    query = {"keywords": keyword, "location": place, **({"f_WT": "2"} if remote else {})}
    return f"https://www.linkedin.com/jobs/search/?{urlencode(query)}"


def _indeed(keyword: str, place: str, country: str) -> str:
    host = f"{GERMAN_SPEAKING.get(country.casefold(), 'www')}.indeed.com"
    return f"https://{host}/jobs?{urlencode({'q': keyword, 'l': place})}"


def _stepstone(keyword: str, place: str) -> str:
    return f"https://www.stepstone.de/jobs/{_slug(keyword)}/in-{quote(_slug(german_name(place)))}"


def _searches(candidate: CandidateProfile, targets: Sequence[Target]) -> list[dict[str, str]]:
    """[{name, keyword}]: every working-student job first, then one search per Target that has search words."""
    general = _keyword(candidate)
    return [{"name": "", "keyword": general}, *({"name": t.name, "keyword": f"{general} {t.search}"} for t in targets if t.search)]


def _listed(searches: Sequence[dict[str, str]]) -> str:
    return ", ".join(f"“{s['keyword']}”" for s in searches)


def alert_guide(candidate: CandidateProfile, targets: Sequence[Target] = ()) -> dict[str, Any]:
    """{"keyword", "platforms": [{name, optional, searches: [{name, keyword, links: [{label, url}]}], how}], "gmail": [steps],
    "label", "without_search": [the names of the Targets without search words]}. A search's `name` is its Target's, "" for
    the general one."""
    keyword, country = _keyword(candidate), candidate.remote_country
    places = [p for p in candidate.places if p.strip()]

    def searches(link, remote=None, targets=targets) -> list[dict[str, Any]]:
        return [{**s, "links": [{"label": place, "url": link(s["keyword"], place)} for place in places]
                 + ([{"label": f"Remote in {country}", "url": remote(s["keyword"])}] if remote and candidate.remote else [])}
                for s in _searches(candidate, targets)]

    platforms = [
        {"name": "LinkedIn", "optional": False,
         "searches": searches(_linkedin, lambda k: _linkedin(k, country, remote=True)),
         "how": "Open a link (log in to LinkedIn), check the results, then switch on “Set alert” (the bell) above the list. "
                "Choose daily e-mails. One alert per link."},
        {"name": "Indeed", "optional": False,
         "searches": searches(lambda k, place: _indeed(k, place, country), lambda k: _indeed(f"{k} remote", country, country)),
         "how": "Open a link, then create the job alert: “Get new jobs for this search by e-mail” (or the bell), with your Gmail address."},
    ]
    if country.casefold() in ("germany", "deutschland"):
        platforms.append({"name": "StepStone", "optional": True, "searches": searches(_stepstone, targets=[t for t in targets if _slug(t.search)]),      # its address holds a-z only
                          "how": "Open a link, then “Jobagent erstellen” / “Create job alert”. Its sender info@jobagent.stepstone.de "
                                 "must be in your Gmail filter too."})
    platforms.append({"name": "Glassdoor", "optional": True,
                      "searches": [{"name": "", "keyword": keyword, "links": [{"label": "Glassdoor job search", "url": "https://www.glassdoor.de/Job/index.htm"}]}],
                      "how": f"Glassdoor takes no search in its address: search {_listed(_searches(candidate, targets))} and your city there, then switch on "
                             "“Create job alert”."})
    gmail = [
        f"In Gmail, create a label “{LABEL}”.",
        "Create a filter (search options → “Create filter”) with From: jobalerts-noreply@linkedin.com OR jobs-noreply@linkedin.com "
        "OR indeed.com OR glassdoor.com OR info@jobagent.stepstone.de — then tick “Skip the Inbox” and “Apply the label: "
        f"{LABEL}”. JobHunt opens only that label, read-only.",
        "Turn on 2-step verification in your Google account (needed for an app password).",
        "Create an app password named “JobHunt” at https://myaccount.google.com/apppasswords — 16 letters.",
        "Connect the mailbox below with your Gmail address and those 16 letters, then press Test mailbox.",
    ]
    return {"keyword": keyword, "label": LABEL, "platforms": platforms, "gmail": gmail,
            "without_search": [t.name for t in targets if not t.search]}
