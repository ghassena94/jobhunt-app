"""First run (T49) — the three things a new install needs, in order: connect an AI, check the CV
repo, make the first CV. `first_run` derives them from what is there; nothing is stored and nothing
is dismissed: the card is gone when an AI is connected and one CV has been made in the app.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from .leads.view import FIT_RANK, FRESHNESS, present
from .profile import CATEGORIES, ProfileError, load_profile
from .store import Store

SETTINGS = "#/settings"
PROVIDER_NAME = {"claude_cli": "your Claude subscription", "anthropic": "Anthropic API key"}     # as Settings calls them (T86)


def _step(key: str, title: str, done: bool, detail: str, action: dict[str, str] | None) -> dict[str, Any]:
    return {"key": key, "title": title, "done": done, "detail": detail, "action": None if done else action}


CONNECT = "#/connect"


def _repo_step(cv_repo: Path, tectonic: dict[str, Any]) -> dict[str, Any]:
    action = {"label": "Open Settings", "href": SETTINGS}
    title = "Check your CV repo"
    if not Path(cv_repo).is_dir():                              # a new install (iteration 11): nothing is connected yet
        return _step("cv_repo", "Connect your CV", False,
                     "Connect your Overleaf project (or a GitHub repository, or a folder on this Mac) — JobHunt reads your CV "
                     "from it and puts the tailored CVs back.", {"label": "Connect your CV", "href": CONNECT})
    if not (cv_repo / "master_cv.tex").is_file():
        return _step("cv_repo", "Import your CV", False,
                     f"Connected: {cv_repo} — but there is no bullet bank in it yet. JobHunt reads your CV and proposes one; "
                     "you review it before anything is written.", {"label": "Import your CV", "href": CONNECT + "/import"})
    if not (cv_repo / "application_cvs").is_dir():
        return _step("cv_repo", title, False,
                     f"No CV repo at {cv_repo} — set the folder that holds master_cv.tex and application_cvs/.", action)
    bullets = 0
    for category in CATEGORIES:
        try:
            profile = load_profile(cv_repo, category)
        except ProfileError as exc:
            return _step("cv_repo", title, False, f"Your bullet bank could not be read: {exc}", action)
        bullets = sum(1 for b in profile.bullets.values() if b.origin == "bank")
    if not tectonic.get("ok"):
        return _step("cv_repo", title, False, str(tectonic.get("detail") or "tectonic not found"), action)
    return _step("cv_repo", title, True,
                 f"Found at {cv_repo} · {bullets} bullets in your bank · {len(CATEGORIES)} base CVs read · tectonic ready", action)


def best_first_lead(store: Store, today: date) -> dict[str, Any] | None:
    """The job to try the app on: listed, not hidden, not applied to — best fit, then freshest."""
    leads = [present(lead, today) for lead in store.list_leads()]
    open_ = [l for l in leads if not l["hidden"] and not l["gone"] and l["application_status"] is None and l["scopes"]]
    open_.sort(key=lambda l: (FIT_RANK.get(l["fit"], 5), FRESHNESS.index(l["freshness"]), l["id"]))
    return open_[0] if open_ else None


def first_run(*, provider: dict[str, Any], cv_repo: Path, tectonic: dict[str, Any], store: Store, today: date) -> dict[str, Any]:
    """`{needed, done, steps}` for Home. `provider` is the status `GET /meta` shows (connected, name,
    model), `tectonic` its tool check. Once an AI is connected and a CV version exists the card is not
    needed and the steps are not computed any more."""
    connected = bool(provider.get("connected"))
    made = store.count_versions() > 0
    if connected and made:
        return {"needed": False, "done": 3, "steps": []}
    ai = _step("ai", "Connect an AI", connected,
               f"Connected: {PROVIDER_NAME.get(provider.get('name'), provider.get('name'))} · {provider.get('model')}" if connected
               else "Use your Claude subscription (no key needed) or paste an Anthropic API key — then press Test connection.",
               {"label": "Connect AI", "href": SETTINGS})
    lead = best_first_lead(store, today)
    href = f"#/lead/{lead['id']}/make" if lead else "#/jobs/all"       # T83: the posting first, then the CV
    how = "paste its posting, press Generate — about a minute."
    detail = ("You have made a CV." if made
              else "Add a job you found — “＋ Add job”, top right — then paste its posting and press Generate." if connected and not store.list_leads()
              else f"After step 1: pick a job, {how}" if not connected or lead is None
              else f"Start with {lead['company']} — {lead['title']}: {how}")
    steps = [ai, _repo_step(Path(cv_repo), tectonic),
             _step("first_cv", "Make your first CV", made, detail, {"label": "Make your first CV", "href": href})]
    return {"needed": True, "done": sum(s["done"] for s in steps), "steps": steps}
