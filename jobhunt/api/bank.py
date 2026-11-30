"""Bullet-bank routes (T104): the entries a bullet can go to, the preview of the change, and the write —
which happens only here, only on the user's click."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import bank
from ..errors import ApiError, not_found
from ..profile import ProfileError

router = APIRouter(prefix="/api")


class BulletBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry_id: str = Field(min_length=1, max_length=300)
    text: str = Field(max_length=2000)
    version_id: int | None = None          # the CV version whose proposed bullet this is (edited or not) …
    proposed_id: str | None = Field(default=None, max_length=400)   # … and which one: it then counts as added


def _do(action, request: Request, body: BulletBody) -> bank.Addition:
    try:
        return action(request.app.state.deps.cv_repo(), body.entry_id, body.text)
    except bank.UnknownEntry:
        raise not_found("Bank entry") from None
    except bank.AlreadyInBank:
        raise ApiError(409, "already_in_bank", "Your bullet bank already has this bullet in this entry.") from None
    except bank.InvalidBullet as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None


def _view(addition: bank.Addition) -> dict:
    return {"bullet_id": addition.bullet_id, "entry_id": addition.entry_id, "entry": addition.entry, "text": addition.text,
            "line": addition.line, "diff": addition.diff, "file": bank.BANK_FILE}


@router.get("/bank/entries")
def bank_entries(request: Request):
    try:
        return {"entries": bank.entries(request.app.state.deps.cv_repo())}
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None


@router.post("/bank/bullets/preview")
def preview_bullet(body: BulletBody, request: Request):
    """The change as a diff. Nothing is written."""
    return _view(_do(bank.preview, request, body))


@router.post("/bank/bullets")
def add_bullet(body: BulletBody, request: Request):
    """The user clicked "Add to bank": one \\item is written into master_cv.tex. Not committed."""
    deps = request.app.state.deps
    addition = _do(bank.add_bullet, request, body)
    deps.store.set_state(bank.EDITED, bank.fingerprint(deps.cv_repo()))      # the next Commit & push offers exactly this file
    if body.version_id is not None and body.proposed_id:
        deps.store.mark_proposal_added(body.version_id, body.proposed_id, addition.bullet_id)
    return _view(addition)


@router.get("/bank/hygiene")
def bank_hygiene(request: Request):
    """T168: numbers that several bullets of the bank state, and bullets that say nearly the same. Read-only — the
    report never changes `master_cv.tex`; what to do about it is the owner's decision."""
    from ..bankhygiene import bank_report
    try:
        return bank_report(request.app.state.deps.cv_repo())
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
