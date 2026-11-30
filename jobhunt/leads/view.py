"""Read-time derivations for a lead: Freshness and scopes are never stored (DESIGN §5)."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable

FRESHNESS = ("this week", "1–2 weeks", "2–4 weeks", "older", "unknown")
FIT_RANK = {"high": 0, "med-high": 1, "med": 2, "med-low": 3, "low": 4}      # the lists' fit label, best first; unknown → 5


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


def scopes(lead: dict[str, Any]) -> list[str]:
    lists = {o["list"] for o in lead["origins"]}
    out = []
    if lists and lists <= {"tracker"}:        # known only from tracker.md: an application, not a listed job
        return out
    if lists & {"berlin", "app"} or not lead["remote"]:
        out.append("berlin")
    if lead["remote"]:
        out.append("remote")
    if "alerts" in lists:
        out.append("alerts")
    return out


CLOSING_SOON_DAYS = 7


def wants_deadline(lead: dict[str, Any]) -> bool:
    """A job the user means to apply to: saved, or waiting as `to-apply` — and neither hidden nor applied to."""
    status = lead.get("application_status")
    return bool((lead["saved"] or status == "to-apply") and not lead["hidden"] and status in (None, "to-apply"))


def closing(lead: dict[str, Any], today: date) -> dict[str, Any]:
    """When applications close and whether that needs the user's attention (T31).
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
    """What makes two leads the same job when they came from two sources (T153): the company without its legal form
    and the title without its gender suffix, letters and digits only — "Siemens AG · Werkstudent (w/m/d) im Bereich
    Data Quality Management" from the Berlin list is "Siemens · Werkstudent (m/w/d) im Bereich Data Quality
    Management" from an alert. Read-time only: nothing is merged in the store."""
    from .markdown import norm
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


def present(lead: dict[str, Any], today: date, applied: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """The lead as the API returns it. `applied` (`applied_companies`): when given, `also_applied` is
    the newest application to *another* job of the same company (T39) — the user should know before
    applying twice."""
    out = {**lead, **closing(lead, today)}
    out["freshness"] = freshness(lead.get("newest_posted") or lead["posted_date"], today)   # a repost is fresh again (T42)
    out["scopes"] = scopes(lead)
    out["has_cv"] = lead["cv_versions"] > 0
    out["also_applied"] = next((a for a in (applied or {}).get(company_key(lead["company"]), []) if a["lead_id"] != lead["id"]), None)
    return out


def counts(leads: Iterable[dict[str, Any]]) -> dict[str, int]:
    """How many leads each sidebar entry holds: all, per scope, saved, applied to."""
    leads = list(leads)
    out = {"all": len(leads)}
    for scope in ("berlin", "remote", "alerts"):
        out[scope] = sum(scope in scopes(lead) for lead in leads)
    out["saved"] = sum(bool(lead["saved"]) for lead in leads)
    out["applied"] = sum(lead["application_status"] not in (None, "to-apply") for lead in leads)
    return out


def shown(store, lead: dict[str, Any], today: date) -> dict[str, Any]:
    """`present` for one lead a route returns."""
    return present(lead, today, applied_companies(store.list_applications()))
