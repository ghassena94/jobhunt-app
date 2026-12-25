"""First-run setup routes (`setup.first_run`): the steps, skipping one for now, and the job-alert guide."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..alertguide import alert_guide
from ..errors import ApiError
from ..setup import skip
from .leads import setup_view

router = APIRouter(prefix="/api/setup")


@router.get("")
def steps(request: Request):
    return setup_view(request.app.state.deps)


def _skip(request: Request, key: str, skipped: bool) -> dict:
    deps = request.app.state.deps
    try:
        skip(deps.store, key, skipped)
    except KeyError:
        raise ApiError(404, "not_found", "No such setup step") from None
    return setup_view(deps)


@router.post("/steps/{key}/skip")
def skip_step(key: str, request: Request):
    """Skip a step for now: the card can be done without it; #/setup and Settings bring it back."""
    return _skip(request, key, True)


@router.delete("/steps/{key}/skip")
def unskip_step(key: str, request: Request):
    return _skip(request, key, False)


@router.get("/alert-guide")
def guide(request: Request):
    deps = request.app.state.deps
    return alert_guide(deps.candidate(), deps.targets())
