"""Routes of the CVs view."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ..cv.compile import CompileError
from ..errors import ApiError, not_found
from ..library import UnknownDocument, cv_ats, cv_pdf, list_cvs, starting_document

router = APIRouter(prefix="/api")


@router.get("/cvs")
def get_cvs(request: Request):
    deps = request.app.state.deps
    repo = deps.cv_repo()
    chosen = [{**c, "pdf_url": f"/api/cv-versions/{c['version_id']}/pdf"} for c in deps.store.chosen_cvs()]
    return {"cvs": [doc.public(repo) for doc in list_cvs(repo, deps.targets())], "chosen": chosen}


@router.get("/cvs/{name}/pdf")
def get_cv_pdf(name: str, request: Request):
    deps = request.app.state.deps
    try:
        path = cv_pdf(name, cv_repo=deps.cv_repo(), data_dir=deps.paths.data_dir, compiler=deps.compiler, targets=deps.targets())
    except UnknownDocument:
        raise not_found("CV") from None
    except CompileError as exc:
        raise _compile_failed(exc) from None
    return FileResponse(path, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{name}.pdf"', "Cache-Control": "no-cache"})


@router.get("/cvs/starting/{target}/pdf")
def get_starting_cv_pdf(target: str, request: Request):
    """The starting CV a job of this Target is made from: what its CV tab shows before it has a CV of its own."""
    deps = request.app.state.deps
    try:
        name = starting_document(target, deps.cv_repo(), deps.targets())
    except UnknownDocument:
        raise not_found("CV") from None
    return get_cv_pdf(name, request)


def _compile_failed(exc: CompileError) -> ApiError:
    missing = "not found" in str(exc)
    return ApiError(409 if missing else 502, "no_tectonic" if missing else "compile_failed", f"{exc}\n{exc.log_tail}".strip())


@router.get("/cvs/{name}/ats")
def get_cv_ats(name: str, request: Request):
    """How a machine reads this document's PDF."""
    deps = request.app.state.deps
    try:
        return {"name": name, "ats": cv_ats(name, cv_repo=deps.cv_repo(), data_dir=deps.paths.data_dir,
                                             compiler=deps.compiler, targets=deps.targets())}
    except UnknownDocument:
        raise not_found("CV") from None
    except CompileError as exc:
        raise _compile_failed(exc) from None
