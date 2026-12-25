"""Adding a job by hand."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ..careers import seed_sources
from ..clock import local_day, stamp
from ..errors import ApiError
from ..leads.jobs import add_job_by_hand
from ..leads.view import shown

router = APIRouter(prefix="/api")


class NewLead(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=40)      # the key of a Target; none: the title decides
    url: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=200)
    label: str = Field(default="", max_length=100)


@router.post("/leads")
def add_lead(body: NewLead, request: Request):
    """Add a job by hand. A job already known (same link, or same company and title) is not added twice."""
    deps = request.app.state.deps
    now = deps.clock()
    try:
        lead_id, created = add_job_by_hand(deps.store, targets=deps.targets(), today=local_day(now), now=stamp(now), **body.model_dump())
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    seed_sources(deps.store, stamp(now))                     # a link to the company's own board makes it the company's source
    lead = shown(deps.store, deps.store.get_lead(lead_id), local_day(now), deps.targets())
    return JSONResponse({"lead": lead, "created": created}, status_code=201 if created else 200)
