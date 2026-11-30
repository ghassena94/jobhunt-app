"""Application routes: save a CV version to the CV repo, change status / dates / notes, list."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from ..applications import (MAX_INTERVIEWER, MAX_PLACE, thanked, OVERLEAF_REMINDER, AlreadyApplied, NotOpen, NothingToPublish, followed_up, PathNotAllowed, UnknownLead, UnknownVersion, pipeline_view, publish, reply_rates,
                            publish_message, publishable_changes, save_version, set_status)
from ..gitrepo import GitError, remote_of
from ..ics import calendar_file
from ..errors import ApiError, not_found
from ..leads.view import shown

router = APIRouter(prefix="/api")
DATE = r"^(\d{4}-\d{2}-\d{2})?$"


class InterviewBody(BaseModel):
    """T156: the keys given change, the others stay. `at`: a day or a day and a time; "" clears the interview."""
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
    confirm_duplicate: bool = False        # "yes, apply at this company a second time" (T43)
    interview: InterviewBody | None = None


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
            "application": deps.store.get_application(version["lead_id"]), "letter": _letter_along(deps, version["lead_id"])}


def _letter_along(deps, lead_id: int) -> dict | None:
    """One Save for the application (T69): a letter the job already has goes into the folder with the CV —
    text, tex and the named PDF. None when there is no letter; a problem with it never fails the CV's save."""
    from ..applications import NoApplication
    from .docs import save_letter_files
    doc = deps.store.latest_doc(lead_id, "cover_letter")
    if doc is None:
        return None
    try:
        saved = save_letter_files(deps, deps.store.get_lead(lead_id), doc)
    except (NoApplication, PathNotAllowed) as exc:
        return {"saved_path": None, "saved_pdf": None, "pdf_error": f"The letter was not saved: {type(exc).__name__}"}
    return {"saved_path": saved["cover_letter"]["saved_path"], "saved_pdf": saved["cover_letter"]["saved_pdf"],
            "pdf_error": saved["pdf_error"]}


@router.put("/leads/{lead_id}/application")
def put_application(lead_id: int, body: ApplicationBody, request: Request):
    deps = request.app.state.deps
    try:
        application = set_status(lead_id, body.status, applied_on=body.applied_on, follow_up_on=body.follow_up_on,
                                 next_step=body.next_step, notes=body.notes, confirm_duplicate=body.confirm_duplicate,
                                 interview=body.interview.model_dump(exclude_none=True) if body.interview is not None else None,
                                 store=deps.store, cv_repo=deps.cv_repo(), clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except AlreadyApplied as exc:              # the UI asks once and repeats the request with confirm_duplicate
        return JSONResponse({"error": {"code": "already_applied", "message": exc.message}, "also_applied": exc.other},
                            status_code=409)
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    return {"application": application, "lead": shown(deps.store, deps.store.get_lead(lead_id), deps.today()),
            "events": deps.store.list_events(lead_id)}


@router.post("/leads/{lead_id}/application/followed-up")
def post_followed_up(lead_id: int, request: Request):
    """"Done · +7" of Today's follow-up line (T130): the follow-up was sent, the next one is a week from today."""
    deps = request.app.state.deps
    try:
        application = followed_up(lead_id, store=deps.store, cv_repo=deps.cv_repo(), clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except NotOpen:
        raise ApiError(409, "not_open", "This job has no application that waits for an answer.") from None
    return {"application": application, "events": deps.store.list_events(lead_id)}


@router.post("/leads/{lead_id}/application/thanked")
def post_thanked(lead_id: int, request: Request):
    """"Sent" of Today's thank-you line (T156): the thank-you after the interview went out."""
    deps = request.app.state.deps
    try:
        application = thanked(lead_id, store=deps.store, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except NotOpen:
        raise ApiError(409, "not_open", "This job has no interview that has taken place.") from None
    return {"application": application, "events": deps.store.list_events(lead_id)}


@router.get("/applications")
def list_applications(request: Request):
    deps = request.app.state.deps
    return {"applications": pipeline_view(deps.store, deps.today()), "reply_rates": reply_rates(deps.store)}


@router.get("/calendar.ics")
def calendar(request: Request):
    """Deadlines and follow-up dates as a file for the user's calendar app (T37). Nothing is sent anywhere."""
    deps = request.app.state.deps
    text = calendar_file(deps.store, deps.today(), deps.clock(), f"http://127.0.0.1:{deps.paths.port}")
    return Response(text.encode("utf-8"), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="jobhunt.ics"'})


# ---- Commit & push (explicit) -------------------------------------------------------------------

class PublishBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lead_id: int | None = None


def _git_failed(exc: GitError) -> ApiError:
    return ApiError(409, "git_failed", f"git {exc.step} failed — nothing was pushed.\n{exc.output}"
                    if exc.step != "repository" else f"git is not set up: {exc.output}")


@router.get("/git/status")
def git_status(request: Request, lead_id: int | None = None):
    """What a Commit & push would publish. Read-only."""
    deps = request.app.state.deps
    empty = {"repo": False, "files": [], "unpushed": 0, "message": None, "detail": "", "remote": remote_of(deps.git)}
    if not deps.git.is_repo():
        return {**empty, "detail": f"{deps.cv_repo()} is not a git repository"}
    try:
        files = publishable_changes(store=deps.store, cv_repo=deps.cv_repo(), git=deps.git)
        message = publish_message(lead_id, files, store=deps.store, cv_repo=deps.cv_repo()) if files else None
        return {**empty, "repo": True, "files": files, "unpushed": deps.git.unpushed(), "message": message}
    except UnknownLead:
        raise not_found("Lead") from None
    except GitError as exc:
        return {**empty, "repo": True, "detail": str(exc)}


@router.post("/git/commit-push")
def commit_push(body: PublishBody, request: Request):
    deps = request.app.state.deps
    try:
        result = publish(body.lead_id, store=deps.store, cv_repo=deps.cv_repo(), git=deps.git, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    except NothingToPublish:
        return {"pushed": False, "files": [], "message": None, "output": "", "reminder": None,
                "detail": "Nothing to publish — your CV repo has no unpublished changes from JobHunt."}
    except GitError as exc:
        raise _git_failed(exc) from None
    return {"pushed": True, "files": result.files, "message": result.message, "output": result.output,
            "reminder": OVERLEAF_REMINDER, "detail": ""}


class RevealBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=400)       # relative to application_cvs/: <category>/<folder>[/<file>]


@router.post("/applications/reveal")
def reveal_in_finder(body: RevealBody, request: Request):
    """Show a saved application in Finder (T78): only an Application folder of the CV repo or a file in it;
    the server runs `open -R <path>` as an argument list. Nothing is written, nothing is sent anywhere."""
    from ..reveal import RevealUnsupported, target
    deps = request.app.state.deps
    try:
        path = target(deps.cv_repo(), body.path)
    except PathNotAllowed:
        raise ApiError(400, "path_not_allowed", "That is not a folder of a saved application — nothing was opened") from None
    except FileNotFoundError:
        raise not_found("Saved application") from None
    shown = f"application_cvs/{path.relative_to(deps.cv_repo() / 'application_cvs').as_posix()}"
    try:
        deps.reveal(path)
    except RevealUnsupported:
        raise ApiError(501, "not_supported", f"“Show in Finder” needs macOS — the files are in {shown}") from None
    except Exception:                                     # `open` missing, failed or timed out: say where the files are
        raise ApiError(500, "reveal_failed", f"Finder could not be opened — the files are in {shown}") from None
    return {"revealed": shown, "dry_run": bool(getattr(deps.reveal, "dry_run", False))}
