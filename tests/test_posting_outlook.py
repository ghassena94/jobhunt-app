"""T82 (UX W-02) — before a request is spent on a job without a posting: can the app read the posting itself?

Pure for the rule (`posting.fetch_outlook`), S2 for where the drawer reads it (`GET /leads/{id}`)."""
from jobhunt.posting import fetch_outlook


def lead(*urls, names=None):
    names = names or {}
    return {"url": urls[0] if urls else "", "platforms": [{"name": names.get(u, ""), "url": u} for u in urls]}


def test_job_with_only_linkedin_links_can_not_be_fetched():
    out = fetch_outlook(lead("https://www.linkedin.com/jobs/view/4000000002/", "https://de.linkedin.com/jobs/view/x"))
    assert out == {"fetchable": False, "never": ["LinkedIn"], "hosts": []}


def test_company_link_is_worth_a_try_and_its_host_is_named_first():
    out = fetch_outlook(lead("https://de.linkedin.com/jobs/view/1", "https://www.stepstone.de/job/1", "https://jobs.acme.example/22"))
    assert out["fetchable"] is True
    assert out["hosts"] == ["jobs.acme.example", "www.stepstone.de"]      # the company's site before a job board
    assert out["never"] == ["LinkedIn"]


def test_job_without_a_link_has_nothing_to_fetch():
    assert fetch_outlook({"url": "", "platforms": []}) == {"fetchable": False, "never": [], "hosts": []}
    assert fetch_outlook({"url": "not a link"}) == {"fetchable": False, "never": [], "hosts": []}


def test_only_the_links_a_run_would_try_are_named():
    out = fetch_outlook(lead(*[f"https://site{i}.example/job" for i in range(6)]))
    assert out["hosts"] == ["site0.example", "site1.example", "site2.example"]


def test_lead_detail_says_whether_its_posting_can_be_fetched(client):
    leads = {l["company"]: l for l in client.get("/api/leads").json()["leads"]}
    only_linkedin = client.get(f"/api/leads/{leads['Contoso Energy']['id']}").json()["posting_outlook"]
    assert only_linkedin == {"fetchable": False, "never": ["LinkedIn"], "hosts": []}
    with_board = client.get(f"/api/leads/{leads['Northwind AG']['id']}").json()["posting_outlook"]
    assert with_board["fetchable"] is True and "join.example" in with_board["hosts"]
