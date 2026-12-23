"""The CV repo, read only: the check that it is there. Used at start (`create_app`), after an import and by the
Settings routes; nothing here is a route. The app runs no git: the CV repo is a folder in data/."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .clock import stamp

if TYPE_CHECKING:
    from .app import Deps

log = logging.getLogger("jobhunt")


def read_cv_repo(deps: Deps) -> str | None:
    """Check that the CV repo is there, and note where companies list their own jobs. A missing CV repo is
    reported, never fatal: → the error, or None."""
    cv_repo = deps.cv_repo()
    if not cv_repo.is_dir():
        return f"CV repo not found at {cv_repo}"                            # a folder without a bank is one import away, not missing
    try:
        from .careers import seed_sources
        seed_sources(deps.store, stamp(deps.clock()))                       # where a company lists its own jobs, from the jobs' links
    except Exception as exc:  # the app must still start so the user can import a CV again
        log.exception("reading the CV repo failed")
        return f"Reading the CV repo failed: {exc}"
    return None
