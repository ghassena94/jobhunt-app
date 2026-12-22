"""Freshness follows the newest date an alert announced a job. Today is 2026-11-28."""
from tests.test_api_leads import lead_of
from tests.test_history import announce
from tests.conftest import make_client


def test_a_job_announced_again_is_fresh_from_its_newest_date(client):
    lead = lead_of(client, "Adatum SE")                # first 2026-11-05, announced again 2026-11-22
    assert lead["posted_date"] == "2026-11-05"          # the first date stays the job's date
    assert (lead["newest_posted"], lead["first_posted"], lead["reposts"]) == ("2026-11-22", "2026-11-05", 1)
    assert lead["freshness"] == "this week"             # 6 days — was "2–4 weeks"


def test_a_lead_without_history_is_as_fresh_as_its_date(client):
    lead = lead_of(client, "Contoso Energy")
    assert (lead["posted_date"], lead["newest_posted"], lead["freshness"]) == ("2026-11-20", "2026-11-20", "1–2 weeks")


def test_a_lead_without_any_date_stays_unknown(client):
    undated = [l for l in client.get("/api/leads").json()["leads"] if l["posted_date"] is None]
    assert undated and all((l["newest_posted"], l["freshness"]) == (None, "unknown") for l in undated)


def test_an_old_job_announced_again_is_fresh_again(client, deps):
    old = announce(deps.store, "2026-10-01", company="Fabrikam Ltd", title="Werkstudent Data")
    assert lead_of(client, "Fabrikam Ltd")["freshness"] == "older"
    announce(deps.store, "2026-11-27", company="Fabrikam Ltd", title="Werkstudent Data")
    lead = lead_of(client, "Fabrikam Ltd")
    assert lead["id"] == old and (lead["newest_posted"], lead["first_posted"], lead["freshness"]) == ("2026-11-27", "2026-10-01", "this week")
