"""Jobs come in by alert or by hand, straight into the database: the dedupe keys, adding a job by hand, the settings
that decide which alert jobs are kept, "Pull now", and the move of an older database."""
import json
import sqlite3

from jobhunt.leads.keys import lead_keys
from jobhunt.store import MIGRATIONS, Store

CAME_IN = next(i for i, sql in enumerate(MIGRATIONS) if "ADD COLUMN came_in" in sql)      # the migration of these tests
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
    for sql in MIGRATIONS[:CAME_IN]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {CAME_IN}")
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


def test_an_update_backs_the_database_up_first_and_a_failed_one_changes_nothing(tmp_path, monkeypatch):
    import jobhunt.store as store_module
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:CAME_IN]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {CAME_IN}")
    db.execute("INSERT INTO leads(company, title, category, first_seen_at, last_seen_at) VALUES ('A', 'B', 'technical', 'x', 'x')")
    db.commit()
    db.close()
    broken = MIGRATIONS[CAME_IN].replace("DROP TABLE imports;", "DROP TABLE imports; SELECT no_such_function();")
    monkeypatch.setattr(store_module, "MIGRATIONS", [*MIGRATIONS[:CAME_IN], broken])
    try:
        Store(path)
    except sqlite3.OperationalError:
        pass
    db = sqlite3.connect(path)
    assert db.execute("PRAGMA user_version").fetchone()[0] == CAME_IN
    assert "came_in" not in [c[1] for c in db.execute("PRAGMA table_info(leads)")]           # nothing half-done
    db.close()
    monkeypatch.setattr(store_module, "MIGRATIONS", MIGRATIONS)
    assert [l["company"] for l in Store(path).list_leads()] == ["A"]                         # and the next start succeeds
    backup = tmp_path / f"old.db.bak-v{CAME_IN}"
    assert backup.exists() and sqlite3.connect(backup).execute("SELECT company FROM leads").fetchall() == [("A",)]


def test_changing_the_places_reads_the_last_alerts_again(deps, client):
    from tests.test_mailalerts import _mailbox
    deps.mail_connect = _mailbox()
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    client.put("/api/settings", json={"alert_places": ["Hamburg"], "alert_remote": False})
    assert client.post("/api/alerts/fetch").json()["new"] == 0
    assert client.post("/api/alerts/fetch").json()["mails"] == 0                # read: not read again
    client.put("/api/settings", json={"alert_places": ["Berlin"]})
    again = client.post("/api/alerts/fetch").json()
    assert again["mails"] == 4 and again["new"] >= 3


def test_a_job_from_linkedin_and_stepstone_is_one_job_with_both_links(tmp_path):
    from jobhunt.store import Store as S
    from tests.test_mailalerts import FakeImap, FakeStepstone, _fetch, _raw, _resolver, _ss_mail
    text = "Werkstudent:in Data Engineering (m/w/d)\nProseware AG\nBerlin-Mitte\nJobangebot ansehen: https://www.linkedin.com/comm/jobs/view/4300000077/\n"
    store = S(tmp_path / "x.db")
    box = FakeImap([_raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", "Sun, 29 Nov 2026 08:00:00 +0100", text=text,
                         ident="<li-77@linkedin.com>"), _ss_mail("<ss-1@stepstone.de>")])
    _fetch(store, box, resolve=_resolver(FakeStepstone()))
    proseware = [l for l in store.list_leads() if l["company"] == "Proseware AG"]
    assert len(proseware) == 1 and [p["name"] for p in proseware[0]["platforms"]] == ["LinkedIn alert", "StepStone alert"]
