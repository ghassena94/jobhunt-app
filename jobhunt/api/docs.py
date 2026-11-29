"""Routes of the documents around an application: cover letter (T21), form answers (T33), follow-up
(T25) and interview prep (T22). The language of each is `Deps.language` — the one rule (T63). Thin: each validates, calls one function of `letters` / `pack` / `prep` /
`applications`, stores what it returns and maps errors."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..ai import AIError
from ..applications import NoApplication, PathNotAllowed, save_cover_letter, save_form_answers
from ..cv.pipeline import LeadInfo
from ..errors import ApiError, not_found
from ..letters import keep_edit, letter_doc, write_cover_letter, write_follow_up
from ..pack import MAX_QUESTION_CHARS, answers_doc, answers_markdown, write_form_answers
from ..prep import interview_prep, with_bullets
from ..profile import ProfileError, load_profile
from .extras import ai_failed

router = APIRouter(prefix="/api")


class LetterBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(default="", max_length=2000)
    language: Literal["auto", "en", "de"] = "auto"


class LetterText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20000)


def _lead(deps, lead_id: int) -> dict:
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    return lead


def lead_info(lead: dict) -> LeadInfo:
    return LeadInfo(company=lead["company"], title=lead["title"], label=lead["label"], location=lead["location"])


def _profile(deps, lead: dict):
    try:
        return load_profile(deps.cv_repo(), lead["category"])
    except (ProfileError, OSError) as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None


def _strict(deps) -> bool:
    """Settings: a name nobody named is an error (T60)."""
    return deps.config is not None and deps.config.load().strict_names


def _facts(deps) -> dict:
    """The application facts of Settings (start, hours, pay, notice)."""
    return deps.config.load().application_facts if deps.config is not None else {}


@router.post("/leads/{lead_id}/cover-letter")
def make_cover_letter(lead_id: int, body: LetterBody, request: Request):
    """Write a new letter (the Posting is used when there is one). The stored one is replaced."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        letter, result = write_cover_letter(lead_info(lead), posting["text"] if posting else None, profile,
                                            body.comment.strip(),
                                            deps.language(lead, posting, body.language, body.comment).language,
                                            deps.provider_factory(), facts=_facts(deps), strict_names=_strict(deps), today=deps.today())
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"cover_letter": deps.store.add_doc(lead_id, "cover_letter", letter_doc(letter, body.comment.strip()),
                                               result.model, deps.stamp())}


@router.put("/leads/{lead_id}/cover-letter")
def edit_cover_letter(lead_id: int, body: LetterText, request: Request):
    """Keep the user's edit (or a letter typed by hand). It is checked again; nothing is removed."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    text = body.text.strip()
    if not text:
        raise ApiError(422, "invalid_request", "text: the letter is empty")
    try:
        profile = load_profile(deps.cv_repo(), lead["category"])
    except (ProfileError, OSError):
        profile = None                          # the letter is the user's: it is kept even when the Bank can not be read
    return {"cover_letter": keep_edit(deps.store, lead_id, text, lead_info(lead), profile, deps.stamp(),
                                      strict_names=_strict(deps), today=deps.today())}


@router.post("/leads/{lead_id}/cover-letter/save")
def save_letter(lead_id: int, request: Request):
    """Write cover_letter.md next to the saved CV."""
    deps = request.app.state.deps
    _lead(deps, lead_id)
    doc = deps.store.latest_doc(lead_id, "cover_letter")
    if doc is None:
        raise ApiError(409, "no_cover_letter", "There is no cover letter yet — generate or write one first.")
    try:
        path = save_cover_letter(lead_id, doc["text"], store=deps.store, cv_repo=deps.cv_repo(), clock=deps.clock)
    except NoApplication:
        raise ApiError(409, "no_application", "Save a CV to applications first — the letter is stored in the "
                       "same folder, next to cv.pdf.") from None
    except PathNotAllowed:
        raise ApiError(400, "path_not_allowed", "That folder is outside application_cvs/ — nothing was written") from None
    relative = f"{deps.store.get_application(lead_id)['folder']}/{path.name}"
    deps.store.update_doc(doc["id"], saved_path=relative)
    return {"cover_letter": deps.store.latest_doc(lead_id, "cover_letter"), "path": str(path)}


Question = Annotated[str, Field(max_length=MAX_QUESTION_CHARS)]


class AnswersBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[Question] = Field(default_factory=list, max_length=20)     # from the form; the first five count
    comment: str = Field(default="", max_length=2000)
    language: Literal["auto", "en", "de"] = "auto"


@router.post("/leads/{lead_id}/form-answers")
def make_form_answers(lead_id: int, body: AnswersBody, request: Request):
    """Answer the standard questions and the ones pasted from the form. The stored answers are replaced."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        answers, result = write_form_answers(lead_info(lead), posting["text"] if posting else None, profile, body.questions,
                                             body.comment.strip(),
                                             deps.language(lead, posting, body.language, body.comment).language,
                                             deps.provider_factory(), facts=_facts(deps), strict_names=_strict(deps), today=deps.today())
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"form_answers": deps.store.add_doc(lead_id, "form_answers", answers_doc(answers, body.questions, body.comment.strip()),
                                               result.model, deps.stamp())}


@router.post("/leads/{lead_id}/form-answers/save")
def save_answers(lead_id: int, request: Request):
    """Write form_answers.md next to the saved CV."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    doc = deps.store.latest_doc(lead_id, "form_answers")
    if doc is None:
        raise ApiError(409, "no_form_answers", "There are no form answers yet — write them first.")
    try:
        path = save_form_answers(lead_id, answers_markdown(lead, doc["answers"]), store=deps.store, cv_repo=deps.cv_repo(),
                                 clock=deps.clock)
    except NoApplication:
        raise ApiError(409, "no_application", "Save a CV to applications first — the answers are stored in the "
                       "same folder, next to cv.pdf.") from None
    except PathNotAllowed:
        raise ApiError(400, "path_not_allowed", "That folder is outside application_cvs/ — nothing was written") from None
    deps.store.update_doc(doc["id"], saved_path=f"{deps.store.get_application(lead_id)['folder']}/{path.name}")
    return {"form_answers": deps.store.latest_doc(lead_id, "form_answers"), "path": str(path)}


class FollowUpBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["auto", "en", "de"] = "auto"


@router.post("/leads/{lead_id}/follow-up")
def make_follow_up(lead_id: int, body: FollowUpBody, request: Request):
    """Draft the e-mail that asks about an application without an answer. The stored one is replaced."""
    from datetime import date
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    application = deps.store.get_application(lead_id)
    if application is None or not application.get("applied_on") or application["status"] == "to-apply":
        raise ApiError(409, "not_applied", "Mark the job applied first — the e-mail refers to the day you applied.")
    profile = _profile(deps, lead)
    try:
        mail, result = write_follow_up(lead_info(lead), date.fromisoformat(application["applied_on"]), profile,
                                       deps.language(lead, deps.store.get_posting(lead_id), body.language).language,
                                       deps.provider_factory(), strict_names=_strict(deps), today=deps.today())
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"follow_up": deps.store.add_doc(lead_id, "follow_up", mail.model_dump(), result.model, deps.stamp())}


def shown_prep(sheet: dict | None, deps, category: str) -> dict | None:
    """The stored prep sheet with the linked bullets' texts from today's Bank."""
    try:
        profile = load_profile(deps.cv_repo(), category)
    except (ProfileError, OSError):
        profile = None
    return with_bullets(sheet, profile)


class PrepBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["auto", "en", "de"] = "auto"


@router.post("/leads/{lead_id}/interview-prep")
def make_prep(lead_id: int, request: Request, body: PrepBody | None = None):
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        sheet, result = interview_prep(lead_info(lead), posting["text"] if posting else None, profile,
                                       deps.provider_factory(),
                                       language=deps.language(lead, posting, body.language if body else "auto").language,
                                       today=deps.today())
    except AIError as exc:
        raise ai_failed(exc) from None
    stored = deps.store.add_doc(lead_id, "interview_prep", sheet.model_dump(), result.model, deps.stamp())
    return {"interview_prep": with_bullets(stored, profile)}
