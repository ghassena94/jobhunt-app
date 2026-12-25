"""Target routes: suggest some from the CV, save the list, sort the Jobs again. A step that moves Jobs answers with their
number first and is done when it is asked again with `confirmed`."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..ai import AIError
from ..errors import ApiError
from ..profile import ProfileError, load_profile
from ..targetedit import TargetsRefused, build, moves, same_sorting, sort_again, suggest
from ..targets import MAX_TARGETS, OTHER
from ..workspace import has_bank
from .extras import ai_failed
from .leads import targets_view

router = APIRouter(prefix="/api/targets")


class ThemeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str | None = Field(default=None, max_length=40)            # none: a new one
    name: str = Field(max_length=200)
    keywords: list[str] = Field(default_factory=list, max_length=2000)      # `build` says what is too much


class TargetBody(ThemeBody):
    search: str | None = Field(default=None, max_length=60)         # the words of its job alerts; "": none
    themes: list[ThemeBody] = Field(default_factory=list, max_length=50)


class SortBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: int | None = Field(default=None, ge=0)               # the number of moves the candidate said yes to


class ListBody(SortBody):
    targets: list[TargetBody] = Field(max_length=20)


class SuggestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    have: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=MAX_TARGETS)       # the names on the page, saved or not


def _answer(deps, change: dict, done: bool) -> dict:
    return {"saved": done, "moves": change["moves"], "jobs": change["jobs"], "by_group": change["by_group"], "targets": targets_view(deps)}


@router.put("")
def save(body: ListBody, request: Request):
    """Save the list. When that moves Jobs it is saved only with `confirmed`, the number of moves shown before."""
    deps = request.app.state.deps
    old = deps.targets()
    try:
        new = build([t.model_dump() for t in body.targets], old)
    except TargetsRefused as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    sorts = not same_sorting(old, new)
    change = moves(deps.store, old, new) if sorts else {"moves": 0, "jobs": 0, "by_group": []}
    if change["moves"] and body.confirmed != change["moves"]:
        return _answer(deps, change, False)
    deps.config.update(targets=[t.model_dump() for t in new])
    if sorts:
        sort_again(deps.store, change["places"], new)
    return _answer(deps, change, True)


@router.post("/sort")
def sort(body: SortBody, request: Request):
    """Sort the Jobs by the saved Targets again."""
    deps = request.app.state.deps
    targets = deps.targets()
    change = moves(deps.store, targets, targets)
    if change["moves"] and body.confirmed != change["moves"]:
        return _answer(deps, change, False)
    sort_again(deps.store, change["places"], targets)
    return _answer(deps, change, True)


@router.post("/suggest")
def suggestions(body: SuggestBody, request: Request):
    """Two or three Targets the AI reads from the CV (one request). Nothing is saved."""
    deps = request.app.state.deps
    if len(body.have) >= MAX_TARGETS:
        raise ApiError(409, "full", f"You have {MAX_TARGETS} targets, the most there can be. Delete one first.")
    if not has_bank(deps.cv_repo()):
        raise ApiError(409, "no_cv", "Upload your CV first: the AI suggests targets from it.")
    try:
        found, result = suggest(load_profile(deps.cv_repo(), OTHER), deps.provider_factory(), deps.candidate(), body.have)
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"targets": found, "model": result.model}
