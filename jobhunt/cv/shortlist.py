"""Apply packs for the shortlist (T38): "prepare my top 5 saved jobs".

`PackQueue` runs ordinary apply-pack runs (T33) for the best saved jobs strictly one after another on
the shared executor — each job submits the next when it has finished, so a queue never holds more
than one worker and can be cancelled between two jobs. The queue itself lives in memory: after a
restart it is gone; what it made (CV versions, letters, answers) is in the store.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any, Callable

from ..store import Store
from .runs import RunConflict, RunService, UnknownLead

log = logging.getLogger("jobhunt.shortlist")
MAX_JOBS = 10
DEFAULT_JOBS = 5
COMPLETE = {"cover_letter", "form_answers"}
_FIT_RANK = {"high": 0, "med-high": 1, "med": 2, "med-low": 3, "low": 4}


class QueueBusy(Exception):
    """A shortlist queue is still running."""


class NothingToPrepare(Exception):
    """No saved job is waiting for its documents."""


class PackQueue:
    def __init__(self, *, store: Store, runs: RunService, executor: Any, clock: Callable[[], datetime]):
        self.store, self.runs, self.executor, self.clock = store, runs, executor, clock
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._status = "idle"                       # idle | running | done | cancelled
        self._started: str | None = None
        self._finished: str | None = None

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    # ---- interface -----------------------------------------------------------------------
    def candidates(self, n: int = DEFAULT_JOBS) -> list[dict[str, Any]]:
        """The saved jobs worth a pack, best first: not hidden, not applied to, not already complete
        (CV + cover letter + form answers), not waiting in the queue. Order: fit score of the
        analysis (highest first), jobs without a score after them by the list's fit label."""
        kinds = self.store.doc_kinds()
        with self._lock:
            waiting = {i["lead_id"] for i in self._items if i["status"] in ("queued", "running")}
        found = [lead for lead in self.store.list_leads()
                 if lead["saved"] and not lead["hidden"] and lead["application_status"] in (None, "to-apply")
                 and lead["id"] not in waiting
                 and not (lead["cv_versions"] > 0 and COMPLETE <= kinds.get(lead["id"], set()))]
        found.sort(key=lambda l: (l["fit_score"] is None, -(l["fit_score"] or 0), _FIT_RANK.get(l["fit"], 5), l["id"]))
        return [{"lead_id": l["id"], "company": l["company"], "title": l["title"], "category": l["category"],
                 "fit_score": l["fit_score"], "has_cv": l["cv_versions"] > 0} for l in found[:n]]

    def start(self, n: int = DEFAULT_JOBS) -> dict[str, Any]:
        """Queue the packs of the top `n` candidates. Raises QueueBusy, NothingToPrepare."""
        chosen = self.candidates(n)
        with self._lock:
            if self._status == "running":
                raise QueueBusy()
            if not chosen:
                raise NothingToPrepare()
            self._items = [{**c, "status": "queued", "run_id": None, "result": None, "error": None} for c in chosen]
            self._status, self._started, self._finished = "running", self._now(), None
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
        return self.view()

    def view(self) -> dict[str, Any]:
        with self._lock:
            return {"status": self._status, "items": [dict(i) for i in self._items], "started_at": self._started,
                    "finished_at": self._finished}

    # ---- the worker ------------------------------------------------------------------------
    def _step(self) -> None:
        """Run the next queued job, then hand the one after it to the executor."""
        with self._lock:
            item = next((i for i in self._items if i["status"] == "queued"), None)
            if item is None:
                return
            item["status"] = "running"
        outcome: dict[str, Any]
        try:
            run = self.runs.get(self.runs.run_now(item["lead_id"], pack=True))
            outcome = {"status": "done" if run["status"] == "done" else "failed", "run_id": run["id"],
                       "result": run["pack_result"], "error": run["error"]["message"] if run["error"] else None}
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
        if more:
            self.executor.submit(self._step)
