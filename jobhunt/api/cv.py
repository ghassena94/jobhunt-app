"""CV routes — runs, versions, PDF, pasted Posting. Thin: validate, call RunService / Store."""
from __future__ import annotations

import secrets
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from ..cv.ats import version_report
from ..cv.changes import diff_versions
from ..cv.compile import CompileError
from ..cv.layout import CONTACT_FIELDS, FIXED_TITLES, Layout, contact as header_contact, links as header_links, view as layout_view
from .. import bank
from ..cv.edit import EditRefused, section_key
from ..cv.render import printed_group, printed_sections, printed_titles
from ..cv.draft import CvDraft, is_local
from ..cv.runs import EntryRefused, LayoutRefused, RunConflict, UnknownLead, UnknownVersion
from ..profile import ProfileError, load_profile, normalise_text
from ..projects import duplicates, project_note

from ..analysis import HAND_OVER_GAP
from ..errors import ApiError, not_found
from .extras import version_coverage
from .pastprojects import MAX_TICKED, Ticked, picked
from ..leads.view import shown
from ..targets import known
from ..posting import PostingError, fetch_for_lead, hand_over, save_posting

router = APIRouter(prefix="/api")

MAX_POSTING = 200_000
INBOX_CHARS = 30_000                 # what the bookmarklet hands over: it travels in a URL fragment


class RunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(default="", max_length=4000)
    language: Literal["auto", "en", "de"] = "auto"
    category: str | None = Field(default=None, max_length=40)      # the Target whose starting CV it is made from
    parent_version_id: int | None = None
    # the Past projects to print as they are, and no other of the bank; []: no projects; left out: the AI chooses
    projects: list[Ticked] | None = Field(default=None, max_length=MAX_TICKED)


class PostingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_POSTING)


@router.post("/leads/{lead_id}/cv-runs", status_code=202)
def start_run(lead_id: int, body: RunBody, request: Request):
    runs = request.app.state.runs
    parent = request.app.state.deps.store.get_version(body.parent_version_id) if body.parent_version_id is not None else None
    # a CV can be revised after its Target was deleted
    if body.category is not None and not known(request.app.state.deps.targets(), body.category) and body.category != (parent or {}).get("category"):
        raise ApiError(422, "invalid_request", "category: not one of your targets")
    picks = None if body.projects is None else picked(request.app.state.deps, body.projects)
    try:
        run_id = runs.start(lead_id, body.comment, body.language, body.category, body.parent_version_id, picks)
    except UnknownLead:
        raise not_found("Lead") from None
    except UnknownVersion:
        raise not_found("CV version") from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    return JSONResponse({"run_id": run_id}, status_code=202)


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
    tex = version.pop("tex")
    version.pop("pdf_path")
    version["coverage"] = version_coverage(version, deps)
    version["pages"] = version["outcome"].get("pages") or 1          # A version made before was always one page
    _with_layout_and_bank(version, deps, tex)
    # what the app did to the AI's draft ("Done by the app" under What changed), lines too wide for the margin and
    # Bank bullets put into a German CV in English
    version["notes"] = [f for f in (version.pop("guard") or {}).get("findings", []) if f.get("action") != "flagged" or f.get("rule") in ("margin", "language")]
    return version


@router.post("/cv-versions/{version_id}/fit", status_code=202)
def fit_one_page(version_id: int, request: Request):
    """"Make it fit on one page": one AI request that shortens this version; the new version names every
    bullet it took out or shortened. Nothing is cut without this request."""
    try:
        return JSONResponse({"run_id": request.app.state.runs.fit(version_id)}, status_code=202)
    except UnknownVersion:
        raise not_found("CV version") from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None


def _editor(version: dict, profile, deps) -> dict:
    """The CV as it is printed, piece by piece, for "Edit this CV" — every section with its key, every entry
    with its heading, every bullet with its id. `local`: of this CV only (not in the bank); `in_bank`: the bank has
    a bullet with this text in that entry / a project with this title by now."""
    try:
        bank_entries = {e["id"]: e for e in bank.entries(deps.cv_repo())}
        bank_sections = bank.project_sections(deps.cv_repo())
        bank_profile = load_profile(deps.cv_repo(), version["category"])
    except (ProfileError, OSError):
        bank_entries, bank_sections, bank_profile = {}, [], None
    titles = {normalise_text(e["title"]) for e in bank_entries.values()}
    known = {(b.entry_id, normalise_text(b.text)) for b in bank_profile.bullets.values()} if bank_profile else set()
    draft = CvDraft.model_validate(version["draft"])
    sections = []
    layout = deps.default_layout().merged(_stored(version))
    for title, chosen in printed_sections(profile, draft, layout):
        first = chosen[0][0]
        sections.append({"key": section_key(first), "layout_key": FIXED_TITLES.get(first.section, first.section_title), "kind": first.section, "title": title, "section_title": first.section_title,
                         "entries": [{"entry_id": e.id, "title": e.title, "right": e.right, "line2_left": e.line2_left,
                                      "line2_right": e.line2_right, "local": e.origin == "cv",
                                      "in_bank": e.origin != "cv" or normalise_text(e.title) in titles,
                                      "bullets": [{"id": b.source_id, "text": b.text, "local": b.source_id not in (bank_profile.bullets if bank_profile else {}),
                                                   "in_bank": (e.id, normalise_text(b.text)) in known} for b in bullets]}
                                     for e, bullets in chosen]})
    titles = printed_titles(profile, draft.language, layout)
    groups = []
    for drafted in draft.skills:
        if (group := profile.group(drafted.group_id)) is not None and drafted.items:
            label, items = printed_group(group, drafted.items, draft.language)
            groups.append({"id": group.id, "label": label, "items": items, "local": is_local(group.id)})
    return {"summary": draft.summary, "summary_title": {"title": titles["summary"], "layout_key": FIXED_TITLES["summary"]},
            "skills": groups, "skills_title": {"title": titles["skills"], "layout_key": profile.skills_title}, "sections": sections,
            "project_sections": list(dict.fromkeys(bank_sections
                                                   + [s["section_title"] for s in sections if s["kind"] == "projects"]))}


def _layout_changes(before: dict, after: dict, tex: str) -> list[dict]:
    """What the header and the section titles of a version print that the version before did not: {"what", "before", "after"}.
    The header is read from the two files; a title is compared as each version set it."""
    def header(source: str) -> dict[str, str]:
        preamble = source.split("\\begin{document}")[0]
        fields = {CONTACT_FIELDS[f]: text for f, text in header_contact(preamble).items()}
        return {**fields, **{f"{link.name} link": link.text for link in header_links(preamble)}}

    was, now = header(before["tex"]), header(tex)
    out = [{"what": what, "before": was[what], "after": text} for what, text in now.items() if what in was and was[what] != text]
    old, new = _stored(before).section_titles, _stored(after).section_titles
    return out + [{"what": "Section title", "before": old.get(t, t), "after": new.get(t, t)}
                  for t in dict.fromkeys([*old, *new]) if old.get(t, t) != new.get(t, t)]


def _stored(version: dict) -> Layout:
    try:
        return Layout.parse(version["layout"])
    except ValueError:
        return Layout()


def _with_layout_and_bank(version: dict, deps, tex: str = "") -> None:
    """What the page prints for every link and section title and where that comes from; for
    every fact of a comment, its entry's name and whether the Bank has it by now."""
    for undone in version["outcome"]["not_done"]:               # A request to find or add projects has its own panel
        undone["projects"] = project_note(undone)
    version["since_previous"] = None
    try:
        bank_profile = load_profile(deps.cv_repo(), version["category"])
        profile = bank_profile.with_cv(version["draft"])
    except (ProfileError, OSError):
        version["layout_view"] = None
        for proposed in version["outcome"]["proposed"]:
            proposed.update(in_bank=False, entry=proposed["entry_id"])
        version["duplicates"] = []
        version["project_entries"] = []
        version["editor"] = None
        return
    try:
        own = Layout.parse(version["layout"])
    except ValueError:
        own = Layout()
    version["layout_view"] = layout_view(profile, deps.default_layout(), own)
    # what this version's file prints for each link — a default of Settings set later is not in it until Apply
    preamble = tex.split("\\begin{document}")[0]
    printed, fields = {link.url: link.text for link in header_links(preamble)}, header_contact(preamble)
    for link in version["layout_view"]["links"]:
        link["printed"] = printed.get(link["url"], link["label"])
    for field in version["layout_view"]["contact"]:
        field["printed"] = fields.get(field["field"], field["label"])
    # the user, 15 Dec 2026: every change of this version against the one it was made from is shown in What changed
    parent = deps.store.get_version(version["parent_version_id"]) if version.get("parent_version_id") else None
    if parent is not None:
        try:
            before = CvDraft.model_validate(parent["draft"])
            version["since_previous"] = {"n": parent["n"], **diff_versions(bank_profile.with_cv(parent["draft"]), before,
                                                                           profile, CvDraft.model_validate(version["draft"]))}
            layout = _layout_changes(parent, version, tex)
            version["since_previous"].update(layout=layout, count=version["since_previous"]["count"] + len(layout))
        except ValueError:
            version["since_previous"] = None
    # The project entries this version prints — each can be taken out with one click, no AI request
    # … with why the AI chose it, and whether it is the project the AI added for this job
    reasons = {r["entry_id"]: r["reason"] for r in version["draft"].get("project_reasons", [])}
    new = (version["draft"].get("new_project") or {}).get("entry_id")
    version["project_entries"] = [{"entry_id": e["entry_id"], "title": entry.title, "reason": reasons.get(e["entry_id"], ""),
                                   "new": e["entry_id"] == new}
                                  for e in version["draft"]["entries"]
                                  if (entry := profile.entry(e["entry_id"])) is not None and entry.section == "projects"]
    version["editor"] = _editor(version, profile, deps)
    once: dict[str, dict] = {}                                  # One text, one line — whatever entry an older run put it under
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
    # A fact of a comment that this CV also prints as a project of the Bank
    version["duplicates"] = duplicates(version["draft"], version["outcome"]["proposed"], profile.with_bullets(
        [(p["entry_id"], p["text"]) for p in version["outcome"]["proposed"] if p["bullet_id"] not in profile.bullets]))


class LayoutBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    link_labels: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=20)
    section_titles: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=20)
    contact: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=10)


@router.post("/cv-versions/{version_id}/layout")
def set_layout(version_id: int, body: LayoutBody, request: Request):
    """Name, contact data, link texts and section titles of this CV, set by the user: a new version of the same CV, made by
    the app — no AI request. The body is everything this CV changes on top of the default of Settings."""
    try:
        layout = Layout.parse({"link_labels": body.link_labels, "section_titles": body.section_titles, "contact": body.contact})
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
    """"Keep only the project": a new version without the comment's bullet that a project of the same CV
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


class NotDoneBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: int = Field(ge=0, le=100)
    request: str = Field(max_length=4000)


@router.post("/cv-versions/{version_id}/not-done/drop")
def drop_not_done(version_id: int, body: NotDoneBody, request: Request):
    """Delete one "not done" item of this version: the warning goes, the version itself is not changed."""
    store = request.app.state.deps.store
    if store.get_version(version_id) is None:
        raise not_found("CV version")
    if not store.drop_not_done(version_id, body.index, body.request):
        raise ApiError(409, "not_done_changed", "This item is not there any more — reload the CV.")
    return {"ok": True}


class EditBody(BaseModel):
    """One edit of a CV version by hand. Which fields count depends on `op` (`cv.edit.apply_edit`)."""
    model_config = ConfigDict(extra="forbid")
    op: Literal["delete_bullet", "delete_entry", "delete_section", "edit_bullet", "edit_summary", "rename_entry", "add_bullet",
                "add_entry", "move_bullet", "move_entry", "edit_skills", "add_skills", "delete_skills", "move_skills"]
    bullet_id: str | None = Field(default=None, max_length=400)
    entry_id: str | None = Field(default=None, max_length=400)
    group_id: str | None = Field(default=None, max_length=400)         # of a skill group; its name is `title`, its skills are `text`
    section: str | None = Field(default=None, max_length=200)          # delete_section: its key; add_entry: education | work | projects
    section_title: str | None = Field(default=None, max_length=200)    # add_entry: the project section it goes into
    text: str | None = Field(default=None, max_length=4000)
    title: str | None = Field(default=None, max_length=1000)
    right: str | None = Field(default=None, max_length=1000)
    line2_left: str | None = Field(default=None, max_length=1000)
    line2_right: str | None = Field(default=None, max_length=1000)
    bullets: list[Annotated[str, Field(max_length=4000)]] | None = Field(default=None, max_length=10)
    direction: Literal["up", "down"] | None = None


@router.post("/cv-versions/{version_id}/edit")
def edit_version(version_id: int, body: EditBody, request: Request):
    """The user edits their CV: delete a bullet, an entry or a section, rewrite a bullet or the summary, change
    a heading or a skill group, add a bullet, an entry or a skill group, move one — a new version made by the app at once. No AI request; the bullet
    bank is not written (what is added is of this CV only, until "Save to bank")."""
    try:
        return {"version_id": request.app.state.runs.edit(version_id, body.model_dump(exclude_none=True))}
    except UnknownVersion:
        raise not_found("CV version") from None
    except EditRefused as exc:
        raise ApiError(409, "edit_refused", str(exc)) from None
    except RunConflict:
        raise ApiError(409, "run_conflict", "A CV is already being made for this job") from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    except CompileError as exc:
        raise ApiError(409, "compile_failed", str(exc)) from None


class EntryBankBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry_id: str = Field(max_length=400)


@router.post("/cv-versions/{version_id}/entries/bank")
def save_entry_to_bank(version_id: int, body: EntryBankBody, request: Request):
    """"Save to bank" of a project this CV has of its own: the entry — its heading and its bullets as this
    version prints them — is written into master_cv.tex, into the project section it stands in. The user's click;
    not committed. (A bullet goes through `POST /bank/bullets`.)"""
    deps = request.app.state.deps
    version = _version(request, version_id)
    printed = next((e for e in version["draft"]["entries"] if e["entry_id"] == body.entry_id), None)
    try:
        entry = load_profile(deps.cv_repo(), version["category"]).with_cv(version["draft"]).entry(body.entry_id)
    except (ProfileError, OSError) as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    if printed is None or entry is None:
        raise not_found("Entry of this CV")
    if entry.origin != "cv":
        raise ApiError(409, "already_in_bank", "This entry is in your bullet bank already.")
    if entry.section != "projects":
        raise ApiError(409, "edit_refused", "Only a project can be saved as a new entry here — a degree or a job has dates and "
                                            "places that belong into master_cv.tex by hand.")
    try:
        addition = bank.add_entry(deps.cv_repo(), section=entry.section_title, title=entry.title, subtitle=entry.right,
                                  bullets=[b["text"] for b in printed["bullets"]], link=entry.line2_left)
    except bank.UnknownEntry:
        raise ApiError(409, "edit_refused", f"Your bullet bank has no section “{entry.section_title}” — add it to master_cv.tex first.") from None
    except bank.AlreadyInBank:
        raise ApiError(409, "already_in_bank", "Your bullet bank already has an entry with this title.") from None
    except bank.InvalidBullet as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None
    return {"entry_id": addition.entry_id, "entry": addition.entry, "section": addition.section, "bullet_ids": addition.bullet_ids,
            "diff": addition.diff, "file": bank.BANK_FILE}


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
    posting = save_posting(deps.store, lead_id, text, "pasted", deps.stamp(), max_hours=deps.candidate().max_hours)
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
                           deps.stamp(), url=found.url, meta=getattr(found, "meta", None), max_hours=deps.candidate().max_hours)
    return {"posting": posting, "auto_analysis": request.app.state.auto.consider(lead_id)}


# ---- posting from the browser ---------------------------------------------------------------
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
        lead_id, posting = hand_over(deps.store, url, body.text, deps.stamp(), deps.candidate().max_hours)
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    if lead_id is None:
        return {"matched": False, "url": url, "lead": None, "posting": None, "auto_analysis": False}
    return {"matched": True, "url": url, "posting": posting, "auto_analysis": request.app.state.auto.consider(lead_id, min_gap=HAND_OVER_GAP),
            "lead": shown(deps.store, deps.store.get_lead(lead_id), deps.today(), deps.targets())}
