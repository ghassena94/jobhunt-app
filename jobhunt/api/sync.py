"""Sync routes: re-import the lead lists (optionally after `git pull --ff-only`), import status,
and adding a job by hand."""
from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..app import import_leads, pull_cv_repo
from ..errors import ApiError
from ..leads.importer import LIST_FILES, add_manual_lead
from ..leads.markdown import alerts_updated
from ..leads.view import shown

router = APIRouter(prefix="/api")


class SyncBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pull: bool = False


class NewLead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    category: Literal["technical", "hybrid", "business"]
    url: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=200)
    label: str = Field(default="", max_length=100)
    fit: Literal["", "high", "med-high", "med", "med-low", "low"] = ""


@router.post("/import")
def sync(body: SyncBody, request: Request):
    """Sync: pull (if asked; a failure is reported, not fatal), then import every lead list."""
    deps, state = request.app.state.deps, request.app.state
    pull = None
    if body.pull:
        state.last_pull = pull_cv_repo(deps)
        pull = {"ok": state.last_pull["ok"], "output": state.last_pull["output"]}
    state.import_error = import_leads(deps, pulled=bool(pull and pull["ok"]))
    return {"pull": pull, "import": deps.store.last_import(), "error": state.import_error}


@router.get("/import/status")
def status(request: Request):
    deps, state = request.app.state.deps, request.app.state
    repo = deps.cv_repo()
    updated = seen = None
    try:
        updated = alerts_updated((repo / "application_cvs" / LIST_FILES["alerts"]).read_text(encoding="utf-8"))
    except OSError:
        pass
    try:
        seen = len(json.loads((repo / "alerts" / "seen.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        pass
    return {"last_import": deps.store.last_import(), "error": state.import_error,
            "alerts": {"updated": updated, "seen": seen},
            "git": {"repo": bool(deps.git and deps.git.is_repo()), "pull_on_start": deps.config.load().pull_on_start,
                    "last_pull": state.last_pull}}


@router.post("/leads")
def add_lead(body: NewLead, request: Request):
    """Add a job by hand. It is written to job_leads_app.md and imported like any other lead."""
    deps = request.app.state.deps
    repo = deps.cv_repo()
    if not (repo / "application_cvs").is_dir():
        raise ApiError(409, "cv_repo_missing", f"CV repo not found at {repo} — check Settings")
    now = deps.clock()
    try:
        lead_id, created = add_manual_lead(repo, deps.store, today=now.astimezone().date(),
                                           now=now.isoformat(timespec="seconds"), **body.model_dump())
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    lead = shown(deps.store, deps.store.get_lead(lead_id), now.astimezone().date())
    return JSONResponse({"lead": lead, "created": created}, status_code=201 if created else 200)
