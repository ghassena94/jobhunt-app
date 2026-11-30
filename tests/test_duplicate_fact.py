"""T121 — after "Use in this CV" a fact can stand in the CV twice: as the bullet of the comment (under a degree)
and as the project the user then wrote for the bank. The app says so and one click keeps only the project — found
and done without the AI."""
from jobhunt.profile import load_profile
from jobhunt.projects import same_fact
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import counted, draft_of
from tests.test_profile import BSC
from tests.test_real_run_v7 import PIPELINE, TARGET, V7


def version_of(client, version_id) -> dict:
    return client.get(f"/api/cv-versions/{version_id}").json()


def texts(version, entry_id) -> list[str]:
    return [b["text"] for e in version["draft"]["entries"] if e["entry_id"] == entry_id for b in e["bullets"]]


def test_two_bullets_that_say_the_same():
    fact = "Added an end to end pipeline to test the data cleaning on machine learning models."
    assert same_fact(fact, "Built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN.")
    assert not same_fact(fact, "Built an agent that opens, edits, and investigates tickets and escalates cases to engineering.")
    assert not same_fact(fact, "Trained machine learning models.")                      # the same field is not the same fact
    assert not same_fact("", "") and not same_fact(fact, "")


def test_a_fact_printed_twice_is_said_and_one_click_keeps_only_the_project(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v7 = make_cv(client, lead_id, comment=V7, language="en")
    [fact] = v7["outcome"]["proposed"]
    assert v7["duplicates"] == []
    draft = draft_of(client, lead_id, said=PIPELINE)                    # written anew — not "Move into a new project"
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json=TARGET).status_code == 200
    used = client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": v7["id"]}).json()
    v8 = version_of(client, used["version_id"])
    assert fact["text"] in texts(v8, BSC)                                # both are in the CV now …
    [twice] = v8["duplicates"]                                           # … and the app says so
    assert twice["bullet_id"] == fact["bullet_id"] and twice["text"] == fact["text"]
    assert twice["project"] == "End-to-end pipeline" and twice["project_text"] == draft["project"]["bullets"][0]
    assert "B.Sc." in twice["entry"] or "Example University" in twice["entry"]

    asked, bank = len(provider.requests), (cv_repo / "master_cv.tex").read_bytes()
    r = client.post(f"/api/cv-versions/{v8['id']}/duplicates/drop", json={"bullet_id": fact["bullet_id"]})
    assert r.status_code == 200, r.text
    v9 = version_of(client, r.json()["version_id"])
    assert len(provider.requests) == asked and (cv_repo / "master_cv.tex").read_bytes() == bank
    assert fact["text"] not in texts(v9, BSC) and texts(v9, BSC)         # the degree keeps a bullet
    assert texts(v9, twice["project_entry_id"]) == draft["project"]["bullets"]
    assert v9["duplicates"] == [] and v9["guard"]["ok"] and v9["n"] == v8["n"] + 1
    assert any("only the project" in line for line in v9["outcome"]["applied"])
    assert v9["outcome"]["proposed"][0]["in_bank"] is True and v9["outcome"]["proposed"][0]["used"] is False
    tex = client.get(f"/api/cv-versions/{v9['id']}/tex").text
    assert "machine learning models" not in tex and "End-to-end pipeline" in tex
    # a regenerate does not bring the comment's bullet back: the bank has the fact
    v10 = make_cv(client, lead_id, comment="shorter summary", language="en", parent_version_id=v9["id"])
    assert fact["text"] not in texts(v10, BSC)


def test_only_a_duplicate_can_be_dropped_this_way(client, deps):
    counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v7 = make_cv(client, lead_id, comment=V7, language="en")
    [fact] = v7["outcome"]["proposed"]
    other = v7["draft"]["entries"][0]["bullets"][0]["source_id"]
    for bullet_id in (fact["bullet_id"], other, "nope"):
        r = client.post(f"/api/cv-versions/{v7['id']}/duplicates/drop", json={"bullet_id": bullet_id})
        assert r.status_code == 409 and r.json()["error"]["code"] == "not_a_duplicate", r.text
    assert client.post("/api/cv-versions/99999/duplicates/drop", json={"bullet_id": "x"}).status_code == 404
    bare = client.post(f"/api/cv-versions/{v7['id']}/duplicates/drop", json={"bullet_id": "x"}, headers={"Origin": "http://evil.example"})
    assert bare.status_code == 403
    assert load_profile  # (the bank is not touched by any of this — see the test above)
