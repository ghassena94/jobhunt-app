"""CV workspace routes (iteration 11): where the CV repo comes from — connect, check, forget the token.
The token is write-only: no answer of these routes contains it."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..errors import ApiError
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
