"""Read-time derivations for a lead: Freshness and scopes are never stored (DESIGN §5)."""
from __future__ import annotations

from datetime import date
from typing import Any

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


def present(lead: dict[str, Any], today: date) -> dict[str, Any]:
    """The lead as the API returns it."""
    out = {**lead, **closing(lead, today)}
    out["freshness"] = freshness(lead["posted_date"], today)
    out["scopes"] = scopes(lead)
    out["has_cv"] = lead["cv_versions"] > 0
    return out
