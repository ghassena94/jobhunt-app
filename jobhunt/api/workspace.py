"""CV workspace routes (iteration 11): where the CV repo comes from — connect, check, forget the token.
The token is write-only: no answer of these routes contains it."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..ai import AIError
from ..cvimport import ImportProposal, SourceError
from ..cvimport.propose import NeedsAI
from ..cvimport.service import UnknownSource
from ..cvimport.source import MAX_BYTES
from ..cvimport.write import WriteError
from ..errors import ApiError
from ..gitrepo import GitError, explain
from ..workspace import WorkspaceError

router = APIRouter(prefix="/api/workspace")


class Connection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["overleaf", "github", "local"]
    address: str = Field(default="", max_length=600)       # the Git address, or the folder's path
    token: str = Field(default="", max_length=400)

    def __repr__(self) -> str:                             # never the token
        return f"Connection(kind={self.kind!r})"

    __str__ = __repr__


def view(deps) -> dict:
    return {**deps.workspaces.status(), "token": deps.workspaces.token_view()}


@router.get("")
def get_workspace(request: Request):
    return view(request.app.state.deps)


@router.post("/check")
def check(body: Connection, request: Request):
    """Can the repository be reached with this token? Saves nothing."""
    try:
        return request.app.state.deps.workspaces.check(body.kind, body.address, body.token)
    except WorkspaceError as exc:
        return {"ok": False, "message": str(exc)}


@router.post("/connect")
def connect(body: Connection, request: Request):
    deps, state = request.app.state.deps, request.app.state
    try:
        result = deps.workspaces.connect(body.kind, body.address, body.token)
    except WorkspaceError as exc:
        raise ApiError(409, "workspace_failed", str(exc)) from None
    from ..sync import import_leads
    state.import_error = import_leads(deps)                 # the lead lists of the new folder, at once
    return {**view(deps), "pull": result["pull"]}


@router.delete("/token")
def forget_token(request: Request):
    deps = request.app.state.deps
    deps.workspaces.forget_token()
    return view(deps)


# ---- import any CV (T95) ---------------------------------------------------------------------------------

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
        source = state.cv_import.source(body.source_id)
        written = state.cv_import.write(body.source_id, body.proposal, body.allow_added)
    except UnknownSource:
        raise _gone() from None
    except WriteError as exc:
        raise ApiError(409, "import_refused", str(exc)) from None
    if source.kind == "tex":
        deps.workspaces.set_main_tex(source.name)
    from ..sync import import_leads
    state.import_error = import_leads(deps)
    return {"written": written, "workspace": view(deps)}


@router.post("/import/publish")
def publish_bank(request: Request):
    """Commit the files of the import and push them — to Overleaf, for an Overleaf workspace. A click, like every push."""
    deps, service = request.app.state.deps, request.app.state.cv_import
    if not deps.git.is_repo():
        raise ApiError(409, "git_failed", f"{deps.cv_repo()} is not a git repository — there is nowhere to push to")
    try:
        files = deps.git.status(service.written_paths())
        if not files and deps.git.unpushed() == 0:
            return {"pushed": [], "message": "Nothing to push — the bullet bank is already there."}
        deps.git.commit_push(files, "Add bullet bank (imported by JobHunt)")
    except GitError as exc:
        raise ApiError(409, "git_failed", explain(exc, deps.workspaces.kind())) from None
    return {"pushed": files, "message": f"Pushed {len(files)} files to {deps.workspaces.status()['remote'] or 'the remote'}."}
