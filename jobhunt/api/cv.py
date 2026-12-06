"""CV routes — runs, versions, PDF, pasted Posting. Thin: validate, call RunService / Store."""
from __future__ import annotations

import secrets
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from ..cv.ats import version_report
from ..cv.commentfacts import MAX_TICK, MAX_TICKS, NotYourText, tickable
from ..cv.compile import CompileError
from ..cv.layout import Layout, view as layout_view
from ..cv.runs import EntryRefused, LayoutRefused, RunConflict, UnknownLead, UnknownVersion
from ..profile import ProfileError, load_profile, normalise_text, planned
from ..projects import duplicates, project_note

from ..analysis import HAND_OVER_GAP
from ..cv.shortlist import DEFAULT_JOBS, MAX_JOBS, NoBudget, NothingToPrepare, NotPaused, QueueBusy
from ..errors import ApiError, not_found
from .extras import version_coverage
from ..leads.view import shown
from ..pack import MAX_QUESTION_CHARS
from ..posting import PostingError, fetch_for_lead, hand_over, save_posting

router = APIRouter(prefix="/api")

MAX_POSTING = 200_000
INBOX_CHARS = 30_000                 # what the bookmarklet hands over: it travels in a URL fragment


class RunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(default="", max_length=4000)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked "I did this" (T135)
    language: Literal["auto", "en", "de"] = "auto"
    category: Literal["technical", "hybrid", "business"] | None = None
    parent_version_id: int | None = None


class PackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(default="", max_length=4000)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked "I did this" (T135)
    language: Literal["auto", "en", "de"] = "auto"
    category: Literal["technical", "hybrid", "business"] | None = None
    questions: list[Annotated[str, Field(max_length=MAX_QUESTION_CHARS)]] = Field(default_factory=list, max_length=20)


class PostingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_POSTING)


@router.post("/leads/{lead_id}/cv-runs", status_code=202)
def start_run(lead_id: int, body: RunBody, request: Request):
    runs = request.app.state.runs
    try:
        run_id = runs.start(lead_id, body.comment, body.language, body.category, body.parent_version_id, stated=body.stated)
    except NotYourText as exc:
        raise ApiError(422, "not_your_text", str(exc)) from None
    except UnknownLead:
        raise not_found("Lead") from None
    except UnknownVersion:
        raise not_found("CV version") from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    return JSONResponse({"run_id": run_id}, status_code=202)


@router.post("/leads/{lead_id}/apply-pack", status_code=202)
def start_pack(lead_id: int, body: PackBody, request: Request):
    """Apply pack (T33): one run that makes the CV (if the job has none), the cover letter (if it has
    none) and answers to the form's questions. Polled like any CV run."""
    try:
        run_id = request.app.state.runs.start(lead_id, body.comment, body.language, body.category, pack=True,
                                              questions=body.questions, stated=body.stated)
    except NotYourText as exc:
        raise ApiError(422, "not_your_text", str(exc)) from None
    except UnknownLead:
        raise not_found("Lead") from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    return JSONResponse({"run_id": run_id}, status_code=202)


# ---- apply packs for the shortlist (T38) ----------------------------------------------------------

class QueueBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n: int = Field(default=DEFAULT_JOBS, ge=1, le=MAX_JOBS)


@router.get("/pack-queue")
def get_queue(request: Request, n: Annotated[int, Query(ge=1, le=MAX_JOBS)] = DEFAULT_JOBS):
    """The shortlist queue as it stands, and the saved jobs a new one would take."""
    shortlist = request.app.state.shortlist
    return {"queue": shortlist.view(), "candidates": shortlist.candidates(n)}


@router.post("/pack-queue", status_code=202)
def start_queue(body: QueueBody, request: Request):
    """Apply packs for the best `n` saved jobs, one after another."""
    try:
        view = request.app.state.shortlist.start(body.n)
    except QueueBusy:
        raise ApiError(409, "queue_busy", "Your shortlist is already being prepared (or waiting for you to resume it) — wait for it or cancel it.") from None
    except NothingToPrepare:
        raise ApiError(409, "nothing_to_prepare", "No saved job is waiting for its documents — bookmark a few jobs first.") from None
    return JSONResponse({"queue": view}, status_code=202)


@router.post("/pack-queue/resume", status_code=202)
def resume_queue(request: Request):
    """Go on with a queue that was found unfinished at start and is waiting for this click (T51)."""
    try:
        return JSONResponse({"queue": request.app.state.shortlist.go_on()}, status_code=202)
    except NotPaused:
        raise ApiError(409, "not_paused", "There is no paused shortlist to go on with.") from None
    except NoBudget as exc:
        raise ApiError(409, "budget_reached", str(exc)) from None


@router.delete("/pack-queue")
def cancel_queue(request: Request):
    """Stop after the job that is running; what was made stays."""
    return {"queue": request.app.state.shortlist.cancel()}


@router.get("/cv-runs/{run_id}")
def get_run(run_id: int, request: Request):
    run = request.app.state.runs.get(run_id)
    if run is None:
        raise not_found("CV run")
    return run


def _version(request: Request, version_id: int) -> dict:
    version = request.app.state.deps.store.get_version(version_id)
    if version is None:
        raise not_found("CV version")
    return version


@router.get("/cv-versions/{version_id}")
def get_version(version_id: int, request: Request):
    version = _version(request, version_id)
    deps = request.app.state.deps
    keywords = (deps.store.latest_analysis(version["lead_id"]) or {}).get("keywords", [])
    version["ats"] = version_report(version, deps.paths.data_dir, keywords)
    for internal in ("tex", "pdf_path"):
        version.pop(internal)
    version["coverage"] = version_coverage(version, deps)
    version["pages"] = version["outcome"].get("pages") or 1          # T199: a version made before was always one page
    _with_layout_and_bank(version, deps)
    # T135: the sentences of this CV's comments, each with whether it is ticked "I did this" — to tick afterwards
    version["said"] = request.app.state.runs.said(version)
    return version


@router.post("/cv-versions/{version_id}/fit", status_code=202)
def fit_one_page(version_id: int, request: Request):
    """"Make it fit on one page" (T199): one AI request that shortens this version; the new version names every
    bullet it took out or shortened. Nothing is cut without this request."""
    try:
        return JSONResponse({"run_id": request.app.state.runs.fit(version_id)}, status_code=202)
    except UnknownVersion:
        raise not_found("CV version") from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None


class SentencesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=4000)


@router.post("/sentences")
def split_sentences(body: SentencesBody):
    """A text of the user's as it can be ticked "I did this": its sentences and clauses, each with a hint ("looks
    like a plan") that decides nothing. Deterministic; no AI request; nothing is stored."""
    return {"sentences": tickable(body.text)}


def _with_layout_and_bank(version: dict, deps) -> None:
    """T99 / T101: what the page prints for every link and section title and where that comes from; for
    every fact of a comment, its entry's name and whether the Bank has it by now."""
    for undone in version["outcome"]["not_done"]:               # T113: a request to find or add projects has its own panel
        undone["projects"] = project_note(undone)
    try:
        profile = load_profile(deps.cv_repo(), version["category"]).with_cv(version["draft"])
    except (ProfileError, OSError):
        version["layout_view"] = None
        for proposed in version["outcome"]["proposed"]:
            proposed.update(in_bank=False, entry=proposed["entry_id"])
        version["duplicates"] = []
        version["project_entries"] = []
        return
    try:
        own = Layout.parse(version["layout"])
    except ValueError:
        own = Layout()
    version["layout_view"] = layout_view(profile, deps.default_layout(), own)
    # T195: the project entries this version prints — each can be taken out with one click, no AI request
    version["project_entries"] = [{"entry_id": e["entry_id"], "title": entry.title, "planned": planned(entry)}
                                  for e in version["draft"]["entries"]
                                  if (entry := profile.entry(e["entry_id"])) is not None and entry.section == "projects"]
    once: dict[str, dict] = {}                                  # T129: one text, one line — whatever entry an older run put it under
    for proposed in version["outcome"]["proposed"]:
        first = once.setdefault(normalise_text(proposed["text"]).rstrip("."), proposed)
        first["used"] = bool(first.get("used") or proposed.get("used"))
        if proposed.get("added_as") and not first.get("added_as"):
            first["added_as"] = proposed["added_as"]            # whichever of them was added to the Bank: it is in the Bank
    version["outcome"]["proposed"] = list(once.values())
    for proposed in version["outcome"]["proposed"]:
        entry = profile.entry(proposed["entry_id"])
        proposed["in_bank"] = proposed["bullet_id"] in profile.bullets or proposed.get("added_as") in profile.bullets
        proposed["entry"] = " · ".join(p for p in (entry.title, entry.line2_left) if p) if entry else proposed["entry_id"]
    # T121: a fact of a comment that this CV also prints as a project of the Bank
    version["duplicates"] = duplicates(version["draft"], version["outcome"]["proposed"], profile.with_bullets(
        [(p["entry_id"], p["text"]) for p in version["outcome"]["proposed"] if p["bullet_id"] not in profile.bullets]))


class LayoutBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    link_labels: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=20)
    section_titles: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=20)


@router.post("/cv-versions/{version_id}/layout")
def set_layout(version_id: int, body: LayoutBody, request: Request):
    """Link texts and section titles of this CV, set by the user (T99): a new version of the same CV, made by
    the app — no AI request. The body is everything this CV changes on top of the default of Settings."""
    try:
        layout = Layout.parse({"link_labels": body.link_labels, "section_titles": body.section_titles})
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    try:
        return {"version_id": request.app.state.runs.relayout(version_id, layout)}
    except UnknownVersion:
        raise not_found("CV version") from None
    except LayoutRefused as exc:
        raise ApiError(422, "invalid_request", " ".join(exc.reasons)) from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except CompileError as exc:
        raise ApiError(409, "compile_failed", str(exc)) from None


class DuplicateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bullet_id: str = Field(max_length=400)


@router.post("/cv-versions/{version_id}/duplicates/drop")
def drop_duplicate(version_id: int, body: DuplicateBody, request: Request):
    """"Keep only the project" (T121): a new version without the comment's bullet that a project of the same CV
    repeats — made by the app, no AI request."""
    try:
        return {"version_id": request.app.state.runs.drop_duplicate(version_id, body.bullet_id)}
    except UnknownVersion:
        raise not_found("CV version") from None
    except EntryRefused as exc:
        raise ApiError(409, "not_a_duplicate", str(exc)) from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except CompileError as exc:
        raise ApiError(409, "compile_failed", str(exc)) from None


class RemoveEntryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry_id: str = Field(max_length=400)


@router.post("/cv-versions/{version_id}/entries/remove")
def remove_entry(version_id: int, body: RemoveEntryBody, request: Request):
    """"Remove from this CV" (T195): a new version without that project entry — made by the app, no AI request;
    the bullet bank keeps the project."""
    try:
        return {"version_id": request.app.state.runs.remove_entry(version_id, body.entry_id)}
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


@router.get("/cv-versions/{version_id}/pdf")
def get_pdf(version_id: int, request: Request):
    version = _version(request, version_id)
    data_dir = request.app.state.deps.paths.data_dir.resolve()
    path = (data_dir / version["pdf_path"]).resolve()
    if not path.is_relative_to(data_dir) or not path.is_file():
        raise not_found("PDF")
    return FileResponse(path, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="cv-v{version["n"]}.pdf"'})


@router.get("/cv-versions/{version_id}/tex")
def get_tex(version_id: int, request: Request):
    return PlainTextResponse(_version(request, version_id)["tex"])


@router.put("/leads/{lead_id}/posting")
def put_posting(lead_id: int, body: PostingBody, request: Request):
    deps = request.app.state.deps
    if deps.store.get_lead(lead_id) is None:
        raise not_found("Lead")
    text = body.text.strip()
    if not text:
        deps.store.delete_posting(lead_id)
        return {"posting": None, "auto_analysis": False}
    posting = save_posting(deps.store, lead_id, text, "pasted", deps.stamp())
    return {"posting": posting, "auto_analysis": request.app.state.auto.consider(lead_id)}


@router.post("/leads/{lead_id}/posting/fetch")
def fetch_posting_route(lead_id: int, request: Request):
    """One click: try the lead's links (company site first). Blocked → the UI asks to paste."""
    deps = request.app.state.deps
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    try:
        found = fetch_for_lead(lead, deps.fetch_posting)
    except PostingError as exc:
        raise ApiError(409, "posting_blocked", str(exc)) from None
    posting = save_posting(deps.store, lead_id, found.text[:MAX_POSTING], "fetched",
                           deps.stamp(), url=found.url, meta=getattr(found, "meta", None))
    return {"posting": posting, "auto_analysis": request.app.state.auto.consider(lead_id)}


# ---- posting from the browser (T26) ---------------------------------------------------------------
# The bookmarklet does not talk to this server from the page the user is reading (that page's CSP
# would block it, and a cross-origin route would need a hole in the CSRF rule). It opens the app
# with the selected text in the URL fragment; the app's own page posts it here. The token proves
# that the hand-over comes from the user's bookmarklet and not from a link some site made up.

class InboxBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=200)
    url: str = Field(min_length=1, max_length=4000)
    text: str = Field(min_length=1, max_length=MAX_POSTING)


def bookmarklet(port: int, token: str) -> str:
    script = ("(()=>{const s=String(getSelection()).trim()||document.body.innerText;"
              f"window.open('http://127.0.0.1:{port}/#/inbox/'+encodeURIComponent(JSON.stringify("
              f"{{token:'{token}',url:location.href,text:s.slice(0,{INBOX_CHARS})}})))}})()")
    return "javascript:" + quote(script, safe="()=>{}:;,.'!+/|")


@router.get("/postings/inbox/bookmarklet")
def get_bookmarklet(request: Request):
    deps = request.app.state.deps
    token = deps.config.inbox_token()
    return {"token": token, "bookmarklet": bookmarklet(deps.paths.port, token)}


@router.post("/postings/inbox")
def posting_inbox(body: InboxBody, request: Request):
    """Text the user selected on a job page. Stored on the lead that has this page among its links;
    an unknown page is reported back so the UI can offer "Add job". Nothing is requested."""
    deps = request.app.state.deps
    if not secrets.compare_digest(body.token.encode(), deps.config.inbox_token().encode()):
        raise ApiError(403, "bad_token", "This did not come from your JobHunt bookmarklet — copy it again from Settings.")
    url = body.url.strip()
    try:
        lead_id, posting = hand_over(deps.store, url, body.text, deps.stamp())
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    if lead_id is None:
        return {"matched": False, "url": url, "lead": None, "posting": None, "auto_analysis": False}
    return {"matched": True, "url": url, "posting": posting, "auto_analysis": request.app.state.auto.consider(lead_id, min_gap=HAND_OVER_GAP),
            "lead": shown(deps.store, deps.store.get_lead(lead_id), deps.today())}
