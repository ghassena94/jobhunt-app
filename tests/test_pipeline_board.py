"""S2 / S9 — the application pipeline: moving a card, follow-ups due, "possibly ghosted", timeline.
Dates are literal; the injected clock is moved by hand."""
from datetime import datetime, timezone

from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, HUMONGOUS_ROW, MUELLER, TRACKER_HEAD, tracker


def at(clock, year, month, day):
    clock.now = datetime(year, month, day, 12, 0, tzinfo=timezone.utc)


def board(client) -> dict:
    return {a["company"]: a for a in client.get("/api/applications").json()["applications"]}


def put(client, lead, **body) -> dict:
    r = client.put(f"/api/leads/{lead['id']}/application", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def events(client, lead) -> list[tuple[str, str]]:
    return [(e["kind"], e["detail"]) for e in client.get(f"/api/leads/{lead['id']}").json()["events"]]


def test_moving_a_card_changes_the_status_adds_an_event_and_rewrites_the_tracker(client, cv_repo):
    wingtip = lead_of(client, "Wingtip Consulting")
    assert board(client)["Wingtip Consulting"]["status"] == "applied"
    put(client, wingtip, status="interview")
    assert board(client)["Wingtip Consulting"]["status"] == "interview"
    assert events(client, wingtip) == [("status", "applied → interview")]
    assert tracker(cv_repo) == TRACKER_HEAD + (
        "| 2026-11-20 | Wingtip Consulting | Working Student Solutions Engineering | hybrid | "
        "hybrid/2026-11_Wingtip-Consulting_Working-Student-Solutions-Engineering | interview | Follow up on 2026-11-27 |\n"
    ) + HUMONGOUS_ROW
    put(client, wingtip, status="interview")                      # dropped on its own column: nothing happens
    assert events(client, wingtip) == [("status", "applied → interview")]


def test_follow_up_is_due_from_its_date_on_and_only_while_the_application_is_open(client, clock):
    fabrikam = lead_of(client, "Fabrikam")
    put(client, fabrikam, status="applied")                       # 2026-11-28 → follow up on 2026-12-05
    card = board(client)["Fabrikam"]
    assert (card["applied_on"], card["follow_up_on"], card["follow_up_due"]) == ("2026-11-28", "2026-12-05", False)
    at(clock, 2026, 12, 4)
    assert board(client)["Fabrikam"]["follow_up_due"] is False
    at(clock, 2026, 12, 5)
    assert board(client)["Fabrikam"]["follow_up_due"] is True
    at(clock, 2026, 12, 9)
    assert board(client)["Fabrikam"]["follow_up_due"] is True
    put(client, fabrikam, status="interview")
    assert board(client)["Fabrikam"]["follow_up_due"] is False    # T156: they answered — an interview is not chased like silence
    put(client, fabrikam, status="rejected")
    assert board(client)["Fabrikam"]["follow_up_due"] is False    # closed: nothing to chase
    assert board(client)["Wingtip Consulting"]["follow_up_due"] is False      # no date set


def test_application_without_news_for_more_than_21_days_is_possibly_ghosted(client, clock):
    fabrikam = lead_of(client, "Fabrikam")
    put(client, fabrikam, status="applied")                       # 2026-11-28
    assert (board(client)["Fabrikam"]["possibly_ghosted"], board(client)["Fabrikam"]["days_quiet"]) == (False, 0)
    at(clock, 2026, 12, 19)
    assert (board(client)["Fabrikam"]["possibly_ghosted"], board(client)["Fabrikam"]["days_quiet"]) == (False, 21)
    at(clock, 2026, 12, 20)
    assert (board(client)["Fabrikam"]["possibly_ghosted"], board(client)["Fabrikam"]["days_quiet"]) == (True, 22)
    put(client, fabrikam, notes="They wrote back: decision in January.")     # news → the clock starts again
    assert (board(client)["Fabrikam"]["possibly_ghosted"], board(client)["Fabrikam"]["days_quiet"]) == (False, 0)
    at(clock, 2027, 1, 20)
    assert board(client)["Fabrikam"]["possibly_ghosted"] is True
    put(client, fabrikam, status="ghosted")
    assert board(client)["Fabrikam"]["possibly_ghosted"] is False            # already marked


def test_tracker_row_without_events_counts_from_its_applied_date_and_only_applied_can_be_ghosted(client, clock):
    assert board(client)["Wingtip Consulting"]["days_quiet"] == 8            # applied 2026-11-20, today 2026-11-28
    at(clock, 2026, 12, 12)
    cards = board(client)
    assert (cards["Wingtip Consulting"]["possibly_ghosted"], cards["Wingtip Consulting"]["days_quiet"]) == (True, 22)
    assert cards["Humongous Insurance"]["possibly_ghosted"] is False         # rejected
    put(client, lead_of(client, "Wingtip Consulting"), status="interview")
    at(clock, 2027, 2, 1)
    assert board(client)["Wingtip Consulting"]["possibly_ghosted"] is False  # an interview is not "applied"


def test_timeline_lists_cv_saved_applied_notes_and_status_changes_in_order(client, clock):
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    client.post(f"/api/cv-versions/{version['id']}/save", json={})
    at(clock, 2026, 11, 30)
    put(client, lead, status="applied")
    at(clock, 2026, 12, 2)
    put(client, lead, notes="Sam (HR) called: tech interview next week.\nBring the Odoo demo.")
    put(client, lead, status="interview", next_step="Tech interview on 2026-12-09")
    put(client, lead, follow_up_on="2026-12-12")
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert [(e["at"][:10], e["kind"], e["detail"]) for e in detail["events"]] == [
        ("2026-11-28", "cv_saved", f"v1 → {FOLDER}"),
        ("2026-11-30", "status", "to-apply → applied"),
        ("2026-12-02", "note", "Sam (HR) called: tech interview next week. Bring the Odoo demo."),
        ("2026-12-02", "status", "applied → interview"),
        ("2026-12-02", "next_step", "Tech interview on 2026-12-09"),
        ("2026-12-02", "follow_up", "2026-12-07 → 2026-12-12"),
    ]


def test_saving_the_same_values_again_adds_no_event(client):
    lead = lead_of(client, "Fabrikam")
    body = dict(status="applied", applied_on="2026-11-28", follow_up_on="2026-12-05", next_step="Wait", notes="n")
    put(client, lead, **body)
    first = events(client, lead)
    assert first == [("status", "applied"), ("next_step", "Wait"), ("note", "n")]     # the given follow-up date is not news
    put(client, lead, **body)
    assert events(client, lead) == first
    put(client, lead, next_step="", notes="", follow_up_on="")
    assert events(client, lead) == first + [("next_step", "(cleared)"), ("follow_up", "2026-12-05 → none")]


def test_board_cards_carry_what_the_board_shows(client):
    card = board(client)["Wingtip Consulting"]
    assert {"lead_id", "company", "title", "category", "status", "applied_on", "follow_up_on", "next_step",
            "follow_up_due", "possibly_ghosted", "days_quiet", "url"} <= set(card)
    assert "tracker_row" not in card
