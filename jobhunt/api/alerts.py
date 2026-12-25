"""Job alerts routes: the mailbox the alerts go to (address + Google app password, kept in data/settings/config.json, 0600)
and "Fetch new jobs". The password is write-only: it is never sent back, logged or put in an error."""
from __future__ import annotations

import re

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..careers import seed_sources
from ..errors import ApiError
from ..mailalerts.imap import LABEL, MailError, check_login, probe_mailbox
from ..mailalerts.service import NotConnected, fetch_new_jobs, load_state, mark_undone

router = APIRouter(prefix="/api")
ADDRESS = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,}$")
APP_PASSWORD = re.compile(r"^[A-Za-z]{16}$")


class Account(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address: str = Field(max_length=254)
    app_password: str = Field(max_length=64)


def _view(deps) -> dict:
    state = load_state(deps.store, deps.paths.home)
    return {"address": deps.config.load().gmail_address, "connected": bool(deps.config.load().gmail_address and deps.gmail.get()),
            "last": state.get("last")}


@router.get("/alerts")
def alerts(request: Request):
    return _view(request.app.state.deps)


@router.put("/alerts/account")
def connect(body: Account, request: Request):
    deps = request.app.state.deps
    address = body.address.strip()
    password = re.sub(r"\s+", "", body.app_password)            # Google shows it as four groups of four
    if not ADDRESS.match(address):
        raise ApiError(422, "invalid_request", "That is not an e-mail address.")
    if not APP_PASSWORD.match(password):
        raise ApiError(422, "invalid_request", "A Google app password is 16 letters (Google shows it as four groups of four). "
                                               "Your normal Google password does not work here.")
    try:
        check_login(address, password, connect=deps.mail_connect)
    except MailError as exc:
        raise ApiError(422, "login_failed", str(exc)) from None
    deps.gmail.set(password)
    deps.config.update(gmail_address=address)
    return _view(deps)


@router.delete("/alerts/account")
def disconnect(request: Request):
    deps = request.app.state.deps
    deps.gmail.delete()
    deps.config.update(gmail_address=None)
    return _view(deps)


@router.post("/alerts/test")
def test_mailbox(request: Request):
    """Test mailbox (setup step 5): does the saved address and app password open the label "Job Alerts"? Never
    raises for a mailbox problem: {"ok", "message"} in plain words."""
    deps = request.app.state.deps
    address, password = deps.config.load().gmail_address, deps.gmail.get()
    if not address or not password:
        return {"ok": False, "code": "not_connected", "message": "Connect the mailbox first: your Gmail address and the app password."}
    try:
        count = probe_mailbox(address, password, connect=deps.mail_connect)
    except MailError as exc:
        return {"ok": False, "code": "mail_failed", "message": str(exc)}
    return {"ok": True, "code": "ok", "message": f"It works: Gmail took the app password and the label “{LABEL}” is there "
                                                 f"({count} e-mail{'' if count == 1 else 's'} in it)."}


@router.post("/alerts/fetch")
def fetch(request: Request):
    deps = request.app.state.deps
    settings = deps.config.load()
    try:
        result = fetch_new_jobs(store=deps.store, address=settings.gmail_address, password=deps.gmail.get(),
                                today=deps.today(), now=deps.stamp(), places=settings.alert_places,
                                remote=settings.alert_remote, home=deps.paths.home, connect=deps.mail_connect,
                                resolve=deps.resolve_alert_link, country=settings.remote_country, targets=settings.targets)
    except NotConnected as exc:
        raise ApiError(409, "not_connected", str(exc)) from None
    except MailError as exc:
        raise ApiError(502, "mail_failed", str(exc)) from None
    seed_sources(deps.store, deps.stamp())                   # a link to the company's own board makes it the company's source
    return result


class UndoArchive(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch: str = Field(max_length=64)


@router.post("/alerts/undo-archive")
def undo_archive(body: UndoArchive, request: Request):
    """Undo of a fetch: the jobs it archived as Stale come back (its `archive_batch`), and no others."""
    deps = request.app.state.deps
    restored = deps.store.undo_archive(body.batch, deps.today().isoformat())
    mark_undone(deps.store, body.batch, restored)
    return {"restored": restored}
