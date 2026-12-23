"""The CV repo, read only: `git pull --ff-only`, and the check that it is there. Used at start (`create_app`) and
by the CV-repo routes; nothing here is a route."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from .clock import stamp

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


def read_cv_repo(deps: Deps) -> str | None:
    """Check that the CV repo is there, and note where companies list their own jobs. A missing CV repo is
    reported, never fatal: → the error, or None."""
    cv_repo = deps.cv_repo()
    if not cv_repo.is_dir():
        return f"CV repo not found at {cv_repo}"                            # a folder without a bank is one import away, not missing
    try:
        from .careers import seed_sources
        seed_sources(deps.store, stamp(deps.clock()))                       # where a company lists its own jobs, from the jobs' links
    except Exception as exc:  # the app must still start so the user can fix the path in Settings
        log.exception("reading the CV repo failed")
        return f"Reading the CV repo failed: {exc}"
    return None


def can_pull(deps: Deps) -> bool:
    """Pull only a CV repo the app has set up (a bank or `application_cvs/`) that is a git repository of its own."""
    from .workspace import is_cv_repo
    return deps.git is not None and is_cv_repo(deps.cv_repo()) and deps.git.is_repo()
