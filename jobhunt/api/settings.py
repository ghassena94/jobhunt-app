"""Settings routes: the AI connection (key write-only), model, CV repo, health checks."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ..ai import AIError, ask
from ..config import models_for
from ..cv.layout import Layout, LayoutRequest, resolve, view as layout_view
from ..errors import ApiError
from ..gitrepo import remote_of
from ..profile import CATEGORIES, ProfileError, load_profile, variant_groups
from ..workspace import has_bank

router = APIRouter(prefix="/api")
FIELDS = {"provider", "anthropic_api_key", "model", "cv_repo", "pull_on_start", "alert_places", "alert_remote", "auto_analyse", "application_facts", "ai_daily_budget", "weekly_goal",
          "default_language", "cv_layout"}


class Ping(BaseModel):
    ok: bool


def _view(deps) -> dict[str, Any]:
    return {**deps.config.public_view(), "models": list(models_for(deps.config.load().provider)), "cv_repo_pinned": deps.paths.cv_repo_pinned,
            "ai_usage": deps.budget.usage() if deps.budget is not None else None}


@router.get("/settings")
def get_settings(request: Request):
    return _view(request.app.state.deps)


@router.put("/settings")
async def put_settings(request: Request):
    # The body may hold the key: it is read here and never logged or echoed (not even in a 422).
    deps = request.app.state.deps
    try:
        changes = await request.json()
    except ValueError:
        changes = None
    if not isinstance(changes, dict) or set(changes) - FIELDS:
        raise ApiError(422, "invalid_request", f"Settings accepts only: {', '.join(sorted(FIELDS))}")
    repo_changed = "cv_repo" in changes
    if repo_changed:
        repo = (changes["cv_repo"] or "").strip() if isinstance(changes["cv_repo"], (str, type(None))) else None
        if repo is None:
            raise ApiError(422, "invalid_request", "cv_repo: must be a path")
        if repo and not (Path(repo).expanduser().is_absolute() and Path(repo).expanduser().is_dir()):
            raise ApiError(422, "invalid_request", "cv_repo: no folder at that path — give the full path of the folder that holds your CV")
        from ..workspace import looks_like_a_cv_folder
        if repo and not looks_like_a_cv_folder(Path(repo).expanduser()):
            raise ApiError(422, "invalid_request", "cv_repo: that folder holds no CV — choose the folder with master_cv.tex, "
                                                   "or with the .tex file of your CV at its top")
        changes["cv_repo"] = str(Path(repo).expanduser()) if repo else None
    if "cv_layout" in changes:
        changes["cv_layout"] = _checked_layout(changes["cv_layout"], deps)
    before = deps.config.load()
    try:
        after = deps.config.update(**changes)
    except (ValueError, TypeError) as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    if (before.alert_places, before.alert_remote) != (after.alert_places, after.alert_remote):
        from ..mailalerts.service import forget_read_mails
        forget_read_mails(deps.store)                                   # jobs the old places skipped can come in now
    if repo_changed:
        from ..cvrepo import read_cv_repo
        request.app.state.repo_error = read_cv_repo(deps)
    return _view(deps)


def _profiles(deps) -> list:
    out = []
    for category in CATEGORIES:
        try:
            out.append(load_profile(deps.cv_repo(), category))
        except (ProfileError, OSError):
            continue
    return out


def _checked_layout(value: Any, deps) -> dict:
    """The default layout as it is saved: plain text (the shape), and — when the CV files can be read — every
    link text says what its link is and every title names a section one of the Base CVs has."""
    try:
        layout = Layout.parse(value)
    except ValueError as exc:
        raise ApiError(422, "invalid_request", f"cv_layout: {exc}") from None
    profiles = _profiles(deps)
    requests = [LayoutRequest(kind="link_label", target=t, label=l) for t, l in layout.link_labels.items()] + \
               [LayoutRequest(kind="section_title", target=t, label=l) for t, l in layout.section_titles.items()]
    for request in requests if profiles else []:
        reasons = [rejected[0].reason for rejected in (resolve([request], p)[1] for p in profiles) if rejected]
        if len(reasons) == len(profiles):                   # no Base CV can use it
            raise ApiError(422, "invalid_request", f"cv_layout: {reasons[0]}")
    return layout.model_dump()


@router.get("/settings/layout")
def get_layout(request: Request):
    """What the default layout can change: the header links and the section titles of the three Base CVs, each
    with what is printed now."""
    deps = request.app.state.deps
    default, links, sections = deps.default_layout(), [], []
    for profile in _profiles(deps):
        shown = layout_view(profile, default, Layout())
        links += [l for l in shown["links"] if all(l["target"] != x["target"] for x in links)]
        sections += [s for s in shown["sections"] if all(s["title"] != x["title"] for x in sections)]
    return {"links": links, "sections": sections}


@router.post("/settings/test")
def test_connection(request: Request):
    """One tiny round-trip through the configured provider."""
    deps = request.app.state.deps
    try:
        provider = deps.provider_factory()
        _, result = ask(provider, "ping", "You answer connection tests with the JSON object asked for.",
                        'Return {"ok": true}.', Ping, max_tokens=2000, effort="low")
    except AIError as exc:
        return {"ok": False, "code": exc.code, "message": exc.user_message}
    if deps.config is not None and provider.name == deps.config.load().provider:      # Remembered until the provider or key changes
        deps.config.update(ai_tested=provider.name)
    return {"ok": True, "provider": provider.name, "model": result.model, "fallback_used": result.fallback_used,
            "message": "Connection works."}


def _profile_health(cv_repo: Path, category: str) -> dict[str, Any]:
    try:
        profile = load_profile(cv_repo, category)
    except ProfileError as exc:
        return {"category": category, "ok": False, "error": str(exc), "entries": [], "bullets": 0,
                "alternatives": 0, "base_bullets": 0, "variant_groups": []}
    bullets = [b for e in profile.entries for b in e.bullets]
    return {"category": category, "ok": True, "error": None,
            "entries": [{"title": e.title, "subtitle": e.line2_left, "bullets": len(e.bullets)} for e in profile.entries],
            "bullets": len(bullets), "alternatives": sum(b.alternative for b in bullets),
            "base_bullets": sum(len(e.bullets) for e in profile.base_draft.entries),
            "variant_groups": [{"entry": g["entry"], "texts": g["texts"], "source": g["source"]}
                               for g in variant_groups(profile)]}


def tool_checks(deps, versions: bool = False) -> dict[str, Any]:
    """Are the binaries there? `versions` also runs `claude --version` and `codex --version` (Settings only)."""
    tectonic = shutil.which(deps.paths.tectonic_bin)
    claude = shutil.which(deps.paths.claude_bin)
    codex = shutil.which(deps.paths.codex_bin)
    checks = {
        "tectonic": {"ok": bool(tectonic), "detail": tectonic or "tectonic not found — install it with: brew install tectonic"},
        "claude": {"ok": bool(claude), "version": None,
                   "detail": claude or "Claude Code CLI not found (only needed for “Use my Claude subscription”)"},
        "codex": {"ok": bool(codex), "version": None,
                  "detail": codex or "Codex CLI not found (only needed for “Use my ChatGPT subscription”)"},
    }
    if versions and claude:
        from ..ai.claude_cli import ClaudeCliProvider
        status = ClaudeCliProvider(deps.paths.claude_bin, deps.config.load().model).check()
        checks["claude"]["ok"] = status.ok
        if status.ok:
            checks["claude"]["version"] = status.detail.removeprefix("Claude Code CLI ").split(" · ")[0]
        else:
            checks["claude"]["detail"] = status.detail
    if versions and codex:
        from ..ai.codex_cli import CodexCliProvider
        status = CodexCliProvider(deps.paths.codex_bin, deps.config.load().model).check()
        checks["codex"]["ok"] = status.ok
        if status.ok:
            checks["codex"]["version"] = status.detail.removeprefix("Codex CLI ").split(" · ")[0]
        else:
            checks["codex"]["detail"] = status.detail
    return checks


@router.get("/settings/health")
def health(request: Request):
    deps = request.app.state.deps
    repo = deps.cv_repo()
    return {"cv_repo": {"path": str(repo), "ok": has_bank(repo), "pinned": deps.paths.cv_repo_pinned,
                        "remote": remote_of(deps.git)},                 # where Pull comes from
            "profiles": [_profile_health(repo, c) for c in CATEGORIES],
            "tools": tool_checks(deps, versions=True)}
