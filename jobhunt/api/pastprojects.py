"""Routes of "Past projects": what the candidate already has written up, for the CV of this job. No AI request anywhere.

- `GET /leads/{id}/past-projects`: every Past project, the most recently used first (`pastprojects`) — which of them a
  CV prints, and why the AI chose it, its version says (`project_entries`);
- `POST /cv-versions/{id}/past-projects`: a new version of that CV that prints the ticked projects and no other.
Before the first CV the ticks go with `POST /leads/{id}/cv-runs` (`projects`), which reads them with `picked`.
A project is only ever named by the id of a stored wording: no text of a CV comes from the request."""
from __future__ import annotations

from typing import Annotated, Sequence

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import pastprojects
from ..cv.chosen import Pick
from ..cv.compile import CompileError
from ..errors import ApiError, not_found
from ..language import for_lead
from ..profile import ProfileError

router = APIRouter(prefix="/api")

MAX_TICKED = 10


class Ticked(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wording: str = Field(max_length=64)
    bullets: list[Annotated[int, Field(ge=0, le=50)]] = Field(min_length=1, max_length=20)      # positions in the wording


class ChooseBody(BaseModel):
    """What the CV prints from now on: the project entries it has and keeps as they are, and the ones ticked new or
    with another choice of bullets. A project of the CV that is in neither leaves it; both empty: no projects."""
    model_config = ConfigDict(extra="forbid")
    projects: list[Ticked] = Field(default_factory=list, max_length=MAX_TICKED)
    keep: list[Annotated[str, Field(max_length=400)]] = Field(max_length=50)


def _collected(deps) -> list[pastprojects.PastProject]:
    try:
        return pastprojects.collect(deps.store, deps.cv_repo())
    except (ProfileError, OSError) as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None


def picked(deps, ticked: Sequence[Ticked]) -> list[Pick]:
    """The ticks of a request as what goes into the CV."""
    if not ticked:
        return []
    try:
        return pastprojects.picks(_collected(deps), [(t.wording, t.bullets) for t in ticked])
    except pastprojects.UnknownWording:
        raise ApiError(409, "past_project_changed", "A ticked project has changed since — reload the page and tick it again.") from None
    except pastprojects.TickedTwice:
        raise ApiError(422, "invalid_request", "Tick each project once — with one wording.") from None


def _view(project: pastprojects.PastProject) -> dict:
    return {"title": project.title, "in_bank": bool(project.entry_id), "entry_ids": project.aliases,
            "wordings": [{"id": w.id, "source": w.source, "job": w.job, "date": w.date[:10], "language": w.language, "title": w.title,
                          "right": w.right, "link": w.line2_left, "bullets": w.bullets} for w in project.wordings]}


@router.get("/leads/{lead_id}/past-projects")
def list_past(lead_id: int, request: Request):
    deps = request.app.state.deps
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    posting = deps.store.get_posting(lead_id)
    return {"projects": [_view(p) for p in _collected(deps)],
            # the language the first CV would be in; a CV that exists has its own
            "language": for_lead(lead, posting, request.app.state.runs.default_language()).language}


@router.post("/cv-versions/{version_id}/past-projects")
def choose_for_cv(version_id: int, body: ChooseBody, request: Request):
    from ..cv.runs import EntryRefused, RunConflict, UnknownVersion
    deps = request.app.state.deps
    picks = picked(deps, body.projects)
    try:
        return {"version_id": request.app.state.runs.choose_past(version_id, picks, body.keep)}
    except UnknownVersion:
        raise not_found("CV version") from None
    except EntryRefused as exc:
        raise ApiError(409, "entry_refused", str(exc)) from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except CompileError as exc:
        raise ApiError(409, "compile_failed", str(exc)) from None
