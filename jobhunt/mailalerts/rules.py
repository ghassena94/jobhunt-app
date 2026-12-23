"""Which alert jobs JobHunt keeps, and what it reads from their titles. Pure, no I/O.

A job is kept when it is in one of the candidate's places (the Profile, Settings) or remote in its country, and its title is not a
senior / full-time / internship role that is no working-student job. The category comes from the title (keywords,
no AI).
"""
from __future__ import annotations

import re
from typing import Iterable

from ..candidate import DEFAULT_COUNTRY, CandidateProfile
from ..leads.keys import norm
from .parse import AlertJob

CATS = {
    "technical": r"\b(ai engineer|ki-engineer|engineer|engineering|developer|entwickl|software|backend|full.?stack|data engineer|machine learning|ml\b|mlops|data scien|python|platform|agent development|llm|genai|devops|cloud)",
    "hybrid": r"\b(automati|automation|n8n|workflow|enablement|product|produkt|solution|forward deployed|gtm|bi\b|business intelligence|analytics|analyst|data analy|projektmanag|project manag|operations|digitalisierung|ki|ai)\b",
    "business": r"\b(consult|beratung|berater|sap|erp|odoo|prozess|process|transformation|strategy|strategie|wirtschaftsinformatik|governance|compliance|controlling|audit|it-management)",
}
NOT_STUDENT = r"(senior|lead\b|head of|vollzeit|full.?time|praktikum(?!.*werkstudent)|internship(?!.*working student)|trainee|ausbildung|duales studium)"
STUDENT = r"werkstudent|working student"


def classify(title: str) -> str:
    t = title.casefold()
    if re.search(CATS["business"], t) and not re.search(r"(engineer|developer|entwickl)", t):
        return "business"
    for cat in ("technical", "hybrid"):
        if re.search(CATS[cat], t):
            return cat
    return "hybrid"


def is_remote(location: str, country: str = DEFAULT_COUNTRY) -> bool:
    """Remote or home office in `country`, or only the country as the place (or no place at all)."""
    return CandidateProfile(remote_country=country).remote_location(location)


def wanted(job: AlertJob, places: Iterable[str], remote: bool, country: str = DEFAULT_COUNTRY) -> bool:
    """Whether JobHunt keeps an alert job: its location fits the Profile (`CandidateProfile.fits_location`, the rule
    Today uses too: one of `places` under any spelling, as whole words, or remote in `country` when `remote`), and its
    title is no senior / full-time / internship role that is no working-student job."""
    low = job.title.casefold()
    if re.search(NOT_STUDENT, low) and not re.search(STUDENT, low):
        return False
    profile = CandidateProfile(places=tuple(p for p in places if p.strip()), remote=remote, remote_country=country)
    return profile.fits_location(job.location)


def same_job(company: str, title: str) -> str:
    """What makes two alerts one job when their sites differ: company and title."""
    return f"{norm(company)}|{norm(title)}"
