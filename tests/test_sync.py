"""S3 — manual leads and `job_leads_app.md`; S2 — Add job, Sync (with a fake GitRepo), import status,
pull on start."""
from datetime import date

import pytest

from jobhunt.applications import FakeGitRepo
from jobhunt.gitrepo import GitError
from jobhunt.leads.importer import add_manual_lead, export_app_leads, import_all
from jobhunt.store import Store
from tests.conftest import make_client, make_deps
from tests.test_api_leads import lead_of
from tests.legacy import import_every_list
from tests.test_importer import ALERT_ROW, BERLIN_ROW, add_alert_rows, add_berlin_rows, by_company, drop_row

TODAY = date(2026, 11, 28)
APP_LIST = """# Job leads added in JobHunt

Jobs added by hand in the app. JobHunt rewrites this file — add jobs in the app.

## Technical (1)

| # | Posted | Date | Fit | Company | Role | Label | Location | Status | Platforms |
|---|---|---|---|---|---|---|---|---|---|
| 1 | ➕ added | ≈2026-11-28 | — | Alpine Ski House | [Working Student Data Platform](https://alpineskihouse.example/jobs/42) | — | Berlin, hybrid | listed | [Link](https://alpineskihouse.example/jobs/42) |

## Hybrid (0)

| # | Posted | Date | Fit | Company | Role | Label | Location | Status | Platforms |
|---|---|---|---|---|---|---|---|---|---|

## Business (0)

| # | Posted | Date | Fit | Company | Role | Label | Location | Status | Platforms |
|---|---|---|---|---|---|---|---|---|---|
"""
ALPINE = dict(company="Alpine Ski House", title="Working Student Data Platform", url="https://alpineskihouse.example/jobs/42",
                 category="technical", location="Berlin, hybrid")


@pytest.fixture
def store(tmp_path, cv_repo) -> Store:
    store = Store(tmp_path / "data" / "jobhunt.db")
    import_every_list(cv_repo, store, TODAY)            # T202: the leads of the retired lists are in the store
    return store


def app_list(cv_repo) -> str:
    return (cv_repo / "application_cvs" / "job_leads_app.md").read_text()


# ---- manual leads -------------------------------------------------------------------------------

def test_added_job_is_a_lead_and_a_row_of_job_leads_app_md(cv_repo, store):
    lead_id, created = add_manual_lead(cv_repo, store, today=TODAY, **ALPINE)
    assert created is True
    lead = store.get_lead(lead_id)
    assert (lead["company"], lead["title"], lead["url"], lead["category"], lead["location"]) == (
        "Alpine Ski House", "Working Student Data Platform", "https://alpineskihouse.example/jobs/42", "technical", "Berlin, hybrid")
    assert lead["origins"] == [{"list": "app", "num": 1}] and (lead["fit"], lead["label"]) == ("", "")
    assert (lead["posted_date"], lead["date_approx"], lead["listing_status"]) == ("2026-11-28", True, "listed")
    assert lead["platforms"] == [{"name": "Link", "url": "https://alpineskihouse.example/jobs/42"}]
    assert app_list(cv_repo) == APP_LIST
    assert len(store.list_leads()) == 17


def test_manual_lead_survives_reimports_without_duplication(cv_repo, store):
    lead_id, _ = add_manual_lead(cv_repo, store, today=TODAY, **ALPINE)
    store.set_lead_flags(lead_id, saved=True)
    stats = import_all(cv_repo, store, TODAY)
    assert stats.lists["app"].rows == 1 and stats.lists["app"].new == 0 and stats.new == 0
    assert len(store.list_leads()) == 17 and by_company(store, "Alpine Ski House")["id"] == lead_id
    assert store.get_lead(lead_id)["saved"] is True and app_list(cv_repo) == APP_LIST


def test_adding_the_same_job_again_adds_no_row(cv_repo, store):
    first, _ = add_manual_lead(cv_repo, store, today=TODAY, **ALPINE)
    again, created = add_manual_lead(cv_repo, store, today=TODAY, **{**ALPINE, "title": "Working Student Data Platform (m/w/d)"})
    assert (again, created) == (first, False) and app_list(cv_repo) == APP_LIST


def test_job_whose_link_is_already_a_lead_merges_into_it(cv_repo, store):
    fabrikam = by_company(store, "Fabrikam")
    lead_id, created = add_manual_lead(cv_repo, store, today=TODAY, company="Fabrikam GmbH", title="Backend Working Student",
                                       url="https://fabrikam.example/careers/123?utm_source=newsletter", category="hybrid")
    assert (lead_id, created) == (fabrikam["id"], False)
    assert len(store.list_leads()) == 16
    merged = store.get_lead(lead_id)
    assert merged["origins"] == [{"list": "app", "num": 1}, {"list": "berlin", "num": 3}]
    assert merged["fit"] == "med" and merged["label"] == "Backend"                   # what the curated list knows is kept
    assert (merged["company"], merged["category"]) == ("Fabrikam GmbH", "hybrid")    # the app list comes first (DESIGN §4.3)
    assert [p["name"] for p in merged["platforms"]] == ["Link", "Company site"]


def test_second_job_gets_the_next_number_in_its_own_section(cv_repo, store):
    add_manual_lead(cv_repo, store, today=TODAY, **ALPINE)
    lead_id, _ = add_manual_lead(cv_repo, store, today=TODAY, company="Lucerne Publishing", title="Werkstudent IT-Projekte",
                                 url="", category="business", location="", fit="high", label="ERP")
    lead = store.get_lead(lead_id)
    assert lead["origins"] == [{"list": "app", "num": 2}] and (lead["url"], lead["platforms"]) == ("", [])
    assert (lead["fit"], lead["label"], lead["category"]) == ("high", "ERP", "business")
    text = app_list(cv_repo)
    assert "## Business (1)" in text and "## Technical (1)" in text
    assert "| 2 | ➕ added | ≈2026-11-28 | high | Lucerne Publishing | Werkstudent IT-Projekte | ERP | — | listed | — |\n" in text


def test_hostile_text_stays_inside_its_cell(cv_repo, store):
    lead_id, _ = add_manual_lead(cv_repo, store, today=TODAY, company="A | B\n## Technical (9)", url="https://x.example/j?a=1|2",
                                 title="Dev [Backend] | Ops\n| 9 | x |", category="technical", location="Berlin | remote")
    lead = store.get_lead(lead_id)
    assert (lead["company"], lead["title"], lead["location"]) == ("A / B ## Technical (9)", "Dev [Backend] / Ops / 9 / x /", "Berlin / remote")
    assert lead["url"] == "https://x.example/j?a=1%7C2"
    assert len(store.list_leads()) == 17
    assert sum(line.startswith("| 1 |") for line in app_list(cv_repo).splitlines()) == 1


def test_export_rewrites_the_same_file_from_the_store(cv_repo, store):
    add_manual_lead(cv_repo, store, today=TODAY, **ALPINE)
    (cv_repo / "application_cvs" / "job_leads_app.md").write_text("garbage")
    export_app_leads(cv_repo, store)
    assert app_list(cv_repo) == APP_LIST


def test_link_must_be_http(cv_repo, store):
    for url in ("javascript:alert(1)", "ftp://x.example/job", "file:///etc/passwd", "not a link"):
        with pytest.raises(ValueError):
            add_manual_lead(cv_repo, store, today=TODAY, **{**ALPINE, "url": url})
    with pytest.raises(ValueError):
        add_manual_lead(cv_repo, store, today=TODAY, **{**ALPINE, "company": "  "})
    assert not (cv_repo / "application_cvs" / "job_leads_app.md").exists()


# ---- Add job over HTTP --------------------------------------------------------------------------

def test_add_job_route_creates_the_lead_and_the_file(client, cv_repo):
    r = client.post("/api/leads", json=ALPINE)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["created"] is True and body["lead"]["company"] == "Alpine Ski House"
    assert body["lead"]["scopes"] == ["berlin"] and body["lead"]["freshness"] == "this week"
    assert lead_of(client, "Alpine Ski House")["id"] == body["lead"]["id"]
    assert app_list(cv_repo) == APP_LIST
    assert client.get("/api/meta").json()["counts"]["all"] == 17


def test_add_job_route_merges_and_validates(client):
    fabrikam = lead_of(client, "Fabrikam")
    r = client.post("/api/leads", json={"company": "Fabrikam", "title": "Backend Student", "category": "technical",
                                        "url": "https://fabrikam.example/careers/123"})
    assert r.status_code == 200 and r.json()["created"] is False and r.json()["lead"]["id"] == fabrikam["id"]
    for bad in ({"company": "", "title": "x", "category": "technical"},
                {"company": "x", "title": "y", "category": "sales"},
                {"company": "x", "title": "y", "category": "technical", "url": "javascript:alert(1)"},
                {"company": "x", "title": "y", "category": "technical", "nonsense": 1},
                {"company": "x" * 300, "title": "y", "category": "technical"}):
        assert client.post("/api/leads", json=bad).status_code == 422, bad
    assert len(client.get("/api/leads").json()["leads"]) == 16


# ---- Sync ---------------------------------------------------------------------------------------

def app_with(paths, clock, git):
    deps = make_deps(paths, clock, git=git)
    return deps, make_client(deps)


def test_sync_reports_new_merged_and_gone_per_list(client, cv_repo):
    add_alert_rows(cv_repo, ALERT_ROW.format(num=7, company="Alpine Ski House", title="Data Student", url="https://www.linkedin.com/jobs/view/4000000099/"))
    drop_row(cv_repo, "job_leads_alerts.md", "Woodgrove Bank")
    # T202: the retired lists are not read — a new row there is no lead, a row taken out closes nothing
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=8, company="Bellows College", title="BI Student", url="https://indeed.example/viewjob?jk=1"))
    drop_row(cv_repo, "job_leads_remote.md", "Trey Research")
    r = client.post("/api/import", json={"pull": False})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pull"] is None and body["error"] is None
    lists = body["import"]["stats"]["lists"]
    assert lists == {"alerts": {"rows": 6, "new": 1, "merged": 0, "gone": 1}}
    assert body["import"]["pulled"] is False and body["import"]["stats"]["new"] == 1
    assert lead_of(client, "Alpine Ski House")["title"] == "Data Student"
    companies = {l["company"] for l in client.get("/api/leads").json()["leads"]}
    assert "Bellows College" not in companies and "Woodgrove Bank" not in companies
    assert lead_of(client, "Trey Research")["gone"] is False


def test_sync_with_pull_pulls_first_and_says_so(paths, clock):
    git = FakeGitRepo()
    deps, client = app_with(paths, clock, git)
    git.calls.clear()
    body = client.post("/api/import", json={"pull": True}).json()
    assert git.calls == [("pull_ff",)]
    assert body["pull"] == {"ok": True, "output": "Already up to date."} and body["import"]["pulled"] is True


def test_failed_pull_is_shown_and_the_import_still_runs(paths, clock, cv_repo):
    git = FakeGitRepo(pull_error=GitError("pull", "fatal: unable to access 'https://github.example/cv.git/'"))
    deps, client = app_with(paths, clock, git)
    add_alert_rows(cv_repo, ALERT_ROW.format(num=7, company="Alpine Ski House", title="Data Student", url="https://www.linkedin.com/jobs/view/4000000099/"))
    r = client.post("/api/import", json={"pull": True})
    assert r.status_code == 200
    body = r.json()
    assert body["pull"]["ok"] is False and "unable to access" in body["pull"]["output"]
    assert body["import"]["stats"]["new"] == 1 and body["import"]["pulled"] is False
    assert lead_of(client, "Alpine Ski House")["company"] == "Alpine Ski House"


def test_import_status_has_the_lists_the_alerts_date_and_the_seen_count(client, cv_repo):
    status = client.get("/api/import/status").json()
    assert status["last_import"]["stats"]["lists"] == {"alerts": {"rows": 6, "new": 0, "merged": 0, "gone": 0}}   # T202
    assert status["alerts"] == {"updated": "2026-11-28", "seen": 3}
    assert status["git"] == {"repo": False, "remote": None, "pull_on_start": True, "last_pull": None}
    (cv_repo / "alerts" / "seen.json").write_text("not json")
    assert client.get("/api/import/status").json()["alerts"] == {"updated": "2026-11-28", "seen": None}


def test_pull_on_start_pulls_once_and_can_be_switched_off(paths, clock):
    git = FakeGitRepo()
    deps, client = app_with(paths, clock, git)
    assert git.calls == [("pull_ff",)]
    assert client.get("/api/import/status").json()["git"]["last_pull"] == {
        "ok": True, "output": "Already up to date.", "at": "2026-11-28T12:00:00+00:00"}
    client.put("/api/settings", json={"pull_on_start": False})
    git.calls.clear()
    make_client(make_deps(paths, clock, git=git))
    assert git.calls == []


def test_failing_pull_on_start_does_not_stop_the_app(paths, clock):
    git = FakeGitRepo(pull_error=GitError("pull", "Could not resolve host: github.example"))
    deps, client = app_with(paths, clock, git)
    assert len(client.get("/api/leads").json()["leads"]) == 16
    last = client.get("/api/import/status").json()["git"]["last_pull"]
    assert last["ok"] is False and "resolve host" in last["output"]
