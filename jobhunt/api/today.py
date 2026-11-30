"""Today routes (T36) — thin: the view is `today.today_view`."""
from __future__ import annotations

import re

from fastapi import APIRouter, Request

from ..profile import ProfileError, load_profile
from ..today import mark_best_seen, mark_seen, today_view, unsave_closed

router = APIRouter(prefix="/api")


def _view(deps) -> dict:
    known: dict[str, list[str]] = {}

    def skills(category: str) -> list[str]:
        """The skills list of the bullet bank in that category — read once per view; none when the bank can not be read."""
        if category not in known:
            try:
                known[category] = [item for group in load_profile(deps.cv_repo(), category).skill_groups for item in group.items
                                   if not re.search(r"language|sprache", group.label, re.IGNORECASE)
                                   or re.search(r"program", group.label, re.IGNORECASE)]      # "Languages: German (C1)" is no skill of a job
            except (ProfileError, OSError, ValueError):
                known[category] = []
        return known[category]

    return today_view(deps.store, deps.today(), budget=deps.budget.usage() if deps.budget is not None else None, skills=skills)


@router.get("/today")
def get_today(request: Request):
    return _view(request.app.state.deps)


@router.post("/today/seen")
def seen(request: Request):
    """The user has looked at the new leads: from now on only later ones are new."""
    deps = request.app.state.deps
    mark_seen(deps.store, deps.stamp())
    return _view(deps)


@router.post("/today/best5/seen")
def best_seen(request: Request):
    """"Seen — until next Monday" (T133): this week's best five are put away. Nothing else changes."""
    deps = request.app.state.deps
    mark_best_seen(deps.store, deps.today())
    return _view(deps)


@router.post("/today/unsave-closed")
def unsave(request: Request):
    """Remove the saved jobs that have closed or left the lists from Saved (T45). Nothing is deleted."""
    deps = request.app.state.deps
    removed = unsave_closed(deps.store, deps.today())
    return {**_view(deps), "removed": removed}
