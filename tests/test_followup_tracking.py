"""T123 — follow-up tracking: how long ago an application was sent, a line in Today after one and after two weeks
without a reply when no follow-up is planned, and the reply rate per CV category. Derived at read time."""
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import at, board, put
from tests.test_today import line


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
    put(client, mueller, status="applied")
    put(client, northwind, status="to-apply")                               # not sent: counts nowhere
    now = rates()
    assert now["hybrid"]["sent"] == start.get("hybrid", {"sent": 0})["sent"] + 1 and now["all"]["sent"] == start["all"]["sent"] + 1
    put(client, mueller, status="interview")                                # an answer
    after = rates()
    assert after["hybrid"]["replied"] == now["hybrid"]["replied"] + 1 and after["hybrid"]["interviews"] == now["hybrid"]["interviews"] + 1
    assert after["hybrid"]["rate"] == round(100 * after["hybrid"]["replied"] / after["hybrid"]["sent"])
    put(client, mueller, status="rejected")                                 # a reply too, no interview
    assert rates()["hybrid"]["replied"] == after["hybrid"]["replied"] and rates()["hybrid"]["interviews"] == now["hybrid"]["interviews"]
    # the category is the one of the CV that was made for the job, when there is one
    make_cv(client, northwind["id"], category="business", language="en")
    put(client, northwind, status="applied")
    assert rates()["business"]["sent"] == start.get("business", {"sent": 0})["sent"] + 1
    assert rates()["all"]["rate"] is None or 0 <= rates()["all"]["rate"] <= 100
