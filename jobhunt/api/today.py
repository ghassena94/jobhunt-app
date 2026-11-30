"""Today routes (T36) — thin: the view is `today.today_view`."""
from __future__ import annotations

import logging
import re
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from ..posting import PostingError, fetch_for_lead, save_posting

from ..cv.shortlist import NothingToPrepare, QueueBusy
from ..errors import ApiError

from ..profile import ProfileError, load_profile
from ..today import PACK_REQUESTS, mark_best_seen, mark_seen, today_view, unsave_closed

router = APIRouter(prefix="/api")
log = logging.getLogger("jobhunt.today")
MAX_POSTING = 200_000


class PrepareBody(BaseModel):
    """`without_posting` (T152) — what to do with the jobs of the five that have no posting: "ask" (the default: read
    them from the job pages first; if one is still missing, prepare nothing and say which), "skip" (prepare the ones
    that have a posting), "title_only" (the user's explicit choice: prepare all, the rest from the job title)."""
    model_config = ConfigDict(extra="forbid")
    without_posting: Literal["ask", "skip", "title_only"] = "ask"


def _read_posting(deps, lead: dict) -> str:
    """One quiet attempt to read a job's posting from its links (never LinkedIn). "" when it is stored now, else why not."""
    try:
        found = fetch_for_lead(lead, deps.fetch_posting, limit=2)
    except PostingError as exc:
        return str(exc).replace(" Open the job page and paste the text here.", "")       # the page has its own link for that
    except Exception:
        log.exception("posting fetch crashed for lead %s", lead["id"])
        return "Could not read the posting."
    save_posting(deps.store, lead["id"], found.text[:MAX_POSTING], "fetched", deps.stamp(), url=found.url, meta=getattr(found, "meta", None))
    return ""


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
                      weekly_goal=deps.config.load().weekly_goal if deps.config is not None else 0,
                      facts=deps.config.load().application_facts if deps.config is not None else None)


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
def best_prepare(request: Request, body: PrepareBody | None = None):
    """"Prepare all five" (T140): this week's best five — as the server computes them now, never a list the page
    sends — go into the pack queue (T38): each is saved, then its CV, cover letter and answers are made one after
    another. This click is what spends the AI requests; the daily budget pauses the queue as for any other.

    T152: a job without a posting would be tailored to its title alone — three requests for little. So the postings
    that are missing are read from the job pages first (no AI; LinkedIn is never read). If one is still missing, the
    answer is a question (200, `ask`: which jobs, why, what each choice costs) and nothing is saved, queued or sent;
    the page asks, and the second call says "skip" or — the user's explicit choice — "title_only"."""
    deps = request.app.state.deps
    mode = (body or PrepareBody()).without_posting
    shortlist = request.app.state.shortlist
    busy = lambda: shortlist.view()["status"] in ("running", "paused")
    five_now = lambda: [i for s in _view(deps)["sections"] if s["key"] == "best5" for i in s["items"]
                        if i.get("state", "open") == "open"]                 # T164: what is ready or sent is not prepared again
    if mode != "ask":
        # The answer to the question: about exactly the jobs the question named (kept here, never a list the page
        # sends, and not the five as they are now — a posting read meanwhile may have moved other jobs up: review 17).
        asked, request.app.state.prepare_ask = getattr(request.app.state, "prepare_ask", None), None
        if asked is None:
            raise ApiError(409, "ask_first", "Nothing was asked yet — press “Prepare all” first; the app then says which jobs have no posting.")
        if busy():
            raise ApiError(409, "queue_busy", "Your shortlist is already being prepared (or waiting for you to resume it) — wait for it or cancel it.")
        skipped = [m for m in asked["missing"] if not deps.store.get_posting(m["lead_id"])] if mode == "skip" else []
        left_out = {m["lead_id"] for m in skipped}
        five = [lead_id for lead_id in asked["leads"] if lead_id not in left_out]
        if not five:
            raise ApiError(409, "no_postings", "None of these jobs has a posting, so nothing was prepared and no AI request was sent. "
                                               "Open a job, paste its posting, and prepare it there.")
    else:
        best = five_now()
        if not best:
            raise ApiError(409, "nothing_to_prepare", "There is no best five to prepare right now.")
        if busy():
            raise ApiError(409, "queue_busy", "Your shortlist is already being prepared (or waiting for you to resume it) — wait for it or cancel it.")
        why: dict[int, str] = {}
        for item in best:
            if not deps.store.get_posting(item["lead_id"]):
                failed = _read_posting(deps, deps.store.get_lead(item["lead_id"]))
                if failed:
                    why[item["lead_id"]] = failed
        # a posting read just now may say the job is none for a working student (full-time, an internship, more than
        # 20 h): such a job has left the five and is not prepared
        still = {i["lead_id"] for i in five_now()}
        named = lambda item, **more: {"lead_id": item["lead_id"], "company": item["company"], "title": item["title"], **more}
        ruled_out = [named(i, why="Its posting, read just now, says it is no job for a working student (full-time, an internship or more than 20 h a week).",
                           href=f"#/lead/{i['lead_id']}/posting") for i in best if i["lead_id"] not in still]
        keep = [i for i in best if i["lead_id"] in still]
        if not keep:
            raise ApiError(409, "nothing_to_prepare", "The postings the app read just now say that these jobs are not for a working student "
                                                      "(full-time, an internship or more than 20 h a week) — nothing was prepared and no AI request was sent.")
        missing = [named(i, why=why[i["lead_id"]], href=f"#/lead/{i['lead_id']}/posting") for i in keep if i["lead_id"] in why]
        if missing:
            request.app.state.prepare_ask = {"leads": [i["lead_id"] for i in keep], "missing": missing}
            left = deps.budget.usage().get("left") if deps.budget is not None else None
            with_posting = len(keep) - len(missing)
            return JSONResponse({"ask": {"jobs": len(keep), "with_posting": with_posting, "missing": missing, "ruled_out": ruled_out, "left": left,
                                         "requests": PACK_REQUESTS * with_posting, "requests_title_only": PACK_REQUESTS * len(missing)},
                                 **_view(deps)}, status_code=200)
        five, skipped = [i["lead_id"] for i in keep], []
    for lead_id in five:                                        # the queue prepares saved jobs: these are yours now
        deps.store.set_lead_flags(lead_id, saved=True)
    try:
        queue = shortlist.start(lead_ids=five)
    except QueueBusy:
        raise ApiError(409, "queue_busy", "Your shortlist is already being prepared — wait for it or cancel it.") from None
    except NothingToPrepare:
        raise ApiError(409, "nothing_to_prepare", "These jobs have their documents already.") from None
    return JSONResponse({"queue": queue, "skipped": skipped, **_view(deps)}, status_code=202)


@router.post("/today/unsave-closed")
def unsave(request: Request):
    """Remove the saved jobs that have closed or left the lists from Saved (T45). Nothing is deleted."""
    deps = request.app.state.deps
    removed = unsave_closed(deps.store, deps.today())
    return {**_view(deps), "removed": removed}
