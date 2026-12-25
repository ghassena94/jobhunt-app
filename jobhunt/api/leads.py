"""Leads routes — thin: validate, call the store, shape the answer."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from .. import careers
from ..ai import AIError
from ..applications import NotADocument, UnknownLead, apply_checklist, record_portal_opened, tick_document
from ..contacts import clean_contacts, people_view
from .docs import shown_prep, upload_view
from .extras import with_bank_coverage
from .settings import tool_checks
from ..errors import ApiError, not_found
from ..language import choices, view
from ..mailalerts.service import load_state
from ..posting import fetch_outlook
from ..setup import first_run
from ..targets import known, own_cv
from ..leads.view import applied_companies, counts, present, shown, within

router = APIRouter(prefix="/api")


class LeadPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool | None = None
    hidden: bool | None = None                  # archived — `archive_reason` says why
    archive_reason: Literal["gone", "not_for_me", "other"] | None = None      # "stale" is the app's alone
    archive_note: str | None = Field(default=None, max_length=300)
    notes: str | None = None
    category: str | None = Field(default=None, max_length=40)                 # move it: the key of a Target, or "other"


def today(request: Request):
    return request.app.state.deps.today()


def _checklist(deps, lead_id: int) -> dict:
    """The Apply checklist with the user's application facts beside the posting."""
    return apply_checklist(lead_id, deps.store, my_facts=deps.config.load().application_facts if deps.config is not None else None,
                           today=deps.today())


@router.get("/leads")
def list_leads(request: Request, since: Literal["24h", "3d", "7d", "14d", "30d", "all"] = "all",
               archived: Literal["no", "any", "stale", "gone", "not_for_me", "other"] = "no"):
    """The jobs whose Last alert is inside `since`. `archived`: "no" — the working jobs only; "any" — the archived
    jobs only; a reason — the jobs archived for it."""
    deps = request.app.state.deps
    day = today(request)
    applied, targets = applied_companies(deps.store.list_applications()), deps.targets()
    wanted = (lambda l: not l["hidden"]) if archived == "no" else (lambda l: l["hidden"]) if archived == "any" \
        else (lambda l: l["hidden"] and l["archive_reason"] == archived)
    return {"leads": [present(lead, day, applied, targets) for lead in deps.store.list_leads() if wanted(lead) and within(lead, since, day)]}


@router.get("/leads/{lead_id}")
def get_lead(lead_id: int, request: Request):
    auto = request.app.state.auto.state(lead_id)       # before the data: "not pending" must mean the analysis is in it
    detail = request.app.state.deps.store.get_lead_detail(lead_id)
    if detail is None:
        raise not_found("Lead")
    detail["lead"] = shown(request.app.state.deps.store, detail["lead"], today(request), request.app.state.deps.targets())
    detail["analysis"] = with_bank_coverage(detail["analysis"], request.app.state.deps, detail["lead"]["category"])
    detail["docs"]["interview_prep"] = shown_prep(detail["docs"]["interview_prep"], request.app.state.deps,
                                                  detail["lead"]["category"])
    detail["checklist"] = _checklist(request.app.state.deps, lead_id)
    # Where the company lists this job itself — what is remembered; a request is made on a click only
    detail["company_posting"] = careers.search(detail["lead"], request.app.state.deps.store, None, request.app.state.deps.clock())
    detail["people"] = people_view(request.app.state.deps.store, detail["lead"], detail["posting"])
    # what each language button gives for this job — shown before a request is spent
    detail["language"] = choices(detail["lead"], detail["posting"], request.app.state.deps.default_language(),
                                 detail["versions"][-1]["language"] if detail["versions"] else None)
    detail["upload"] = upload_view(request.app.state.deps, detail["lead"], detail["posting"], detail["docs"], detail["versions"])
    detail["auto_analysis"] = auto
    detail["posting_outlook"] = fetch_outlook(detail["lead"])     # Can a run read the posting itself? (no request)
    latest = detail["lead"]["cv_run"]                            # the CV tab shows why the job's latest run failed
    detail["failed_run"] = request.app.state.runs.get(latest["id"]) if latest and latest["state"] == "failed" else None
    return detail


@router.get("/leads/{lead_id}/language")
def get_language(lead_id: int, request: Request, asked: Literal["auto", "en", "de"] = "auto",
                 comment: Annotated[str, Query(max_length=2000)] = "", document: bool = False):
    """The language a CV — or, with `document`, a letter / the prep sheet / the follow-up, which follow the
    job's CV — would be written in, and why. Reads only; no AI."""
    deps = request.app.state.deps
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    return view(deps.language(lead, deps.store.get_posting(lead_id), asked, comment, follow_cv=document))


@router.post("/leads/{lead_id}/portal-opened")
def portal_opened(lead_id: int, request: Request):
    """The user clicked through to the job page from the checklist (recorded once)."""
    deps = request.app.state.deps
    try:
        record_portal_opened(lead_id, store=deps.store, clock=deps.clock)
    except UnknownLead:
        raise not_found("Lead") from None
    return {"checklist": _checklist(deps, lead_id), "events": deps.store.list_events(lead_id)}


@router.patch("/leads/{lead_id}")
def patch_lead(lead_id: int, patch: LeadPatch, request: Request):
    store, targets = request.app.state.deps.store, request.app.state.deps.targets()
    if store.get_lead(lead_id) is None:
        raise not_found("Lead")
    flags = patch.model_dump(exclude_none=True)
    if patch.category is not None and not known(targets, patch.category):
        raise ApiError(422, "invalid_request", "category: not one of your targets")
    if (flags.get("archive_reason") or flags.get("archive_note")) and "hidden" not in flags:
        raise ApiError(422, "invalid_request", "A reason is given with archiving: send hidden: true with it.")
    if "hidden" in flags:
        flags["on"] = request.app.state.deps.today().isoformat()      # since when it is archived, or kept
    store.set_lead_flags(lead_id, **flags)
    queued = bool(patch.saved) and request.app.state.auto.consider(lead_id)      # a bookmarked job is worth an analysis
    return {"lead": shown(store, store.get_lead(lead_id), today(request), targets), "auto_analysis": queued}


@router.get("/meta")
def meta(request: Request):
    deps = request.app.state.deps
    repo = deps.cv_repo()
    provider, tools = provider_status(deps), tool_checks(deps)
    return {
        "counts": counts(deps.store.list_leads()),
        "setup": setup_view(deps, provider, tools),
        "last_fetch": load_state(deps.store, deps.paths.home).get("last"),
        "cv_repo": {"path": str(repo), "ok": (_workspace(deps) or {}).get("state", "ready" if repo.is_dir() else "not_found") == "ready",
                    "error": request.app.state.repo_error},
        "workspace": _workspace(deps),                                   # the CV repo folder: chosen, and its state
        "provider": provider,
        "targets": targets_view(deps),                                   # what the candidate is looking for
        "profile": deps.candidate().view(),                              # where, how many hours, which languages
        "application_facts": len(deps.config.load().application_facts) if deps.config is not None else 0,   # how many are stated
        "tools": tools,
        "ai_budget": deps.budget.usage() if deps.budget is not None else None,          # {used, limit, left, day}
        "auto_analyse": bool(deps.config.load().auto_analyse) if deps.config is not None else False,   # Said on the Posting tab
    }


def targets_view(deps) -> list[dict]:
    """The candidate's Targets as the pages show them. `own_cv`: it has a starting CV of its own."""
    repo = deps.cv_repo()
    return [{**t.model_dump(), "own_cv": (repo / own_cv(t.key)).is_file()} for t in deps.targets()]


def _workspace(deps) -> dict | None:
    if deps.cv_folder is None:
        return None
    status = deps.cv_folder.status()
    return {"state": status["state"]}


def provider_status(deps) -> dict:
    """Is an AI connected? Cheap: builds the adapter and asks its `check()` (no model call)."""
    try:
        provider = deps.provider_factory()
        status = provider.check()
    except AIError as exc:
        return {"connected": False, "name": None, "model": None, "detail": exc.user_message}
    return {"connected": status.ok, "name": provider.name, "model": getattr(provider, "model", None),
            "detail": status.detail}


class DocumentTick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    done: bool


@router.put("/leads/{lead_id}/documents")
def put_document(lead_id: int, body: DocumentTick, request: Request):
    """A document the posting asks for is ready — or not. Only what the app can not see itself."""
    deps = request.app.state.deps
    try:
        tick_document(lead_id, body.key, body.done, store=deps.store)
        return {"checklist": _checklist(deps, lead_id)}
    except UnknownLead:
        raise not_found("Lead") from None
    except NotADocument:
        raise ApiError(422, "invalid_request", "key: not a document this posting asks for that you can tick") from None


class ContactsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contacts: list[dict]


@router.put("/leads/{lead_id}/contacts")
def put_contacts(lead_id: int, body: ContactsBody, request: Request):
    """The people of the job as the user wants them: from now on the list is theirs, not the posting's."""
    deps = request.app.state.deps
    lead = deps.store.get_lead(lead_id)
    if lead is None:
        raise not_found("Lead")
    try:
        contacts = clean_contacts(body.contacts)
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    deps.store.set_lead_people(lead_id, contacts=contacts)
    return {"people": people_view(deps.store, lead, deps.store.get_posting(lead_id))}


def setup_view(deps, provider: dict | None = None, tools: dict | None = None) -> dict:
    """The first-run steps (`setup.first_run`) from what the app has now."""
    config = deps.config.load()
    provider = provider if provider is not None else provider_status(deps)
    tools = tools if tools is not None else tool_checks(deps)
    return first_run(provider=provider, cv_repo=deps.cv_repo(), tectonic=tools["tectonic"], store=deps.store,
                     ai_tested=config.ai_tested, profile_saved=config.profile_confirmed, candidate=deps.candidate(), targets=deps.targets(),
                     mailbox=bool(config.gmail_address and deps.gmail is not None and deps.gmail.get()),
                     fetched=load_state(deps.store, deps.paths.home).get("last") is not None)
