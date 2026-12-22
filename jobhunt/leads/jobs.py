"""Jobs: what an application can be in, and adding a job by hand."""
from __future__ import annotations

import functools
import threading
from datetime import date

from ..store import Store
from .keys import clean_url, lead_keys
from .trackermd import tracker_cell

STATUSES = ("to-apply", "applied", "interview", "offer", "rejected", "ghosted")
CATEGORIES = ("technical", "hybrid", "business")

# One at a time: fetching alerts, adding a job and reading or writing tracker.md change the same jobs and files.
# The start-up pull runs in the background while the user already clicks, so these must not interleave.
# Re-entrant: one of them may call another.
REPO_LOCK = threading.RLock()


def one_at_a_time(fn):
    """The function runs alone among everything that adds jobs or reads or writes tracker.md."""
    @functools.wraps(fn)
    def alone(*args, **kwargs):
        with REPO_LOCK:
            return fn(*args, **kwargs)
    return alone


@one_at_a_time
def add_job_by_hand(store: Store, *, company: str, title: str, category: str, url: str = "", location: str = "",
                    label: str = "", fit: str = "", today: date, now: str) -> tuple[int, bool]:
    """A job the candidate adds themselves. One already known (same link, or same company and title) is not added
    twice. → (lead id, created). ValueError for an empty company/title, an unknown category or a link that is not
    http(s)."""
    company, title = tracker_cell(company), tracker_cell(title)
    if not company or not title:
        raise ValueError("company and title are required")
    if category not in CATEGORIES:
        raise ValueError(f"unknown category '{category}'")
    url = clean_url(url)
    return store.add_lead({"company": company, "title": title, "url": url, "category": category,
                           "fit": tracker_cell(fit), "label": tracker_cell(label), "location": tracker_cell(location),
                           "remote": "", "posted_date": today.isoformat(), "date_approx": True,
                           "platforms": [{"name": "Link", "url": url}] if url else [], "came_in": "hand"},
                          lead_keys(company, title, [url]), now)
