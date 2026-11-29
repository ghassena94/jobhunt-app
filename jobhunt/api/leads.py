"""Leads routes — thin: validate, call the store, shape the answer."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from ..ai import AIError
from ..applications import apply_checklist
from .docs import shown_prep
from .extras import with_bank_coverage
from .settings import tool_checks
from ..errors import not_found
from ..leads.view import applied_companies, present, shown

router = APIRouter(prefix="/api")


class LeadPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool | None = None
    hidden: bool | None = None
    notes: str | None = None
    category: Literal["technical", "hybrid", "business"] | None = None


def today(request: Request):
    return request.app.state.deps.clock().astimezone().date()


@router.get("/leads")
def list_leads(request: Request):
    deps = request.app.state.deps
    day = today(request)
    applied = applied_companies(deps.store.list_applications())
    return {"leads": [present(lead, day, applied) for lead in deps.store.list_leads()]}


@router.get("/leads/{lead_id}")
def get_lead(lead_id: int, request: Request):
    auto = request.app.state.auto.state(lead_id)       # before the data: "not pending" must mean the analysis is in it
    detail = request.app.state.deps.store.get_lead_detail(lead_id)
    if detail is None:
        raise not_found("Lead")
    detail["lead"] = shown(request.app.state.deps.store, detail["lead"], today(request))
    detail["analysis"] = with_bank_coverage(detail["analysis"], request.app.state.deps, detail["lead"]["category"])
    detail["docs"]["interview_prep"] = shown_prep(detail["docs"]["interview_prep"], request.app.state.deps,
                                                  detail["lead"]["category"])
    detail["checklist"] = apply_checklist(lead_id, request.app.state.deps.store)
    detail["auto_analysis"] = auto
    return detail


@router.post("/leads/{lead_id}/portal-opened")
def portal_opened(lead_id: int, request: Request):
    """The user clicked through to the job page from the checklist (recorded once)."""
    deps = request.app.state.deps
    if deps.store.get_lead(lead_id) is None:
        raise not_found("Lead")
    if not any(e["kind"] == "portal_opened" for e in deps.store.list_events(lead_id)):
        deps.store.add_event(lead_id, deps.clock().isoformat(timespec="seconds"), "portal_opened")
    return {"checklist": apply_checklist(lead_id, deps.store), "events": deps.store.list_events(lead_id)}


@router.patch("/leads/{lead_id}")
def patch_lead(lead_id: int, patch: LeadPatch, request: Request):
    store = request.app.state.deps.store
    if store.get_lead(lead_id) is None:
        raise not_found("Lead")
    store.set_lead_flags(lead_id, **patch.model_dump(exclude_none=True))
    queued = bool(patch.saved) and request.app.state.auto.consider(lead_id)      # a bookmarked job is worth an analysis
    return {"lead": shown(store, store.get_lead(lead_id), today(request)), "auto_analysis": queued}


@router.get("/meta")
def meta(request: Request):
    deps = request.app.state.deps
    leads = [present(lead, today(request)) for lead in deps.store.list_leads()]
    counts = {"all": len(leads)}
    for scope in ("berlin", "remote", "alerts"):
        counts[scope] = sum(scope in lead["scopes"] for lead in leads)
    counts["saved"] = sum(lead["saved"] for lead in leads)
    counts["applied"] = sum(lead["application_status"] not in (None, "to-apply") for lead in leads)
    repo = deps.cv_repo()
    return {
        "counts": counts,
        "last_import": deps.store.last_import(),
        "cv_repo": {"path": str(repo), "ok": (repo / "application_cvs").is_dir(),
                    "error": request.app.state.import_error},
        "provider": provider_status(deps),
        "application_facts": len(deps.config.load().application_facts) if deps.config is not None else 0,   # how many are stated (T34)
        "tools": tool_checks(deps),
    }


def provider_status(deps) -> dict:
    """Is an AI connected? Cheap: builds the adapter and asks its `check()` (no model call)."""
    try:
        provider = deps.provider_factory()
        status = provider.check()
    except AIError as exc:
        return {"connected": False, "name": None, "model": None, "detail": exc.user_message}
    return {"connected": status.ok, "name": provider.name, "model": getattr(provider, "model", None),
            "detail": status.detail}
