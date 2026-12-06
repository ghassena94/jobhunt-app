"""T195 — a project entry in a CV version can be taken out with one click: a new version made by the app, no AI
request, the bank untouched. Education and work entries can not be removed this way."""
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import counted
from tests.test_duplicate_fact import version_of
from tests.test_profile import BSC

def test_remove_a_project_from_the_cv_makes_a_new_version_without_ai(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="lead with the agent work", language="en")
    projects = [p["entry_id"] for p in v1["project_entries"]]
    assert all(p["title"] for p in v1["project_entries"])
    in_cv = [e["entry_id"] for e in v1["draft"]["entries"] if e["entry_id"] in projects]
    assert in_cv, "the fixture CV has a project entry"
    asked, bank = len(provider.requests), (cv_repo / "master_cv.tex").read_bytes()

    r = client.post(f"/api/cv-versions/{v1['id']}/entries/remove", json={"entry_id": in_cv[0]})
    assert r.status_code == 200, r.text
    v2 = version_of(client, r.json()["version_id"])
    assert len(provider.requests) == asked and (cv_repo / "master_cv.tex").read_bytes() == bank
    assert in_cv[0] not in [e["entry_id"] for e in v2["draft"]["entries"]] and v2["n"] == v1["n"] + 1
    assert any(line.startswith("Removed “") and "no AI request" in line for line in v2["outcome"]["applied"])
    assert in_cv[0] not in [p["entry_id"] for p in v2["project_entries"]]

def test_only_project_entries_can_be_removed(client, deps):
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="lead with the agent work", language="en")
    r = client.post(f"/api/cv-versions/{v1['id']}/entries/remove", json={"entry_id": BSC})
    assert r.status_code == 409 and r.json()["error"]["code"] == "entry_refused"
    r = client.post(f"/api/cv-versions/{v1['id']}/entries/remove", json={"entry_id": "no-such-entry"})
    assert r.status_code == 409
    assert client.post("/api/cv-versions/99999/entries/remove", json={"entry_id": BSC}).status_code == 404


def test_removing_every_project_leaves_no_empty_section(client, deps):
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id, comment="lead with the agent work", language="en")
    while version["project_entries"]:
        r = client.post(f"/api/cv-versions/{version['id']}/entries/remove", json={"entry_id": version["project_entries"][0]["entry_id"]})
        assert r.status_code == 200, r.text
        version = version_of(client, r.json()["version_id"])
    tex = client.get(f"/api/cv-versions/{version['id']}/tex").text
    assert "AI Projects" not in tex and "Projects" not in tex.split("\\section")[-1][:40]
