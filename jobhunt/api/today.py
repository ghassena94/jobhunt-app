"""Today routes (T36) — thin: the view is `today.today_view`."""
from __future__ import annotations

import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..cv.shortlist import NothingToPrepare, QueueBusy
from ..errors import ApiError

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

    return today_view(deps.store, deps.today(), budget=deps.budget.usage() if deps.budget is not None else None, skills=skills,
                      weekly_goal=deps.config.load().weekly_goal if deps.config is not None else 0)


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


@router.post("/today/best5/prepare", status_code=202)
def best_prepare(request: Request):
    """"Prepare all five" (T140): this week's best five — as the server computes them now, never a list the page
    sends — go into the pack queue (T38): each is saved, then its CV, cover letter and answers are made one after
    another. This click is what spends the AI requests; the daily budget pauses the queue as for any other."""
    deps = request.app.state.deps
    five = [i["lead_id"] for s in _view(deps)["sections"] if s["key"] == "best5" for i in s["items"]]
    if not five:
        raise ApiError(409, "nothing_to_prepare", "There is no best five to prepare right now.")
    shortlist = request.app.state.shortlist
    if shortlist.view()["status"] in ("running", "paused"):
        raise ApiError(409, "queue_busy", "Your shortlist is already being prepared (or waiting for you to resume it) — wait for it or cancel it.")
    for lead_id in five:                                        # the queue prepares saved jobs: these are yours now
        deps.store.set_lead_flags(lead_id, saved=True)
    try:
        queue = shortlist.start(lead_ids=five)
    except QueueBusy:
        raise ApiError(409, "queue_busy", "Your shortlist is already being prepared — wait for it or cancel it.") from None
    except NothingToPrepare:
        raise ApiError(409, "nothing_to_prepare", "These jobs have their documents already.") from None
    return JSONResponse({"queue": queue, **_view(deps)}, status_code=202)


@router.post("/today/unsave-closed")
def unsave(request: Request):
    """Remove the saved jobs that have closed or left the lists from Saved (T45). Nothing is deleted."""
    deps = request.app.state.deps
    removed = unsave_closed(deps.store, deps.today())
    return {**_view(deps), "removed": removed}
