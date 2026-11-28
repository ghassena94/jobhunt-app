"""CV routes — runs, versions, PDF, pasted Posting. Thin: validate, call RunService / Store."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from ..cv.runs import RunConflict, UnknownLead, UnknownVersion
from ..errors import ApiError, not_found
from .extras import version_coverage
from ..posting import PostingError, fetch_for_lead, save_posting

router = APIRouter(prefix="/api")

MAX_POSTING = 200_000


class RunBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(default="", max_length=4000)
    language: Literal["auto", "en", "de"] = "auto"
    category: Literal["technical", "hybrid", "business"] | None = None
    parent_version_id: int | None = None


class PostingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_POSTING)


@router.post("/leads/{lead_id}/cv-runs", status_code=202)
def start_run(lead_id: int, body: RunBody, request: Request):
    runs = request.app.state.runs
    try:
        run_id = runs.start(lead_id, body.comment, body.language, body.category, body.parent_version_id)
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
    for internal in ("tex", "pdf_path"):
        version.pop(internal)
    version["coverage"] = version_coverage(version, request.app.state.deps)
    return version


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
        return {"posting": None}
    return {"posting": save_posting(deps.store, lead_id, text, "pasted", deps.clock().isoformat(timespec="seconds"))}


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
    return {"posting": save_posting(deps.store, lead_id, found.text[:MAX_POSTING], "fetched",
                                    deps.clock().isoformat(timespec="seconds"), url=found.url)}
