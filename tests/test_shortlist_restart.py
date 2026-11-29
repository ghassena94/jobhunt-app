"""T41 — S2 across app re-creation: the shortlist queue is kept in the store and goes on after a restart."""
from datetime import datetime, timezone

import pytest

from jobhunt.ai import AIRateLimited
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.runs import HeldExecutor
from tests.conftest import make_client, make_deps
from tests.test_shortlist import A, B, C, build, docs, queue, statuses

LATER = datetime(2026, 11, 29, 7, 30, 0, tzinfo=timezone.utc)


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
    run_next()                                                    # A is done, B and C wait — then the laptop is closed
    clock.now = LATER
    client, provider, executor = restart(paths, clock)
    view = queue(client)["queue"]
    assert view["status"] == "running" and view["resumed_at"] == "2026-11-29T07:30:00+00:00"
    assert view["started_at"] == "2026-11-28T12:00:00+00:00"
    assert statuses(client) == [(A, "done"), (B, "queued"), (C, "queued")]
    executor.run_all()
    assert statuses(client) == [(A, "done"), (B, "done"), (C, "done")]
    view = queue(client)["queue"]
    assert view["status"] == "done" and view["finished_at"] == "2026-11-29T07:30:00+00:00"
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
    assert queue(client)["queue"] == {"status": "idle", "items": [], "started_at": None, "finished_at": None, "resumed_at": None}


# ---- Today says once what the queue made --------------------------------------------------------------

def notes(client) -> list[str]:
    return [n["text"] for n in client.get("/api/today").json()["notes"]]


def test_today_says_what_the_shortlist_made_until_seen(paths, clock):
    client, provider, ids, run_next = started(paths, clock, n=2)
    assert notes(client) == []                                    # nothing has finished yet
    clock.now = LATER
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
