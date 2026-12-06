"""T202: `job_leads.md` and `job_leads_remote.md` are retired — the app no longer reads them, and the leads they
brought stay in the store. The tests start where the user is: a store that already holds those leads."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from jobhunt.leads.importer import LIST_FILES, RETIRED_FILES, import_all
from jobhunt.store import Store

EVERY_LIST = {**LIST_FILES, **RETIRED_FILES}


def import_every_list(cv_repo: Path, store: Store, today: date, **kw):
    """The import as it was while the two hand-kept lists were still read."""
    return import_all(cv_repo, store, today, lists=EVERY_LIST, **kw)
