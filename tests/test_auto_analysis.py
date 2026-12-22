"""T32 — saved jobs get their fit analysis without a click. S2: the routes that store a Posting or
bookmark a job, with the fake provider and the inline executor (the background job runs at once)."""
from datetime import datetime, timezone

import pytest

from jobhunt.ai import AIRateLimited
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.runs import HeldExecutor
from tests.conftest import make_client, make_deps
from tests.test_analysis import ANALYSIS, POSTING
from tests.test_api_leads import lead_of
from tests.test_posting import BODY, Web, page


@pytest.fixture
def app(paths, clock):
    deps = make_deps(paths, clock)
    provider = FakeProvider({"fit_analysis": lambda req: dict(ANALYSIS)})
    deps.provider_factory = lambda: provider
    return deps, make_client(deps), provider


def save(client, company="Northwind AG") -> int:
    lead = lead_of(client, company)
    assert client.patch(f"/api/leads/{lead['id']}", json={"saved": True}).status_code == 200
    return lead["id"]


def put_posting(client, lead_id, text=POSTING) -> dict:
    r = client.put(f"/api/leads/{lead_id}/posting", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_posting_saved_for_a_bookmarked_job_is_analysed_without_a_click(app):
    _, client, provider = app
    lead_id = save(client)
    assert put_posting(client, lead_id)["auto_analysis"] is True
    assert [r.task for r in provider.requests] == ["fit_analysis"] and POSTING in provider.requests[0].user
    assert lead_of(client, "Northwind AG")["fit_score"] == 100
    detail = client.get(f"/api/leads/{lead_id}").json()
    assert detail["analysis"]["summary"] == ANALYSIS["summary"]
    assert detail["auto_analysis"] == {"pending": False, "error": None}


def test_bookmarking_a_job_that_already_has_a_posting_analyses_it(app):
    _, client, provider = app
    lead = lead_of(client, "Northwind AG")
    assert put_posting(client, lead["id"])["auto_analysis"] is False and provider.requests == []
    r = client.patch(f"/api/leads/{lead['id']}", json={"saved": True}).json()
    assert r["auto_analysis"] is True and r["lead"]["fit_score"] == 100
    assert len(provider.requests) == 1


def test_same_posting_is_not_analysed_twice(app, clock):
    from datetime import datetime, timezone
    _, client, provider = app
    lead_id = save(client)
    put_posting(client, lead_id)
    clock.now = datetime(2026, 11, 29, 9, tzinfo=timezone.utc)
    assert put_posting(client, lead_id)["auto_analysis"] is False            # the same text, saved again
    client.patch(f"/api/leads/{lead_id}", json={"saved": False})
    assert client.patch(f"/api/leads/{lead_id}", json={"saved": True}).json()["auto_analysis"] is False
    assert len(provider.requests) == 1
    assert put_posting(client, lead_id, POSTING + " Start: ab sofort.")["auto_analysis"] is True     # a changed posting
    assert len(provider.requests) == 2


def test_analysis_made_by_hand_counts_for_that_posting(app):
    _, client, provider = app
    lead = lead_of(client, "Northwind AG")
    put_posting(client, lead["id"])
    assert client.post(f"/api/leads/{lead['id']}/analysis", json={}).status_code == 200
    assert client.patch(f"/api/leads/{lead['id']}", json={"saved": True}).json()["auto_analysis"] is False
    assert len(provider.requests) == 1


def test_unsaved_job_removed_posting_and_other_patches_start_nothing(app):
    _, client, provider = app
    lead = lead_of(client, "Northwind AG")
    assert put_posting(client, lead["id"])["auto_analysis"] is False
    assert client.patch(f"/api/leads/{lead['id']}", json={"hidden": True}).json()["auto_analysis"] is False
    other = save(client, "Fabrikam")                                         # saved, but no posting
    assert client.put(f"/api/leads/{other}/posting", json={"text": ""}).json() == {"posting": None, "auto_analysis": False}
    assert provider.requests == []


def test_fetched_posting_of_a_saved_job_is_analysed(paths, clock):
    web = Web({"https://mueller-soehne.example/jobs/ki-agenten": page(body=f"<main>{BODY}</main>")})
    deps = make_deps(paths, clock, fetch_posting=web.fetch)
    provider = FakeProvider({"fit_analysis": dict(ANALYSIS)})
    deps.provider_factory = lambda: provider
    client = make_client(deps)
    lead_id = save(client, "Müller & Söhne GmbH")
    assert client.post(f"/api/leads/{lead_id}/posting/fetch", json={}).json()["auto_analysis"] is True
    assert lead_of(client, "Müller & Söhne GmbH")["fit_score"] == 100


def test_posting_handed_over_by_the_bookmarklet_is_analysed_for_a_saved_job(app):
    _, client, provider = app
    lead_id = save(client, "Blue Yonder Labs")
    token = client.get("/api/postings/inbox/bookmarklet").json()["token"]
    r = client.post("/api/postings/inbox", json={"token": token, "url": "https://www.linkedin.com/jobs/view/4000000021/",
                                                  "text": POSTING})
    assert r.status_code == 200 and r.json()["matched"] is True and r.json()["auto_analysis"] is True
    assert lead_of(client, "Blue Yonder Labs")["id"] == lead_id and len(provider.requests) == 1


def test_setting_switches_it_off(app):
    _, client, provider = app
    assert client.get("/api/settings").json()["auto_analyse"] is True
    assert client.put("/api/settings", json={"auto_analyse": False}).json()["auto_analyse"] is False
    lead_id = save(client)
    assert put_posting(client, lead_id)["auto_analysis"] is False and provider.requests == []
    assert client.post(f"/api/leads/{lead_id}/analysis", json={}).status_code == 200        # by hand still works


def test_without_a_provider_nothing_is_queued_and_the_route_answers_as_before(paths, clock):
    client = make_client(make_deps(paths, clock, provider_override=None))
    lead_id = save(client)
    r = client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    assert r.status_code == 200 and r.json()["auto_analysis"] is False and r.json()["posting"]["text"] == POSTING


def test_provider_failure_is_quiet_and_shown_on_the_lead(paths, clock):
    deps = make_deps(paths, clock)
    provider = FakeProvider({"fit_analysis": AIRateLimited(retry_after=30)})
    deps.provider_factory = lambda: provider
    client = make_client(deps)
    lead_id = save(client)
    r = client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    assert r.status_code == 200 and r.json()["posting"]["text"] == POSTING
    detail = client.get(f"/api/leads/{lead_id}").json()
    assert detail["analysis"] is None
    assert detail["auto_analysis"] == {"pending": False, "error": "The AI provider is rate-limiting requests — try again in a moment."}
    provider.responses = {"fit_analysis": dict(ANALYSIS)}                    # the next trigger tries again
    assert client.patch(f"/api/leads/{lead_id}", json={"saved": True}).json()["auto_analysis"] is True
    assert client.get(f"/api/leads/{lead_id}").json()["auto_analysis"] == {"pending": False, "error": None}


def test_analysis_runs_in_the_background_one_at_a_time_per_job(paths, clock):
    held = HeldExecutor()
    deps = make_deps(paths, clock, executor=held)
    provider = FakeProvider({"fit_analysis": lambda req: dict(ANALYSIS)})
    deps.provider_factory = lambda: provider
    client = make_client(deps)
    lead_id = save(client)
    assert put_posting(client, lead_id)["auto_analysis"] is True
    assert provider.requests == []                                           # the route did not wait for the AI
    assert client.get(f"/api/leads/{lead_id}").json()["auto_analysis"] == {"pending": True, "error": None}
    assert put_posting(client, lead_id, POSTING + " More.")["auto_analysis"] is False     # one is already on its way
    held.run_all()
    assert len(provider.requests) == 1 and POSTING + " More." in provider.requests[0].user      # it reads the posting as it is then
    assert client.get(f"/api/leads/{lead_id}").json()["auto_analysis"] == {"pending": False, "error": None}


# ---- REVIEW SEC-9: the bookmarklet's token can not be used to spend AI requests in a loop --------------

def test_text_handed_over_from_the_browser_is_analysed_at_most_once_in_ten_minutes_per_job(app, clock):
    """The token is readable by the page the bookmarklet runs on (SEC-5); a page that kept it can open
    the app's inbox link again and again with new text. Each hand-over stores the text — but only the
    first one in ten minutes costs an AI request. The user's own "Save posting" is not slowed down."""
    from datetime import datetime, timedelta, timezone
    _, client, provider = app
    lead = lead_of(client, "Blue Yonder Labs")
    url = "https://www.linkedin.com/jobs/view/4000000021/"
    save(client, "Blue Yonder Labs")
    token = client.get("/api/postings/inbox/bookmarklet").json()["token"]
    hand = lambda text: client.post("/api/postings/inbox", json={"token": token, "url": url, "text": text}).json()
    assert hand(POSTING)["auto_analysis"] is True
    for n in range(5):
        r = hand(f"{POSTING} — changed {n}")
        assert r["matched"] is True and r["auto_analysis"] is False
    assert len(provider.requests) == 1
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"]["text"].endswith("changed 4")       # the text is kept
    assert put_posting(client, lead["id"], POSTING + " — typed by the user")["auto_analysis"] is True     # a click in the app
    clock.now = clock.now + timedelta(minutes=11)
    assert hand(POSTING + " — later")["auto_analysis"] is True
    assert len(provider.requests) == 3


def test_starting_the_app_never_starts_an_automatic_fit_analysis(paths, clock):
    """A saved job is analysed when it is saved or gets its posting — a click. What was not analysed then (no AI
    connected, a failed request) is not caught up on at the next start."""
    deps = make_deps(paths, clock)
    failing = FakeProvider({"fit_analysis": [AIRateLimited(retry_after=5)]})
    deps.provider_factory = lambda: failing
    client = make_client(deps)
    lead = lead_of(client, "Northwind AG")
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent, 20 h/Woche."})
    client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    assert client.get(f"/api/leads/{lead['id']}").json()["analysis"] is None
    clock.now = datetime(2026, 11, 28, 12, 5, 0, tzinfo=timezone.utc)
    executor = HeldExecutor()
    deps = make_deps(paths, clock, executor=executor)
    provider = FakeProvider({})
    deps.provider_factory = lambda: provider
    client = make_client(deps)
    executor.run_all()
    client.get("/api/today"), client.get("/api/leads"), client.get(f"/api/leads/{lead['id']}"), client.get("/api/meta")
    executor.run_all()
    assert provider.requests == []
