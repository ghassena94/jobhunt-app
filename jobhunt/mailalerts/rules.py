"""Which alert jobs JobHunt keeps, and what it reads from their titles. Pure, no I/O.

A job is kept when it is in one of the candidate's places (Settings) or remote in Germany, and its title is not a
senior / full-time / internship role that is no working-student job. Category and fit come from the title
(keywords, no AI).
"""
from __future__ import annotations

import re
from typing import Iterable

from ..leads.keys import norm
from .parse import AlertJob

CATS = {
    "technical": r"\b(ai engineer|ki-engineer|engineer|engineering|developer|entwickl|software|backend|full.?stack|data engineer|machine learning|ml\b|mlops|data scien|python|platform|agent development|llm|genai|devops|cloud)",
    "hybrid": r"\b(automati|automation|n8n|workflow|enablement|product|produkt|solution|forward deployed|gtm|bi\b|business intelligence|analytics|analyst|data analy|projektmanag|project manag|operations|digitalisierung|ki|ai)\b",
    "business": r"\b(consult|beratung|berater|sap|erp|odoo|prozess|process|transformation|strategy|strategie|wirtschaftsinformatik|governance|compliance|controlling|audit|it-management)",
}
HIGH = r"(\bki\b|\bai\b|\bki-|-ki\b|\bagent|\bllm|genai|automati|\bn8n\b|\bodoo\b|\berp\b|data quality|datenqualit|wirtschaftsinformatik|\benablement\b|forward deployed|künstliche intelligenz|machine learning)"
OFFDOMAIN = r"(marketing|sales|vertrieb|recruit|hr-|human resources|social media|content|grafik|design|buchhaltung|accounting|finance|kundenservice|customer service|tutor|nachhilfe|lager|logistik(?!.*daten)|einkauf|steuer)"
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


def fit(title: str) -> str:
    t = title.casefold()
    if re.search(OFFDOMAIN, t) and not re.search(HIGH, t):
        return "low"
    if re.search(HIGH, t):
        return "high"
    if re.search("|".join(CATS.values()), t):
        return "med"
    return "low"


def is_remote(location: str) -> bool:
    l = location.casefold()
    return "remote" in l or "homeoffice" in l or l.strip() in ("deutschland", "germany", "")


def wanted(job: AlertJob, places: Iterable[str], remote: bool) -> bool:
    """Whether JobHunt keeps an alert job: in one of `places`, or remote (Germany) when `remote`, and no title of a
    senior / full-time / internship role that is no working-student job."""
    low = job.title.casefold()
    if re.search(NOT_STUDENT, low) and not re.search(STUDENT, low):
        return False
    location = job.location.casefold()
    if any(p.casefold() in location for p in places if p.strip()):
        return True
    return remote and is_remote(job.location)


def same_job(company: str, title: str) -> str:
    """What makes two alerts one job when their sites differ: company and title."""
    return f"{norm(company)}|{norm(title)}"
