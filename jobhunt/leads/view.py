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


def present(lead: dict[str, Any], today: date) -> dict[str, Any]:
    """The lead as the API returns it."""
    out = dict(lead)
    out["freshness"] = freshness(lead["posted_date"], today)
    out["scopes"] = scopes(lead)
    out["has_cv"] = lead["cv_versions"] > 0
    return out
