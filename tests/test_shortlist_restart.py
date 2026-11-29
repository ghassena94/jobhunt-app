"""T41 — S2 across app re-creation: the shortlist queue is kept in the store and goes on after a restart.
T51: by itself only when the restart follows within ten minutes; later it waits for a click."""
from datetime import datetime, timedelta, timezone

import pytest

from jobhunt.ai import AIRateLimited
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.runs import HeldExecutor
from tests.conftest import make_client, make_deps
from tests.test_shortlist import A, B, C, build, docs, queue, statuses

SOON = datetime(2026, 11, 28, 12, 5, 0, tzinfo=timezone.utc)           # five minutes after the queue's last change
LATER = datetime(2026, 11, 29, 7, 30, 0, tzinfo=timezone.utc)          # the next morning
IDLE = {"status": "idle", "items": [], "started_at": None, "finished_at": None, "resumed_at": None,
        "touched_at": None, "stopped_at": None, "paused_for": None}


class Crash(BaseException):
    """The process dies in the middle of a job (not an Exception: nothing may catch and tidy up)."""


def started(paths, clock, n=3):
    executor = HeldExecutor()
    client, provider, ids = build(paths, clock, executor=executor)
    assert client.post("/api/pack-queue", json={"n": n}).status_code == 202

    def run_next() -> None:
        fn, args = executor.jobs.pop(0)
        fn(*args)
    return client, provider, ids, run_next


def restart(paths, clock):
    """A new process on the same data: new app, new executor, the same (fake) AI."""
    executor = HeldExecutor()
    deps = make_deps(paths, clock, executor=executor)
    provider = FakeProvider({})
    deps.provider_factory = lambda: provider
    return make_client(deps), provider, executor


def test_a_running_queue_goes_on_after_a_restart_where_it_stopped(paths, clock):
    client, _, ids, run_next = started(paths, clock)
    run_next()                                                    # A is done, B and C wait — then the app is restarted
    clock.now = SOON
    client, provider, executor = restart(paths, clock)
    view = queue(client)["queue"]
    assert view["status"] == "running" and view["resumed_at"] == "2026-11-28T12:05:00+00:00"
    assert view["started_at"] == "2026-11-28T12:00:00+00:00"
    assert statuses(client) == [(A, "done"), (B, "queued"), (C, "queued")]
    executor.run_all()
    assert statuses(client) == [(A, "done"), (B, "done"), (C, "done")]
    view = queue(client)["queue"]
    assert view["status"] == "done" and view["finished_at"] == "2026-11-28T12:05:00+00:00"
    assert docs(client, ids[A]) == docs(client, ids[B]) == docs(client, ids[C]) == (1, True, True)   # no second CV for A
    assert [r.task for r in provider.requests] == ["cv_draft", "cover_letter", "form_answers"] * 2
    assert "Northwind AG" not in provider.requests[0].user


def test_the_job_that_was_being_written_is_made_again(paths, clock):
    client, provider, ids, run_next = started(paths, clock, n=2)
    provider.responses["cv_draft"] = [Crash()]
    with pytest.raises(Crash):
        run_next()
    assert statuses(client) == [(A, "running"), (B, "queued")]
    client, provider, executor = restart(paths, clock)
    assert statuses(client) == [(A, "queued"), (B, "queued")]
    executor.run_all()
    assert statuses(client) == [(A, "done"), (B, "done")]
    assert docs(client, ids[A]) == (1, True, True)
    runs = [client.get(f"/api/cv-runs/{n}").json() for n in (1, 2)]
    assert (runs[0]["status"], runs[0]["error"]["code"]) == ("failed", "interrupted")       # the run that died is said so
    assert runs[1]["status"] == "done" and runs[1]["lead_id"] == ids[A]


def test_a_cancelled_queue_is_shown_but_not_resumed(paths, clock):
    client, _, ids, run_next = started(paths, clock)
    run_next()
    client.delete("/api/pack-queue")
    client, provider, executor = restart(paths, clock)
    executor.run_all()
    view = queue(client)["queue"]
    assert view["status"] == "cancelled" and view["resumed_at"] is None
    assert statuses(client) == [(A, "done"), (B, "cancelled"), (C, "cancelled")]
    assert docs(client, ids[B]) == (0, False, False) and provider.requests == []
    assert [c["company"] for c in queue(client)["candidates"]] == [B, C]      # they can be queued again


def test_a_finished_queue_is_still_shown_after_a_restart(paths, clock):
    client, _, ids, run_next = started(paths, clock, n=1)
    run_next()
    client, provider, executor = restart(paths, clock)
    executor.run_all()
    view = queue(client)["queue"]
    assert view["status"] == "done" and view["resumed_at"] is None
    assert [(i["company"], i["status"], i["result"]["cv"]) for i in view["items"]] == [(A, "done", "made")]
    assert provider.requests == []


def test_a_stored_queue_that_can_not_be_read_is_an_idle_queue(paths, clock, deps):
    deps.store.set_state("pack_queue", "{not json")
    client = make_client(deps)
    assert queue(client)["queue"] == IDLE


# ---- Today says once what the queue made --------------------------------------------------------------

def notes(client) -> list[str]:
    return [n["text"] for n in client.get("/api/today").json()["notes"]]


def test_today_says_what_the_shortlist_made_until_seen(paths, clock):
    client, provider, ids, run_next = started(paths, clock, n=2)
    assert notes(client) == []                                    # nothing has finished yet
    clock.now = SOON
    run_next()
    assert notes(client) == []                                    # still running
    provider.responses["cv_draft"] = [Crash()]                    # B dies with the process …
    with pytest.raises(Crash):
        run_next()
    client, provider, executor = restart(paths, clock)
    provider.responses["cv_draft"] = [AIRateLimited(retry_after=5)]
    executor.run_all()                                            # … and fails when the queue goes on
    assert notes(client) == ["Your shortlist finished after a restart: 1 pack is ready to review, 1 could not be made."]
    note = client.get("/api/today").json()["notes"][0]
    assert note["href"] == "#/saved"
    clock.now = datetime(2026, 11, 29, 8, 0, 0, tzinfo=timezone.utc)
    client.post("/api/today/seen")
    assert notes(client) == []


# ---- T51: never an AI request after a restart without a click -------------------------------------------

def paused_after(paths, clock, when, n=3):
    """Three jobs queued, A made — then the app is closed and started again at `when`."""
    client, _, ids, run_next = started(paths, clock, n=n)
    run_next()
    clock.now = when
    client, provider, executor = restart(paths, clock)
    executor.run_all()
    return client, provider, executor, ids


def test_a_queue_found_running_the_next_morning_waits_for_a_click(paths, clock):
    client, provider, executor, ids = paused_after(paths, clock, LATER)
    view = queue(client)["queue"]
    assert view["status"] == "paused" and view["resumed_at"] is None and view["finished_at"] is None
    assert view["stopped_at"] == "2026-11-28T12:00:00+00:00"
    assert statuses(client) == [(A, "done"), (B, "queued"), (C, "queued")]
    assert provider.requests == [] and executor.jobs == []                  # nothing was sent, nothing is waiting to be
    assert docs(client, ids[B]) == (0, False, False)
    note = client.get("/api/today").json()["notes"][0]
    assert note["key"] == "shortlist_paused" and note["text"] == "Resume preparing 2 packs?"
    assert "2026-11-28 12:00" in note["detail"] and "AI" in note["detail"]
    assert note["actions"] == [{"label": "Resume", "method": "POST", "path": "/pack-queue/resume"},
                               {"label": "Don't", "method": "DELETE", "path": "/pack-queue"}]
    assert [c["company"] for c in queue(client)["candidates"]] == []       # they still wait in the queue
    busy = client.post("/api/pack-queue", json={"n": 1})
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "queue_busy"


def test_resume_makes_the_waiting_packs_and_nothing_twice(paths, clock):
    client, provider, executor, ids = paused_after(paths, clock, LATER)
    r = client.post("/api/pack-queue/resume")
    assert r.status_code == 202 and r.json()["queue"]["status"] == "running"
    assert r.json()["queue"]["resumed_at"] == "2026-11-29T07:30:00+00:00"
    executor.run_all()
    assert statuses(client) == [(A, "done"), (B, "done"), (C, "done")] and queue(client)["queue"]["status"] == "done"
    assert [r.task for r in provider.requests] == ["cv_draft", "cover_letter", "form_answers"] * 2
    assert docs(client, ids[A]) == (1, True, True)
    assert notes(client) == ["Your shortlist finished after a restart: 3 packs are ready to review."]
    again = client.post("/api/pack-queue/resume")
    assert again.status_code == 409 and again.json()["error"]["code"] == "not_paused"


def test_dont_drops_the_waiting_jobs_without_an_ai_request(paths, clock):
    client, provider, executor, ids = paused_after(paths, clock, LATER)
    assert client.delete("/api/pack-queue").json()["queue"]["status"] == "cancelled"
    executor.run_all()
    assert statuses(client) == [(A, "done"), (B, "cancelled"), (C, "cancelled")]
    assert provider.requests == [] and notes(client) == []
    assert [c["company"] for c in queue(client)["candidates"]] == [B, C]      # they can be queued again


def test_a_paused_queue_stays_paused_over_further_restarts_however_quick(paths, clock):
    paused_after(paths, clock, LATER)
    clock.now = LATER + timedelta(minutes=1)
    client, provider, executor = restart(paths, clock)
    executor.run_all()
    view = queue(client)["queue"]
    assert view["status"] == "paused" and view["stopped_at"] == "2026-11-28T12:00:00+00:00" and provider.requests == []
    assert notes(client) == ["Resume preparing 2 packs?"]


def test_the_job_that_was_being_written_counts_as_waiting_when_the_queue_is_paused(paths, clock):
    client, provider, ids, run_next = started(paths, clock, n=2)
    provider.responses["cv_draft"] = [Crash()]
    with pytest.raises(Crash):
        run_next()
    clock.now = LATER
    client, provider, executor = restart(paths, clock)
    assert statuses(client) == [(A, "queued"), (B, "queued")] and notes(client) == ["Resume preparing 2 packs?"]
    assert provider.requests == [] and executor.jobs == []


@pytest.mark.parametrize("minutes, status", [(10, "running"), (11, "paused"), (-1, "paused")])
def test_ten_minutes_is_the_limit_and_a_clock_that_went_back_is_not_trusted(paths, clock, minutes, status):
    client, _, ids, run_next = started(paths, clock)
    run_next()
    clock.now = clock.now + timedelta(minutes=minutes)
    client, provider, executor = restart(paths, clock)
    assert queue(client)["queue"]["status"] == status


def test_a_running_queue_stored_by_an_older_version_is_paused(paths, clock, deps):
    import json
    deps.store.set_state("pack_queue", json.dumps({"status": "running", "started_at": "2026-11-28T11:59:00+00:00",
                                                   "finished_at": None, "resumed_at": None,
                                                   "items": [{"lead_id": 1, "company": "X", "title": "Y", "status": "queued"}]}))
    client, provider, executor = restart(paths, clock)
    assert queue(client)["queue"]["status"] == "paused" and provider.requests == [] and executor.jobs == []
    assert notes(client) == ["Resume preparing 1 pack?"]


def test_starting_the_app_never_starts_an_automatic_fit_analysis(paths, clock):
    """T32 analyses a saved job when it is saved or gets its posting — a click. What was not analysed
    then (no AI connected, a failed request) is not caught up on at the next start."""
    from tests.test_api_leads import lead_of
    deps = make_deps(paths, clock)
    failing = FakeProvider({"fit_analysis": [AIRateLimited(retry_after=5)]})
    deps.provider_factory = lambda: failing
    client = make_client(deps)
    lead = lead_of(client, A)
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent, 20 h/Woche."})
    client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    assert client.get(f"/api/leads/{lead['id']}").json()["analysis"] is None
    clock.now = SOON
    client, provider, executor = restart(paths, clock)
    executor.run_all()
    client.get("/api/today"), client.get("/api/leads"), client.get(f"/api/leads/{lead['id']}"), client.get("/api/meta")
    executor.run_all()
    assert provider.requests == []
