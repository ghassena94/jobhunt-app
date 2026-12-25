"""Read-time derivations for a lead: Freshness and scopes are never stored."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable, Sequence

from ..targets import OTHER, Target, by_key, theme_of

FRESHNESS = ("this week", "1–2 weeks", "2–4 weeks", "older", "unknown")


def freshness(posted_date: str | None, today: date) -> str:
    if not posted_date:
        return "unknown"
    age = (today - date.fromisoformat(posted_date)).days
    if age <= 7:
        return "this week"
    if age <= 14:
        return "1–2 weeks"
    if age <= 28:
        return "2–4 weeks"
    return "older"


# The windows of the Jobs list's date filter: the most days a job's Last alert may be ago. "24h" is today and yesterday
# (alerts carry a day, no hour).
SINCE = {"24h": 1, "3d": 3, "7d": 7, "14d": 14, "30d": 30}


def touched(lead: dict[str, Any]) -> bool:
    """Touched: saved, a CV made for it, an application or notes (the store's UNTOUCHED_SQL, read from a lead)."""
    return bool(lead["saved"] or lead["cv_versions"] or lead["application_status"] is not None or (lead["notes"] or "").strip())


def within(lead: dict[str, Any], since: str, today: date) -> bool:
    """Is the job's Last alert inside the window (`SINCE`, or "all")? A Touched job always is."""
    return since == "all" or touched(lead) or (today - date.fromisoformat(lead["last_alert"])).days <= SINCE[since]


def job_date(lead: dict[str, Any]) -> str | None:
    """The Job date: the day its posting says it was published, else the earliest day an alert announced it."""
    return (lead.get("posting_facts") or {}).get("posted") or lead.get("first_posted")


def scopes(lead: dict[str, Any]) -> list[str]:
    """The sidebar lists a job is in: "berlin" (on site), "remote", and "alerts" when an alert brought it."""
    out = ["remote" if lead["remote"] else "berlin"]
    if lead["came_in"] == "alert":
        out.append("alerts")
    return out


CLOSING_SOON_DAYS = 7


def wants_deadline(lead: dict[str, Any]) -> bool:
    """A job the user means to apply to: saved, or waiting as `to-apply` — and neither hidden nor applied to."""
    status = lead.get("application_status")
    return bool((lead["saved"] or status == "to-apply") and not lead["hidden"] and status in (None, "to-apply"))


def closing(lead: dict[str, Any], today: date) -> dict[str, Any]:
    """When applications close and whether that needs the user's attention.
    `closes_on`: the deadline the posting text names, else the date the site gives (`validThrough`);
    `closing_soon`: 0–7 days left on a job the user means to apply to (saved, or waiting as `to-apply`)
    and has neither hidden nor applied to."""
    facts = lead.get("posting_facts") or {}
    closes_on = facts.get("deadline") or facts.get("valid_through")
    try:
        days = (date.fromisoformat(closes_on) - today).days if closes_on else None
    except ValueError:
        closes_on, days = None, None
    return {"closes_on": closes_on, "closes_in_days": days,
            "closing_soon": bool(wants_deadline(lead) and days is not None and 0 <= days <= CLOSING_SOON_DAYS)}


_LEGAL_FORMS = {"gmbh", "ag", "se", "kg", "mbh", "ug", "kgaa", "ev", "inc", "ltd", "llc", "co", "corp", "plc", "sa", "bv"}


def company_key(name: str) -> str:
    """A company name without its legal form: "Wingtip Consulting GmbH" and "Wingtip Consulting" are one company."""
    parts = re.findall(r"[^\W_]+", re.sub(r"\(.*?\)", " ", name).casefold())
    while len(parts) > 1 and parts[-1] in _LEGAL_FORMS:
        parts.pop()
    return "".join(parts)


def job_key(lead: dict[str, Any]) -> tuple[str, str]:
    """What makes two leads the same job when they came from two sources: the company without its legal form
    and the title without its gender suffix, letters and digits only — "Siemens AG · Werkstudent (w/m/d) im Bereich
    Data Quality Management" from the Berlin list is "Siemens · Werkstudent (m/w/d) im Bereich Data Quality
    Management" from an alert. Read-time only: nothing is merged in the store."""
    from .keys import norm
    return company_key(lead["company"]), norm(lead["title"])


def applied_companies(applications: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """company key → the applications already sent there (anything beyond `to-apply`), newest first."""
    out: dict[str, list[dict[str, Any]]] = {}
    for app in applications:
        if app["status"] != "to-apply":
            out.setdefault(company_key(app["company"]), []).append(
                {"lead_id": app["lead_id"], "title": app["title"], "status": app["status"], "applied_on": app["applied_on"]})
    for sent in out.values():
        sent.sort(key=lambda a: a["applied_on"] or "", reverse=True)
    return out


RUN_STATE = {"queued": "queued", "running": "running", "done": "ready", "failed": "failed"}


def row_run(run: dict[str, Any] | None) -> dict[str, Any] | None:
    """The job's latest CV run as its row in the Jobs list shows it: `state` queued / running / ready / failed,
    `code` and `reason` (its first line) of why it failed, `n` the number of the version it made, `posting` whether the CV was made from the Posting (False: from the
    title only; None: not known yet)."""
    if run is None:
        return None
    reason = (run["error"] or "").strip().split("\n", 1)[0].strip() or None if run["status"] == "failed" else None
    return {"id": run["id"], "state": RUN_STATE.get(run["status"], run["status"]), "version_id": run["version_id"],
            "n": run["n"], "code": run["code"] if run["status"] == "failed" else None, "reason": reason,
            "posting": None if run["posting"] is None else bool(run["posting"])}


def in_progress(lead: dict[str, Any]) -> bool:
    """In progress: worked on — a CV version or a cover letter — but neither applied to (no status beyond `to-apply`)
    nor archived."""
    return bool((lead["cv_versions"] or lead.get("letter_at")) and not lead["hidden"]
                and lead["application_status"] in (None, "to-apply"))


# The job page tab where each next step is done.
STEP_TAB = {"Make the CV": "cv", "Write the cover letter": "letter", "Download and send, then Mark applied": "activity"}


def next_step(lead: dict[str, Any]) -> str | None:
    """The one thing left to do on a job in progress."""
    if not in_progress(lead):
        return None
    if not lead["cv_versions"]:
        return "Make the CV"
    if not lead.get("letter_at"):
        return "Write the cover letter"
    return "Download and send, then Mark applied"


def present(lead: dict[str, Any], today: date, applied: dict[str, list[dict[str, Any]]] | None = None,
            targets: Sequence[Target] | None = None) -> dict[str, Any]:
    """The lead as the API returns it. `applied` (`applied_companies`): when given, `also_applied` is
    the newest application to *another* job of the same company — the user should know before
    applying twice. `targets`: when given, the Job stands in one of them or in `OTHER`, and has its `theme`."""
    out = {**lead, **closing(lead, today)}
    if targets is not None:
        target = by_key(targets, lead["category"])
        out["category"], out["theme"] = target.key if target else OTHER, theme_of(lead["title"], target)
    out["freshness"] = freshness(lead.get("newest_posted") or lead["posted_date"], today)   # a repost is fresh again
    out["scopes"] = scopes(lead)
    out["job_date"] = job_date(lead)
    out["touched"] = touched(lead)
    out["alert_age"] = (today - date.fromisoformat(lead["last_alert"])).days     # days since its Last alert
    out["has_cv"] = lead["cv_versions"] > 0
    out["cv_run"] = row_run(lead.get("cv_run"))
    out["has_letter"] = bool(lead.get("letter_at"))
    out["last_work_at"] = max((at for at in (lead.get("cv_at"), lead.get("letter_at")) if at), default=None)   # newest CV or letter
    out["in_progress"] = in_progress(lead)
    out["next_step"] = next_step(lead)
    out["also_applied"] = next((a for a in (applied or {}).get(company_key(lead["company"]), []) if a["lead_id"] != lead["id"]), None)
    return out


def counts(leads: Iterable[dict[str, Any]]) -> dict[str, int]:
    """How many jobs each sidebar entry holds: all (not archived), from alerts, saved, in progress, applied to, archived."""
    leads = list(leads)
    working = [lead for lead in leads if not lead["hidden"]]
    return {"all": len(working), "alerts": sum(lead["came_in"] == "alert" for lead in working),
            "saved": sum(bool(lead["saved"]) for lead in working),
            "in_progress": sum(in_progress(lead) for lead in working),
            "applied": sum(lead["application_status"] not in (None, "to-apply") for lead in leads),
            "archived": len(leads) - len(working)}


def shown(store, lead: dict[str, Any], today: date, targets: Sequence[Target] = ()) -> dict[str, Any]:
    """`present` for one lead a route returns."""
    return present(lead, today, applied_companies(store.list_applications()), targets)
