"""`save_version` / `set_status`: Applications live in the database only; over HTTP: the routes on top of them."""
from datetime import datetime, timezone

import pytest

from jobhunt.applications import save_version, set_status
from tests.conftest import make_client, make_deps
from tests.helpers import MUELLER, lead_of, make_cv, put, snapshot


def kw(deps) -> dict:
    return dict(store=deps.store, clock=deps.clock)


@pytest.fixture
def mueller(client, deps):
    """Lead + posting + a v1 made with the hybrid base CV."""
    lead = lead_of(client, MUELLER)
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "We build agents."})
    version = make_cv(client, lead["id"], comment="emphasize Salesforce", category="hybrid")
    return lead, version


# ---- choosing a CV for the application -----------------------------------------------------------

def test_making_a_cv_and_choosing_it_writes_nothing_into_the_cv_repo(client, deps, cv_repo):
    before = snapshot(cv_repo)
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).status_code == 200
    client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied", "notes": "sent"})
    assert snapshot(cv_repo) == before                                   # byte for byte, tracker.md of old included


def test_choosing_v1_adds_a_to_apply_application_and_marks_the_version(client, deps, cv_repo, mueller):
    lead, version = mueller
    app = save_version(version["id"], **kw(deps))
    assert (app["status"], app["applied_on"], app["created_on"]) == ("to-apply", None, "2026-11-28")
    assert "folder" not in app and "tracker_row" not in app
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert [(e["kind"], e["detail"]) for e in detail["events"]] == [("cv_saved", "v1")]
    assert [v["saved"] for v in detail["versions"]] == [True]
    assert client.get(f"/api/cv-versions/{version['id']}").json()["saved"] is True
    assert lead_of(client, MUELLER)["application_status"] == "to-apply"


def test_choosing_again_is_one_event_and_v2_can_be_chosen_too(client, deps, mueller):
    lead, v1 = mueller
    save_version(v1["id"], **kw(deps))
    save_version(v1["id"], **kw(deps))
    v2 = make_cv(client, lead["id"], comment="[fake:long]", parent_version_id=v1["id"], category="technical")
    deps.clock.now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    app = save_version(v2["id"], **kw(deps))
    assert app["status"] == "to-apply" and app["created_on"] == "2026-11-28"
    kinds = [(e["kind"], e["detail"]) for e in client.get(f"/api/leads/{lead['id']}").json()["events"]]
    assert kinds == [("cv_saved", "v1"), ("cv_saved", "v2")]


def test_choosing_keeps_the_status_of_an_application_that_went_out(client, deps, mueller):
    lead, version = mueller
    set_status(lead["id"], "applied", **kw(deps))
    assert save_version(version["id"], **kw(deps))["status"] == "applied"


def test_choosing_writes_nothing_into_the_cv_repo(paths, clock, cv_repo):
    client = make_client(make_deps(paths, clock))
    before = snapshot(cv_repo)
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"])
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).status_code == 200
    client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied"})
    assert snapshot(cv_repo) == before and not (cv_repo / ".git").exists()


def test_the_chosen_cv_is_downloaded_from_the_cv_tab_under_its_upload_name(client, mueller):
    lead, version = mueller
    client.post(f"/api/cv-versions/{version['id']}/save", json={})
    r = client.get(f"/api/leads/{lead['id']}/upload/cv.pdf?version_id={version['id']}")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == 'attachment; filename="Example_Alex_CV_Mueller_Soehne.pdf"'
    assert r.content == client.get(f"/api/cv-versions/{version['id']}/pdf").content


# ---- status -------------------------------------------------------------------------------------

def test_mark_applied_sets_today_and_a_follow_up_in_a_week(client, deps, cv_repo, mueller):
    lead, version = mueller
    save_version(version["id"], **kw(deps))
    deps.clock.now = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
    app = set_status(lead["id"], "applied", **kw(deps))
    assert (app["status"], app["applied_on"], app["follow_up_on"]) == ("applied", "2026-11-30", "2026-12-07")
    events = deps.store.list_events(lead["id"])
    assert [(e["kind"], e["detail"]) for e in events] == [("cv_saved", "v1"), ("status", "to-apply → applied")]


def test_given_dates_next_step_and_notes_are_kept_in_the_database_only(client, deps, cv_repo):
    before = snapshot(cv_repo)
    lead = lead_of(client, "Fabrikam")                               # no CV chosen: an application all the same
    app = set_status(lead["id"], "interview", applied_on="2026-11-20", follow_up_on="2026-12-05",
                     next_step="Call with Sam | Tue", notes="Asked about Go.", **kw(deps))
    assert (app["status"], app["applied_on"], app["follow_up_on"], app["next_step"], app["notes"]) == (
        "interview", "2026-11-20", "2026-12-05", "Call with Sam | Tue", "Asked about Go.")
    assert snapshot(cv_repo) == before


def test_unknown_status_or_lead_is_rejected(deps, client):
    with pytest.raises(ValueError):
        set_status(lead_of(client, "Fabrikam")["id"], "hired", **kw(deps))
    with pytest.raises(LookupError):
        set_status(9999, "applied", **kw(deps))


def test_a_hand_edit_of_an_old_tracker_md_is_not_read(client, deps, cv_repo):
    path = cv_repo / "application_cvs" / "tracker.md"
    path.write_text(path.read_text() + "| 2026-11-27 | Lucerne Publishing | Werkstudent IT | business | | applied | |\n")
    text = path.read_text()
    set_status(lead_of(client, "Fabrikam")["id"], "applied", **kw(deps))
    leads = client.get("/api/leads").json()["leads"]
    assert not any(l["company"] == "Lucerne Publishing" for l in leads) and path.read_text() == text


# ---- routes -------------------------------------------------------------------------------------

def test_save_route_returns_the_application(client, mueller):
    lead, version = mueller
    r = client.post(f"/api/cv-versions/{version['id']}/save", json={})
    assert r.status_code == 200
    assert r.json() == {"version_id": version["id"], "application": r.json()["application"]}
    assert r.json()["application"]["status"] == "to-apply"
    assert client.post("/api/cv-versions/9999/save", json={}).status_code == 404


def test_application_route_marks_applied_and_edits_the_fields(client, cv_repo):
    lead = lead_of(client, "Fabrikam")
    r = client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied"})
    assert r.status_code == 200
    assert (r.json()["application"]["applied_on"], r.json()["application"]["follow_up_on"]) == ("2026-11-28", "2026-12-05")
    assert r.json()["lead"]["application_status"] == "applied"
    r = client.put(f"/api/leads/{lead['id']}/application", json={"next_step": "Send references", "notes": "n"})
    assert (r.json()["application"]["status"], r.json()["application"]["next_step"]) == ("applied", "Send references")
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert [e["kind"] for e in detail["events"]] == ["status", "next_step", "note"] and detail["application"]["notes"] == "n"
    assert client.put(f"/api/leads/{lead['id']}/application", json={"status": "hired"}).status_code == 422
    assert client.put(f"/api/leads/{lead['id']}/application", json={"applied_on": "yesterday"}).status_code == 422
    assert client.put("/api/leads/9999/application", json={"status": "applied"}).status_code == 404
    other = lead_of(client, "Contoso Energy")
    r = client.put(f"/api/leads/{other['id']}/application", json={"notes": "no status yet"})
    assert r.status_code == 422                                      # a new application needs a status


def test_applications_list_has_the_applications_of_the_database(client):
    lead = lead_of(client, "Fabrikam")
    client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied"})
    apps = client.get("/api/applications").json()["applications"]
    assert {(a["company"], a["status"]) for a in apps} == {
        ("Wingtip Consulting", "applied"), ("Humongous Insurance", "rejected"), ("Fabrikam", "applied")}
    wingtip = next(a for a in apps if a["company"] == "Wingtip Consulting")
    assert (wingtip["applied_on"], wingtip["next_step"], wingtip["category"]) == (
        "2026-11-20", "Follow up on 2026-11-27", "hybrid")
    assert "folder" not in wingtip and "tracker_row" not in wingtip


# ---- the database of an earlier version --------------------------------------------------------------

def test_an_older_database_keeps_every_application_and_which_cv_was_saved(tmp_path):
    import sqlite3

    from jobhunt.store import MIGRATIONS, Store
    db_only = next(i for i, sql in enumerate(MIGRATIONS) if "DROP COLUMN tracker_row" in sql)
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:db_only]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {db_only}")
    for n, company in enumerate(("A", "B"), start=1):
        db.execute("INSERT INTO leads(company, title, category, first_seen_at, last_seen_at) VALUES (?, 'Werkstudent', 'technical', 'x', 'x')",
                   (company,))
        db.execute("INSERT INTO cv_versions(lead_id, n, category, language, draft, tex, pdf_path, guard, changes, created_at, "
                   "saved_folder) VALUES (?, 1, 'technical', 'en', '{}', '', '', '{}', '{}', 'x', ?)",
                   (n, "technical/2026-11_A_Werkstudent" if n == 1 else None))
    db.execute("INSERT INTO applications(lead_id, status, applied_on, follow_up_on, next_step, notes, created_on, folder, tracker_row, "
               "updated_at) VALUES (1, 'interview', '2026-11-20', '2026-12-01', 'Call Sam', 'Asked about Go.', '2026-11-18', "
               "'technical/2026-11_A_Werkstudent', '| 2026-11-20 | A |', 'x')")
    db.execute("INSERT INTO app_state(key, value) VALUES ('bank_edited', 'abc'), ('today_seen_at', 'x')")
    db.commit()
    db.close()
    store = Store(path)
    app = store.get_application(1)
    assert (app["status"], app["applied_on"], app["follow_up_on"], app["next_step"], app["notes"], app["created_on"]) == (
        "interview", "2026-11-20", "2026-12-01", "Call Sam", "Asked about Go.", "2026-11-18")
    assert "folder" not in app and "tracker_row" not in app
    assert [v["saved"] for v in store.list_versions(1)] == [True] and [v["saved"] for v in store.list_versions(2)] == [False]
    db = sqlite3.connect(path)
    assert db.execute("SELECT key FROM app_state ORDER BY key").fetchall() == [("adopt_former_categories",), ("today_seen_at",)]
    db.close()
    assert (tmp_path / f"old.db.bak-v{db_only}").exists()


# ---- reply rates ---------------------------------------------------------------------------------------------------

def test_the_reply_rate_counts_the_category_of_the_cv_that_was_saved(client, clock):
    rates = lambda: {r["category"]: r["sent"] for r in client.get("/api/applications").json()["reply_rates"]}
    start = rates()
    lead = lead_of(client, "Northwind AG")
    sent = make_cv(client, lead["id"], category="business", language="en")
    assert client.post(f"/api/cv-versions/{sent['id']}/save", json={}).status_code == 200
    make_cv(client, lead["id"], category="hybrid", language="en")               # tried afterwards, never saved
    put(client, lead, status="applied")
    now = rates()
    assert now["business"] == start.get("business", 0) + 1 and now.get("hybrid", 0) == start.get("hybrid", 0)


def test_an_archived_job_still_to_apply_leaves_the_board_but_a_sent_one_stays(client, deps):
    from tests.test_archive import _patch
    waiting, sent = lead_of(client, "Fabrikam"), lead_of(client, MUELLER)
    client.put(f"/api/leads/{waiting['id']}/application", json={"status": "to-apply"})
    client.put(f"/api/leads/{sent['id']}/application", json={"status": "applied"})
    for lead in (waiting, sent):
        _patch(client, deps, lead["id"], {"hidden": True, "archive_reason": "gone"})
    companies = {a["company"] for a in client.get("/api/applications").json()["applications"]}
    assert "Fabrikam" not in companies and MUELLER in companies
    _patch(client, deps, waiting["id"], {"hidden": False})                       # back from the archive: back on the board
    assert "Fabrikam" in {a["company"] for a in client.get("/api/applications").json()["applications"]}
