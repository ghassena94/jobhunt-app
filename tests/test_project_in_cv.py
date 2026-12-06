"""T112 — "Use in this CV": a project the user added to the bank becomes part of a CV version without an AI
request — put in by the app, checked by the fact-guard, fitted to one page — and a bullet from a comment can be
moved into a project of its own."""
from jobhunt.cv.compile import FakeCompiler
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv, with_provider
from tests.test_api_leads import lead_of
from tests.test_api_projects import NEW, SAID, counted, draft_of, northwind, used
from tests.test_profile import BSC, HABIT, TRIAGE

TARGET = {"target": "entry", "section": "AI Projects"}
MOVE = "add that i have built an end to end pipeline to test the data cleaning on machine learning models"


def written(client, lead_id, **body) -> dict:
    draft = draft_of(client, lead_id, **body)
    r = client.post(f"/api/projects/drafts/{draft['id']}/write", json=TARGET)
    assert r.status_code == 200, r.text
    return r.json()["draft"]


def use(client, draft, version) -> dict:
    r = client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": version["id"]})
    assert r.status_code == 200, r.text
    return client.get(f"/api/cv-versions/{r.json()['version_id']}").json()


def bullets_of(version, entry_id) -> list[str]:
    return [b["text"] for e in version["draft"]["entries"] if e["entry_id"] == entry_id for b in e["bullets"]]


def test_the_new_entry_is_put_into_the_cv_by_the_app_without_an_ai_request(client, deps):
    provider = counted(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="rename the section AI Projects to Projects", language="en")
    draft = written(client, lead_id, said=SAID)
    asked, spent = len(provider.requests), used(deps)
    assert spent == 2                                                                  # the CV and the reformulation
    v2 = use(client, draft, v1)
    assert len(provider.requests) == asked and used(deps) == spent                     # no AI request
    assert (v2["n"], v2["parent_version_id"], v2["comment"], v2["language"]) == (2, v1["id"], "", "en")
    assert bullets_of(v2, NEW) == draft["project"]["bullets"]
    assert [e["entry_id"] for e in v2["draft"]["entries"] if e["entry_id"].startswith("projects-")] == [TRIAGE, HABIT, NEW]
    tex = client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert "\\begin{rSubsection}{End-to-end pipeline}{}{}{}" in tex and "\\item " + draft["project"]["bullets"][0] in tex
    assert "\\begin{rSection}{Projects}" in tex and v2["layout"] == v1["layout"]       # the job's layout stays
    assert v2["guard"]["ok"] and client.get(f"/api/cv-versions/{v2['id']}/pdf").status_code == 200
    change = next(e for e in v2["changes"]["entries"] if e["entry_id"] == NEW)
    assert [b["status"] for b in change["bullets"]] == ["added"] and change["in_cv"] is True
    assert any("End-to-end pipeline" in line and "no AI" in line for line in v2["outcome"]["applied"])
    assert client.get(f"/api/leads/{lead_id}/projects").json()["drafts"][0]["used_in"] == v2["id"]
    assert bullets_of(v1, NEW) == [] and client.get(f"/api/cv-versions/{v1['id']}").json()["n"] == 1    # v1 is untouched


def test_a_full_page_gets_longer_and_nothing_is_dropped_for_the_project(paths, clock):
    deps = make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=15))
    client = make_client(deps)
    with_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    count = lambda v: sum(len(e["bullets"]) for e in v["draft"]["entries"])
    assert count(v1) == 15 and v1["pages"] == 1
    v2 = use(client, written(client, lead_id, said=SAID), v1)
    assert count(v2) == 16 and len(bullets_of(v2, NEW)) == 1                           # T199: everything of v1 is still there
    assert v2["pages"] == 2 and v2["dropped"] == v1["dropped"] == []
    assert any("2 pages long" in line and "Make it fit on one page" in line for line in v2["outcome"]["applied"])
    assert not any(b["status"] == "dropped_for_fit" for e in v2["changes"]["entries"] for b in e["bullets"])


def test_a_cv_can_only_take_what_the_bank_has(client, deps):
    with_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id)
    draft = draft_of(client, lead_id, said=SAID)
    r = client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": v1["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_written"
    client.post(f"/api/projects/drafts/{draft['id']}/write", json=TARGET)
    other = make_cv(client, lead_of(client, "Fabrikam")["id"])           # a CV of another job is not this draft's to change
    assert client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": other["id"]}).status_code == 404
    assert client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": 99999}).status_code == 404
    v2 = use(client, draft, v1)
    again = client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": v2["id"]})
    assert again.status_code == 409 and again.json()["error"]["code"] == "entry_refused"       # it is in that CV already


def test_a_german_cv_gets_the_project_with_a_note_that_it_is_english(client, deps):
    with_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="de")
    v2 = use(client, written(client, lead_id, said=SAID), v1)
    assert v2["language"] == "de" and bullets_of(v2, NEW)
    notes = [f for f in v2["guard"]["findings"] if f["rule"] == "language" and f["where"].startswith(NEW)]
    assert len(notes) == 1 and notes[0]["severity"] == "warning" and "English" in notes[0]["message"]


def test_a_bullet_from_a_comment_is_moved_into_a_project_of_its_own(client, deps):
    provider = with_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment=MOVE, language="en")
    [fact] = v1["outcome"]["proposed"]
    assert fact["entry_id"] == BSC and fact["text"] in bullets_of(v1, BSC)             # where the v7 run put it
    draft = draft_of(client, lead_id, version_id=v1["id"], bullet_id=fact["bullet_id"])
    assert draft["said"] == fact["text"] and draft["source"] == "said" and draft["added"] == []
    assert draft["from_bullet"] == {"version_id": v1["id"], "bullet_id": fact["bullet_id"], "entry_id": BSC}
    assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"version_id": v1["id"], "bullet_id": "nope"}).status_code == 404
    done = client.post(f"/api/projects/drafts/{draft['id']}/write", json=TARGET).json()["draft"]
    entry_id = done["written"]["entry_id"]
    assert client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"][0]["in_bank"] is True
    asked = len(provider.requests)
    v2 = use(client, done, v1)
    assert len(provider.requests) == asked
    assert fact["text"] not in bullets_of(v2, BSC) and bullets_of(v2, BSC)             # moved, and the degree keeps a bullet
    assert bullets_of(v2, entry_id) == done["project"]["bullets"]
    assert v2["guard"]["ok"] and v2["outcome"]["proposed"][0]["used"] is False
