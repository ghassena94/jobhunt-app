"""T38 — S2: apply packs for the shortlist. The best saved jobs get their pack one after another;
the queue can be cancelled. Inline executor: a queue runs to its end inside the request; held
executor: one job per `run_next()`."""
import re

import pytest

from jobhunt.ai import AIRateLimited
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.runs import HeldExecutor
from tests.conftest import make_client, make_deps
from tests.test_analysis import ANALYSIS
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import put

A, B, C, D = "Northwind AG", MUELLER, "Contoso Energy", "Adatum SE"       # scores 80, 60, none; D is applied to


def build(paths, clock, **kw):
    deps = make_deps(paths, clock, **kw)
    provider = FakeProvider({"fit_analysis": lambda req: {**ANALYSIS, "score": int(re.search(r"SCORE (\d+)", req.user).group(1))}})
    deps.provider_factory = lambda: provider
    client = make_client(deps)
    if kw.get("executor") is not None:
        kw["executor"].run_all()                      # the pull on start
    ids = {}
    for company, score in ((A, 80), (B, 60), (C, None), (D, 95)):
        lead = lead_of(client, company)
        ids[company] = lead["id"]
        if score is not None:
            client.put(f"/api/leads/{lead['id']}/posting", json={"text": f"Werkstudent, 20 h/Woche. SCORE {score}"})
        client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    if kw.get("executor") is not None:
        kw["executor"].run_all()                      # the automatic analyses
    put(client, {"id": ids[D]}, status="applied")
    provider.requests.clear()
    return client, provider, ids


@pytest.fixture
def app(paths, clock):
    return build(paths, clock)


def queue(client, n=5) -> dict:
    return client.get(f"/api/pack-queue?n={n}").json()


def statuses(client) -> list[tuple[str, str]]:
    return [(i["company"], i["status"]) for i in queue(client)["queue"]["items"]]


def docs(client, lead_id) -> tuple[int, bool, bool]:
    detail = client.get(f"/api/leads/{lead_id}").json()
    return len(detail["versions"]), detail["docs"]["cover_letter"] is not None, detail["docs"]["form_answers"] is not None


def test_candidates_are_the_saved_jobs_not_applied_to_best_fit_score_first(app):
    client, _, ids = app
    view = queue(client)
    assert view["queue"] == {"status": "idle", "items": [], "started_at": None, "finished_at": None, "resumed_at": None,
                             "touched_at": None, "stopped_at": None, "paused_for": None}
    assert [(c["lead_id"], c["company"], c["fit_score"]) for c in view["candidates"]] == [
        (ids[A], A, 80), (ids[B], B, 60), (ids[C], C, None)]
    assert [c["company"] for c in queue(client, n=2)["candidates"]] == [A, B]


def test_start_makes_the_packs_of_the_top_jobs_in_order_and_leaves_the_others_alone(app):
    client, provider, ids = app
    r = client.post("/api/pack-queue", json={"n": 2})
    assert r.status_code == 202, r.text
    view = queue(client)["queue"]
    assert view["status"] == "done" and view["started_at"] == view["finished_at"] == "2026-11-28T12:00:00+00:00"
    assert [(i["lead_id"], i["status"], i["result"], i["error"]) for i in view["items"]] == [
        (ids[A], "done", {"cv": "made", "letter": "made", "answers": "made", "errors": {}}, None),
        (ids[B], "done", {"cv": "made", "letter": "made", "answers": "made", "errors": {}}, None)]
    assert [r.task for r in provider.requests] == ["cv_draft", "cover_letter", "form_answers"] * 2
    assert "Northwind AG" in provider.requests[0].user and MUELLER in provider.requests[3].user
    assert docs(client, ids[A]) == docs(client, ids[B]) == (1, True, True)
    assert docs(client, ids[C]) == docs(client, ids[D]) == (0, False, False)
    assert all(client.get(f"/api/cv-runs/{i['run_id']}").json()["pack"] is True for i in view["items"])


def test_job_that_is_complete_is_no_candidate_any_more(app):
    client, _, ids = app
    client.post("/api/pack-queue", json={"n": 1})
    assert [c["company"] for c in queue(client)["candidates"]] == [B, C]


def test_failing_job_is_reported_and_the_next_one_still_runs(app):
    client, provider, ids = app
    provider.responses["cv_draft"] = [AIRateLimited(retry_after=30)]
    client.post("/api/pack-queue", json={"n": 2})
    items = queue(client)["queue"]["items"]
    assert [(i["company"], i["status"]) for i in items] == [(A, "failed"), (B, "done")]
    assert items[0]["error"] == "The AI provider is rate-limiting requests — try again in a moment." and items[0]["result"] is None
    assert docs(client, ids[A]) == (0, False, False) and docs(client, ids[B]) == (1, True, True)


def test_requests_are_validated_and_an_empty_shortlist_is_said_so(app, paths, clock):
    client, _, ids = app
    assert client.post("/api/pack-queue", json={"n": 0}).status_code == 422
    assert client.post("/api/pack-queue", json={"n": 11}).status_code == 422
    assert client.get("/api/pack-queue?n=0").status_code == 422
    for company in (A, B, C):
        client.patch(f"/api/leads/{ids[company]}", json={"saved": False})
    r = client.post("/api/pack-queue", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_prepare"


# ---- one after another, cancellable ---------------------------------------------------------------

@pytest.fixture
def held(paths, clock):
    executor = HeldExecutor()
    client, provider, ids = build(paths, clock, executor=executor)

    def run_next() -> None:
        fn, args = executor.jobs.pop(0)
        fn(*args)
    return client, provider, ids, executor, run_next


def test_jobs_run_strictly_one_after_another_and_a_second_start_is_refused(held):
    client, provider, ids, executor, run_next = held
    assert client.post("/api/pack-queue", json={"n": 3}).status_code == 202
    assert statuses(client) == [(A, "queued"), (B, "queued"), (C, "queued")] and queue(client)["queue"]["status"] == "running"
    assert len(executor.jobs) == 1                                         # never two jobs at once
    busy = client.post("/api/pack-queue", json={"n": 1})
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "queue_busy"
    run_next()
    assert statuses(client) == [(A, "done"), (B, "queued"), (C, "queued")] and len(executor.jobs) == 1
    assert [c["company"] for c in queue(client)["candidates"]] == []       # what is queued is not offered again
    run_next()
    run_next()
    assert statuses(client) == [(A, "done"), (B, "done"), (C, "done")] and executor.jobs == []
    assert queue(client)["queue"]["status"] == "done"


def test_cancel_lets_the_running_job_finish_and_drops_the_rest(held):
    client, provider, ids, executor, run_next = held
    client.post("/api/pack-queue", json={"n": 3})
    run_next()
    r = client.delete("/api/pack-queue")
    assert r.status_code == 200 and r.json()["queue"]["status"] == "cancelled"
    assert statuses(client) == [(A, "done"), (B, "cancelled"), (C, "cancelled")]
    executor.run_all()                                                     # the waiting step finds nothing to do
    assert docs(client, ids[A]) == (1, True, True) and docs(client, ids[B]) == docs(client, ids[C]) == (0, False, False)
    assert client.post("/api/pack-queue", json={"n": 1}).status_code == 202      # a new queue may start
    assert statuses(client) == [(B, "queued")]


def test_job_with_a_cv_run_in_progress_is_skipped(held):
    client, provider, ids, executor, run_next = held
    assert client.post(f"/api/leads/{ids[A]}/cv-runs", json={}).status_code == 202      # held: stays queued
    client.post("/api/pack-queue", json={"n": 2})
    executor.jobs.pop(0)                                                   # the user's own run never finishes here
    executor.run_all()
    items = queue(client)["queue"]["items"]
    assert [(i["company"], i["status"]) for i in items] == [(A, "skipped"), (B, "done")]
    assert items[0]["error"] == "A CV is already being made for this job."


# ---- T44: a job that closes this week goes first --------------------------------------------------------

def closes(client, lead_id, score, deadline: str) -> None:
    client.put(f"/api/leads/{lead_id}/posting", json={"text": f"Werkstudent, 20 h/Woche. Bewerbungsfrist: {deadline}. SCORE {score}"})


def test_a_job_that_closes_this_week_goes_before_a_better_score(app):
    client, _, ids = app
    closes(client, ids[B], 60, "01.12.2026")                              # today is 2026-11-28: 3 days left
    assert [(c["company"], c["fit_score"], c["closes_in_days"]) for c in queue(client)["candidates"]] == [
        (B, 60, 3), (A, 80, None), (C, None, None)]
    client.post("/api/pack-queue", json={"n": 1})
    assert statuses(client) == [(B, "done")]


def test_two_urgent_jobs_go_soonest_first_and_a_deadline_next_week_is_not_urgent(app):
    client, _, ids = app
    closes(client, ids[C], 10, "30.11.2026")                              # 2 days
    closes(client, ids[B], 60, "05.12.2026")                              # 7 days: still this week
    closes(client, ids[A], 80, "06.12.2026")                              # 8 days: by score
    assert [(c["company"], c["closes_in_days"]) for c in queue(client)["candidates"]] == [(C, 2), (B, 7), (A, 8)]


def test_a_job_whose_deadline_has_passed_is_no_candidate(app):
    client, _, ids = app
    closes(client, ids[A], 80, "27.11.2026")                              # yesterday
    assert [c["company"] for c in queue(client)["candidates"]] == [B, C]
    assert client.post("/api/pack-queue", json={"n": 5}).status_code == 202
    assert statuses(client) == [(B, "done"), (C, "done")]


# ---- REVIEW SPEC-10: a job the user dealt with while it waited is not paid for ---------------------------

def test_a_waiting_job_that_was_applied_to_unsaved_or_hidden_meanwhile_is_skipped_without_an_ai_call(held):
    client, provider, ids, executor, run_next = held
    assert client.post("/api/pack-queue", json={"n": 3}).status_code == 202
    put(client, {"id": ids[A]}, status="applied", confirm_duplicate=True)   # sent by hand while the queue waited
    client.patch(f"/api/leads/{ids[B]}", json={"saved": False})
    executor.jobs[1:] = []                                                 # (the automatic analyses are not the point here)
    provider.requests.clear()
    run_next()
    run_next()
    run_next()
    items = queue(client)["queue"]["items"]
    assert [(i["company"], i["status"]) for i in items] == [(A, "skipped"), (B, "skipped"), (C, "done")]
    assert "applied" in items[0]["error"] and "Saved" in items[1]["error"]
    assert [r.task for r in provider.requests] == ["cv_draft", "cover_letter", "form_answers"]       # C only
    assert docs(client, ids[A]) == docs(client, ids[B]) == (0, False, False)
