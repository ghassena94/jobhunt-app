"""T113 — the owner's run v7 replayed (Siemens, "Data Quality Management"): one comment asked for a rename, a new
project of their own and a search for projects that fit. Then: the rename worked, the pipeline became a bullet
under the B.Sc. (the app could not make an entry), the search was refused. Now the refusal leads to "Projects for
this job": ideas to do (never on a CV, never in the bank), the user's own project reformulated without added facts
and written as a new entry only on the click, usable in the CV without an AI request — and a suggestion nobody
built is never taken for the user's statement."""
from jobhunt.profile import load_profile
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import counted, draft_of, used
from tests.test_profile import BSC, HABIT, TRIAGE

V7 = ("change the section name from AI-projects to projects, and add an end to end pipeline to test the data cleaning on "
      "machine learning models. and search for some data quality projects that could fit here and add them.")
PIPELINE = ("built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN, "
            "Python, scikit-learn")
POSTING = ("Working Student Data Quality Management (m/f/d). You profile and validate data with Great Expectations and dbt, "
           "schedule checks with Airflow and write SQL. 20 hours per week, Berlin.")
TARGET = {"target": "entry", "section": "AI Projects"}
NEW = "projects-end-to-end-pipeline"


def tex_of(client, version) -> str:
    return client.get(f"/api/cv-versions/{version['id']}/tex").text


def test_run_v7_and_what_the_projects_panel_makes_of_it(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    bank = (cv_repo / "master_cv.tex").read_bytes()

    # ---- the run as it went: rename done, the pipeline a bullet of the B.Sc., the search refused ----------------
    v7 = make_cv(client, lead_id, comment=V7, language="en")
    tex = tex_of(client, v7)
    assert "\\begin{rSection}{Projects}" in tex and "\\begin{rSection}{AI Projects}" not in tex
    [fact] = v7["outcome"]["proposed"]
    assert fact["entry_id"] == BSC and "end to end pipeline" in fact["text"].lower() and fact["used"] is True
    [undone] = v7["outcome"]["not_done"]
    assert undone["kind"] == "bank" and "search" in undone["request"]
    assert undone["projects"] is True and "Projects for this job" in undone["how_to_fix"]      # … and now it says where to go
    assert (cv_repo / "master_cv.tex").read_bytes() == bank

    # ---- 1. ideas: shown, and nowhere else -----------------------------------------------------------------------
    spent = used(deps)
    ideas = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"]
    assert len(ideas) == 2 and used(deps) == spent + 1
    assert {"dbt", "Airflow"} <= {tool for idea in ideas for tool in idea["tools"]}             # the posting's gaps
    assert (cv_repo / "master_cv.tex").read_bytes() == bank
    v8 = make_cv(client, lead_id, comment="lead with the thesis", language="en", parent_version_id=v7["id"])
    cv_request = next(r for r in reversed(provider.requests) if r.task == "cv_draft")
    for idea in ideas:
        for text in (idea["title"], idea["what_to_build"]):
            assert text not in tex_of(client, v8) and text not in cv_request.system and text not in cv_request.user

    # ---- 2. the user's own project, reformulated: nothing they did not write ---------------------------------------
    draft = draft_of(client, lead_id, said=PIPELINE, idea_id=ideas[0]["id"])                    # an idea as the starting point
    assert (draft["source"], draft["added"]) == ("said", [])
    said_words = {w.strip(".,").lower() for w in PIPELINE.replace("-", " ").split()}
    for text in (draft["project"]["title"], *draft["project"]["bullets"]):
        assert {w.strip(".,").lower() for w in text.replace("-", " ").split()} <= said_words
    for idea in ideas:
        assert idea["title"] not in " ".join(draft["project"]["bullets"])
    assert provider.requests[-1].task == "project_entry" and f"<said>\n{PIPELINE}\n</said>" in provider.requests[-1].user

    # ---- 3. the entry is written only on the click -------------------------------------------------------------------
    assert (cv_repo / "master_cv.tex").read_bytes() == bank
    preview = client.post(f"/api/projects/drafts/{draft['id']}/preview", json=TARGET).json()
    assert "+\\begin{rSubsection}{End-to-end pipeline}{}{}{}" in preview["diff"]
    assert (cv_repo / "master_cv.tex").read_bytes() == bank
    done = client.post(f"/api/projects/drafts/{draft['id']}/write", json=TARGET)
    assert done.status_code == 200 and "confirmed_added" not in done.json()["draft"]["written"]
    profile = load_profile(cv_repo, "technical")
    assert [e.id for e in profile.entries if e.section == "projects"] == [TRIAGE, HABIT, NEW]
    assert [b.text for b in profile.entry(NEW).bullets] == draft["project"]["bullets"]

    # ---- 4. the CV can use it: at once without the AI, and in every later run as a bank entry ------------------------
    asked = len(provider.requests)
    r = client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": v8["id"]})
    v9 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert len(provider.requests) == asked and v9["guard"]["ok"]
    tex = tex_of(client, v9)
    assert "\\begin{rSubsection}{End-to-end pipeline}" in tex and tex.index("{Projects}") < tex.index("{End-to-end pipeline}")
    assert not [n for n in v9["outcome"]["not_done"] if n.get("projects")]                      # the request is settled
    make_cv(client, lead_id, comment="shorter summary", language="en", parent_version_id=v9["id"])
    cv_request = next(r for r in reversed(provider.requests) if r.task == "cv_draft")
    assert NEW in cv_request.system and NEW in cv_request.user                                  # bank entry, and in the draft revised

    # ---- 5. a suggestion nobody built is not the user's fact ------------------------------------------------------------
    after = (cv_repo / "master_cv.tex").read_bytes()
    suggested = draft_of(client, lead_id, idea_id=ideas[1]["id"])
    assert suggested["source"] == "idea" and suggested["added"]
    for step in ("preview", "write"):
        refused = client.post(f"/api/projects/drafts/{suggested['id']}/{step}", json=TARGET)
        assert refused.status_code == 409 and refused.json()["error"]["code"] == "added_words"
        yes = client.post(f"/api/projects/drafts/{suggested['id']}/{step}", json={**TARGET, "accept_added": True})
        assert yes.status_code in (409, 422)                                                    # no yes makes an idea a fact
    assert (cv_repo / "master_cv.tex").read_bytes() == after
    assert client.post(f"/api/projects/drafts/{suggested['id']}/use", json={"version_id": v9["id"]}).status_code == 409


def test_the_pipeline_bullet_under_the_degree_is_moved_into_a_project(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v7 = make_cv(client, lead_id, comment=V7, language="en")
    [fact] = v7["outcome"]["proposed"]
    draft = draft_of(client, lead_id, version_id=v7["id"], bullet_id=fact["bullet_id"])
    assert draft["said"] == fact["text"] and draft["added"] == []
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json=TARGET).status_code == 200
    asked = len(provider.requests)
    r = client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": v7["id"]})
    v8 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert len(provider.requests) == asked
    by_entry = {e["entry_id"]: [b["text"] for b in e["bullets"]] for e in v8["draft"]["entries"]}
    assert fact["text"] not in by_entry[BSC] and by_entry[BSC]
    moved = [texts for entry_id, texts in by_entry.items() if entry_id.startswith("projects-") and entry_id not in (TRIAGE, HABIT)]
    assert moved == [draft["project"]["bullets"]]
    assert v8["outcome"]["proposed"][0]["in_bank"] is True


def test_the_cv_prompt_sends_a_search_for_projects_to_the_panel():
    from jobhunt.cv.pipeline import SYSTEM_RULES
    assert "Projects for this job" in SYSTEM_RULES
