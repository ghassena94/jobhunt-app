"""Make CV on a row of the Jobs list: the click queues a CV run, the row shows the job's latest run."""
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.runs import HeldExecutor
from tests.conftest import make_client, make_deps
from tests.helpers import BERLIN, _mailbox, lead_of, start


def held_client(paths, clock, **kw):
    held = HeldExecutor()
    return held, make_client(make_deps(paths, clock, executor=held, **kw))


def row_run(client, company) -> dict | None:
    return lead_of(client, company)["cv_run"]


def test_a_click_queues_a_run_and_the_row_shows_queued_then_ready(paths, clock):
    held, client = held_client(paths, clock)
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert row_run(client, "Northwind AG") is None
    run_id = start(client, lead_id)
    queued = row_run(client, "Northwind AG")
    assert (queued["id"], queued["state"], queued["version_id"], queued["reason"]) == (run_id, "queued", None, None)
    held.run_all()
    ready = row_run(client, "Northwind AG")
    version_id = client.get(f"/api/cv-runs/{run_id}").json()["version_id"]
    assert (ready["id"], ready["state"], ready["version_id"], ready["n"]) == (run_id, "ready", version_id, 1)
    assert lead_of(client, "Northwind AG")["cv_versions"] == 1


def test_three_rows_queue_three_runs_and_each_row_shows_its_own_state(paths, clock):
    held, client = held_client(paths, clock)
    companies = ["Northwind AG", "Fabrikam", "Müller & Söhne GmbH"]
    runs = {c: start(client, lead_of(client, c)["id"]) for c in companies}
    assert len(set(runs.values())) == 3 and len(held.jobs) == 3
    assert [row_run(client, c)["state"] for c in companies] == ["queued"] * 3
    fn, args = held.jobs.pop(0)                                    # the executor takes the first one
    fn(*args)
    assert [row_run(client, c)["state"] for c in companies] == ["ready", "queued", "queued"]
    held.run_all()
    assert [(row_run(client, c)["id"], row_run(client, c)["state"]) for c in companies] == \
        [(runs[c], "ready") for c in companies]


def test_a_second_click_while_queued_starts_no_second_run(paths, clock):
    held, client = held_client(paths, clock)
    lead_id = lead_of(client, "Northwind AG")["id"]
    run_id = start(client, lead_id)
    again = client.post(f"/api/leads/{lead_id}/cv-runs", json={})
    assert again.status_code == 409 and again.json()["error"]["code"] == "run_conflict"
    assert len(held.jobs) == 1 and row_run(client, "Northwind AG")["id"] == run_id


def test_a_failed_run_shows_failed_on_the_row_with_a_short_reason(paths, clock):
    client = make_client(make_deps(paths, clock, compiler=FakeCompiler(fail_with="! Undefined control sequence.")))
    start(client, lead_of(client, "Northwind AG")["id"])
    failed = row_run(client, "Northwind AG")
    assert failed["state"] == "failed" and failed["version_id"] is None
    assert failed["reason"] == "The CV did not compile."               # the first line, not the compiler's log
    assert failed["code"] == "compile_failed"
    lead_id = lead_of(client, "Northwind AG")["id"]
    detail = client.get(f"/api/leads/{lead_id}").json()["failed_run"]           # the CV tab shows all of it
    assert detail["id"] == failed["id"] and "Undefined control sequence" in detail["error"]["message"]
    client = make_client(make_deps(paths, clock))
    start(client, lead_of(client, "Fabrikam")["id"], comment="[fake:refuse]")
    refused = row_run(client, "Fabrikam")
    assert refused["state"] == "failed" and refused["reason"] and "\n" not in refused["reason"]
    assert refused["code"] == "provider_refused"
    fabrikam = lead_of(client, "Fabrikam")["id"]
    start(client, fabrikam)
    assert client.get(f"/api/leads/{fabrikam}").json()["failed_run"] is None    # the latest run is not a failed one


def test_a_cv_made_without_a_posting_says_so_on_the_row_until_one_is_pasted(client):
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert client.get(f"/api/leads/{lead_id}").json()["posting"] is None
    assert lead_of(client, "Northwind AG")["has_posting"] is False          # the button says so before the click
    start(client, lead_id)                                         # the fetch fails: tailored to the title only
    assert row_run(client, "Northwind AG")["posting"] is False
    client.put(f"/api/leads/{lead_id}/posting", json={"text": "We need Salesforce and Python skills."})
    assert lead_of(client, "Northwind AG")["has_posting"] is True
    start(client, lead_id)
    assert row_run(client, "Northwind AG")["posting"] is True


def test_an_own_edit_keeps_what_the_cv_was_made_from(client):
    lead_id = lead_of(client, "Northwind AG")["id"]
    run = client.get(f"/api/cv-runs/{start(client, lead_id)}").json()
    r = client.post(f"/api/cv-versions/{run['version_id']}/layout", json={"section_titles": {"AI Projects": "Projects"}})
    assert r.status_code == 200, r.text
    row = row_run(client, "Northwind AG")
    assert row["version_id"] == r.json()["version_id"] and row["posting"] is False
    assert row["n"] == 2                                            # the version's own number


def test_no_run_is_made_by_fetching_opening_saving_or_scoring_a_job(deps, client):
    deps.mail_connect = _mailbox()
    client.put("/api/settings", json=BERLIN)
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    assert client.post("/api/alerts/fetch").json()["new"] == 5
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": "We need Salesforce and Python skills."})
    client.patch(f"/api/leads/{lead_id}", json={"saved": True})
    assert client.get(f"/api/leads/{lead_id}").status_code == 200
    assert client.post(f"/api/leads/{lead_id}/analysis").status_code == 200
    every = client.get("/api/leads").json()["leads"] + client.get("/api/leads", params={"archived": "any"}).json()["leads"]
    assert [l["cv_run"] for l in every] == [None] * len(every)


def test_queued_rows_share_the_daily_ai_budget(client):
    client.put("/api/settings", json={"ai_daily_budget": 1})
    start(client, lead_of(client, "Northwind AG")["id"])
    start(client, lead_of(client, "Fabrikam")["id"])
    assert row_run(client, "Northwind AG")["state"] == "ready"
    over = row_run(client, "Fabrikam")
    assert over["state"] == "failed" and "1 of 1 AI requests today" in over["reason"]


class BrokenExecutor:
    def submit(self, fn, *args):
        raise RuntimeError("cannot schedule new futures after shutdown")


def test_a_run_the_executor_refuses_fails_at_once_and_does_not_block_the_job(paths, clock):
    client = make_client(make_deps(paths, clock, executor=BrokenExecutor()))
    lead_id = lead_of(client, "Northwind AG")["id"]
    run_id = start(client, lead_id)
    run = client.get(f"/api/cv-runs/{run_id}").json()
    assert run["status"] == "failed" and run["error"]["code"] == "internal"
    assert row_run(client, "Northwind AG")["state"] == "failed"
    assert client.get(f"/api/leads/{lead_id}").json()["active_run"] is None
    client = make_client(make_deps(paths, clock))
    start(client, lead_id)                                          # the next click is free
    assert row_run(client, "Northwind AG")["state"] == "ready"
