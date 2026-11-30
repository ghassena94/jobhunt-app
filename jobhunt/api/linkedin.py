"""LinkedIn profile kit routes (T79): thin — validate, call `linkedin.write_profile_kit`, store, map errors.
A kit is kept per language in the app's own state (it belongs to no job)."""
from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..ai import AIError
from ..cv.commentfacts import MAX_TICK, MAX_TICKS, NotYourText, ticked
from ..errors import ApiError
from ..linkedin import LIMITS, MAX_FOCUS, kit_focus, write_profile_kit
from ..profile import ProfileError, load_profile
from .extras import ai_failed

router = APIRouter(prefix="/api")
LANGUAGES = ("en", "de")


class KitBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "de"]
    category: Literal["technical", "hybrid", "business"] = "hybrid"       # whose Base CV summary the AI reads first
    focus: str = Field(default="", max_length=MAX_FOCUS)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked as a fact (T149)


def _stored(deps, language: str) -> dict | None:
    raw = deps.store.get_state(f"linkedin_kit:{language}")
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


@router.get("/linkedin")
def get_kits(request: Request):
    deps = request.app.state.deps
    return {"kits": {language: _stored(deps, language) for language in LANGUAGES}, "limits": LIMITS}


@router.post("/linkedin")
def make_kit(body: KitBody, request: Request):
    """Write the kit for one language (one AI request). The stored one of that language is replaced."""
    deps = request.app.state.deps
    try:
        profile = load_profile(deps.cv_repo(), body.category)
    except (ProfileError, OSError) as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    try:                                    # a tick is only ever on a sentence of the focus line itself — before any request
        stated = ticked(body.stated, [kit_focus(body.focus)])
    except NotYourText as exc:
        raise ApiError(422, "not_your_text", str(exc)) from None
    strict = deps.config is not None and deps.config.load().strict_names
    try:
        kit, result = write_profile_kit(profile, body.language, body.focus, deps.provider_factory(), stated=stated,
                                        strict_names=strict, today=deps.today())
    except AIError as exc:
        raise ai_failed(exc) from None
    doc = {**kit.model_dump(), "category": body.category, "model": result.model, "made_at": deps.stamp()}
    deps.store.set_state(f"linkedin_kit:{body.language}", json.dumps(doc, ensure_ascii=False))
    return {"kit": doc}
