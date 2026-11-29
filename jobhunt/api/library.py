"""Routes of the CVs and Research views (T23)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ..cv.compile import CompileError
from ..errors import ApiError, not_found
from ..library import UnknownDocument, cv_ats, cv_pdf, list_cvs, list_reports, read_report

router = APIRouter(prefix="/api")


@router.get("/cvs")
def get_cvs(request: Request):
    deps = request.app.state.deps
    repo = deps.cv_repo()
    return {"cvs": [doc.public(repo) for doc in list_cvs(repo, deps.store)]}


@router.get("/cvs/{name}/pdf")
def get_cv_pdf(name: str, request: Request):
    deps = request.app.state.deps
    try:
        path = cv_pdf(name, cv_repo=deps.cv_repo(), store=deps.store, data_dir=deps.paths.data_dir, compiler=deps.compiler)
    except UnknownDocument:
        raise not_found("CV") from None
    except CompileError as exc:
        raise _compile_failed(exc) from None
    return FileResponse(path, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{name}.pdf"', "Cache-Control": "no-cache"})


def _compile_failed(exc: CompileError) -> ApiError:
    missing = "not found" in str(exc)
    return ApiError(409 if missing else 502, "no_tectonic" if missing else "compile_failed", f"{exc}\n{exc.log_tail}".strip())


@router.get("/cvs/{name}/ats")
def get_cv_ats(name: str, request: Request):
    """How a machine reads this document's PDF (T40)."""
    deps = request.app.state.deps
    try:
        return {"name": name, "ats": cv_ats(name, cv_repo=deps.cv_repo(), store=deps.store, data_dir=deps.paths.data_dir,
                                             compiler=deps.compiler)}
    except UnknownDocument:
        raise not_found("CV") from None
    except CompileError as exc:
        raise _compile_failed(exc) from None


@router.get("/reports")
def get_reports(request: Request):
    return {"reports": list_reports(request.app.state.deps.paths.reports_dir)}


@router.get("/reports/{name}")
def get_report(name: str, request: Request):
    try:
        return read_report(request.app.state.deps.paths.reports_dir, name)
    except UnknownDocument:
        raise not_found("Report") from None
