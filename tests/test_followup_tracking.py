"""Follow-up tracking: how long ago an application was sent, a line in Today after one and after two weeks
without a reply when no follow-up is planned, and the reply rate per CV category. Derived at read time."""
from jobhunt.applications import NO_CV
from tests.helpers import MUELLER, at, board, events, lead_of, line, make_cv, put


def test_the_board_says_how_many_days_ago_an_application_was_sent(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                                     # sent on 2026-11-28
    assert board(client)[MUELLER]["days_since_applied"] == 0 and board(client)[MUELLER]["nudge"] is None
    at(clock, 2026, 12, 7)
    assert board(client)[MUELLER]["days_since_applied"] == 9
    assert board(client)["Wingtip Consulting"]["days_since_applied"] == 17           # the tracker's: applied 2026-11-20
    put(client, lead_of(client, "Northwind AG"), status="to-apply")
    assert board(client)["Northwind AG"]["days_since_applied"] is None


def test_today_reminds_after_one_and_after_two_weeks_when_no_follow_up_is_planned(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", follow_up_on="")                    # the user cleared the date: nothing is planned
    at(clock, 2026, 12, 4)
    assert line(client, "follow_ups", MUELLER) is None and board(client)[MUELLER]["nudge"] is None     # day 6
    at(clock, 2026, 12, 5)
    week = line(client, "follow_ups", MUELLER)
    assert week["detail"] == "applied on 2026-11-28 · 7 days ago, no reply — one week: a short follow-up is fine now"
    assert week["action"] == {"label": "Draft e-mail", "href": f"#/lead/{lead['id']}/activity"}
    assert board(client)[MUELLER]["nudge"] == 7
    at(clock, 2026, 12, 12)
    two = line(client, "follow_ups", MUELLER)
    assert two["detail"] == "applied on 2026-11-28 · 14 days ago, no reply — two weeks: follow up once more, or move on"
    assert board(client)[MUELLER]["nudge"] == 14
    # a planned follow-up, an answer, or anything that happened this week ends the reminder
    put(client, lead, follow_up_on="2026-12-20")
    assert line(client, "follow_ups", MUELLER) is None and board(client)[MUELLER]["nudge"] is None
    put(client, lead, follow_up_on="", status="interview")
    assert line(client, "follow_ups", MUELLER) is None
    at(clock, 2027, 1, 30)                                                  # long quiet: the "possibly ghosted" line is the one
    put(client, lead, status="applied")
    put(client, lead, follow_up_on="")
    assert board(client)[MUELLER]["nudge"] is None                          # the status change is news of today


def test_a_due_follow_up_is_one_line_not_two(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                                     # follow-up on 2026-12-05 (set by the app)
    at(clock, 2026, 12, 6)
    lines = [i for s in client.get("/api/today").json()["sections"] for i in s["items"] if i["company"] == MUELLER]
    assert len(lines) == 1 and "follow-up was due" in lines[0]["detail"]
    assert board(client)[MUELLER]["nudge"] is None and board(client)[MUELLER]["days_since_applied"] == 8


def test_the_reply_rate_is_counted_per_cv_category(client, clock):
    rates = lambda: {r["category"]: r for r in client.get("/api/applications").json()["reply_rates"]}
    start = rates()
    assert start["all"]["sent"] == sum(r["sent"] for c, r in start.items() if c != "all")
    mueller, northwind = lead_of(client, MUELLER), lead_of(client, "Northwind AG")
    put(client, mueller, status="applied")                                  # no CV from the app — a row of its own, not "hybrid"
    put(client, northwind, status="to-apply")                               # not sent: counts nowhere
    now = rates()
    assert now[NO_CV]["sent"] == start.get(NO_CV, {"sent": 0})["sent"] + 1 and now["all"]["sent"] == start["all"]["sent"] + 1
    put(client, mueller, status="interview")                                # an answer
    after = rates()
    assert after[NO_CV]["replied"] == now[NO_CV]["replied"] + 1 and after[NO_CV]["interviews"] == now[NO_CV]["interviews"] + 1
    assert after[NO_CV]["rate"] == round(100 * after[NO_CV]["replied"] / after[NO_CV]["sent"])
    put(client, mueller, status="rejected", rejection_stage="before_interview")   # a reply too, no interview
    assert rates()[NO_CV]["replied"] == after[NO_CV]["replied"] and rates()[NO_CV]["interviews"] == now[NO_CV]["interviews"]
    # the category is the one of the CV that was made for the job, when there is one
    make_cv(client, northwind["id"], category="business", language="en")
    put(client, northwind, status="applied")
    assert rates()["business"]["sent"] == start.get("business", {"sent": 0})["sent"] + 1
    assert rates()["all"]["rate"] is None or 0 <= rates()["all"]["rate"] <= 100


# ---- the follow-up day and the quiet week --------------------------------------------------------------------------

def test_a_corrected_applied_day_moves_the_follow_up_the_app_set(client, clock):
    lead = lead_of(client, "Northwind AG")
    assert put(client, lead, status="applied")["application"]["follow_up_on"] == "2026-12-05"
    assert put(client, lead, applied_on="2026-11-20")["application"]["follow_up_on"] == "2026-11-27"
    put(client, lead, follow_up_on="2026-12-24")                               # the user's own date stays
    assert put(client, lead, applied_on="2026-11-21")["application"]["follow_up_on"] == "2026-12-24"


def test_the_follow_up_is_a_week_after_the_day_it_was_sent(client, clock):
    """Marked applied on 2026-11-28 for an application sent on the 18th: the follow-up was set to 5 December."""
    lead = lead_of(client, MUELLER)
    application = put(client, lead, status="applied", applied_on="2026-11-18")["application"]
    assert (application["applied_on"], application["follow_up_on"]) == ("2026-11-18", "2026-11-25")
    due = line(client, "follow_ups", MUELLER)
    assert due and "follow-up was due on 2026-11-25" in due["detail"]
    other = lead_of(client, "Northwind AG")
    assert put(client, other, status="applied")["application"]["follow_up_on"] == "2026-12-05"          # today + 7, as before
    # the day is corrected: the follow-up the app set moves with it; one the user set would stay
    assert put(client, lead, status="interview", applied_on="2026-11-10")["application"]["follow_up_on"] == "2026-11-17"


def test_the_users_own_date_edits_do_not_end_the_quiet_week(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", follow_up_on="")
    at(clock, 2026, 12, 6)
    assert board(client)[MUELLER]["nudge"] == 7
    put(client, lead, follow_up_on="2026-12-20")                 # planned: no reminder
    assert board(client)[MUELLER]["nudge"] is None
    put(client, lead, follow_up_on="")                           # … cleared again: an edit of today is no reply
    assert ("follow_up", "2026-12-20 → none") in events(client, lead)
    assert board(client)[MUELLER]["nudge"] == 7 and line(client, "follow_ups", MUELLER)
    put(client, lead, applied_on="2026-11-27")
    assert board(client)[MUELLER]["nudge"] == 7
    put(client, lead, notes="They wrote: an answer comes next week")            # news from the company
    assert board(client)[MUELLER]["nudge"] is None


def test_marking_an_old_application_applied_today_is_no_news(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", applied_on="2026-11-10", follow_up_on="")
    assert board(client)[MUELLER]["nudge"] == 14 and board(client)[MUELLER]["days_since_applied"] == 18
    put(client, lead, status="interview")                        # a status away from applied ends it
    assert board(client)[MUELLER]["nudge"] is None


def test_done_plus_seven_on_the_follow_up_line(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                          # follow-up on 2026-12-05
    at(clock, 2026, 12, 6)
    due = line(client, "follow_ups", MUELLER)
    assert due["second"] == {"label": "Done · +7", "path": f"/leads/{lead['id']}/application/followed-up"}
    r = client.post(f"/api/leads/{lead['id']}/application/followed-up", json={})
    assert r.status_code == 200, r.text
    assert r.json()["application"]["follow_up_on"] == "2026-12-13"
    assert line(client, "follow_ups", MUELLER) is None and board(client)[MUELLER]["nudge"] is None
    assert ("followed_up", "next follow-up on 2026-12-13") in events(client, lead)
    assert all(i.get("second") is None for s in client.get("/api/today").json()["sections"] if s["key"] != "follow_ups" for i in s["items"])
    # only for an application that is open, with the app's header, and for a lead there is
    assert client.post(f"/api/leads/{lead_of(client, 'Northwind AG')['id']}/application/followed-up", json={}).status_code == 409
    assert client.post("/api/leads/99999/application/followed-up", json={}).status_code == 404
    assert client.post(f"/api/leads/{lead['id']}/application/followed-up", json={}, headers={"Origin": "http://evil.example"}).status_code == 403
