"""Jobs: what an application can be in, and adding a job by hand."""
from __future__ import annotations

import functools
import re
import threading
from datetime import date
from typing import Sequence

from ..store import Store
from ..targets import Target, known, sort_title
from .keys import clean_url, lead_keys

STATUSES = ("to-apply", "applied", "interview", "offer", "rejected", "ghosted")

# One at a time: fetching alerts, adding a job and changing an application change the same jobs.
# The start-up pull runs in the background while the user already clicks, so these must not interleave.
# Re-entrant: one of them may call another.
REPO_LOCK = threading.RLock()


def one_at_a_time(fn):
    """The function runs alone among everything that adds jobs or changes an application."""
    @functools.wraps(fn)
    def alone(*args, **kwargs):
        with REPO_LOCK:
            return fn(*args, **kwargs)
    return alone


def one_line(text: object) -> str:
    """A value typed by hand as one line: no pipes, no line breaks."""
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()


@one_at_a_time
def add_job_by_hand(store: Store, *, company: str, title: str, category: str | None = None, targets: Sequence[Target] = (), url: str = "", location: str = "",
                    label: str = "", today: date, now: str) -> tuple[int, bool]:
    """A job the candidate adds themselves. One already known (same link, or same company and title) is not added
    twice. `category`: the Target the candidate chose, else the title decides. → (lead id, created). ValueError for an
    empty company/title, an unknown Target or a link that is not http(s)."""
    company, title = one_line(company), one_line(title)
    if not company or not title:
        raise ValueError("company and title are required")
    if category is not None and not known(targets, category):
        raise ValueError(f"unknown target '{category}'")
    url = clean_url(url)
    lead_id, created = store.add_lead(
                          {"company": company, "title": title, "url": url, "category": sort_title(title, targets),
                           "label": one_line(label), "location": one_line(location),
                           "remote": "", "posted_date": today.isoformat(), "date_approx": True,
                           "platforms": [{"name": "Link", "url": url}] if url else [], "came_in": "hand",
                           "last_alert": today.isoformat()},          # the date window counts from the day it was added
                          lead_keys(company, title, [url]), now)
    if created and category is not None:
        store.set_lead_flags(lead_id, category=category)
    return lead_id, created
