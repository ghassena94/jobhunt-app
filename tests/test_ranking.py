"""Ranking without the keyword fit label and without the week's best five: a Job carries no label, Today has no
picks, Saved has no pack queue, and an older database loses the label and nothing else."""
import json
import sqlite3
from pathlib import Path

from jobhunt.store import MIGRATIONS, Store
from tests.helpers import lead_of

NO_FIT = next(i for i, sql in enumerate(MIGRATIONS) if "DROP COLUMN fit" in sql)      # the migration of these tests
JS = Path(__file__).parent.parent / "jobhunt" / "web" / "js"


def test_a_job_has_no_fit_label_and_one_can_not_be_given(client):
    lead = lead_of(client, "Northwind AG")
    assert "fit" not in lead and "fit_score" in lead                               # the analysis score stays
    r = client.post("/api/leads", json={"company": "Fit Ltd", "title": "Werkstudent Data", "category": "technical", "fit": "high"})
    assert r.status_code == 422
    r = client.post("/api/leads", json={"company": "Fit Ltd", "title": "Werkstudent Data", "category": "technical"})
    assert r.status_code == 201 and "fit" not in r.json()["lead"]


def test_today_has_no_picks_and_their_routes_are_gone(client):
    view = client.get("/api/today").json()
    assert [s["key"] for s in view["sections"]] == ["interviews", "follow_ups", "ghosted", "deadlines", "ready", "builds", "new", "start", "closed"]
    for path in ("/api/today/best5/seen", "/api/today/best5/prepare", "/api/today/best5/company-postings"):
        assert client.post(path, json={}).status_code in (404, 405), path


def test_saved_has_no_pack_queue(client):
    assert client.get("/api/pack-queue").status_code == 404
    for method in ("POST", "DELETE"):
        assert client.request(method, "/api/pack-queue").status_code in (404, 405)
    assert client.post("/api/pack-queue/resume", json={}).status_code in (404, 405)
    assert not (JS / "shortlist.js").exists()
    assert "Prepare my top" not in (JS / "views" / "jobs.js").read_text(encoding="utf-8")


def test_the_jobs_list_sorts_by_newest_analysis_score_and_company_and_has_no_fit_chips():
    jobs = (JS / "views" / "jobs.js").read_text(encoding="utf-8")
    sort = jobs[jobs.index('<select class="sel" id="sort"'):]
    sort = sort[:sort.index("</select>")]
    assert [part.rsplit("}>", 1)[1] for part in sort.split("</option>")[:-1]] == ["Newest first", "Analysis score", "Company A–Z"]
    assert "chipGroup('fit'" not in jobs and "fitRank" not in jobs


def test_an_older_database_loses_the_label_and_the_picks_and_keeps_everything_else(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:NO_FIT]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {NO_FIT}")
    db.execute("INSERT INTO leads(company, title, category, fit, saved, notes, first_seen_at, last_seen_at) "
               "VALUES ('A', 'Werkstudent', 'technical', 'high', 1, 'mine', 'x', 'x')")
    db.execute("INSERT INTO applications(lead_id, status, updated_at) VALUES (1, 'applied', 'x')")
    db.execute("INSERT INTO analyses(lead_id, data, created_at) VALUES (1, ?, 'x')", (json.dumps({"score": 72}),))
    db.executemany("INSERT INTO app_state(key, value) VALUES (?, ?)",
                   [("best5_pick", "{}"), ("best5_seen_week", "2026-W48"), ("pack_queue", "{}"), ("today_seen_at", "x")])
    db.commit()
    db.close()
    store = Store(path)
    [lead] = store.list_leads()
    assert "fit" not in lead and lead["saved"] and lead["notes"] == "mine" and lead["application_status"] == "applied"
    assert lead["fit_score"] == 72
    db = sqlite3.connect(path)
    assert db.execute("SELECT key FROM app_state ORDER BY key").fetchall() == [("adopt_former_categories",), ("today_seen_at",)]
    db.close()
    assert (tmp_path / f"old.db.bak-v{NO_FIT}").exists()
