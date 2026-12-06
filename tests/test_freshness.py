"""T42 — Freshness follows the newest posting date a lead is known to have (S3 → S2). Today is 2026-11-28."""
from tests.test_api_leads import lead_of
from tests.test_history import redate_alert
from tests.conftest import make_client


def test_a_job_posted_again_on_another_list_is_fresh_from_its_newest_date(client):
    lead = lead_of(client, "Adatum SE")                # Berlin list: 2026-11-05 · remote list: 2026-11-22
    assert lead["posted_date"] == "2026-11-05"          # the first list's date stays the lead's date
    assert (lead["newest_posted"], lead["first_posted"], lead["reposts"]) == ("2026-11-22", "2026-11-05", 1)
    assert lead["freshness"] == "this week"             # 6 days — was "2–4 weeks"


def test_a_lead_without_history_is_as_fresh_as_its_date(client):
    lead = lead_of(client, "Contoso Energy")
    assert (lead["posted_date"], lead["newest_posted"], lead["freshness"]) == ("2026-11-20", "2026-11-20", "1–2 weeks")


def test_a_lead_without_any_date_stays_unknown(client):
    undated = [l for l in client.get("/api/leads").json()["leads"] if l["posted_date"] is None]
    assert undated and all((l["newest_posted"], l["freshness"]) == (None, "unknown") for l in undated)


def test_a_date_that_moves_forward_at_a_later_import_makes_the_job_fresh_again(client, deps, cv_repo, clock):
    redate_alert(cv_repo, "2026-11-24", "2026-10-01")   # an old job of the alerts list …
    client.post("/api/import", json={"pull": False})
    assert lead_of(client, "Coho Winery")["freshness"] == "older"
    redate_alert(cv_repo, "2026-10-01", "2026-11-27")   # … is posted again
    client.post("/api/import", json={"pull": False})
    lead = lead_of(client, "Coho Winery")
    assert (lead["newest_posted"], lead["first_posted"], lead["freshness"]) == ("2026-11-27", "2026-10-01", "this week")

