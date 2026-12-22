"""Jobs come in by alert or by hand, straight into the database: the dedupe keys, adding a job by hand, the settings
that decide which alert jobs are kept, "Pull now", and the move of an older database."""
import json
import sqlite3

from jobhunt.leads.keys import lead_keys
from jobhunt.store import MIGRATIONS, Store
from tests.test_api_leads import lead_of


def test_every_job_has_a_dedupe_key():
    assert lead_keys("???", "!!!", []) == lead_keys(" ??? ", "!!!", [""])
    assert len(lead_keys("???", "!!!", [])) == 1
    assert lead_keys("???", "!!!", []) != lead_keys("???", "…", [])
    assert lead_keys("—", "Werkstudent (m/w/d)", []) != lead_keys("?", "Werkstudent (m/w/d)", [])
    assert lead_keys("Acme", "Dev", ["https://acme.example/jobs/1"]) == {"ct:acme|dev", "url:acme.example/jobs/1"}


def test_a_job_added_by_hand_is_a_job_by_hand_and_no_file_is_written(client, cv_repo):
    before = sorted(p.relative_to(cv_repo) for p in cv_repo.rglob("*"))
    r = client.post("/api/leads", json={"company": "Acme", "title": "Werkstudent Data", "category": "technical",
                                        "url": "https://acme.example/jobs/7", "location": "Berlin"})
    assert r.status_code == 201
    lead = r.json()["lead"]
    assert (lead["came_in"], lead["posted_date"], lead["platforms"]) == (
        "hand", "2026-11-28", [{"name": "Link", "url": "https://acme.example/jobs/7"}])
    assert "alerts" not in lead["scopes"] and lead_of(client, "Acme")["id"] == lead["id"]
    assert sorted(p.relative_to(cv_repo) for p in cv_repo.rglob("*")) == before


def test_adding_a_known_job_opens_it_instead(client):
    northwind = lead_of(client, "Northwind AG")
    same = client.post("/api/leads", json={"company": "Northwind AG", "title": northwind["title"], "category": "technical"})
    assert same.status_code == 200 and same.json()["created"] is False and same.json()["lead"]["id"] == northwind["id"]
    body = {"company": "???", "title": "!!!", "category": "technical"}
    first, second = client.post("/api/leads", json=body), client.post("/api/leads", json=body)
    assert (first.status_code, second.status_code) == (201, 200) and first.json()["lead"]["id"] == second.json()["lead"]["id"]


def test_an_added_job_needs_company_title_and_an_http_link(client):
    assert client.post("/api/leads", json={"company": " ", "title": "x", "category": "technical"}).status_code == 422
    assert client.post("/api/leads", json={"company": "A", "title": "B", "category": "sales"}).status_code == 422
    assert client.post("/api/leads", json={"company": "A", "title": "B", "category": "technical",
                                           "url": "javascript:alert(1)"}).status_code == 422


def test_the_places_and_remote_rule_are_settings(client):
    s = client.get("/api/settings").json()
    assert (s["alert_places"], s["alert_remote"]) == (["Berlin", "Potsdam", "Teltow"], True)
    r = client.put("/api/settings", json={"alert_places": [" Hamburg ", "Hamburg", ""], "alert_remote": False})
    assert r.status_code == 200 and (r.json()["alert_places"], r.json()["alert_remote"]) == (["Hamburg"], False)
    assert client.put("/api/settings", json={"alert_places": "Hamburg"}).status_code == 422
    assert client.put("/api/settings", json={"alert_remote": "yes"}).status_code == 422


def test_the_fetched_jobs_follow_the_places_setting(deps, client):
    from tests.test_mailalerts import _mailbox
    deps.mail_connect = _mailbox()
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    client.put("/api/settings", json={"alert_places": ["München"], "alert_remote": False})
    assert client.post("/api/alerts/fetch").json()["new"] == 1
    assert lead_of(client, "Woodgrove")["came_in"] == "alert"


def test_the_sidebar_has_no_sync_and_settings_can_pull_now(client, deps):
    assert 'id="sync-open"' not in client.get("/").text
    assert client.post("/api/import", json={}).status_code in (404, 405)       # no lead import any more
    status = client.get("/api/cv-repo").json()
    assert status["repo"] is False and status["pull_on_start"] is True
    assert client.post("/api/cv-repo/pull").status_code == 409            # the fixture repo is no git repository


def test_an_older_database_keeps_its_jobs_and_learns_how_they_came_in(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:-1]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {len(MIGRATIONS) - 1}")
    rows = [("A", '[{"list": "alerts", "num": 1}]', 0), ("B", '[{"list": "app", "num": 1}]', 1),
            ("C", '[{"list": "berlin", "num": 2}, {"list": "remote", "num": 3}]', 0), ("D", '[{"list": "tracker", "num": 1}]', 0)]
    for company, origins, saved in rows:
        db.execute("INSERT INTO leads(company, title, category, origins, listing_status, saved, notes, first_seen_at, last_seen_at) "
                   "VALUES (?, 'Werkstudent', 'technical', ?, 'open', ?, 'mine', 'x', 'x')", (company, origins, saved))
    db.execute("INSERT INTO applications(lead_id, status, updated_at) VALUES (2, 'applied', 'x')")
    db.commit()
    db.close()
    store = Store(path)
    leads = {l["company"]: l for l in store.list_leads()}
    assert {c: l["came_in"] for c, l in leads.items()} == {"A": "alert", "B": "hand", "C": "alert", "D": "hand"}
    assert leads["B"]["saved"] is True and leads["B"]["notes"] == "mine" and leads["B"]["application_status"] == "applied"
    assert not {"origins", "listing_status", "gone"} & set(leads["A"])
