"""Apply packs for the shortlist (T38): "prepare my top 5 saved jobs".

`PackQueue` runs ordinary apply-pack runs (T33) for the best saved jobs strictly one after another on
the shared executor — each job submits the next when it has finished, so a queue never holds more
than one worker and can be cancelled between two jobs. The queue is kept in the store (T41,
`app_state.pack_queue`, written on every change): `resume()` at start lets a queue that was running
go on where it stopped; what it made (CV versions, letters, answers) is in the store anyway.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime
from typing import Any, Callable

from ..leads.view import CLOSING_SOON_DAYS, closing
from ..store import Store
from .runs import RunConflict, RunService, UnknownLead
from ..clock import local_day, stamp

log = logging.getLogger("jobhunt.shortlist")
MAX_JOBS = 10
DEFAULT_JOBS = 5
COMPLETE = {"cover_letter", "form_answers"}
_FIT_RANK = {"high": 0, "med-high": 1, "med": 2, "med-low": 3, "low": 4}
STATE_KEY = "pack_queue"
_IDLE = {"status": "idle", "items": [], "started_at": None, "finished_at": None, "resumed_at": None}


def stored_view(store: Store) -> dict[str, Any]:
    """The queue as the store has it — what `PackQueue.view()` last said, also after a restart."""
    try:
        saved = json.loads(store.get_state(STATE_KEY) or "null")
    except ValueError:
        saved = None
    if not isinstance(saved, dict) or not isinstance(saved.get("items"), list):
        return {**_IDLE, "items": []}
    return {**_IDLE, **{k: saved.get(k) for k in _IDLE if k in saved}}


def finished_note(store: Store, since: str | None) -> dict[str, str] | None:
    """One line for Today about a queue that has finished since `since` (the "Seen" mark)."""
    view = stored_view(store)
    if view["status"] != "done" or not since or (view["finished_at"] or "") <= since:
        return None
    ready = sum(i["status"] == "done" for i in view["items"])
    failed = len(view["items"]) - ready
    parts = [f"{ready} pack{'s are' if ready != 1 else ' is'} ready to review" if ready else "no pack could be made"]
    if failed and ready:
        parts.append(f"{failed} could not be made")
    how = " after a restart" if view["resumed_at"] else ""
    return {"key": "shortlist", "text": f"Your shortlist finished{how}: {', '.join(parts)}.", "href": "#/saved"}


class QueueBusy(Exception):
    """A shortlist queue is still running."""


class NothingToPrepare(Exception):
    """No saved job is waiting for its documents."""


class _Skip(Exception):
    """A waiting job is left out; the message is what the queue shows."""


class PackQueue:
    def __init__(self, *, store: Store, runs: RunService, executor: Any, clock: Callable[[], datetime]):
        self.store, self.runs, self.executor, self.clock = store, runs, executor, clock
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._status = "idle"                       # idle | running | done | cancelled
        self._started: str | None = None
        self._finished: str | None = None
        self._resumed: str | None = None            # when a restart picked the queue up again (T41)

    def _now(self) -> str:
        return stamp(self.clock())

    # ---- interface -----------------------------------------------------------------------
    def candidates(self, n: int = DEFAULT_JOBS) -> list[dict[str, Any]]:
        """The saved jobs worth a pack, best first: not hidden, not applied to, not already complete
        (CV + cover letter + form answers), not waiting in the queue, not closed. Order: jobs that
        close within the week first, soonest first (T44 — a pack must be ready before the deadline,
        whatever the score); then the fit score of the analysis (highest first), jobs without a
        score after them by the list's fit label."""
        kinds = self.store.doc_kinds()
        today = local_day(self.clock())
        with self._lock:
            waiting = {i["lead_id"] for i in self._items if i["status"] in ("queued", "running")}
        found = [lead for lead in self.store.list_leads()
                 if lead["saved"] and not lead["hidden"] and lead["application_status"] in (None, "to-apply")
                 and lead["id"] not in waiting
                 and not (lead["cv_versions"] > 0 and COMPLETE <= kinds.get(lead["id"], set()))]
        days = {lead["id"]: closing(lead, today)["closes_in_days"] for lead in found}
        found = [lead for lead in found if days[lead["id"]] is None or days[lead["id"]] >= 0]
        urgent = lambda l: days[l["id"]] is not None and days[l["id"]] <= CLOSING_SOON_DAYS
        found.sort(key=lambda l: (not urgent(l), days[l["id"]] if urgent(l) else 0,
                                  l["fit_score"] is None, -(l["fit_score"] or 0), _FIT_RANK.get(l["fit"], 5), l["id"]))
        return [{"lead_id": l["id"], "company": l["company"], "title": l["title"], "category": l["category"],
                 "fit_score": l["fit_score"], "has_cv": l["cv_versions"] > 0, "closes_in_days": days[l["id"]]}
                for l in found[:n]]

    def start(self, n: int = DEFAULT_JOBS) -> dict[str, Any]:
        """Queue the packs of the top `n` candidates. Raises QueueBusy, NothingToPrepare."""
        chosen = self.candidates(n)
        with self._lock:
            if self._status == "running":
                raise QueueBusy()
            if not chosen:
                raise NothingToPrepare()
            self._items = [{**c, "status": "queued", "run_id": None, "result": None, "error": None} for c in chosen]
            self._status, self._started, self._finished, self._resumed = "running", self._now(), None, None
            self._save()
        self.executor.submit(self._step)
        return self.view()

    def cancel(self) -> dict[str, Any]:
        """Jobs that have not started are dropped; the one that is running finishes."""
        with self._lock:
            if self._status == "running":
                for item in self._items:
                    if item["status"] == "queued":
                        item["status"] = "cancelled"
                self._status, self._finished = "cancelled", self._now()
                self._save()
        return self.view()

    def resume(self) -> bool:
        """At start: load the stored queue. One that was running goes on — the job that was being
        written when the process ended is queued again (a pack run makes only what is missing), jobs
        that are finished stay as they are. A cancelled or finished queue is only shown. True when it resumed."""
        saved = stored_view(self.store)
        with self._lock:
            self._items = [dict(i) for i in saved["items"] if isinstance(i, dict) and "lead_id" in i and "status" in i]
            self._status, self._started, self._finished = saved["status"], saved["started_at"], saved["finished_at"]
            self._resumed = saved["resumed_at"]
            if self._status != "running":
                return False
            for item in self._items:
                if item["status"] == "running":
                    item.update(status="queued", run_id=None)
            if not any(i["status"] == "queued" for i in self._items):
                self._status, self._finished = "done", self._now()
                self._save()
                return False
            self._resumed = self._now()
            self._save()
        self.executor.submit(self._step)
        return True

    def view(self) -> dict[str, Any]:
        with self._lock:
            return self._view()

    def _view(self) -> dict[str, Any]:
        return {"status": self._status, "items": [dict(i) for i in self._items], "started_at": self._started,
                "finished_at": self._finished, "resumed_at": self._resumed}

    def _save(self) -> None:
        """Called with the lock held, after every change."""
        self.store.set_state(STATE_KEY, json.dumps(self._view(), ensure_ascii=False))

    # ---- the worker ------------------------------------------------------------------------
    def _no_longer_wanted(self, lead_id: int) -> str | None:
        """Why a waiting job is not worth its AI requests any more (REVIEW SPEC-10) — the user applied,
        took it out of Saved or hid it after the queue was started. None: still wanted."""
        lead = self.store.get_lead(lead_id)
        if lead is None:
            return None                                 # `run_now` says so (UnknownLead)
        if lead["application_status"] not in (None, "to-apply"):
            return "You have applied to this job in the meantime — nothing was written."
        if not lead["saved"]:
            return "This job is not in Saved any more — nothing was written."
        if lead["hidden"]:
            return "You have hidden this job — nothing was written."
        return None

    def _step(self) -> None:
        """Run the next queued job, then hand the one after it to the executor."""
        with self._lock:
            item = next((i for i in self._items if i["status"] == "queued"), None)
            if item is None:
                return
            item["status"] = "running"
            self._save()
        outcome: dict[str, Any]
        try:
            unwanted = self._no_longer_wanted(item["lead_id"])
            if unwanted:                                # decided while the job waited: no AI request for it
                raise _Skip(unwanted)
            run = self.runs.get(self.runs.run_now(item["lead_id"], pack=True))
            outcome = {"status": "done" if run["status"] == "done" else "failed", "run_id": run["id"],
                       "result": run["pack_result"], "error": run["error"]["message"] if run["error"] else None}
        except _Skip as skip:
            outcome = {"status": "skipped", "error": str(skip)}
        except RunConflict:
            outcome = {"status": "skipped", "error": "A CV is already being made for this job."}
        except UnknownLead:
            outcome = {"status": "skipped", "error": "This job is not in your lists any more."}
        except Exception as exc:                        # one job must never stop the queue
            log.exception("shortlist pack for lead %s crashed", item["lead_id"])
            outcome = {"status": "failed", "error": f"Something went wrong — see the server log ({type(exc).__name__})."}
        with self._lock:
            item.update(outcome)
            more = any(i["status"] == "queued" for i in self._items)
            if not more and self._status == "running":
                self._status, self._finished = "done", self._now()
            self._save()
        if more:
            self.executor.submit(self._step)
