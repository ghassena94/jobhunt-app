"""Routes of the documents around an application: cover letter (T21), form answers (T33), follow-up
(T25) and interview prep (T22). The language of each is `Deps.language` — the one rule (T63). Thin: each validates, calls one function of `letters` / `pack` / `prep` /
`applications`, stores what it returns and maps errors."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from ..ai import AIError
from ..applications import INTERVIEW_FOLLOW_UP_DAYS, THANK_YOU_DAYS, NoApplication, PathNotAllowed, interview_day, save_cover_letter, save_form_answers
from ..contacts import first_contact, match_contact, people_view
from ..language import form_of_address
from ..cv.commentfacts import MAX_TICK, MAX_TICKS, NotYourText, ticked
from ..cv.compile import CompileError
from ..cv.pipeline import LeadInfo
from ..errors import ApiError, not_found
from ..letterpdf import MAX_RECIPIENT_CHARS, StoredLetterPdf, clean_recipient, default_recipient, ensure_pdf
from ..letters import NothingToPutBack, candidate_name, keep_edit, letter_doc, put_back, write_cover_letter, write_follow_up
from ..uploadnames import header_name, upload_names
from ..pack import MAX_QUESTION_CHARS, answers_doc, answers_markdown, write_form_answers
from ..prep import CvLine, cv_prep, interview_prep, with_bullets
from ..profile import ProfileError, load_profile
from .extras import ai_failed

router = APIRouter(prefix="/api")


def _ticks(comment: str, stated: list[str]) -> list[str]:
    """The ticked sentences of a comment — each a stretch of it, else 422 (T135)."""
    try:
        return ticked(stated, [comment])
    except NotYourText as exc:
        raise ApiError(422, "not_your_text", str(exc)) from None


class LetterBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(default="", max_length=2000)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked as a fact (T135)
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
    stated = _ticks(body.comment, body.stated)
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        letter, result = write_cover_letter(lead_info(lead), posting["text"] if posting else None, profile,
                                            body.comment.strip(),
                                            deps.language(lead, posting, body.language, body.comment, follow_cv=True).language,
                                            deps.provider_factory(), facts=_facts(deps), strict_names=_strict(deps), today=deps.today(),
                                            stated=stated)
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"cover_letter": deps.store.add_doc(lead_id, "cover_letter", letter_doc(letter, body.comment.strip(), stated),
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
                                      strict_names=_strict(deps), today=deps.today(),
                                      language=deps.language(lead, deps.store.get_posting(lead_id), follow_cv=True).language)}


class PutBackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding: int = Field(ge=0, le=500)             # the place of the finding in the letter's list


@router.post("/leads/{lead_id}/cover-letter/put-back")
def put_sentence_back(lead_id: int, body: PutBackBody, request: Request):
    """Put the sentence a finding removed back into the letter (T73). No AI; the letter is the user's afterwards."""
    deps = request.app.state.deps
    _lead(deps, lead_id)
    doc = _letter(deps, lead_id)
    try:
        changed = put_back(doc, body.finding)
    except NothingToPutBack:
        raise ApiError(409, "nothing_to_put_back", "That finding removed no sentence — or the sentence is back already.") from None
    deps.store.update_doc(doc["id"], **{key: changed[key] for key in ("text", "findings", "edited", "saved_path", "saved_pdf", "pdf")})
    return {"cover_letter": deps.store.latest_doc(lead_id, "cover_letter")}


def _letter(deps, lead_id: int) -> dict:
    doc = deps.store.latest_doc(lead_id, "cover_letter")
    if doc is None:
        raise ApiError(409, "no_cover_letter", "There is no cover letter yet — generate or write one first.")
    return doc


def _header(deps, lead: dict, profile) -> str:
    """The letter's header is the CV's (T99): the link texts of Settings, and what the job's newest CV changed."""
    from ..cv.layout import Layout, apply_links
    layout = deps.default_layout()
    versions = deps.store.list_versions(lead["id"])
    if versions:
        try:
            layout = layout.merged(Layout.parse(deps.store.get_version(versions[-1]["id"])["layout"]))
        except ValueError:
            pass
    return apply_links(profile.preamble, layout.link_labels)


def letter_pdf(deps, lead: dict, doc: dict, *, force: bool = False) -> tuple[dict, StoredLetterPdf]:
    """The PDF of the stored letter (T69), compiled if it has to be; the letter's doc then carries what
    came out (`pdf`). Returns (doc, files). Raises ApiError (the Bank can not be read) and CompileError."""
    profile = _profile(deps, lead)
    names = upload_names(candidate_name(profile), lead["company"], doc.get("language") or "en")
    stored = ensure_pdf(doc, lead, deps.store.get_posting(lead["id"]), preamble=_header(deps, lead, profile), search_path=profile.cv_repo,
                        data_dir=deps.paths.data_dir, filename=names.letter, compiler=deps.compiler, today=deps.today(),
                        force=force)
    if doc.get("pdf") != stored.info:
        deps.store.update_doc(doc["id"], pdf=stored.info)
    return deps.store.latest_doc(lead["id"], "cover_letter"), stored


def _compile_failed(exc: CompileError) -> ApiError:
    tail = " ".join((exc.log_tail or "").split())[-300:]
    return ApiError(409, "compile_failed", f"The letter could not be made into a PDF — {exc}{': ' + tail if tail else ''}")


@router.post("/leads/{lead_id}/cover-letter/pdf")
def make_letter_pdf(lead_id: int, request: Request):
    """Compile the letter to a PDF in the CV's design: one page if it fits, read back like a CV."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    try:
        doc, _ = letter_pdf(deps, lead, _letter(deps, lead_id), force=True)
    except CompileError as exc:
        raise _compile_failed(exc) from None
    return {"cover_letter": doc}


@router.get("/leads/{lead_id}/cover-letter/pdf")
def get_letter_pdf(lead_id: int, request: Request, download: bool = False):
    """The letter's PDF under the name a recruiter expects; made now if the letter has changed since."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    try:
        doc, stored = letter_pdf(deps, lead, _letter(deps, lead_id))
    except CompileError as exc:
        raise _compile_failed(exc) from None
    kind = "attachment" if download else "inline"
    return FileResponse(stored.pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'{kind}; filename="{doc["pdf"]["filename"]}"', "Cache-Control": "no-store"})


class RecipientBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_RECIPIENT_CHARS + 200)


@router.put("/leads/{lead_id}/cover-letter/recipient")
def put_recipient(lead_id: int, body: RecipientBody, request: Request):
    """Who the letter's PDF is addressed to (company and address, line by line). Empty: the company and
    the address the posting states."""
    deps = request.app.state.deps
    _lead(deps, lead_id)
    doc = _letter(deps, lead_id)
    lines = clean_recipient(body.text)
    deps.store.update_doc(doc["id"], recipient="\n".join(lines) or None, pdf=None, saved_pdf=None)
    return {"cover_letter": deps.store.latest_doc(lead_id, "cover_letter")}


def upload_view(deps, lead: dict, posting: dict | None, docs: dict, versions: list[dict]) -> dict:
    """What the lead detail says about the files to upload: their names, the CV version a download gives,
    and who the letter would go to. The name is the one in the CV header; "" when the Bank can not be read."""
    try:
        name = candidate_name(load_profile(deps.cv_repo(), lead["category"]))
    except (ProfileError, OSError):
        name = ""
    letter = docs.get("cover_letter") or {}
    names = upload_names(name, lead["company"], letter.get("language") or deps.language(lead, posting, follow_cv=True).language)
    saved = [v for v in versions if v.get("saved_folder")]
    chosen = (saved or versions or [None])[-1]
    return {"cv": names.cv, "letter": names.letter, "cv_version_id": chosen["id"] if chosen else None,
            "recipient": clean_recipient(letter.get("recipient")) or default_recipient(lead["company"], (posting or {}).get("text"))}


@router.get("/leads/{lead_id}/upload/cv.pdf")
def get_upload_cv(lead_id: int, request: Request, version_id: int | None = None):
    """The CV as a download under its recruiter name: the version given, else the saved one, else the newest."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    versions = deps.store.list_versions(lead_id)
    if version_id is not None:
        versions = [v for v in versions if v["id"] == version_id]
    chosen = ([v for v in versions if v.get("saved_folder")] or versions or [None])[-1]
    version = deps.store.get_version(chosen["id"]) if chosen else None
    if version is None:
        raise not_found("CV")
    data_dir = deps.paths.data_dir.resolve()
    path = (data_dir / version["pdf_path"]).resolve()
    if not path.is_relative_to(data_dir) or not path.is_file():
        raise not_found("PDF")
    name = upload_names(header_name(version["tex"]), lead["company"], version.get("language") or "en").cv
    return FileResponse(path, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


def save_letter_files(deps, lead: dict, doc: dict) -> dict:
    """Write the letter into the application folder: `cover_letter.md`, and — when it compiles —
    `cover_letter.tex` and the PDF under its recruiter name. Returns {cover_letter, path, pdf_error}.
    Raises NoApplication, PathNotAllowed; a letter that does not compile is still saved as text."""
    files, pdf_name, pdf_error = {}, None, None
    try:
        doc, stored = letter_pdf(deps, lead, doc)
        pdf_name = doc["pdf"]["filename"]
        files = {"cover_letter.tex": stored.tex.read_bytes(), pdf_name: stored.pdf.read_bytes()}
    except CompileError as exc:
        pdf_error = _compile_failed(exc).message
    except ApiError as exc:                                   # the Bank can not be read: the text is still the user's
        pdf_error = exc.message
    path = save_cover_letter(lead["id"], doc["text"], store=deps.store, cv_repo=deps.cv_repo(), clock=deps.clock, files=files)
    folder = deps.store.get_application(lead["id"])["folder"]
    deps.store.update_doc(doc["id"], saved_path=f"{folder}/{path.name}", saved_pdf=f"{folder}/{pdf_name}" if pdf_name else None)
    return {"cover_letter": deps.store.latest_doc(lead["id"], "cover_letter"), "path": str(path), "pdf_error": pdf_error}


@router.post("/leads/{lead_id}/cover-letter/save")
def save_letter(lead_id: int, request: Request):
    """Write the letter next to the saved CV: the text, its tex and the PDF a portal wants (T69)."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    doc = _letter(deps, lead_id)
    try:
        return save_letter_files(deps, lead, doc)
    except NoApplication:
        raise ApiError(409, "no_application", "Save a CV to applications first — the letter is stored in the "
                       "same folder, next to cv.pdf.") from None
    except PathNotAllowed:
        raise ApiError(400, "path_not_allowed", "That folder is outside application_cvs/ — nothing was written") from None


Question = Annotated[str, Field(max_length=MAX_QUESTION_CHARS)]


class AnswersBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questions: list[Question] = Field(default_factory=list, max_length=20)     # from the form; the first five count
    comment: str = Field(default="", max_length=2000)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked as a fact (T135)
    language: Literal["auto", "en", "de"] = "auto"


@router.post("/leads/{lead_id}/form-answers")
def make_form_answers(lead_id: int, body: AnswersBody, request: Request):
    """Answer the standard questions and the ones pasted from the form. The stored answers are replaced."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    stated = _ticks(body.comment, body.stated)
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        answers, result = write_form_answers(lead_info(lead), posting["text"] if posting else None, profile, body.questions,
                                             body.comment.strip(),
                                             deps.language(lead, posting, body.language, body.comment, follow_cv=True).language,
                                             deps.provider_factory(), facts=_facts(deps), strict_names=_strict(deps), today=deps.today(),
                                             stated=stated)
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"form_answers": deps.store.add_doc(lead_id, "form_answers", answers_doc(answers, body.questions, body.comment.strip(), stated),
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
    kind: Literal["auto", "status", "thank_you", "after_interview"] = "auto"      # T157


def mail_kind(application: dict, today) -> str:
    """The e-mail an application needs now (T157): a thank-you on the day of the interview and the two after it
    (unless one was sent), a follow-up about the interview later; before an interview — or without one — the
    question about the application."""
    if application.get("status") != "interview":
        return "status"
    day = interview_day(application.get("interview"))
    if day is None or day > today:
        return "before"                 # T177: somebody answered — before the interview there is nothing to chase
    after = (today - day).days
    if after <= THANK_YOU_DAYS and not application["interview"].get("thanked_on"):
        return "thank_you"
    # between the thank-you and the day a follow-up is fine there is nothing to send (review 18)
    return "after_interview" if after >= INTERVIEW_FOLLOW_UP_DAYS else "wait"


@router.post("/leads/{lead_id}/follow-up")
def make_follow_up(lead_id: int, body: FollowUpBody, request: Request):
    """Draft the e-mail that asks about an application without an answer. The stored one is replaced."""
    from datetime import date
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    application = deps.store.get_application(lead_id)
    if application is None or not application.get("applied_on") or application["status"] == "to-apply":
        raise ApiError(409, "not_applied", "Mark the job applied first — the e-mail refers to the day you applied.")
    kind = mail_kind(application, deps.today()) if body.kind == "auto" else body.kind
    if kind == "before":
        raise ApiError(409, "nothing_to_send", "Nothing to send: you are in the interview stage — there is nothing to chase before the "
                                               "interview. Afterwards this is where the thank-you is drafted.")
    if kind == "wait":
        raise ApiError(409, "nothing_to_send", "Nothing to send yet: the thank-you is out, and a follow-up is fine from "
                                               f"{INTERVIEW_FOLLOW_UP_DAYS} days after the interview on.")
    met = interview_day(application.get("interview"))
    if kind != "status" and (met is None or met > deps.today()):
        raise ApiError(409, "no_interview", "This e-mail is for after an interview — set the interview's date first (Activity), "
                                            "and draft it once the interview has taken place.")
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    to = mail_contact(deps, lead_id, application, kind)
    try:
        mail, result = write_follow_up(lead_info(lead), date.fromisoformat(application["applied_on"]), profile,
                                       deps.language(lead, posting, body.language, follow_cv=True).language,
                                       deps.provider_factory(), strict_names=_strict(deps), today=deps.today(),
                                       kind=kind, interview_on=met if kind != "status" else None,
                                       contact=to["name"], address=form_of_address((posting or {}).get("text")) or "")
    except AIError as exc:
        raise ai_failed(exc) from None
    return {"follow_up": deps.store.add_doc(lead_id, "follow_up", {**mail.model_dump(), "to": to["email"], "to_name": to["name"]},
                                            result.model, deps.stamp())}


def mail_contact(deps, lead_id: int, application: dict, kind: str) -> dict[str, str]:
    """Whom a follow-up or a thank-you is addressed to (T166) — {name, email}: after an interview the interviewer,
    when the user named one; else the first person among the job's contacts (the posting's, or the user's own)."""
    meeting = application.get("interview") or {}
    lead = deps.store.get_lead(lead_id)
    people = people_view(deps.store, lead, deps.store.get_posting(lead_id))
    if kind != "status" and meeting.get("interviewer"):
        # T177: the interviewer is one of the job's contacts — their address is known; nobody's address is guessed
        known = match_contact(meeting["interviewer"], people["contacts"])
        return {"name": meeting["interviewer"], "email": (known or {}).get("email", "")}
    person = first_contact(people)
    return {"name": person["name"], "email": person["email"]} if person else {"name": "", "email": ""}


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
                                       language=deps.language(lead, posting, body.language if body else "auto", follow_cv=True).language,
                                       today=deps.today())
    except AIError as exc:
        raise ai_failed(exc) from None
    stored = deps.store.add_doc(lead_id, "interview_prep", sheet.model_dump(), result.model, deps.stamp())
    return {"interview_prep": with_bullets(stored, profile)}


# ---- interview prep for one CV version, line by line (T122) ---------------------------------------------------

def _cv_prep_kind(version_id: int) -> str:
    return f"cv_prep:{version_id}"


def _version_of(deps, version_id: int) -> dict:
    version = deps.store.get_version(version_id)
    if version is None:
        raise not_found("CV version")
    return version


@router.get("/cv-versions/{version_id}/interview-prep")
def get_cv_prep(version_id: int, request: Request):
    """The stored sheet of that CV version, or null. No AI request."""
    deps = request.app.state.deps
    version = _version_of(deps, version_id)
    return {"prep": deps.store.latest_doc(version["lead_id"], _cv_prep_kind(version_id))}


@router.post("/cv-versions/{version_id}/interview-prep")
def make_cv_prep(version_id: int, request: Request, body: PrepBody | None = None):
    """One AI request: for every bullet this CV version prints, the question it invites and the STAR story to have
    ready. A bullet that is a fact of a comment (not in the Bank) is marked `from_comment` — "be ready to explain"."""
    deps = request.app.state.deps
    version = _version_of(deps, version_id)
    lead = _lead(deps, version["lead_id"])
    # The lines are the version's own, word for word. The Bank is the one of today, in the version's category (a
    # version does not keep the Bank it was made from): what the user can back up now is what an interview asks for —
    # a comment's fact that was added to the Bank since is no longer "from a comment".
    profile = _profile(deps, {"category": version["category"]}).with_cv(version["draft"])
    stated = {p["bullet_id"]: p for p in version["outcome"]["proposed"]
              if p["bullet_id"] not in profile.bullets and p.get("added_as") not in profile.bullets}
    lines = []
    for entry_draft in version["draft"]["entries"]:
        entry = profile.entry(entry_draft["entry_id"])
        name = " · ".join(p for p in (entry.title, entry.line2_left) if p) if entry else entry_draft["entry_id"]
        lines += [CvLine(bullet_id=b["source_id"], entry=name, text=b["text"], from_comment=b["source_id"] in stated)
                  for b in entry_draft["bullets"]]
    posting = deps.store.get_posting(lead["id"])
    try:
        sheet, result = cv_prep(lead_info(lead), posting["text"] if posting else None, profile, lines, deps.provider_factory(),
                                language=body.language if body and body.language in ("en", "de") else version["language"],
                                today=deps.today())
    except ValueError as exc:
        raise ApiError(409, "nothing_to_prepare", str(exc)) from None
    except AIError as exc:
        raise ai_failed(exc) from None
    data = {**sheet.model_dump(), "version_id": version["id"], "version_n": version["n"]}
    return {"prep": deps.store.add_doc(lead["id"], _cv_prep_kind(version_id), data, result.model, deps.stamp())}
