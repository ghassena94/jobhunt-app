"""The Last alert of a Job: the Jobs list filters by it, a Job untouched for more than 60 days after it is archived
as Stale at the end of "Fetch new jobs" (with an Undo), a repost brings a Stale Job back, and archived Jobs are found
only in the Archived view. Gmail is a fake, the clock is fixed."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from tests.helpers import FakeImap, _raw, make_cv

START = date(2026, 12, 1)
ORIGIN = {"origin": "http://127.0.0.1:8765"}


def day(n: int) -> date:
    return START + timedelta(days=n)


def mail(n: int, *jobs: tuple[str, int], ident: str | None = None) -> bytes:
    """A LinkedIn alert sent on day `n` that announces `jobs` (title, LinkedIn job id), all in Berlin."""
    cards = "\n---------------------------------------------------------\n\n".join(
        f"Werkstudent {title}\nCompany {title}\nBerlin\nJobangebot ansehen: https://www.linkedin.com/comm/jobs/view/{job_id}/\n"
        for title, job_id in jobs)
    sent = datetime.combine(day(n), datetime.min.time()).replace(hour=7)
    return _raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", sent.strftime("%a, %d %b %Y %H:%M:%S +0100"),
                text=f"Ihre Jobbenachrichtigung\n{cards}", ident=ident or f"<li-{n}-{jobs[0][1] if jobs else 0}@linkedin.com>")


@pytest.fixture
def fetch(deps, client):
    """Fetch new jobs on day `n` with these alert mails in the mailbox → the fetch result."""
    deps.mail_connect = FakeImap([])
    assert client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"}).status_code == 200
    box: list[bytes] = []

    def go(n: int, *mails: bytes) -> dict:
        box.extend(mails)
        deps.mail_connect = FakeImap(list(box))
        deps.clock.now = datetime.combine(day(n), datetime.min.time(), tzinfo=timezone.utc).replace(hour=12)
        r = client.post("/api/alerts/fetch")
        assert r.status_code == 200, r.text
        return r.json()
    return go


def leads(client, **params) -> dict[str, dict]:
    r = client.get("/api/leads", params=params)
    assert r.status_code == 200, r.text
    return {l["company"]: l for l in r.json()["leads"]}


def job(client, name: str, **params) -> dict | None:
    return leads(client, **params).get(f"Company {name}")


def patch(client, lead_id: int, **body) -> dict:
    r = client.patch(f"/api/leads/{lead_id}", json=body, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return r.json()["lead"]


# ---- the date filter ----------------------------------------------------------------------------------------

def test_the_seven_day_window_lists_a_last_alert_seven_days_ago_and_not_eight(client, fetch):
    fetch(10, mail(2, ("Eight", 4400000008)), mail(3, ("Seven", 4400000007)), mail(10, ("Today", 4400000010)))
    week = leads(client, since="7d")
    assert "Company Seven" in week and "Company Today" in week and "Company Eight" not in week
    assert "Company Eight" in leads(client, since="14d") and "Company Eight" in leads(client, since="all")
    assert set(leads(client, since="24h")) & {"Company Seven", "Company Eight", "Company Today"} == {"Company Today"}


def test_an_unknown_window_is_refused(client):
    assert client.get("/api/leads", params={"since": "5d"}).status_code == 422


def test_a_job_announced_again_keeps_its_job_date_and_moves_its_last_alert(client, fetch):
    fetch(0, mail(0, ("Twice", 4400000100)))
    fetch(20, mail(20, ("Twice", 4400000100)))
    lead = job(client, "Twice")
    assert (lead["job_date"], lead["last_alert"]) == (day(0).isoformat(), day(20).isoformat())


def add_by_hand(client, company: str, title: str = "Werkstudent Data") -> dict:
    r = client.post("/api/leads", json={"company": company, "title": title, "category": "technical"})
    assert r.status_code == 201, r.text
    return r.json()["lead"]


def test_a_job_added_by_hand_counts_from_the_day_it_was_added(client, deps):
    assert add_by_hand(client, "Hand Made")["last_alert"] == deps.today().isoformat()


def test_a_job_added_by_hand_just_before_midnight_counts_from_the_local_day(client, deps, monkeypatch):
    import time

    from jobhunt.clock import local_day
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    try:
        deps.clock.now = datetime(2026, 11, 28, 23, 30, tzinfo=timezone.utc)      # 00:30 on the 29th in Berlin
        assert local_day(deps.clock.now).isoformat() == "2026-11-29"
        assert add_by_hand(client, "Late Night")["last_alert"] == "2026-11-29"
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()


def test_an_older_alert_does_not_move_a_hand_added_job_back(client, fetch):
    fetch(10)
    lead = add_by_hand(client, "Company Hand", "Werkstudent Hand")
    fetch(10, mail(5, ("Hand", 4400000020)))
    assert job(client, "Hand")["id"] == lead["id"] and job(client, "Hand")["last_alert"] == day(10).isoformat()


def test_a_touched_job_is_listed_whatever_the_window(client, fetch):
    fetch(0, mail(0, ("Saved", 4400000030), ("Plain", 4400000031)))
    patch(client, job(client, "Saved")["id"], saved=True)
    fetch(20)
    week = leads(client, since="7d")
    assert "Company Saved" in week and "Company Plain" not in week


# ---- archiving as Stale at the end of a fetch ---------------------------------------------------------------

def test_an_untouched_job_is_archived_as_stale_61_days_after_its_last_alert_not_60(client, fetch):
    fetch(0, mail(0, ("Old", 4400000200)))
    fetch(60)
    assert not job(client, "Old")["hidden"]
    done = fetch(61)
    assert done["archived"] >= 1 and job(client, "Old") is None
    lead = job(client, "Old", archived="stale")
    assert lead["hidden"] and lead["archive_reason"] == "stale" and lead["archived_on"] == day(61).isoformat()


@pytest.mark.parametrize("touch", ["saved", "cv", "application", "notes"])
def test_each_way_of_touching_a_job_keeps_it_from_being_archived(client, fetch, touch):
    fetch(0, mail(0, ("Kept", 4400000300)))
    lead = job(client, "Kept")
    if touch == "saved":
        patch(client, lead["id"], saved=True)
    elif touch == "cv":
        make_cv(client, lead["id"])
    elif touch == "application":
        assert client.put(f"/api/leads/{lead['id']}/application", json={"status": "to-apply"}).status_code == 200
    else:
        patch(client, lead["id"], notes="call Anna first")
    fetch(90)
    assert not job(client, "Kept")["hidden"]


def test_opening_a_job_does_not_touch_it(client, fetch):
    fetch(0, mail(0, ("Read", 4400000350)))
    assert client.get(f"/api/leads/{job(client, 'Read')['id']}").status_code == 200
    fetch(61)
    assert job(client, "Read") is None and job(client, "Read", archived="stale")


def test_undo_restores_exactly_the_jobs_that_fetch_archived(client, fetch):
    fetch(0, mail(0, ("First", 4400000401)), mail(5, ("Second", 4400000402), ("Third", 4400000403)))
    not_mine = job(client, "Third")
    patch(client, not_mine["id"], hidden=True, archive_reason="not_for_me")
    early = fetch(61)                                   # First goes stale
    late = fetch(66)                                    # Second goes stale
    assert early["archived"] >= 1 and late["archived"] == 1 and early["archive_batch"] != late["archive_batch"]

    r = client.post("/api/alerts/undo-archive", json={"batch": late["archive_batch"]}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    assert r.json()["restored"] == 1
    assert not job(client, "Second")["hidden"]
    assert job(client, "First") is None and job(client, "First", archived="stale")
    assert job(client, "Third", archived="not_for_me")


def test_a_job_brought_back_from_stale_is_not_archived_again_by_the_next_fetch(client, fetch):
    fetch(0, mail(0, ("Back", 4400000450)))
    done = fetch(61)
    client.post("/api/alerts/undo-archive", json={"batch": done["archive_batch"]}, headers=ORIGIN)
    assert fetch(62)["archived"] == 0 and not job(client, "Back")["hidden"]
    assert job(client, "Back", archived="stale") is None


def test_a_job_brought_back_and_announced_the_same_day_goes_stale_again_later(client, fetch):
    fetch(0, mail(0, ("Again", 4400000460)))
    done = fetch(61)
    client.post("/api/alerts/undo-archive", json={"batch": done["archive_batch"]}, headers=ORIGIN)
    fetch(61, mail(61, ("Again", 4400000460)))          # a new alert on the day it was brought back
    fetch(122)
    assert job(client, "Again") is None and job(client, "Again", archived="stale")


def test_a_job_added_by_hand_is_never_archived_as_stale(client, fetch):
    fetch(0)
    add_by_hand(client, "By Hand")
    fetch(90)
    assert not leads(client)["By Hand"]["hidden"]


def test_the_last_fetch_remembers_its_undo(client, fetch):
    fetch(0, mail(0, ("Undone", 4400000470)))
    done = fetch(61)
    assert client.get("/api/alerts").json()["last"]["archive_batch"] == done["archive_batch"]
    restored = client.post("/api/alerts/undo-archive", json={"batch": done["archive_batch"]}, headers=ORIGIN).json()["restored"]
    assert client.get("/api/alerts").json()["last"]["undone"] == restored >= 1


def test_the_app_alone_archives_as_stale(client):
    lead_id = leads(client)["Fabrikam"]["id"]
    r = client.patch(f"/api/leads/{lead_id}", json={"hidden": True, "archive_reason": "stale"}, headers=ORIGIN)
    assert r.status_code == 422


def test_undo_of_an_unknown_fetch_restores_nothing(client):
    r = client.post("/api/alerts/undo-archive", json={"batch": "nonsense"}, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["restored"] == 0


# ---- reposts ------------------------------------------------------------------------------------------------

def test_a_repost_brings_a_stale_job_back_but_not_one_archived_as_not_for_me(client, fetch):
    fetch(0, mail(0, ("Stale", 4400000501), ("Mine", 4400000502)))
    patch(client, job(client, "Mine")["id"], hidden=True, archive_reason="not_for_me")
    fetch(61)
    assert job(client, "Stale", archived="stale")
    fetch(63, mail(63, ("Stale", 4400000501), ("Mine", 4400000502)))
    back = job(client, "Stale")
    assert back and not back["hidden"] and back["archive_reason"] is None and back["last_alert"] == day(63).isoformat()
    assert job(client, "Mine") is None and job(client, "Mine", archived="not_for_me")["last_alert"] == day(63).isoformat()


# ---- the Archived view --------------------------------------------------------------------------------------

def test_archived_jobs_are_only_in_the_archived_view_filtered_by_reason_and_restore_brings_them_back(client, fetch):
    fetch(0, mail(0, ("Gone", 4400000601), ("Bored", 4400000602)))
    patch(client, job(client, "Gone")["id"], hidden=True, archive_reason="gone")
    fetch(61)                                           # Bored goes stale
    assert job(client, "Gone") is None and job(client, "Bored") is None
    archived = leads(client, archived="any")
    assert {"Company Gone", "Company Bored"} <= set(archived) and all(l["hidden"] for l in archived.values())
    assert "Company Gone" in leads(client, archived="gone") and "Company Gone" not in leads(client, archived="stale")
    assert client.get("/api/leads", params={"archived": "bored"}).status_code == 422
    counts = client.get("/api/meta").json()["counts"]
    assert counts["archived"] == len(archived) and counts["all"] == len(leads(client))

    back = patch(client, job(client, "Bored", archived="stale")["id"], hidden=False)
    assert not back["hidden"] and job(client, "Bored")


def test_archived_jobs_are_not_on_today(client, fetch):
    fetch(0, mail(0, ("Quiet", 4400000701)))
    fetch(61)
    assert "Company Quiet" not in json.dumps(client.get("/api/today").json())


# ---- the Berlin and Remote (DE) views are gone --------------------------------------------------------------

def test_the_sidebar_has_no_berlin_or_remote_view(client):
    counts = client.get("/api/meta").json()["counts"]
    assert "berlin" not in counts and "remote" not in counts
    html = client.get("/").text
    assert "#/jobs/berlin" not in html and "#/jobs/remote" not in html and "Archived" in html


def test_the_old_lists_untouched_jobs_are_archived_as_stale_and_touched_ones_stay(tmp_path, clock):
    from jobhunt.store import MIGRATIONS, Store
    before = next(i for i, sql in enumerate(MIGRATIONS) if "kept_on" in sql)
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:before]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {before}")
    rows = [  # company, label, platforms, saved, notes, last alert
        ("List Only", "Backend", '[{"name": "LinkedIn", "url": "https://x/1"}]', 0, "", "2025-11-20"),   # older than 60 days
        ("List Saved", "Backend", '[{"name": "Jobware", "url": "https://x/2"}]', 1, "", "2026-11-20"),
        ("List Noted", "Backend", '[{"name": "Jobware", "url": "https://x/3"}]', 0, "ask Bob", None),
        ("List Applied", "Backend", '[{"name": "Jobware", "url": "https://x/4"}]', 0, "", "2026-11-20"),
        ("List And Alert", "Backend", '[{"name": "LinkedIn", "url": "https://x/5"}, {"name": "LinkedIn alert", "url": "https://x/6"}]', 0, "", "2026-11-20"),
        ("Alert Only", "", '[{"name": "Indeed alert", "url": "https://x/7"}]', 0, "", "2026-11-20"),
    ]
    for company, label, platforms, saved, notes, last in rows:
        db.execute("INSERT INTO leads(company, title, category, label, platforms, saved, notes, last_alert, came_in, "
                   "first_seen_at, last_seen_at) VALUES (?, 'Werkstudent', 'technical', ?, ?, ?, ?, ?, 'alert', "
                   "'2026-11-20T08:00:00Z', '2026-11-20T08:00:00Z')", (company, label, platforms, saved, notes, last))
    db.execute("INSERT INTO leads(company, title, category, came_in, first_seen_at, last_seen_at) "
               "VALUES ('By Hand', 'Werkstudent', 'technical', 'hand', '2026-11-20T08:00:00Z', '2026-11-20T08:00:00Z')")
    db.execute("INSERT INTO applications(lead_id, status, updated_at) "
               "SELECT id, 'applied', 'x' FROM leads WHERE company = 'List Applied'")
    db.commit()
    db.close()

    store = Store(path)
    by_company = {l["company"]: l for l in store.list_leads()}
    assert len(by_company) == 7 and store.get_application(by_company["List Applied"]["id"])["status"] == "applied"
    assert by_company["List Only"]["hidden"] and by_company["List Only"]["archive_reason"] == "stale"
    assert {c for c, l in by_company.items() if l["hidden"]} == {"List Only"}
    assert by_company["List Only"]["archive_batch"] == "migration"              # "Restore these" brings them back at once
    assert store.undo_archive("migration", "2026-12-23") == 1 and not store.get_lead(by_company["List Only"]["id"])["hidden"]
    assert (tmp_path / f"old.db.bak-v{before}").exists()


def test_the_update_to_60_days_brings_back_the_stale_jobs_under_60_days_and_nothing_else(tmp_path):
    from jobhunt.store import MIGRATIONS, Store
    before = next(i for i, sql in enumerate(MIGRATIONS) if "-60 days" in sql)
    path = tmp_path / "older.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:before]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {before}")
    ago = lambda n: (date.today() - timedelta(days=n)).isoformat()
    rows = [  # company, archive reason, batch, last alert
        ("Stale 40", "stale", "2026-12-23T11:26:39+00:00", ago(40)),
        ("Stale 60", "stale", "migration", ago(60)),
        ("Stale 61", "stale", "2026-12-23T11:26:39+00:00", ago(61)),
        ("Old List 400", "stale", "migration", ago(400)),
        ("Not For Me 10", "not_for_me", None, ago(10)),
        ("Gone 10", "gone", None, ago(10)),
    ]
    for company, reason, batch, last in rows:
        db.execute("INSERT INTO leads(company, title, category, platforms, last_alert, came_in, hidden, archive_reason, "
                   "archived_on, archive_batch, first_seen_at, last_seen_at) VALUES (?, 'Werkstudent', 'technical', '[]', ?, "
                   "'alert', 1, ?, '2026-12-23', ?, '2026-10-01T08:00:00Z', '2026-10-01T08:00:00Z')", (company, last, reason, batch))
    db.commit()
    db.close()

    store = Store(path)
    by_company = {l["company"]: l for l in store.list_leads()}
    assert len(by_company) == len(rows)
    back = {c for c, l in by_company.items() if not l["hidden"]}
    assert back == {"Stale 40", "Stale 60"}
    for company in back:
        lead = by_company[company]
        assert (lead["archive_reason"], lead["archived_on"], lead["archive_batch"], lead["kept_on"]) == (None, None, None, None)
    assert by_company["Stale 61"]["archive_reason"] == "stale" and by_company["Old List 400"]["archive_batch"] == "migration"
    assert by_company["Not For Me 10"]["archive_reason"] == "not_for_me" and by_company["Gone 10"]["archive_reason"] == "gone"
    assert (tmp_path / f"older.db.bak-v{before}").exists()
