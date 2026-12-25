"""First run — what a new candidate needs to get from an empty app to their first Jobs, in order:

    1. ai       Connect an AI           a subscription's command line logged in, or an API key — and a Test connection
                                        that went through (the CLIs are in the image, so `--version` proves no login)
    2. cv       Upload your CV          the bullet bank is written (data/cv_repo); a PDF or Word CV is read by the AI
    3. targets  Your targets            the kinds of work they look for: the AI suggests some, or typed by hand
    4. profile  Your profile            places, hours, languages saved once (Settings → Your profile)
    5. alerts   Set up job alerts       the platforms' alerts go to a Gmail label the app reads (a guide: ADR 0001)
    6. fetch    Fetch new jobs          the first "📬 Fetch new jobs"

`first_run` derives each step from what is there; only "skipped" is stored (`app_state`). Every step can be skipped
and done later (#/setup, linked from Settings); the card on Home is gone when every step is done or skipped.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

from .candidate import CandidateProfile
from .profile import ProfileError, load_profile
from .store import Store
from .targets import Target, starting_cvs

SETUP = "#/setup"
SKIPPED_KEY = "setup_skipped"
STEPS = ("ai", "cv", "targets", "profile", "alerts", "fetch")
PROVIDER_NAME = {"claude_cli": "your Claude subscription", "anthropic": "Anthropic API key",
                 "codex_cli": "your ChatGPT subscription"}        # as Settings calls them

CLAUDE_LOGIN = "docker compose exec jobhunt claude auth login"    # or the Log in button (#51)
CODEX_LOGIN = "docker compose exec jobhunt codex login --device-auth"


def _step(key: str, title: str, done: bool, detail: str, action: dict[str, str] | None, skipped: set[str]) -> dict[str, Any]:
    return {"key": key, "title": title, "done": done, "skipped": key in skipped and not done, "detail": detail,
            "action": None if done else action}


def skipped_steps(store: Store) -> set[str]:
    try:
        return set(json.loads(store.get_state(SKIPPED_KEY) or "[]")) & set(STEPS)
    except ValueError:
        return set()


def skip(store: Store, key: str, skipped: bool = True) -> None:
    """Skip a step for now (`skipped=False`: take it up again)."""
    if key not in STEPS:
        raise KeyError(key)
    keys = skipped_steps(store)
    keys = keys | {key} if skipped else keys - {key}
    store.set_state(SKIPPED_KEY, json.dumps(sorted(keys)))


def _cv_step(cv_repo: Path, tectonic: dict[str, Any], skipped: set[str], targets: Sequence[Target]) -> dict[str, Any]:
    upload = {"label": "Upload your CV", "href": "#/connect/import"}
    title = "Upload your CV"
    if not (cv_repo / "master_cv.tex").is_file() or not (cv_repo / "application_cvs").is_dir():
        return _step("cv", title, False, "PDF, Word (.docx), LaTeX (.tex) or text. JobHunt reads it (a PDF or Word file with the AI of step 1) and "
                     "proposes a bullet bank — "
                     "your CV as entries, bullets and skills; you review it before anything is saved.", upload, skipped)
    bullets, starts = 0, starting_cvs(cv_repo, targets)
    for category, _ in starts:
        try:
            profile = load_profile(cv_repo, category)
        except ProfileError as exc:
            return _step("cv", title, False, f"Your bullet bank could not be read: {exc}", {"label": "Open Settings", "href": "#/settings"},
                         skipped)
        bullets = sum(1 for b in profile.bullets.values() if b.origin == "bank")
    if not tectonic.get("ok"):
        return _step("cv", title, False, str(tectonic.get("detail") or "tectonic not found"), {"label": "Open Settings", "href": "#/settings"},
                     skipped)
    return _step("cv", title, True, f"Your bullet bank is saved · {bullets} bullets · {len(starts)} starting CV{'' if len(starts) == 1 else 's'}", upload, skipped)


def _ai_step(provider: dict[str, Any], ai_tested: str | None, skipped: set[str]) -> dict[str, Any]:
    """Done when the chosen provider answered a Test connection (`ai_tested`). The fake provider of the tests and the
    demo has no login to prove."""
    connected = bool(provider.get("connected")) and (provider.get("name") == "fake" or
                                                     (ai_tested is not None and ai_tested == provider.get("name")))
    detail = (f"Connected: {PROVIDER_NAME.get(provider.get('name'), provider.get('name'))} · {provider.get('model')}" if connected
              else "A Claude or ChatGPT subscription: press its Log in button (or in a terminal run "
                   f"“{CLAUDE_LOGIN}” or “{CODEX_LOGIN}”). Or paste an API key. Then press Test connection.")
    return _step("ai", "Connect an AI", connected, detail, {"label": "Connect an AI", "href": f"{SETUP}/ai"}, skipped)


def first_run(*, provider: dict[str, Any], cv_repo: Path, tectonic: dict[str, Any], store: Store,
              ai_tested: str | None = None, profile_saved: bool = False, candidate: CandidateProfile | None = None, mailbox: bool = False,
              fetched: bool = False, targets: Sequence[Target] = ()) -> dict[str, Any]:
    """`{needed, done, steps}` for Home and #/setup. `provider` is the status `GET /meta` shows (connected, name, model),
    `ai_tested` the provider whose Test connection last went through, `tectonic` its tool check, `profile_saved` whether the Profile was saved once, `mailbox` whether the job-alert
    mailbox is connected, `fetched` whether alerts were fetched once."""
    skipped = skipped_steps(store)
    candidate = candidate or CandidateProfile()
    steps = [
        _ai_step(provider, ai_tested, skipped),
        _cv_step(Path(cv_repo), tectonic, skipped, targets),
        _step("targets", "Your targets", bool(targets), " · ".join(t.name for t in targets) if targets
              else "The kinds of work you look for, such as “Data analyst” or “Tax & audit”. They sort your jobs.",
              {"label": "Choose your targets", "href": f"{SETUP}/targets"}, skipped),
        _step("profile", "Your profile", profile_saved,
              f"Working-student jobs for {candidate.student()} {candidate.where()}, at most {candidate.max_hours} h a week, in {candidate.languages_text() or 'any language'}"
              + ("." if profile_saved else " — check it and save it once."),
              {"label": "Set your profile", "href": f"{SETUP}/profile"}, skipped),
        _step("alerts", "Set up job alerts", mailbox,
              "Connected: the app reads your Gmail label “Job Alerts”." if mailbox
              else "Create alerts on LinkedIn and Indeed for your cities, put them under a Gmail label, connect the mailbox.",
              {"label": "Open the guide", "href": f"{SETUP}/alerts"}, skipped),
        _step("fetch", "Fetch new jobs", fetched, "Your alerts were read." if fetched
              else "Read your alert e-mails for the first time: their jobs appear on Home.",
              {"label": "Fetch new jobs", "href": f"{SETUP}/fetch"}, skipped),
    ]
    finished = sum(s["done"] or s["skipped"] for s in steps)
    return {"needed": finished < len(steps), "done": sum(s["done"] for s in steps), "steps": steps}
