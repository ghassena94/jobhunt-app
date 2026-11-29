"""Settings routes: the AI connection (key write-only), model, CV repo, health checks."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ..ai import AIError, ask
from ..config import MODELS
from ..errors import ApiError
from ..gitrepo import remote_of
from ..profile import CATEGORIES, ProfileError, load_profile, variant_groups

router = APIRouter(prefix="/api")
FIELDS = {"provider", "anthropic_api_key", "model", "cv_repo", "pull_on_start", "auto_analyse", "application_facts", "ai_daily_budget", "strict_names",
          "default_language"}


class Ping(BaseModel):
    ok: bool


def _view(deps) -> dict[str, Any]:
    return {**deps.config.public_view(), "models": list(MODELS), "cv_repo_pinned": deps.paths.cv_repo_pinned,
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
        if repo and not (Path(repo).expanduser() / "application_cvs").is_dir():
            raise ApiError(422, "invalid_request", "cv_repo: not a CV repo (no application_cvs/ folder there)")
        changes["cv_repo"] = str(Path(repo).expanduser()) if repo else None
        changes["workspace"] = None                                     # a path typed here is a local folder again (T92)
    try:
        deps.config.update(**changes)
    except (ValueError, TypeError) as exc:
        raise ApiError(422, "invalid_request", str(exc)) from None
    if repo_changed:
        from ..sync import import_leads
        request.app.state.import_error = import_leads(deps)
    return _view(deps)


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
    if deps.config is not None and provider.name == deps.config.load().provider:      # T86: remembered until the provider or key changes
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
    """Are the binaries there? `versions` also runs `claude --version` (Settings only)."""
    tectonic = shutil.which(deps.paths.tectonic_bin)
    claude = shutil.which(deps.paths.claude_bin)
    checks = {
        "tectonic": {"ok": bool(tectonic), "detail": tectonic or "tectonic not found — install it with: brew install tectonic"},
        "claude": {"ok": bool(claude), "version": None,
                   "detail": claude or "Claude Code CLI not found (only needed for “Use my Claude subscription”)"},
    }
    if versions and claude:
        from ..ai.claude_cli import ClaudeCliProvider
        status = ClaudeCliProvider(deps.paths.claude_bin, deps.config.load().model).check()
        checks["claude"]["ok"] = status.ok
        if status.ok:
            checks["claude"]["version"] = status.detail.removeprefix("Claude Code CLI ").split(" · ")[0]
        else:
            checks["claude"]["detail"] = status.detail
    return checks


@router.get("/settings/health")
def health(request: Request):
    deps = request.app.state.deps
    repo = deps.cv_repo()
    return {"cv_repo": {"path": str(repo), "ok": (repo / "application_cvs").is_dir(), "pinned": deps.paths.cv_repo_pinned,
                        "remote": remote_of(deps.git)},                 # T85: where pull and push go
            "profiles": [_profile_health(repo, c) for c in CATEGORIES],
            "tools": tool_checks(deps, versions=True)}
