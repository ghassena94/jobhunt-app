"""Sync — bringing the CV repo's lead lists (jobs added in the app, job alerts — T202) into the store: the import, the optional `git pull
--ff-only` before it, and what the Sync panel says about the alerts routine. Used at start
(`create_app`) and by the Sync routes; nothing here is a route.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .clock import local_day, stamp
from .leads.importer import LIST_FILES, import_all
from .leads.markdown import alerts_updated

if TYPE_CHECKING:
    from .app import Deps

log = logging.getLogger("jobhunt")


def pull_cv_repo(deps: Deps) -> dict[str, Any]:
    """`git pull --ff-only` in the CV repo. Never raises: {"ok", "output", "at"}."""
    from .gitrepo import GitError
    at = deps.stamp()
    try:
        return {"ok": True, "output": deps.git.pull_ff(), "at": at}
    except GitError as exc:
        return {"ok": False, "output": exc.output, "at": at}
    except Exception as exc:                                  # a pull must never take the app down
        log.exception("pull failed")
        return {"ok": False, "output": str(exc), "at": at}


def import_leads(deps: Deps, pulled: bool = False) -> str | None:
    """Run the lead import; a missing or broken CV repo is reported, never fatal."""
    cv_repo = deps.cv_repo()
    if not (cv_repo / "application_cvs").is_dir():
        return f"CV repo not found at {cv_repo}"
    try:
        now = deps.clock()
        import_all(cv_repo, deps.store, local_day(now), now=stamp(now), pulled=pulled)
        from .careers import seed_sources
        seed_sources(deps.store, stamp(now))                # T183: where a company lists its own jobs, from the leads' links
    except Exception as exc:  # the app must still start so the user can fix the path in Settings
        log.exception("lead import failed")
        return f"Lead import failed: {exc}"
    return None


def alerts_status(cv_repo: Path) -> dict[str, Any]:
    """What the e-mail alerts routine of the CV repo last did: the "Last update" day of its list and
    how many alerts it has seen (`alerts/seen.json`). Each is None when the file is missing or unreadable."""
    updated = seen = None
    try:
        updated = alerts_updated((Path(cv_repo) / "application_cvs" / LIST_FILES["alerts"]).read_text(encoding="utf-8"))
    except OSError:
        pass
    try:
        seen = len(json.loads((Path(cv_repo) / "alerts" / "seen.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        pass
    return {"updated": updated, "seen": seen}
