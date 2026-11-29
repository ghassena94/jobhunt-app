"""T59 — a daily budget for AI requests (IDEAS #66). S6 at `budget.AiBudget` / `BudgetedProvider`, S2 for
Settings, meta, Today, a CV run and the shortlist queue (which pauses instead of failing)."""
from datetime import datetime, timezone

import pytest

from jobhunt.ai import AIAuthError, AIRateLimited, ask
from jobhunt.ai.fake import FakeProvider
from jobhunt.api.settings import Ping
from jobhunt.budget import AIBudgetReached, AiBudget, BudgetedProvider
from jobhunt.store import Store
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_shortlist import A, B, C, build, docs, queue, statuses

TOMORROW = datetime(2026, 11, 29, 9, 0, 0, tzinfo=timezone.utc)


def budget_of(tmp_path, clock, limit):
    box = {"limit": limit}
    budget = AiBudget(Store(tmp_path / "b.db"), limit=lambda: box["limit"], today=lambda: clock().date())
    return budget, box


def ping(provider):
    return ask(provider, "ping", "s", "u", Ping)


# ---- the counter ------------------------------------------------------------------------------------

def test_every_request_counts_and_the_one_over_the_limit_never_reaches_the_provider(tmp_path, clock):
    budget, _ = budget_of(tmp_path, clock, 3)
    inner = FakeProvider()
    provider = BudgetedProvider(inner, budget)
    assert budget.usage() == {"used": 0, "limit": 3, "left": 3, "day": "2026-11-28"}
    for _ in range(3):
        ping(provider)
    assert budget.usage() == {"used": 3, "limit": 3, "left": 0, "day": "2026-11-28"}
    with pytest.raises(AIBudgetReached) as stopped:
        ping(provider)
    assert stopped.value.code == "budget_reached"
    assert stopped.value.user_message == ("You have used 3 of 3 AI requests today — raise the limit in Settings or "
                                          "go on tomorrow. Nothing was sent.")
    assert len(inner.requests) == 3 and budget.usage()["used"] == 3


def test_the_next_local_day_starts_at_zero(tmp_path, clock):
    budget, _ = budget_of(tmp_path, clock, 1)
    provider = BudgetedProvider(FakeProvider(), budget)
    ping(provider)
    with pytest.raises(AIBudgetReached):
        ping(provider)
    clock.now = TOMORROW
    assert budget.usage() == {"used": 0, "limit": 1, "left": 1, "day": "2026-11-29"}
    ping(provider)


def test_no_limit_never_stops_and_still_counts(tmp_path, clock):
    budget, _ = budget_of(tmp_path, clock, 0)
    provider = BudgetedProvider(FakeProvider(), budget)
    for _ in range(60):
        ping(provider)
    assert budget.usage() == {"used": 60, "limit": 0, "left": None, "day": "2026-11-28"}


def test_raising_the_limit_lets_the_day_go_on(tmp_path, clock):
    budget, box = budget_of(tmp_path, clock, 1)
    provider = BudgetedProvider(FakeProvider(), budget)
    ping(provider)
    box["limit"] = 2
    ping(provider)
    assert budget.usage()["left"] == 0


def test_the_count_is_kept_in_the_store_and_a_broken_value_is_zero(tmp_path, clock):
    budget, _ = budget_of(tmp_path, clock, 5)
    ping(BudgetedProvider(FakeProvider(), budget))
    again = AiBudget(Store(tmp_path / "b.db"), limit=lambda: 5, today=lambda: clock().date())
    assert again.usage()["used"] == 1
    again.store.set_state("ai_usage", "{not json")
    assert again.usage()["used"] == 0


def test_a_request_that_never_reached_a_model_is_given_back_and_a_real_failure_is_not(tmp_path, clock):
    budget, _ = budget_of(tmp_path, clock, 5)
    with pytest.raises(AIAuthError):
        ping(BudgetedProvider(FakeProvider({"ping": AIAuthError()}), budget))
    assert budget.usage()["used"] == 0
    with pytest.raises(AIRateLimited):
        ping(BudgetedProvider(FakeProvider({"ping": AIRateLimited()}), budget))
    assert budget.usage()["used"] == 1


def test_the_wrapper_is_the_provider_for_everything_else(tmp_path, clock):
    budget, _ = budget_of(tmp_path, clock, 5)
    inner = FakeProvider()
    provider = BudgetedProvider(inner, budget)
    assert (provider.name, provider.model, provider.check().ok) == ("fake", "fake-1", True)
    assert budget.usage()["used"] == 0                      # a check is no request


# ---- Settings, meta, Today ----------------------------------------------------------------------------

def test_the_setting_has_a_default_and_limits(client):
    assert client.get("/api/settings").json()["ai_daily_budget"] == 40
    assert client.put("/api/settings", json={"ai_daily_budget": 12}).json()["ai_daily_budget"] == 12
    for bad in (-1, 501, "many", 2.5, None, True):
        r = client.put("/api/settings", json={"ai_daily_budget": bad})
        assert r.status_code == 422, bad
    assert client.get("/api/settings").json()["ai_daily_budget"] == 12


def test_meta_and_settings_show_the_counter_and_the_connection_test_counts(client):
    assert client.get("/api/meta").json()["ai_budget"] == {"used": 0, "limit": 40, "left": 40, "day": "2026-11-28"}
    assert client.post("/api/settings/test", json={}).json()["ok"] is True
    assert client.get("/api/meta").json()["ai_budget"]["used"] == 1
    assert client.get("/api/settings").json()["ai_usage"] == {"used": 1, "limit": 40, "left": 39, "day": "2026-11-28"}


def test_at_the_limit_a_cv_run_fails_with_the_message_and_today_says_so(client, deps):
    client.put("/api/settings", json={"ai_daily_budget": 1})
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert client.get("/api/today").json()["notes"] == []
    make_cv(client, lead_id)                                           # the draft: request 1 of 1
    run_id = client.post(f"/api/leads/{lead_id}/cv-runs", json={"comment": "shorter"}).json()["run_id"]
    run = client.get(f"/api/cv-runs/{run_id}").json()
    assert run["status"] == "failed" and run["error"]["code"] == "budget_reached"
    assert "1 of 1 AI requests today" in run["error"]["message"]
    note = client.get("/api/today").json()["notes"][0]
    assert note["key"] == "ai_budget" and note["href"] == "#/settings" and "1 of 1" in note["text"]
    test = client.post("/api/settings/test", json={}).json()
    assert test["ok"] is False and test["code"] == "budget_reached"
    r = client.post(f"/api/leads/{lead_id}/cover-letter", json={})
    assert r.status_code == 429 and r.json()["error"]["code"] == "budget_reached"


def test_an_automatic_analysis_is_not_started_without_budget(paths, clock):
    deps = make_deps(paths, clock)
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    with make_client(deps) as client:
        client.put("/api/settings", json={"ai_daily_budget": 1})
        client.post("/api/settings/test", json={})
        lead = lead_of(client, "Northwind AG")
        client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent, 20 h/Woche, Python."})
        assert client.patch(f"/api/leads/{lead['id']}", json={"saved": True}).json()["auto_analysis"] is False
        assert [r.task for r in provider.requests] == ["ping"]


# ---- the shortlist queue pauses ---------------------------------------------------------------------------

def test_a_queue_pauses_when_the_budget_is_used_up_and_nothing_fails(paths, clock):
    client, provider, ids = build(paths, clock)
    used = client.get("/api/meta").json()["ai_budget"]["used"]
    client.put("/api/settings", json={"ai_daily_budget": used + 3})           # enough for one pack: CV, letter, answers
    assert client.post("/api/pack-queue", json={"n": 3}).status_code == 202
    view = queue(client)["queue"]
    assert statuses(client) == [(A, "done"), (B, "queued"), (C, "queued")]
    assert view["status"] == "paused" and view["paused_for"] == "budget"
    assert [r.task for r in provider.requests] == ["cv_draft", "cover_letter", "form_answers"]
    note = next(n for n in client.get("/api/today").json()["notes"] if n["key"] == "shortlist_paused")
    assert "2 packs" in note["text"] and "budget" in note["detail"]

    r = client.post("/api/pack-queue/resume", json={})                        # still no budget: nothing is sent
    assert r.status_code == 409 and r.json()["error"]["code"] == "budget_reached"
    assert len(provider.requests) == 3 and queue(client)["queue"]["status"] == "paused"

    client.put("/api/settings", json={"ai_daily_budget": 0})                  # no limit
    assert client.post("/api/pack-queue/resume", json={}).status_code == 202
    assert statuses(client) == [(A, "done"), (B, "done"), (C, "done")]
    assert queue(client)["queue"]["status"] == "done" and queue(client)["queue"]["paused_for"] is None
    assert docs(client, ids[A]) == docs(client, ids[B]) == docs(client, ids[C]) == (1, True, True)


def test_a_pack_that_runs_out_in_the_middle_is_queued_again_and_finished_later(paths, clock):
    client, provider, ids = build(paths, clock)
    used = client.get("/api/meta").json()["ai_budget"]["used"]
    client.put("/api/settings", json={"ai_daily_budget": used + 4})           # A whole, B only its CV
    client.post("/api/pack-queue", json={"n": 2})
    assert statuses(client) == [(A, "done"), (B, "queued")]
    assert queue(client)["queue"]["status"] == "paused"
    assert docs(client, ids[B]) == (1, False, False)
    clock.now = TOMORROW                                                       # a new day, a new budget
    assert client.post("/api/pack-queue/resume", json={}).status_code == 202
    assert statuses(client) == [(A, "done"), (B, "done")]
    assert docs(client, ids[B]) == (1, True, True)                             # the CV was not made twice
    assert [r.task for r in provider.requests].count("cv_draft") == 2


def test_cancel_answers_a_queue_paused_for_the_budget(paths, clock):
    client, provider, ids = build(paths, clock)
    used = client.get("/api/meta").json()["ai_budget"]["used"]
    client.put("/api/settings", json={"ai_daily_budget": used + 3})
    client.post("/api/pack-queue", json={"n": 3})
    assert client.delete("/api/pack-queue").json()["queue"]["status"] == "cancelled"
    assert statuses(client) == [(A, "done"), (B, "cancelled"), (C, "cancelled")]


def test_a_queue_paused_for_the_budget_stays_paused_over_a_restart(paths, clock):
    client, provider, ids = build(paths, clock)
    used = client.get("/api/meta").json()["ai_budget"]["used"]
    client.put("/api/settings", json={"ai_daily_budget": used + 3})
    client.post("/api/pack-queue", json={"n": 3})
    deps = make_deps(paths, clock)
    again = FakeProvider()
    deps.provider_factory = lambda: again
    with make_client(deps) as restarted:
        view = queue(restarted)["queue"]
        assert view["status"] == "paused" and view["paused_for"] == "budget" and again.requests == []


def test_a_failure_that_may_have_reached_a_model_is_counted(tmp_path, clock):
    """T80 (REVIEW I3-12): `AIUnavailable` is also a CLI that ran and failed, and a 5xx of the API — the request
    may have been worked on, so it is not given back. Only what surely was not sent is."""
    from jobhunt.ai import AIRequest, AIUnavailable
    from jobhunt.ai.claude_cli import ClaudeCliProvider

    class Proc:
        returncode, stdout, stderr = 1, "", "internal error after 40 s"

    budget = AiBudget(Store(tmp_path / "b.db"), limit=lambda: 5, today=lambda: clock().date())
    ran = BudgetedProvider(ClaudeCliProvider("claude", "claude-fable-5-2", runner=lambda *a, **k: Proc()), budget)
    with pytest.raises(AIUnavailable) as failed:
        ran.complete_json(AIRequest(task="t", system="s", user="u", schema={}))
    assert failed.value.maybe_sent is True and budget.usage()["used"] == 1

    def missing(*a, **k):
        raise FileNotFoundError("claude")
    absent = BudgetedProvider(ClaudeCliProvider("claude", "claude-fable-5-2", runner=missing), budget)
    with pytest.raises(AIUnavailable) as not_there:
        absent.complete_json(AIRequest(task="t", system="s", user="u", schema={}))
    assert not_there.value.maybe_sent is False and budget.usage()["used"] == 1          # given back
