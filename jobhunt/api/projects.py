"""Routes of "Projects for this job" (T111). Thin: validate, call `projects` / `bank` / the store, map errors.

- ideas: `POST /leads/{id}/projects/ideas` — one AI request, stored with the job; never part of a CV or the Bank.
  `PUT /projects/ideas/{id}/todo` (T132): "Build by <date>" — a date on the idea for Today to remind of, nothing else;
  `…/todo/postpone` moves it a week. The to-do ends when the user writes what they built (a draft of their own text).
- the user's own project: `POST /leads/{id}/projects/drafts` (one AI request), `PUT /projects/drafts/{id}` (their
  edit, checked again, no request), `…/preview` (the diff, writes nothing), `…/write` (the click: master_cv.tex),
  `…/use` (a new CV version with it, no AI request).
The user's own text is what they ticked "I did this" in "You said" (`stated`, SPEC D-50): the request carries the
ticked sentences, each must be a stretch of "You said" (422 `not_your_text`), and a text with no tick states
nothing — no request is spent on it, it reaches no entry, no bank and closes no to-do. What an entry says beyond
the ticked text is stored with the draft (`added`) and checked again when it is previewed or written: such an
entry is refused with `added_words` — always (SPEC D-40); the ways out are to remove the words from the entry or
to write them into "You said" and tick them. An idea alone is never a fact.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import bank
from ..ai import AIError
from ..cv.compile import CompileError
from ..cv.layout import Layout
from ..cv.pipeline import CannotFitOnePage
from ..cv.runs import EntryRefused, PlanDoesNotFit, RunConflict, UnknownVersion, _stored_layout
from ..errors import ApiError, not_found
from ..profile import ProfileError
from ..cv.commentfacts import MAX_TICK, MAX_TICKS, NotYourText, tickable, ticked
from ..projects import MAX_SAID, Idea, NothingStated, Project, check_project, clean_project, from_suggestion, idea_text, reformulate, rejected_projects, suggest_ideas
from .docs import _lead, _profile, lead_info
from .extras import ai_failed

router = APIRouter(prefix="/api")

MAX_IDEAS_PER_JOB = 30


class IdeasBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    said: str = Field(default="", max_length=MAX_SAID)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked "I did this"
    idea_id: int | None = None
    version_id: int | None = None                                   # "move into a new project": the CV version …
    bullet_id: str | None = Field(default=None, max_length=400)     # … and its bullet from a comment


class EditBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    said: str = Field(default="", max_length=MAX_SAID)
    stated: list[Annotated[str, Field(max_length=MAX_TICK)]] = Field(default_factory=list, max_length=MAX_TICKS)   # ticked "I did this"
    title: str = Field(max_length=400)
    subtitle: str = Field(default="", max_length=400)
    bullets: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=10)
    link: str = Field(default="", max_length=400)


class TargetBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["entry", "bullets"]
    section: str | None = Field(default=None, max_length=200)       # entry: the project section it goes into
    entry_id: str | None = Field(default=None, max_length=300)      # bullets: the entry they go into


class TodoBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    build_by: str = Field(pattern=r"^(\d{4}-\d{2}-\d{2})?$")           # "" drops the plan


class UseBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version_id: int
    # T196: the project entries of that CV this one takes the place of. [] = next to them; left out = the ones the
    # draft's chat turns down (`rejects` of the draft)
    replaces: list[Annotated[str, Field(max_length=400)]] | None = Field(default=None, max_length=20)


def _idea(deps, lead_id: int, idea_id: int | None) -> dict | None:
    if idea_id is None:
        return None
    idea = deps.store.get_project_idea(idea_id)
    if idea is None or idea["lead_id"] != lead_id:
        raise not_found("Project idea")
    return idea


def _draft(deps, draft_id: int) -> dict:
    draft = deps.store.get_project_draft(draft_id)
    if draft is None:
        raise not_found("Project draft")
    return draft


def _suggestions(deps, lead_id: int, entry: str = "") -> list[str]:
    """The texts that are a suggestion's, not the user's: every idea of the job and the entry the AI wrote from one."""
    return [*(idea_text(Idea.model_validate({k: i[k] for k in Idea.model_fields})) for i in deps.store.list_project_ideas(lead_id)), entry]


def _sentences(deps, lead_id: int, said: str, stated: list[str], entry: str = "") -> list[dict]:
    """"You said" as it can be ticked: [{text, hint, hint_text, ticked}]. A hint never decides (T135)."""
    suggestions = _suggestions(deps, lead_id, entry)
    out = []
    for item in tickable(said):
        if from_suggestion(item["text"], suggestions):
            item = {**item, "hint": "idea", "hint_text": "the text of an idea — tick it only if you built it"}
        out.append({**item, "ticked": item["text"] in stated})
    return out


def _stored_ticks(draft: dict) -> list[str]:
    """What of the draft's "You said" is ticked — read back, so a tick whose sentence is gone counts for nothing. A
    draft stored before ticks existed has none: the user ticks once (documented in VERIFICATION §19)."""
    return ticked(draft.get("stated") or [], [draft.get("said") or ""], stored=True)


def _rejects(deps, draft: dict) -> list[str]:
    """T196: the project entries of the Bank that this draft's "You said" turns down ("the German documents idea has
    no value — another one instead"): what "Use in this CV" offers to replace first. Deterministic, no AI request."""
    try:
        known = [(e["id"], e["title"]) for e in bank.entries(deps.cv_repo())
                 if e["section"] == "projects" and e["id"] != (draft.get("written") or {}).get("entry_id")]
    except (ProfileError, OSError):
        return []
    return rejected_projects(draft.get("said") or "", known, own=(draft.get("project") or {}).get("title", ""))


def _view(deps, draft: dict) -> dict:
    idea = deps.store.get_project_idea(draft["idea_id"]) if draft.get("idea_id") else None
    keep = ("id", "lead_id", "said", "source", "project", "added", "from_bullet", "written", "used_in", "model", "created_at", "updated_at")
    said, stated = (draft.get("said") or "").strip(), _stored_ticks(draft)
    return {**{k: draft.get(k) for k in keep}, "idea": {"id": idea["id"], "title": idea["title"]} if idea else None,
            "rejects": _rejects(deps, draft), "stated": stated, "sentences": _sentences(deps, draft["lead_id"], said, stated, draft.get("from_idea", "")),
            # there is a text, and nothing of it is ticked "I did this": it states nothing
            "nothing_stated": bool(said) and not stated}


def _ticks(said: str, stated: list[str]) -> list[str]:
    try:
        return ticked(stated, [said])
    except NotYourText as exc:
        raise ApiError(422, "not_your_text", str(exc)) from None


NOTHING_TICKED = ("Nothing of your text is ticked “I did this”. The app does not guess what you did: tick the sentences that say "
                  "what you built — a plan, an idea's text or somebody else's work stays unticked.")


def _job_layout(deps, lead_id: int) -> Layout:
    versions = deps.store.list_versions(lead_id)
    newest = deps.store.get_version(versions[-1]["id"]) if versions else None
    return deps.default_layout().merged(_stored_layout(newest))


@router.get("/leads/{lead_id}/projects")
def get_projects(lead_id: int, request: Request):
    """The ideas and drafts of the job, and where a project can go in the Bank. No AI request."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    targets = {"sections": [], "entries": []}
    try:
        entries, titles = bank.entries(deps.cv_repo()), bank.project_sections(deps.cv_repo())
    except (ProfileError, OSError):
        entries, titles = [], []
    printed = _job_layout(deps, lead_id).section_titles
    targets["sections"] = [{"title": t, "printed": printed.get(t, t), "new": False} for t in titles] or \
                          [{"title": bank.NEW_SECTION, "printed": bank.NEW_SECTION, "new": True}]
    targets["entries"] = [{k: e[k] for k in ("id", "title", "subtitle", "section")} for e in entries]
    return {"ideas": deps.store.list_project_ideas(lead["id"]),
            "drafts": [_view(deps, d) for d in deps.store.list_project_drafts(lead["id"])], "targets": targets}


@router.post("/leads/{lead_id}/projects/ideas")
def more_ideas(lead_id: int, request: Request, body: IdeasBody | None = None):
    """One AI request: 2–3 project ideas for the gaps of this posting, other than the ones the job has."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    known = deps.store.list_project_ideas(lead_id)
    if len(known) >= MAX_IDEAS_PER_JOB:
        raise ApiError(409, "enough_ideas", f"This job has {len(known)} ideas already — build one of them.")
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        ideas, result = suggest_ideas(lead_info(lead), posting["text"] if posting else None, profile, deps.provider_factory(),
                                      gaps=(deps.store.latest_analysis(lead_id) or {}).get("gaps", []),
                                      known=[i["title"] for i in known])
    except AIError as exc:
        raise ai_failed(exc) from None
    deps.store.add_project_ideas(lead_id, [i.model_dump() for i in ideas], result.model, deps.stamp())
    return {"ideas": deps.store.list_project_ideas(lead_id), "added": len(ideas)}


# ---- an idea as a to-do (T132) -------------------------------------------------------------------------------

MAX_PLAN_DAYS = 365
POSTPONE_DAYS = 7


def _any_idea(deps, idea_id: int) -> dict:
    idea = deps.store.get_project_idea(idea_id)
    if idea is None:
        raise not_found("Project idea")
    return idea


@router.put("/projects/ideas/{idea_id}/todo")
def plan_idea(idea_id: int, body: TodoBody, request: Request):
    """"Build by <date>": the user plans to build this idea. Stored on the idea, shown in Today — and nowhere else:
    a plan is no fact (no CV, no prompt, not the Bank). An empty date drops the plan. No AI request."""
    deps = request.app.state.deps
    idea = _any_idea(deps, idea_id)
    today = deps.today()
    if not body.build_by:
        deps.store.update_project_idea(idea_id, todo=None)
        return {"idea": deps.store.get_project_idea(idea_id)}
    try:
        day = date.fromisoformat(body.build_by)
    except ValueError:
        raise ApiError(422, "invalid_request", "That is not a date.") from None
    if not today <= day <= today + timedelta(days=MAX_PLAN_DAYS):
        raise ApiError(422, "invalid_request", "Choose a day from today on, within a year.")
    deps.store.update_project_idea(idea_id, todo={"build_by": day.isoformat(), "set_on": ((idea.get("todo") or {}).get("set_on") or today.isoformat()),
                                                  "done_on": None})
    return {"idea": deps.store.get_project_idea(idea_id)}


@router.post("/projects/ideas/{idea_id}/todo/postpone")
def postpone_idea(idea_id: int, request: Request):
    """"Not yet · +7" of Today's line: the plan is moved to a week from today."""
    deps = request.app.state.deps
    todo = _any_idea(deps, idea_id).get("todo")
    if not todo or todo.get("done_on"):
        raise ApiError(409, "not_planned", "Nothing is planned for this idea.")
    later = max(date.fromisoformat(todo["build_by"]), deps.today()) + timedelta(days=POSTPONE_DAYS)      # never to an earlier day
    deps.store.update_project_idea(idea_id, todo={**todo, "build_by": later.isoformat()})
    return {"idea": deps.store.get_project_idea(idea_id)}


@router.post("/leads/{lead_id}/projects/drafts")
def make_draft(lead_id: int, body: DraftBody, request: Request):
    """One AI request: what the user wrote about their project, as an entry — with what it says beyond their text."""
    deps = request.app.state.deps
    lead = _lead(deps, lead_id)
    idea = _idea(deps, lead_id, body.idea_id)
    said, from_bullet = body.said.strip(), None
    if body.version_id is not None or body.bullet_id:
        version = deps.store.get_version(body.version_id) if body.version_id is not None else None
        proposed = next((p for p in (version or {}).get("outcome", {}).get("proposed", [])
                         if p["bullet_id"] == body.bullet_id), None) if version and version["lead_id"] == lead_id else None
        if proposed is None:
            raise not_found("Bullet from a comment")
        from_bullet = {"version_id": version["id"], "bullet_id": proposed["bullet_id"], "entry_id": proposed["entry_id"]}
        said = said or proposed["text"]                     # their own statement, checked when the CV was made
    # T135: the user's own text is what they ticked; a bullet moved from a CV is a fact they ticked when it was made
    stated = [said] if from_bullet and not body.said.strip() else _ticks(said, body.stated)
    if not said and idea is None:
        raise ApiError(422, "invalid_request", "Write what you built first — or start from one of the ideas.")
    if said and not stated:                                  # no request is spent on a text that states nothing
        raise ApiError(422, "nothing_ticked", NOTHING_TICKED)
    source = "said" if stated else "idea"
    profile = _profile(deps, lead)
    posting = deps.store.get_posting(lead_id)
    try:
        project, result = reformulate("\n".join(stated), profile, deps.provider_factory(), lead=lead_info(lead),
                                      posting_text=posting["text"] if posting else None,
                                      idea=Idea.model_validate({k: idea[k] for k in Idea.model_fields}) if idea else None)
    except NothingStated as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    except AIError as exc:
        raise ai_failed(exc) from None
    if not project.title or not project.bullets:
        raise ApiError(502, "invalid_output", "The AI returned no usable entry — try again, or say a little more about the project.")
    data = {"said": said, "stated": stated, "source": source, "project": project.model_dump(), "from_bullet": from_bullet, "written": None,
            # what the AI wrote from a suggestion alone: pasted into "You said" it is still the suggestion
            "from_idea": " ".join([project.title, project.subtitle, *project.bullets]) if source == "idea" else "",
            "added": check_project(project, stated, profile)}
    draft_id = deps.store.add_project_draft(lead_id, data, result.model, deps.stamp(), idea_id=idea["id"] if idea else None)
    wrote = bool(body.said.strip())                         # a bullet moved from a CV is no "what you built" for an idea
    if idea and source == "said" and wrote and (idea.get("todo") or {}).get("build_by") and not idea["todo"].get("done_on"):
        # T132 / T135: the user wrote what they built AND ticked it "I did this" — only then is the to-do done
        deps.store.update_project_idea(idea["id"], todo={**idea["todo"], "done_on": deps.today().isoformat()})
    return {"draft": _view(deps, deps.store.get_project_draft(draft_id))}


@router.put("/projects/drafts/{draft_id}")
def edit_draft(draft_id: int, body: EditBody, request: Request):
    """The user's edit of their text or of the entry: stored and checked again. No AI request."""
    deps = request.app.state.deps
    draft = _draft(deps, draft_id)
    if draft.get("written"):
        raise ApiError(409, "already_written", "This project is in your bullet bank already — change it in master_cv.tex.")
    project = clean_project(Project(title=body.title, subtitle=body.subtitle, bullets=body.bullets, link=body.link))
    if not project.title or not project.bullets:
        raise ApiError(422, "invalid_request", "A project needs a title and at least one bullet (of at most 300 characters).")
    lead = _lead(deps, draft["lead_id"])
    said = body.said.strip()
    stated = _ticks(said, body.stated)
    source = "said" if stated or not draft.get("idea_id") else "idea"
    deps.store.update_project_draft(draft_id, deps.stamp(), said=said, stated=stated, source=source, project=project.model_dump(),
                                    added=check_project(project, stated, _profile(deps, lead)))
    return {"draft": _view(deps, deps.store.get_project_draft(draft_id))}


@router.delete("/projects/drafts/{draft_id}")
def discard_draft(draft_id: int, request: Request):
    deps = request.app.state.deps
    if _draft(deps, draft_id).get("written"):
        raise ApiError(409, "already_written", "This project is in your bullet bank — the draft is kept as its record.")
    deps.store.delete_project_draft(draft_id)
    return {"deleted": True}


def _named(words: list[str], limit: int = 8) -> str:
    return ", ".join(f"“{w}”" for w in words[:limit]) + (" …" if len(words) > limit else "")


def _added_now(deps, draft: dict) -> tuple[list[dict], str]:
    """What the stored entry says beyond what the user ticked — computed now, never taken from the stored row."""
    lead = _lead(deps, draft["lead_id"])
    stated = _stored_ticks(draft)
    source = "said" if stated or not draft.get("idea_id") else "idea"
    return check_project(Project.model_validate(draft["project"]), stated, _profile(deps, lead)), source


def _planned(deps, draft: dict, body: TargetBody, action_entry, action_bullets) -> bank.EntryAddition:
    if draft.get("written"):
        raise ApiError(409, "already_written", "This project is in your bullet bank already.")
    added, source = _added_now(deps, draft)
    words = list(dict.fromkeys(w for f in added for w in f["words"]))
    if words and not _stored_ticks(draft) and (draft.get("said") or "").strip():
        raise ApiError(409, "added_words", NOTHING_TICKED)
    if words and source == "idea":
        raise ApiError(409, "added_words", "This entry comes from a suggestion, not from something you wrote — and an idea is not a "
                                           "fact. Write under “You said” what you built, in your own words, and tick it “I did this”: only "
                                           "what is ticked there can be saved.")
    if words:
        raise ApiError(409, "added_words", f"The professional version says more than you wrote: {_named(words)}. Remove these "
                                           "words — or, if they are true, write them into your own text under “You said” and tick the sentence.")
    project = Project.model_validate(draft["project"])
    try:
        if body.target == "entry":
            if not (body.section or "").strip():
                raise ApiError(422, "invalid_request", "Choose the section the project goes into.")
            return action_entry(deps.cv_repo(), section=body.section.strip(), title=project.title, subtitle=project.subtitle,
                                bullets=project.bullets, link=project.link)
        if not body.entry_id:
            raise ApiError(422, "invalid_request", "Choose the entry the bullets go into.")
        return action_bullets(deps.cv_repo(), body.entry_id, project.bullets)
    except bank.UnknownEntry:
        raise not_found("Bank section" if body.target == "entry" else "Bank entry") from None
    except bank.AlreadyInBank:
        raise ApiError(409, "already_in_bank", "Your bullet bank already has an entry with this title."
                       if body.target == "entry" else "Your bullet bank already has one of these bullets in this entry.") from None
    except bank.InvalidBullet as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    except ProfileError as exc:
        raise ApiError(409, "profile_error", f"Your bullet bank could not be read: {exc}") from None


def _change(addition: bank.EntryAddition) -> dict:
    return {"entry_id": addition.entry_id, "entry": addition.entry, "section": addition.section, "created": addition.created,
            "new_section": addition.new_section, "bullet_ids": addition.bullet_ids, "bullets": addition.bullets,
            "diff": addition.diff, "file": bank.BANK_FILE}


@router.post("/projects/drafts/{draft_id}/preview")
def preview_write(draft_id: int, body: TargetBody, request: Request):
    """The change to master_cv.tex as a diff. Nothing is written."""
    deps = request.app.state.deps
    return _change(_planned(deps, _draft(deps, draft_id), body, bank.preview_entry, bank.preview_bullets))


@router.post("/projects/drafts/{draft_id}/write")
def write_project(draft_id: int, body: TargetBody, request: Request):
    """The user clicked: the project entry (or its bullets) is written into master_cv.tex. Not committed."""
    deps = request.app.state.deps
    draft = _draft(deps, draft_id)
    addition = _planned(deps, draft, body, bank.add_entry, bank.add_bullets)
    deps.store.set_state(bank.EDITED, bank.fingerprint(deps.cv_repo()))      # the next Commit & push offers exactly this file
    deps.store.update_project_draft(draft_id, deps.stamp(), written={
        "target": body.target, "entry_id": addition.entry_id, "entry": addition.entry, "section": addition.section,
        "bullet_ids": addition.bullet_ids, "at": deps.stamp()})
    moved = draft.get("from_bullet")
    if moved:                                                                # the fact of the comment is in the Bank now
        deps.store.mark_proposal_added(moved["version_id"], moved["bullet_id"], addition.bullet_ids[0])
    return {"draft": _view(deps, deps.store.get_project_draft(draft_id)), **_change(addition)}


@router.post("/projects/drafts/{draft_id}/use")
def use_in_cv(draft_id: int, body: UseBody, request: Request):
    """"Use in this CV": a new version of that CV with the project the user added to the Bank — put in by the app,
    fitted to one page, no AI request. `replaces` (T196): it takes the place of those project entries of the CV."""
    deps = request.app.state.deps
    draft = _draft(deps, draft_id)
    written = draft.get("written")
    if not written:
        raise ApiError(409, "not_written", "Add the project to your bullet bank first — a CV only says what the bank has.")
    version = deps.store.get_version(body.version_id)
    if version is None or version["lead_id"] != draft["lead_id"]:
        raise not_found("CV version")
    moved = draft.get("from_bullet") or {}
    in_cv = {e["entry_id"] for e in version["draft"]["entries"]}
    swap = body.replaces if body.replaces is not None else [e for e in _rejects(deps, draft) if e in in_cv]
    try:
        new_id = request.app.state.runs.add_bullets(body.version_id, written["bullet_ids"],
                                                    replaces=[moved["bullet_id"]] if moved.get("bullet_id") else [],
                                                    replace_entries=swap)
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
    except PlanDoesNotFit as exc:
        raise ApiError(409, "cannot_fit", str(exc)) from None
    except CannotFitOnePage as exc:
        raise ApiError(409, "cannot_fit", f"{exc} Regenerate the CV and ask for the project in the comment.") from None
    deps.store.update_project_draft(draft_id, deps.stamp(), used_in=new_id)
    return {"version_id": new_id}
