"""Review 3 (T57) — the ATS report of a CV version is stored with the keywords the posting's analysis had
when the CV was made. A fit analysis made afterwards (the usual order for a first CV, and every
re-analysis) never reached it: the ATS tab went on saying "After a fit analysis this also checks …"."""
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of


def keywords_of(client, version_id):
    return {k["keyword"]: k["status"] for k in client.get(f"/api/cv-versions/{version_id}").json()["ats"]["keywords"]}


def analysis(deps, lead_id, keywords, now="2026-11-28T13:00:00+00:00"):
    deps.store.add_analysis(lead_id, {"keywords": keywords}, "fake-1", now)


def test_keywords_of_an_analysis_made_after_the_cv_are_checked(client, deps):
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id)
    assert version["ats"]["keywords"] == []
    analysis(deps, lead_id, ["Python", "Kubernetes"])
    assert keywords_of(client, version["id"]) == {"Python": "found", "Kubernetes": "not_in_cv"}
    again = client.get(f"/api/cv-versions/{version['id']}").json()["ats"]
    assert again["ok"] is True and again["lines_found"] == version["ats"]["lines_found"] and again["text"] == version["ats"]["text"]


def test_a_newer_analysis_replaces_the_keywords_and_the_same_one_changes_nothing(client, deps):
    lead_id = lead_of(client, "Northwind AG")["id"]
    analysis(deps, lead_id, ["Python"])
    version = make_cv(client, lead_id)
    assert keywords_of(client, version["id"]) == {"Python": "found"}
    assert client.get(f"/api/cv-versions/{version['id']}").json()["ats"] == version["ats"]
    analysis(deps, lead_id, ["Docker", "python"], now="2026-11-28T14:00:00+00:00")
    assert keywords_of(client, version["id"]) == {"Docker": "found", "python": "found"}
