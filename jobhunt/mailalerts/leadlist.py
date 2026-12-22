"""The alerts list of the CV repo (T191): `alerts/seen.json` (every job ever read from an alert, by key) and the
table `application_cvs/job_leads_alerts.md` the lead import reads. Same format as the repo's own `alerts/ingest.py`
(which wrote LinkedIn alerts only), so both can keep the list. Pure apart from `load_seen` / `write`.

Rules kept from ingest.py: only Berlin-area and remote (Germany) jobs; a senior / full-time / internship title that
is no working-student job is skipped; fit and category come from the title (keywords, no AI).
New: one job sent by two sites (same company and title) is one row with both links.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from ..leads.markdown import norm
from .parse import LABEL, AlertJob

LIST_FILE = "job_leads_alerts.md"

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


def where(location: str) -> str:
    l = location.casefold()
    if any(city in l for city in ("berlin", "potsdam", "teltow")):
        return "berlin"
    if "remote" in l or "homeoffice" in l or l.strip() in ("deutschland", "germany", ""):
        return "remote"
    return "other"


def bucket(day: date, today: date) -> str:
    age = (today - day).days
    return "🟢 this week" if age <= 7 else "🟡 1–2 weeks" if age <= 14 else "🟠 2–4 weeks" if age <= 31 else "🔴 older"


def load_seen(repo: Path) -> dict:
    try:
        seen = json.loads((repo / "alerts" / "seen.json").read_text(encoding="utf-8"))
        return seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        return {}


def same_job(company: str, title: str) -> str:
    """What makes two alerts one job when their sites differ: company and title."""
    return f"{norm(company)}|{norm(title)}"


def _same_job(seen: dict) -> dict[str, str]:
    return {same_job(r.get("company", ""), r.get("title", "")): key for key, r in seen.items()}


def wanted(job: AlertJob) -> str | None:
    """The scope ("berlin" / "remote") of a job the list keeps — None for another city, or a senior / full-time /
    internship title that is no working-student job."""
    low = job.title.casefold()
    if re.search(NOT_STUDENT, low) and not re.search(STUDENT, low):
        return None
    scope = where(job.location)
    return None if scope == "other" else scope


def merge(seen: dict, jobs: list[tuple[AlertJob, date]]) -> tuple[dict, list[str]]:
    """`seen` with the jobs of the e-mails added (`jobs`: each with the day of its e-mail) → (the new seen, the keys
    of the jobs that are new). A job already there by key is left as it is; one with the same company and title
    from another site gets that site's link added to the row it already has."""
    seen = {key: dict(row) for key, row in seen.items()}
    same = _same_job(seen)
    new: list[str] = []
    for job, day in sorted(jobs, key=lambda j: j[1], reverse=True):
        if not job.key or not job.url or job.key in seen:      # no key: a card whose link was never resolved
            continue
        scope = wanted(job)
        if scope is None:
            continue
        twin = same.get(same_job(job.company, job.title))
        if twin and twin in seen:
            links = seen[twin].setdefault("links", [])
            if not any(l[1] == job.url for l in links):
                links.append([LABEL[job.source], job.url])
            continue
        seen[job.key] = {"title": job.title, "company": job.company, "location": job.location, "url": job.url, "key": job.key,
                         "date": day.isoformat(), "scope": scope, "category": classify(job.title), "fit": fit(job.title),
                         "platform": LABEL[job.source]}
        same[same_job(job.company, job.title)] = job.key
        new.append(job.key)
    return seen, new


def _cell(text: str) -> str:
    return str(text or "").replace("|", "/").replace("[", "(").replace("]", ")").replace("\n", " ")


def _complete(row: dict) -> dict:
    """A row of seen.json with every field the table needs — older or hand-made rows may lack some."""
    r = dict(row)
    try:
        r["date"] = date.fromisoformat(str(r.get("date") or "")).isoformat()
    except ValueError:
        r["date"] = ""
    r.setdefault("company", "")
    r["category"] = r.get("category") if r.get("category") in CATS else classify(r["title"])
    r["fit"] = r.get("fit") if r.get("fit") in ("high", "med", "low") else fit(r["title"])
    r.setdefault("scope", "berlin" if where(r.get("location", "")) == "berlin" else "remote")
    return r


def render(seen: dict, today: date, new: int) -> str:
    rank = {"high": 0, "med": 1, "low": 2}
    old = (today - timedelta(days=60)).isoformat()
    rows = [_complete(r) for r in seen.values() if r.get("title") and r.get("url")]
    rows.sort(key=lambda r: (not r["date"] or r["date"] < old, -int(r["date"].replace("-", "") or 0), rank.get(r["fit"], 2)))
    md = ["# Job leads from email alerts", "",
          f"Imported from job-alert emails (LinkedIn, Indeed, Glassdoor, StepStone). Last update **{today.isoformat()}** · {len(rows)} jobs · {new} new in this run.", "",
          "- Same labels as the other lists. **Fit here is keyword-based** (from the title only) — open the posting before applying.",
          "- `in lists` = the job was also in the hand-kept lists `job_leads.md` / `job_leads_remote.md` (no longer read by JobHunt).",
          "- Only Berlin-area and remote (Germany) roles are kept; other cities are skipped.", ""]
    n = 0
    for cat, heading in (("technical", "Technical"), ("hybrid", "Hybrid"), ("business", "Business / Information Systems")):
        part = [r for r in rows if r.get("category") == cat]
        md += [f"## {heading} ({len(part)})", "",
               "| # | Posted | Date | Fit | Where | Company | Role | Location | Status | Platforms |", "|---|---|---|---|---|---|---|---|---|---|"]
        for r in part:
            n += 1
            place = ("📍 Berlin" if r.get("scope") == "berlin" else "🏠 remote") + (" · in lists" if r.get("also") else "")
            links = [[r.get("platform") or "LinkedIn alert", r["url"]], *r.get("links", [])]
            platforms = " · ".join(f"[{_cell(name)}]({url})" for name, url in links)
            posted = bucket(date.fromisoformat(r["date"]), today) if r["date"] else "—"
            md.append(f"| {n} | {posted} | {r['date'] or '—'} | {r['fit']} | {place} | "
                      f"{_cell(r['company'])} | [{_cell(r['title'])}]({r['url']}) | {_cell(r.get('location', ''))} | listed | {platforms} |")
        md.append("")
    return "\n".join(md)


def write(repo: Path, seen: dict, today: date, new: int) -> None:
    """seen.json and the table, each through a temporary file (a crash never leaves half a file)."""
    for path, text in ((repo / "alerts" / "seen.json", json.dumps(seen, ensure_ascii=False, indent=1)),
                       (repo / "application_cvs" / LIST_FILE, render(seen, today, new))):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
