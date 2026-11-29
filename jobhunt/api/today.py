"""Today routes (T36) — thin: the view is `today.today_view`."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..today import mark_seen, today_view, unsave_closed

router = APIRouter(prefix="/api")


def _view(deps) -> dict:
    return today_view(deps.store, deps.clock().astimezone().date())


@router.get("/today")
def get_today(request: Request):
    return _view(request.app.state.deps)


@router.post("/today/seen")
def seen(request: Request):
    """The user has looked at the new leads: from now on only later ones are new."""
    deps = request.app.state.deps
    mark_seen(deps.store, deps.clock().isoformat(timespec="seconds"))
    return _view(deps)


@router.post("/today/unsave-closed")
def unsave(request: Request):
    """Remove the saved jobs that have closed or left the lists from Saved (T45). Nothing is deleted."""
    deps = request.app.state.deps
    removed = unsave_closed(deps.store, deps.clock().astimezone().date())
    return {**_view(deps), "removed": removed}
