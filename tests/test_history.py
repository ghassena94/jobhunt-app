"""Reposts: a job an alert announces again a week or more after its last announcement is a repost — recorded in
its history, shown by the routes and listed by Today as news; and "applied at this company". Dates are literal."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

from jobhunt.leads.keys import lead_keys
from jobhunt.store import Store
from tests.test_api_leads import lead_of
from tests.test_today import add_job, section


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "data" / "jobhunt.db")


def announce(store: Store, day: str, company: str = "Contoso Energy", title: str = "Werkstudent Softwareentwicklung",
             url: str = "https://example.com/jobs/1") -> int:
    """An alert announces the job on `day`."""
    lead = {"company": company, "title": title, "url": url, "category": "technical", "posted_date": day,
            "date_approx": False, "platforms": [{"name": "LinkedIn alert", "url": url}], "came_in": "alert"}
    lead_id, _ = store.record_alert(lead, lead_keys(company, title, [url]), f"{day}T08:00:00+00:00")
    return lead_id


def history(store: Store, lead_id: int) -> list[tuple[str, str, str]]:
    return [(h["at"][:10], h["kind"], h["detail"]) for h in store.lead_history(lead_id)]


def test_a_new_job_has_no_history_and_its_first_date_is_its_date(store):
    lead_id = announce(store, "2026-11-20")
    lead = store.get_lead(lead_id)
    assert (lead["posted_date"], lead["first_posted"], lead["reposts"]) == ("2026-11-20", "2026-11-20", 0)
    assert history(store, lead_id) == []


def test_an_alert_a_week_later_is_a_repost_recorded_once(store):
    lead_id = announce(store, "2026-11-20")
    announce(store, "2026-11-28")
    announce(store, "2026-11-29")                                          # the day after: no new repost
    lead = store.get_lead(lead_id)
    assert (lead["posted_date"], lead["newest_posted"], lead["first_posted"], lead["reposts"]) == (
        "2026-11-20", "2026-11-28", "2026-11-20", 1)
    assert history(store, lead_id) == [("2026-11-28", "reposted", "2026-11-20 → 2026-11-28")]


def test_a_second_repost_counts_and_the_first_date_stays(store):
    lead_id = announce(store, "2026-11-20")
    announce(store, "2026-11-28")
    announce(store, "2026-12-10")
    lead = store.get_lead(lead_id)
    assert (lead["newest_posted"], lead["first_posted"], lead["reposts"]) == ("2026-12-10", "2026-11-20", 2)


@pytest.mark.parametrize("again", ["2026-11-23", "2026-11-26", "2026-11-10"])
def test_an_alert_within_a_week_or_an_earlier_one_is_no_repost(store, again):
    lead_id = announce(store, "2026-11-20")
    announce(store, again)
    assert store.get_lead(lead_id)["reposts"] == 0 and history(store, lead_id) == []


def test_the_same_job_from_another_site_adds_its_link(store):
    lead_id = announce(store, "2026-11-20")
    again = announce(store, "2026-11-21", url="https://www.stepstone.de/stellenangebote----1-inline.html")
    assert again == lead_id
    assert [p["url"] for p in store.get_lead(lead_id)["platforms"]] == [
        "https://example.com/jobs/1", "https://www.stepstone.de/stellenangebote----1-inline.html"]


# ---- the routes ---------------------------------------------------------------------------------------------------

def test_routes_show_the_repost_and_today_lists_it_as_news(client, deps, clock):
    coho = lead_of(client, "Coho Winery")
    assert coho["reposts"] == 0
    clock.now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    announce(deps.store, "2026-12-01", company=coho["company"], title=coho["title"], url=coho["url"])
    lead = lead_of(client, "Coho Winery")
    assert (lead["reposts"], lead["first_posted"]) == (1, "2026-11-24")
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert [(h["kind"], h["detail"]) for h in detail["history"]] == [("reposted", "2026-11-24 → 2026-12-01")]
    assert detail["lead"]["reposts"] == 1
    news = [i for i in section(client, "new") if i["company"] == "Coho Winery"]
    assert [i["detail"] for i in news] == ["fit: med · Berlin · from alert · posted 2026-12-01 · reposted ×1 (first posted 2026-11-24)"]
    client.post("/api/today/seen", json={})
    assert section(client, "new") == []


def test_second_job_at_a_company_the_user_applied_to_says_so(client):
    wingtip = lead_of(client, "Wingtip Consulting")                       # the fixture tracker: applied on 2026-11-20
    assert wingtip["also_applied"] is None
    other = add_job(client, "Wingtip Consulting GmbH")
    expected = {"lead_id": wingtip["id"], "title": "Working Student Solutions Engineering", "status": "applied",
                "applied_on": "2026-11-20"}
    assert other["also_applied"] == expected
    assert lead_of(client, "Wingtip Consulting GmbH")["also_applied"] == expected
    assert client.patch(f"/api/leads/{other['id']}", json={"saved": True}).json()["lead"]["also_applied"] == expected
    assert client.get(f"/api/leads/{other['id']}").json()["lead"]["also_applied"] == expected
    assert lead_of(client, "Northwind AG")["also_applied"] is None


def test_today_says_that_a_new_lead_is_at_a_company_already_applied_to(client, clock):
    clock.now = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)
    add_job(client, "Wingtip Consulting GmbH")
    assert [i["detail"] for i in section(client, "new")] == ["added by you · you applied at this company (applied)"]


def test_a_job_mailed_again_day_after_day_is_no_repost(store):
    lead_id = announce(store, "2026-12-01")
    for day in ("2026-12-02", "2026-12-07", "2026-12-12"):                  # never a week after the last alert
        announce(store, day)
    lead = store.get_lead(lead_id)
    assert lead["reposts"] == 0 and lead["last_alert"] == "2026-12-12"


def test_the_first_alert_of_a_job_added_by_hand_is_no_repost(store):
    from jobhunt.leads.jobs import add_job_by_hand
    from datetime import date
    lead_id, _ = add_job_by_hand(store, company="Contoso Energy", title="Werkstudent Softwareentwicklung", category="technical",
                                 url="https://example.com/jobs/1", today=date(2026, 11, 1), now="2026-11-01T08:00:00+00:00")
    assert announce(store, "2026-11-20") == lead_id
    assert store.get_lead(lead_id)["reposts"] == 0 and store.get_lead(lead_id)["last_alert"] == "2026-11-20"
    announce(store, "2026-11-28")
    assert store.get_lead(lead_id)["reposts"] == 1


def test_the_same_posting_under_another_linkedin_address_is_no_second_link(store):
    lead_id = announce(store, "2026-11-20", url="https://de.linkedin.com/jobs/view/werkstudent-4300000001")
    announce(store, "2026-11-21", url="https://www.linkedin.com/jobs/view/4300000001/")
    assert len(store.get_lead(lead_id)["platforms"]) == 1
