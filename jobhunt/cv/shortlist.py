"""Apply packs for the shortlist (T38): "prepare my top 5 saved jobs".

`PackQueue` runs ordinary apply-pack runs (T33) for the best saved jobs strictly one after another on
the shared executor — each job submits the next when it has finished, so a queue never holds more
than one worker and can be cancelled between two jobs. The queue is kept in the store (T41,
`app_state.pack_queue`, written on every change); what it made (CV versions, letters, answers) is in
the store anyway.

Starting the app never spends AI requests nobody just asked for (T51): `resume()` lets a queue that was
running go on by itself only when its last change is at most `RESUME_WITHIN` old — the app was
restarted, not left. Otherwise the queue is `paused` and waits for `go_on()` (a click) or `cancel()`.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import date, datetime, timedelta
from typing import Any, Callable, Sequence

from ..leads.view import CLOSING_SOON_DAYS, FIT_RANK, closing
from ..store import Store
from .runs import RunConflict, RunService, UnknownLead
from ..clock import local_day, stamp

log = logging.getLogger("jobhunt.shortlist")
MAX_JOBS = 10
DEFAULT_JOBS = 5
COMPLETE = {"cover_letter", "form_answers"}
STATE_KEY = "pack_queue"
RESUME_WITHIN = timedelta(minutes=10)           # a restart; anything longer is "I was away" and needs a click
_IDLE = {"status": "idle", "items": [], "started_at": None, "finished_at": None, "resumed_at": None,
         "touched_at": None,                    # the last change of the queue — its last sign of life
         "stopped_at": None,                    # paused: the last sign of life before the app was closed
         "paused_for": None}                    # paused: "restart" (T51) | "budget" (T59: today's AI requests are used up)


def stored_view(store: Store) -> dict[str, Any]:
    """The queue as the store has it — what `PackQueue.view()` last said, also after a restart."""
    try:
        saved = json.loads(store.get_state(STATE_KEY) or "null")
    except ValueError:
        saved = None
    if not isinstance(saved, dict) or not isinstance(saved.get("items"), list):
        return {**_IDLE, "items": []}
    return {**_IDLE, **{k: saved.get(k) for k in _IDLE if k in saved}}


FINISHED_NOTE_DAYS = 2          # T180: how long Today goes on saying that a queue finished


def finished_note(store: Store, since: str | None, today: date | None = None) -> dict[str, str] | None:
    """One line for Today about a queue that has finished since `since` (the "Seen" mark) — on the day it finished
    and the two after it (`today`): "Seen" is only there when leads are new, so the line would stay for ever."""
    view = stored_view(store)
    if view["status"] != "done" or not since or (view["finished_at"] or "") <= since:
        return None
    try:
        if today is not None and (today - local_day(datetime.fromisoformat(view["finished_at"]))).days > FINISHED_NOTE_DAYS:
            return None
    except (TypeError, ValueError):
        pass
    ready = sum(i["status"] == "done" for i in view["items"])
    failed = len(view["items"]) - ready
    parts = [f"{ready} pack{'s are' if ready != 1 else ' is'} ready to review" if ready else "no pack could be made"]
    if failed and ready:
        parts.append(f"{failed} could not be made")
    how = " after a restart" if view["resumed_at"] else ""
    return {"key": "shortlist", "text": f"Your shortlist finished{how}: {', '.join(parts)}.", "href": "#/saved"}


def paused_note(store: Store) -> dict[str, Any] | None:
    """The Today line of a paused queue (T51): the question, and the two answers as actions."""
    view = stored_view(store)
    waiting = sum(i.get("status") == "queued" for i in view["items"] if isinstance(i, dict))
    if view["status"] != "paused" or not waiting:
        return None
    actions = [{"label": "Resume", "method": "POST", "path": "/pack-queue/resume"},
               {"label": "Don't", "method": "DELETE", "path": "/pack-queue"}]
    if view["paused_for"] == "budget":
        return {"key": "shortlist_paused", "href": "#/saved", "actions": actions,
                "text": f"{waiting} pack{'s are' if waiting != 1 else ' is'} waiting — today's AI budget is used up",
                "detail": "Your shortlist paused instead of failing: what was made is kept. Resume tomorrow, or raise the "
                          "daily budget in Settings and press Resume."}
    since = f" (last activity {str(view['stopped_at'])[:16].replace('T', ' ')} UTC)" if view["stopped_at"] else ""
    return {"key": "shortlist_paused", "text": f"Resume preparing {waiting} pack{'s' if waiting != 1 else ''}?",
            "detail": f"JobHunt was closed while your shortlist was being prepared{since}. Nothing is sent to the AI "
                      "until you say so — up to three AI requests per job.",
            "href": "#/saved", "actions": actions}


class QueueBusy(Exception):
    """A shortlist queue is still running, or paused and waiting for an answer."""


class NoBudget(Exception):
    """Today's AI requests are used up (T59); the message is the budget's own."""


class NotPaused(Exception):
    """There is no paused queue to go on with."""


class NothingToPrepare(Exception):
    """No saved job is waiting for its documents."""


class _Skip(Exception):
    """A waiting job is left out; the message is what the queue shows."""


class PackQueue:
    def __init__(self, *, store: Store, runs: RunService, executor: Any, clock: Callable[[], datetime], budget: Any = None):
        self.store, self.runs, self.executor, self.clock = store, runs, executor, clock
        self.budget = budget                        # budget.AiBudget or None: the queue pauses when it is used up (T59)
        self._paused_for: str | None = None
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._status = "idle"                       # idle | running | paused | done | cancelled
        self._started: str | None = None
        self._finished: str | None = None
        self._resumed: str | None = None            # when a restart picked the queue up again (T41)
        self._touched: str | None = None
        self._stopped: str | None = None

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
                                  l["fit_score"] is None, -(l["fit_score"] or 0), FIT_RANK.get(l["fit"], 5), l["id"]))
        return [{"lead_id": l["id"], "company": l["company"], "title": l["title"], "category": l["category"],
                 "fit_score": l["fit_score"], "has_cv": l["cv_versions"] > 0, "closes_in_days": days[l["id"]]}
                for l in found[:n]]

    def start(self, n: int = DEFAULT_JOBS, *, lead_ids: Sequence[int] | None = None) -> dict[str, Any]:
        """Queue the packs of the top `n` candidates — or of exactly `lead_ids`, in that order, where they are
        candidates (saved, not applied to, not complete): "Prepare all five" (T140). Raises QueueBusy,
        NothingToPrepare."""
        if lead_ids is None:
            chosen = self.candidates(n)
        else:
            by_id = {c["lead_id"]: c for c in self.candidates(10 ** 6)}
            chosen = [by_id[i] for i in lead_ids if i in by_id]
        with self._lock:
            if self._status in ("running", "paused"):
                raise QueueBusy()
            if not chosen:
                raise NothingToPrepare()
            self._items = [{**c, "status": "queued", "run_id": None, "result": None, "error": None} for c in chosen]
            self._status, self._started, self._finished, self._resumed = "running", self._now(), None, None
            self._stopped = self._paused_for = None
            self._save()
        self.executor.submit(self._step)
        return self.view()

    def cancel(self) -> dict[str, Any]:
        """Jobs that have not started are dropped; the one that is running finishes. Also the "Don't"
        of a paused queue."""
        with self._lock:
            if self._status in ("running", "paused"):
                for item in self._items:
                    if item["status"] == "queued":
                        item["status"] = "cancelled"
                self._status, self._finished = "cancelled", self._now()
                self._save()
        return self.view()

    def resume(self) -> bool:
        """At start: load the stored queue. One that was running and changed at most `RESUME_WITHIN`
        ago goes on — the job that was being written when the process ended is queued again (a pack
        run makes only what is missing), jobs that are finished stay as they are. One that was left
        longer (or has no readable last change, or one in the future) becomes `paused`: nothing is
        submitted until `go_on()`. A cancelled or finished queue is only shown. True when it goes on."""
        saved = stored_view(self.store)
        with self._lock:
            self._items = [dict(i) for i in saved["items"] if isinstance(i, dict) and "lead_id" in i and "status" in i]
            self._status, self._started, self._finished = saved["status"], saved["started_at"], saved["finished_at"]
            self._resumed, self._touched, self._stopped = saved["resumed_at"], saved["touched_at"], saved["stopped_at"]
            self._paused_for = saved["paused_for"] if self._status == "paused" else None
            if self._status not in ("running", "paused"):
                return False
            for item in self._items:
                if item["status"] == "running":
                    item.update(status="queued", run_id=None)
            if not any(i["status"] == "queued" for i in self._items):
                self._status, self._finished = "done", self._now()
                self._save()
                return False
            if self._status == "paused":
                self._save()
                return False
            if not self._fresh(self._touched):
                self._status, self._stopped = "paused", self._touched or self._started
                self._paused_for = "restart"
                self._save()
                return False
            self._resumed = self._now()
            self._save()
        self.executor.submit(self._step)
        return True

    def _fresh(self, touched: str | None) -> bool:
        try:
            gap = self.clock() - datetime.fromisoformat(touched or "")
        except (TypeError, ValueError):
            return False
        return timedelta(0) <= gap <= RESUME_WITHIN

    def go_on(self) -> dict[str, Any]:
        """The user's "Resume" for a paused queue. Raises NotPaused; NoBudget when today's AI requests
        are used up — the queue stays paused and nothing is sent."""
        with self._lock:
            if self._status != "paused":
                raise NotPaused()
            stopped = self.budget.reached() if self.budget is not None else None
            if stopped is not None:
                raise NoBudget(stopped.user_message)
            self._status, self._resumed, self._paused_for = "running", self._now(), None
            self._save()
        self.executor.submit(self._step)
        return self.view()

    def view(self) -> dict[str, Any]:
        with self._lock:
            return self._view()

    def _view(self) -> dict[str, Any]:
        return {"status": self._status, "items": [dict(i) for i in self._items], "started_at": self._started,
                "finished_at": self._finished, "resumed_at": self._resumed, "touched_at": self._touched,
                "stopped_at": self._stopped, "paused_for": self._paused_for}

    def _save(self) -> None:
        """Called with the lock held, after every change."""
        self._touched = self._now()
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

    def _pause_for_budget(self) -> None:
        """Called with the lock held."""
        self._status, self._paused_for, self._stopped = "paused", "budget", self._now()
        self._save()

    def _ran_out(self, outcome: dict[str, Any]) -> bool:
        """Did this job stop — wholly or in one of its documents — because the budget was used up?"""
        if self.budget is None or self._status != "running":
            return False
        if outcome.pop("code", None) == "budget_reached":
            return True
        result = outcome.get("result") or {}            # a document step reports its failure as text only
        return self.budget.left() == 0 and "failed" in (result.get("letter"), result.get("answers"))

    def _step(self) -> None:
        """Run the next queued job, then hand the one after it to the executor."""
        with self._lock:
            item = next((i for i in self._items if i["status"] == "queued"), None)
            if item is None or self._status != "running":
                return
            if self.budget is not None and self.budget.left() == 0:      # no request left today: wait, do not fail (T59)
                self._pause_for_budget()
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
                       "result": run["pack_result"], "error": run["error"]["message"] if run["error"] else None,
                       "code": run["error"]["code"] if run["error"] else None}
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
            if self._ran_out(outcome):                  # the budget ended inside this pack: it waits with the rest,
                item.update(status="queued", run_id=None, result=None, error=None)      # a pack run makes what is missing
                self._pause_for_budget()
                return
            outcome.pop("code", None)
            item.update(outcome)
            more = any(i["status"] == "queued" for i in self._items)
            if not more and self._status == "running":
                self._status, self._finished = "done", self._now()
            self._save()
        if more:
            self.executor.submit(self._step)
