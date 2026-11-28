"""Application routes: save a CV version to the CV repo, change status / dates / notes, list."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..applications import PathNotAllowed, UnknownLead, UnknownVersion, save_version, set_status
from ..errors import ApiError, not_found
from ..leads.view import present

router = APIRouter(prefix="/api")
DATE = r"^(\d{4}-\d{2}-\d{2})?$"


class ApplicationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["to-apply", "applied", "interview", "offer", "rejected", "ghosted"] | None = None
    applied_on: str | None = Field(default=None, pattern=DATE)       # "" clears the date
    follow_up_on: str | None = Field(default=None, pattern=DATE)
    next_step: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=20000)


def _today(deps):
    return deps.clock().astimezone().date()


@router.post("/cv-versions/{version_id}/save")
def save(version_id: int, request: Request):
    deps = request.app.state.deps
    try:
        folder = save_version(version_id, store=deps.store, cv_repo=deps.cv_repo(), data_dir=deps.paths.data_dir,
                              clock=deps.clock)
    except UnknownVersion:
        raise not_found("CV version") from None
    except PathNotAllowed:
        raise ApiError(400, "path_not_allowed", "That folder is outside application_cvs/ — nothing was written") from None
    except FileNotFoundError as exc:
        raise ApiError(409, "cannot_save", str(exc)) from None
    version = deps.store.get_version(version_id)
    return {"folder": version["saved_folder"], "path": str(folder),
            "application": deps.store.get_application(version["lead_id"])}


@router.put("/leads/{lead_id}/application")
def put_application(lead_id: int, body: ApplicationBody, request: Request):
    deps = request.app.state.deps
    try:
        application = set_status(lead_id, body.status, applied_on=body.applied_on, follow_up_on=body.follow_up_on,
                                 next_step=body.next_step, notes=body.notes, store=deps.store,
                                 cv_repo=deps.cv_repo(), clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    return {"application": application, "lead": present(deps.store.get_lead(lead_id), _today(deps)),
            "events": deps.store.list_events(lead_id)}


@router.get("/applications")
def list_applications(request: Request):
    deps = request.app.state.deps
    today = _today(deps).isoformat()
    applications = []
    for app in deps.store.list_applications():
        app.pop("tracker_row", None)
        app["follow_up_due"] = bool(app["follow_up_on"]) and app["follow_up_on"] <= today \
            and app["status"] in ("applied", "interview")
        applications.append(app)
    return {"applications": applications}
