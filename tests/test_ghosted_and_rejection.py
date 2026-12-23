"""Ghosted is suggested on Today 30 days after the last follow-up, and only the candidate sets it; a rejection
records its Rejection stage (before any interview, or after one), counted on the Pipeline. Through the HTTP API, the
injected clock moved by hand."""
from tests.helpers import MUELLER, at, board, events, lead_of, line, put, section


def ghosted(client) -> list[str]:
    return [i["company"] for i in section(client, "ghosted")]


def post(client, path):
    return client.post(f"/api{path}", json={})


def rejections(client) -> dict:
    return client.get("/api/applications").json()["rejections"]


# ---- Probably ghosted -----------------------------------------------------------------------------------

def test_an_application_is_suggested_as_ghosted_30_days_after_its_last_follow_up_and_not_at_29(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                                     # 2026-11-28 → follow up on 2026-12-05
    at(clock, 2027, 1, 3)                                                   # 29 days after the follow-up date
    assert MUELLER not in ghosted(client) and board(client)[MUELLER]["possibly_ghosted"] is False
    at(clock, 2027, 1, 4)                                                   # 30 days
    item = line(client, "ghosted", MUELLER)
    assert item["detail"] == "applied on 2026-11-28 · no reply 30 days after the follow-up of 2026-12-05"
    assert item["action"]["label"] == "Confirm ghosted" and item["action"]["path"] == f"/leads/{lead['id']}/application/ghosted"
    assert item["second"] == {"label": "Dismiss", "path": f"/leads/{lead['id']}/application/ghosted/dismiss"}
    assert line(client, "follow_ups", MUELLER) is None                      # one line, not a follow-up as well
    assert board(client)[MUELLER]["possibly_ghosted"] is True
    assert board(client)[MUELLER]["status"] == "applied"                    # suggested, never set


def test_without_a_follow_up_date_the_day_it_was_sent_counts(client, clock):
    at(clock, 2026, 12, 19)                                                 # Wingtip: applied 2026-11-20, no follow-up date
    assert "Wingtip Consulting" not in ghosted(client)
    at(clock, 2026, 12, 20)
    assert "Wingtip Consulting" in ghosted(client)
    assert "Humongous Insurance" not in ghosted(client)                     # rejected: nothing to suggest


def test_a_follow_up_sent_moves_the_suggestion_on(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                                     # follow-up on 2026-12-05
    at(clock, 2026, 12, 6)
    assert post(client, f"/leads/{lead['id']}/application/followed-up").status_code == 200     # next one on 2026-12-13
    at(clock, 2027, 1, 4)
    assert MUELLER not in ghosted(client)
    at(clock, 2027, 1, 12)
    assert MUELLER in ghosted(client)


def test_confirm_sets_ghosted(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    at(clock, 2027, 1, 4)
    r = post(client, f"/leads/{lead['id']}/application/ghosted")
    assert r.status_code == 200, r.text
    assert r.json()["application"]["status"] == "ghosted"
    assert board(client)[MUELLER]["status"] == "ghosted"
    assert ("status", "applied → ghosted") in events(client, lead)
    assert MUELLER not in ghosted(client)
    assert post(client, f"/leads/{lead['id']}/application/ghosted").status_code == 409        # nothing waits any more


def test_dismiss_removes_the_suggestion_and_it_does_not_return(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    at(clock, 2027, 1, 4)
    r = post(client, f"/leads/{lead['id']}/application/ghosted/dismiss")
    assert r.status_code == 200, r.text
    assert MUELLER not in ghosted(client) and board(client)[MUELLER]["possibly_ghosted"] is False
    at(clock, 2027, 6, 1)
    assert MUELLER not in ghosted(client) and board(client)[MUELLER]["status"] == "applied"
    assert line(client, "follow_ups", MUELLER) is not None                  # the follow-up it was is still due


def test_ghosted_is_never_set_without_the_candidate(client, clock):
    at(clock, 2028, 1, 1)
    assert board(client)["Wingtip Consulting"]["status"] == "applied"
    assert "Wingtip Consulting" in ghosted(client)


def test_only_an_application_that_waits_for_a_reply_can_be_confirmed_or_dismissed(client):
    humongous = lead_of(client, "Humongous Insurance")                      # rejected
    assert post(client, f"/leads/{humongous['id']}/application/ghosted").status_code == 409
    assert post(client, f"/leads/{humongous['id']}/application/ghosted/dismiss").status_code == 409
    assert post(client, "/leads/99999/application/ghosted").status_code == 404


# ---- Rejection stage --------------------------------------------------------------------------------------

def test_rejecting_without_a_rejection_stage_is_refused(client):
    wingtip = lead_of(client, "Wingtip Consulting")
    r = client.put(f"/api/leads/{wingtip['id']}/application", json={"status": "rejected"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "rejection_stage_needed"
    assert board(client)["Wingtip Consulting"]["status"] == "applied"       # nothing changed


def test_a_rejection_with_its_stage_is_stored_and_counted(client):
    assert rejections(client) == {"before_interview": 0, "after_interview": 0, "not_recorded": 1}     # Humongous, from before
    wingtip, mueller = lead_of(client, "Wingtip Consulting"), lead_of(client, MUELLER)
    out = put(client, wingtip, status="rejected", rejection_stage="before_interview")
    assert out["application"]["rejection_stage"] == "before_interview"
    put(client, mueller, status="interview")
    put(client, mueller, status="rejected", rejection_stage="after_interview")
    assert board(client)[MUELLER]["rejection_stage"] == "after_interview"
    assert ("rejection_stage", "after an interview") in events(client, mueller)
    assert rejections(client) == {"before_interview": 1, "after_interview": 1, "not_recorded": 1}


def test_the_stage_of_an_earlier_rejection_can_be_added_and_other_changes_do_not_ask_for_it(client):
    humongous = lead_of(client, "Humongous Insurance")
    put(client, humongous, notes="Standard rejection e-mail.")             # already rejected: no stage needed
    put(client, humongous, rejection_stage="before_interview")
    assert board(client)["Humongous Insurance"]["rejection_stage"] == "before_interview"
    assert rejections(client)["not_recorded"] == 0


def test_a_stage_needs_a_rejection_and_one_of_the_two_values(client):
    wingtip = lead_of(client, "Wingtip Consulting")
    r = client.put(f"/api/leads/{wingtip['id']}/application", json={"rejection_stage": "before_interview"})
    assert r.status_code == 422                                             # still applied
    r = client.put(f"/api/leads/{wingtip['id']}/application", json={"status": "rejected", "rejection_stage": "at_lunch"})
    assert r.status_code == 422
    assert board(client)["Wingtip Consulting"]["rejection_stage"] is None


def test_leaving_rejected_clears_the_stage(client):
    humongous = lead_of(client, "Humongous Insurance")
    put(client, humongous, rejection_stage="after_interview")
    put(client, humongous, status="interview")                              # they came back
    assert board(client)["Humongous Insurance"]["rejection_stage"] is None
    assert rejections(client) == {"before_interview": 0, "after_interview": 0, "not_recorded": 0}


# ---- the database of an earlier version -------------------------------------------------------------------

def test_an_older_database_keeps_its_applications_with_no_stage_and_no_dismissal(tmp_path):
    import sqlite3

    from jobhunt.store import MIGRATIONS, Store
    before = next(i for i, sql in enumerate(MIGRATIONS) if "ADD COLUMN rejection_stage" in sql)
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:before]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {before}")
    db.execute("INSERT INTO leads(company, title, category, first_seen_at, last_seen_at) VALUES ('A', 'Werkstudent', 'technical', 'x', 'x')")
    db.execute("INSERT INTO applications(lead_id, status, applied_on, follow_up_on, next_step, notes, created_on, updated_at) "
               "VALUES (1, 'rejected', '2026-11-20', '2026-11-27', 'none', 'Said no.', '2026-11-18', 'x')")
    db.commit()
    db.close()
    app = Store(path).get_application(1)
    assert (app["status"], app["applied_on"], app["follow_up_on"], app["notes"], app["created_on"]) == (
        "rejected", "2026-11-20", "2026-11-27", "Said no.", "2026-11-18")
    assert (app["rejection_stage"], app["ghosted_dismissed_on"]) == (None, None)
    assert (tmp_path / f"old.db.bak-v{before}").exists()
