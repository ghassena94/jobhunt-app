"""The job-alert guide of the first-run setup (step 5). JobHunt cannot create an Alert (ADR 0001): the candidate
creates them on each Platform. This gives them a link to the Platform's job search prefilled from the Profile —
"Werkstudent" and each city, and remote in the Profile's country — where the Platform takes the search in its address,
and says how to turn that search into an alert. Pure: no I/O.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote, urlencode

from .candidate import CandidateProfile, german_name
from .mailalerts.imap import LABEL

GERMAN_SPEAKING = {"germany": "de", "deutschland": "de", "austria": "at", "österreich": "at", "switzerland": "ch", "schweiz": "ch"}
_UMLAUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _keyword(candidate: CandidateProfile) -> str:
    return "Werkstudent" if candidate.remote_country.casefold() in GERMAN_SPEAKING else "working student"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold().translate(_UMLAUT)).strip("-")


def _linkedin(keyword: str, place: str, remote: bool = False) -> str:
    query = {"keywords": keyword, "location": place, **({"f_WT": "2"} if remote else {})}
    return f"https://www.linkedin.com/jobs/search/?{urlencode(query)}"


def _indeed(keyword: str, place: str, country: str) -> str:
    host = f"{GERMAN_SPEAKING.get(country.casefold(), 'www')}.indeed.com"
    return f"https://{host}/jobs?{urlencode({'q': keyword, 'l': place})}"


def _stepstone(place: str) -> str:
    return f"https://www.stepstone.de/jobs/werkstudent/in-{quote(_slug(german_name(place)))}"


def alert_guide(candidate: CandidateProfile) -> dict[str, Any]:
    """{"keyword", "platforms": [{name, optional, links: [{label, url}], how}], "gmail": [steps], "label"}."""
    keyword, country = _keyword(candidate), candidate.remote_country
    places = [p for p in candidate.places if p.strip()]
    linkedin = [{"label": place, "url": _linkedin(keyword, place)} for place in places]
    indeed = [{"label": place, "url": _indeed(keyword, place, country)} for place in places]
    if candidate.remote:
        linkedin.append({"label": f"Remote in {country}", "url": _linkedin(keyword, country, remote=True)})
        indeed.append({"label": f"Remote in {country}", "url": _indeed(f"{keyword} remote", country, country)})
    platforms = [
        {"name": "LinkedIn", "optional": False, "links": linkedin,
         "how": "Open a link (log in to LinkedIn), check the results, then switch on “Set alert” (the bell) above the list. "
                "Choose daily e-mails. One alert per city."},
        {"name": "Indeed", "optional": False, "links": indeed,
         "how": "Open a link, then create the job alert: “Get new jobs for this search by e-mail” (or the bell), with your Gmail address."},
    ]
    if country.casefold() in ("germany", "deutschland"):
        platforms.append({"name": "StepStone", "optional": True, "links": [{"label": place, "url": _stepstone(place)} for place in places],
                          "how": "Open a link, then “Jobagent erstellen” / “Create job alert”. Its sender info@jobagent.stepstone.de "
                                 "must be in your Gmail filter too."})
    platforms.append({"name": "Glassdoor", "optional": True, "links": [{"label": "Glassdoor job search", "url": "https://www.glassdoor.de/Job/index.htm"}],
                      "how": f"Glassdoor takes no search in its address: search “{keyword}” and your city there, then switch on "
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
    return {"keyword": keyword, "label": LABEL, "platforms": platforms, "gmail": gmail}
