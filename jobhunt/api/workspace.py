"""CV repo folder routes: what state the folder is in, and "Import your CV" — a bullet bank written into the
folder when the candidate clicks. Nothing here runs git."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..ai import AIError
from ..cvimport import ImportProposal, SourceError
from ..cvimport.propose import NeedsAI
from ..cvimport.service import UnknownSource
from ..cvimport.source import MAX_BYTES
from ..cvimport.write import WriteError
from ..errors import ApiError

router = APIRouter(prefix="/api/workspace")


def view(deps) -> dict:
    return deps.cv_folder.status()


@router.get("")
def get_workspace(request: Request):
    return view(request.app.state.deps)


# ---- import any CV ---------------------------------------------------------------------------------------

class WorkspaceFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file: str = Field(min_length=1, max_length=300)


class ProposeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(max_length=40)
    use_ai: bool = False


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(max_length=40)
    proposal: ImportProposal


class WriteBody(ReviewBody):
    allow_added: bool = False          # "these words are not in my CV, and they are true" — the user's own statement


def _source_view(source_id: str, source) -> dict:
    return {"source_id": source_id, "name": source.name, "kind": source.kind, "described": source.described,
            "chars": len(source.text), "text": source.text, "has_outline": source.outline is not None}


def _gone() -> ApiError:
    return ApiError(409, "import_source_gone", "JobHunt was restarted since the file was read — choose the file again")


@router.post("/import/read")
async def read_cv(request: Request, name: str = ""):
    """Read the CV: JSON `{"file": "main.tex"}` for a file of the workspace, or the file itself as the body
    (`?name=cv.pdf`, any other content type). Nothing is written and no AI is asked."""
    service = request.app.state.cv_import
    try:
        if request.headers.get("content-type", "").startswith("application/json"):
            try:
                body = WorkspaceFile.model_validate(await request.json())
            except ValueError:
                raise ApiError(422, "invalid_request", "file: the name of a .tex file of the workspace") from None
            return _source_view(*service.read_workspace_file(body.file))
        if int(request.headers.get("content-length") or 0) > MAX_BYTES:
            raise SourceError("This file is larger than 10 MB — that is not a CV")
        return _source_view(*service.read_upload(name, await request.body()))
    except SourceError as exc:
        raise ApiError(422, "import_unreadable", str(exc)) from None


@router.post("/import/propose")
def propose_bank(body: ProposeBody, request: Request):
    """A bullet bank for what was read: no request for a file whose structure the app reads itself, one AI
    request otherwise (or when `use_ai` asks for it)."""
    deps, service = request.app.state.deps, request.app.state.cv_import
    from .extras import ai_failed
    try:
        source = service.source(body.source_id)
        provider = None
        if source.outline is None or body.use_ai:
            try:
                provider = deps.provider_factory()
            except AIError:
                if source.outline is None:
                    raise NeedsAI() from None
        return service.propose(body.source_id, provider, use_ai=body.use_ai)
    except UnknownSource:
        raise _gone() from None
    except NeedsAI:
        raise ApiError(409, "import_needs_ai", "This kind of file has no structure the app can read by itself — connect an AI "
                       "(Settings → AI connection) and try again. It is asked once, to sort your own text.") from None
    except AIError as exc:
        raise ai_failed(exc) from None


@router.post("/import/check")
def check_proposal(body: ReviewBody, request: Request):
    """The diff check of an edited proposal against what was read."""
    try:
        return request.app.state.cv_import.review(body.source_id, body.proposal)
    except UnknownSource:
        raise _gone() from None


@router.post("/import/write")
def write(body: WriteBody, request: Request):
    deps, state = request.app.state.deps, request.app.state
    try:
        written = state.cv_import.write(body.source_id, body.proposal, body.allow_added)
    except UnknownSource:
        raise _gone() from None
    except WriteError as exc:
        raise ApiError(409, "import_refused", str(exc)) from None
    from ..cvrepo import read_cv_repo
    state.repo_error = read_cv_repo(deps)
    return {"written": written, "workspace": view(deps)}
