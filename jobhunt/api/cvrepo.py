"""CV-repo routes — "Pull now" and what Settings shows about the repo — and adding a job by hand."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..careers import seed_sources
from ..clock import local_day, stamp
from ..cvrepo import pull_cv_repo, read_cv_repo
from ..errors import ApiError
from ..gitrepo import remote_of
from ..leads.jobs import add_job_by_hand
from ..leads.view import shown

router = APIRouter(prefix="/api")


class NewLead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    category: Literal["technical", "hybrid", "business"]
    url: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=200)
    label: str = Field(default="", max_length=100)
    fit: Literal["", "high", "med-high", "med", "med-low", "low"] = ""


def _status(request: Request) -> dict:
    deps, state = request.app.state.deps, request.app.state
    return {"error": state.repo_error, "repo": bool(deps.git and deps.git.is_repo()), "remote": remote_of(deps.git),
            "pull_on_start": deps.config.load().pull_on_start, "last_pull": state.last_pull}


@router.get("/cv-repo")
def status(request: Request):
    return _status(request)


@router.post("/cv-repo/pull")
def pull(request: Request):
    """Pull now: `git pull --ff-only`, then read the repo again. A failed pull is reported, not fatal."""
    deps, state = request.app.state.deps, request.app.state
    if not (deps.git and deps.git.is_repo()):
        raise ApiError(409, "not_a_repo", "The CV repo is not a git repository, so there is nothing to pull.")
    state.last_pull = pull_cv_repo(deps)
    if state.last_pull["ok"]:
        state.repo_error = read_cv_repo(deps)
    return _status(request)


@router.post("/leads")
def add_lead(body: NewLead, request: Request):
    """Add a job by hand. A job already known (same link, or same company and title) is not added twice."""
    deps = request.app.state.deps
    now = deps.clock()
    try:
        lead_id, created = add_job_by_hand(deps.store, today=local_day(now), now=stamp(now), **body.model_dump())
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    seed_sources(deps.store, stamp(now))                     # a link to the company's own board makes it the company's source
    lead = shown(deps.store, deps.store.get_lead(lead_id), local_day(now))
    return JSONResponse({"lead": lead, "created": created}, status_code=201 if created else 200)
