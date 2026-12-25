"""Application routes: choose a CV version for the application, change status / dates / notes, list."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..applications import (MAX_INTERVIEWER, MAX_PLACE, AlreadyApplied, NotOpen, RejectionStageNeeded, UnknownLead,
                            UnknownVersion, confirm_ghosted, dismiss_ghosted, followed_up, pipeline_view, rejection_counts,
                            reply_rates, save_version, set_status, thanked)
from ..errors import ApiError, not_found
from ..leads.view import shown

router = APIRouter(prefix="/api")
DATE = r"^(\d{4}-\d{2}-\d{2})?$"


class InterviewBody(BaseModel):
    """The keys given change, the others stay. `at`: a day or a day and a time; "" clears the interview."""
    model_config = ConfigDict(extra="forbid")
    at: str | None = Field(default=None, max_length=16)
    place: str | None = Field(default=None, max_length=MAX_PLACE)
    interviewer: str | None = Field(default=None, max_length=MAX_INTERVIEWER)


class ApplicationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["to-apply", "applied", "interview", "offer", "rejected", "ghosted"] | None = None
    applied_on: str | None = Field(default=None, pattern=DATE)       # "" clears the date
    follow_up_on: str | None = Field(default=None, pattern=DATE)
    next_step: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=20000)
    confirm_duplicate: bool = False        # "yes, apply at this company a second time"
    interview: InterviewBody | None = None
    rejection_stage: Literal["before_interview", "after_interview"] | None = None     # required when it becomes rejected


@router.post("/cv-versions/{version_id}/save")
def save(version_id: int, request: Request):
    """Choose this CV version for the application. Nothing is written outside the app's data folder."""
    deps = request.app.state.deps
    try:
        application = save_version(version_id, store=deps.store, clock=deps.clock)
    except UnknownVersion:
        raise not_found("CV version") from None
    return {"version_id": version_id, "application": application}


@router.put("/leads/{lead_id}/application")
def put_application(lead_id: int, body: ApplicationBody, request: Request):
    deps = request.app.state.deps
    try:
        application = set_status(lead_id, body.status, applied_on=body.applied_on, follow_up_on=body.follow_up_on,
                                 next_step=body.next_step, notes=body.notes, confirm_duplicate=body.confirm_duplicate,
                                 interview=body.interview.model_dump(exclude_none=True) if body.interview is not None else None,
                                 rejection_stage=body.rejection_stage, store=deps.store, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except AlreadyApplied as exc:              # the UI asks once and repeats the request with confirm_duplicate
        return JSONResponse({"error": {"code": "already_applied", "message": exc.message}, "also_applied": exc.other},
                            status_code=409)
    except RejectionStageNeeded:               # the UI asks "before any interview, or after one?" and repeats the request
        raise ApiError(422, "rejection_stage_needed", "Where were you rejected: before any interview, or after one?") from None
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    return {"application": application, "lead": shown(deps.store, deps.store.get_lead(lead_id), deps.today(), deps.targets()),
            "events": deps.store.list_events(lead_id)}


@router.post("/leads/{lead_id}/application/followed-up")
def post_followed_up(lead_id: int, request: Request):
    """"Done · +7" of Today's follow-up line: the follow-up was sent, the next one is a week from today."""
    deps = request.app.state.deps
    try:
        application = followed_up(lead_id, store=deps.store, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except NotOpen:
        raise ApiError(409, "not_open", "This job has no application that waits for an answer.") from None
    return {"application": application, "events": deps.store.list_events(lead_id)}


@router.post("/leads/{lead_id}/application/thanked")
def post_thanked(lead_id: int, request: Request):
    """"Sent" of Today's thank-you line: the thank-you after the interview went out."""
    deps = request.app.state.deps
    try:
        application = thanked(lead_id, store=deps.store, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except NotOpen:
        raise ApiError(409, "not_open", "This job has no interview that has taken place.") from None
    return {"application": application, "events": deps.store.list_events(lead_id)}


@router.post("/leads/{lead_id}/application/ghosted")
def post_ghosted(lead_id: int, request: Request):
    """"Confirm ghosted" of Today's suggestion — the one way the suggestion changes a status."""
    return _ghosted(lead_id, request, confirm_ghosted)


@router.post("/leads/{lead_id}/application/ghosted/dismiss")
def post_ghosted_dismiss(lead_id: int, request: Request):
    """"Dismiss" of Today's suggestion: the status stays, and Ghosted is not suggested for it again."""
    return _ghosted(lead_id, request, dismiss_ghosted)


def _ghosted(lead_id: int, request: Request, action):
    deps = request.app.state.deps
    try:
        application = action(lead_id, store=deps.store, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except NotOpen:
        raise ApiError(409, "not_open", "This job has no application that waits for a reply.") from None
    return {"application": application, "events": deps.store.list_events(lead_id)}


@router.get("/applications")
def list_applications(request: Request):
    deps = request.app.state.deps
    return {"applications": pipeline_view(deps.store, deps.today()), "reply_rates": reply_rates(deps.store, deps.targets()),
            "rejections": rejection_counts(deps.store)}
