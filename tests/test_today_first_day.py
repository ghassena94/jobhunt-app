"""T84 (UX W-04, W-13) — S2: Today on the first day. A fresh install calls no lead new (T36) — so the first
session had nothing to triage. Until the user has pressed "Seen" once, `start` lists the best leads to begin with."""
from tests.test_api_leads import lead_of
from tests.test_pipeline_board import at, put
from tests.test_today import add_job, section, today


def test_first_day_offers_the_best_leads_to_start_with(client):
    view = today(client)
    start = next(s for s in view["sections"] if s["key"] == "start")
    assert start["title"] == "Start here — the best of your leads"
    assert 1 <= len(start["items"]) <= 8
    first = start["items"][0]
    five = next(s for s in view["sections"] if s["key"] == "best5")["items"]
    assert "Northwind AG" in [i["company"] for i in five]                         # fit high, posted this week: among the best five (T138)
    assert not {i["lead_id"] for i in five} & {i["lead_id"] for i in start["items"]}     # … and each lead in one list only
    assert first["action"] == {"label": "Review", "href": f"#/lead/{first['lead_id']}/posting"}
    assert first["detail"].startswith("fit: ")
    ranks = [i["detail"].split(" · ")[0] for i in start["items"]]
    assert ranks == sorted(ranks, key=["fit: high", "fit: med-high", "fit: med", "fit: med-low", "fit: low"].index)
    waiting = [i["company"] for sec in view["sections"] if sec["key"] not in ("start", "best5", "next5") for i in sec["items"]]
    assert waiting == ["Wingtip Consulting"]                                     # T123: sent on 20 Nov, a week without a reply
    assert view["count"] == 1                                                    # a suggestion is not something that is waiting


def test_seen_ends_the_first_day(client):
    assert section(client, "start")
    assert client.post("/api/today/seen", json={}).status_code == 200
    assert section(client, "start") == []


def test_leads_the_user_has_dealt_with_are_not_offered(client):
    offered = [i["lead_id"] for i in section(client, "start")]
    saved, hidden, applied = offered[0], offered[1], offered[2]
    client.patch(f"/api/leads/{saved}", json={"saved": True})
    client.patch(f"/api/leads/{hidden}", json={"hidden": True})
    put(client, {"id": applied}, status="applied")
    left = [i["lead_id"] for i in section(client, "start")]
    assert not {saved, hidden, applied} & set(left)
    # the others keep their order (a lead may join from the best five, whose pick changed with the application — T138)
    assert [i for i in left if i in offered[3:]] == offered[3:]


def test_a_lead_that_arrives_later_is_new_not_a_start(client, clock):
    at(clock, 2026, 11, 29)
    lead = add_job(client, "Lucerne Publishing", fit="high")
    assert [i["lead_id"] for i in section(client, "new")] == [lead["id"]]
    assert lead["id"] not in [i["lead_id"] for i in section(client, "start")]


def test_follow_up_due_today_says_today(client, clock):
    lead = lead_of(client, "Northwind AG")
    put(client, lead, status="applied")                                          # follow up on 2026-12-05
    at(clock, 2026, 12, 5)
    mine = lambda: next(i for i in section(client, "follow_ups") if i["company"] == "Northwind AG")
    assert mine()["detail"] == "applied on 2026-11-28 · follow-up is due today"
    at(clock, 2026, 12, 7)
    assert mine()["detail"] == "applied on 2026-11-28 · follow-up was due on 2026-12-05"
