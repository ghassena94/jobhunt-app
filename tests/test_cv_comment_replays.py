"""The owner's real CV sessions replayed, with the comments exactly as they were typed (Siemens, "Data Quality
Management").

The first session, CV runs 3, 4 and 5: the AI could do almost none of what the comments asked and, on the third
try, deleted both projects. Now the link texts change (the address stays), the section is renamed with its entries
kept, the thesis fact is in the CV and offered for the bank, and nothing doable is "not done".

The second session: one comment asked for a rename, a new project of the user's own and a search for
projects that fit. The rename worked, the pipeline became a bullet under the B.Sc. (the app could not make an
entry) and the search was refused. Now the refusal leads to "Projects for this job": ideas to do (never on a CV,
never in the bank), the user's own project reformulated without added facts and written as a new entry only on the
click, usable in the CV without an AI request; and a suggestion nobody built is marked as a suggestion."""
from jobhunt.cv.layout import Layout
from jobhunt.profile import load_profile
from tests.helpers import BSC, HABIT, NEW, PIPELINE, TARGET, TRIAGE, V7, budget_used, counted, draft_of, lead_of, make_cv, with_provider

COMMENT = "Emphasize my bachelor's thesis work on data quality assessment tools."
RUN_3 = ("Change the link of LinkedIn to linkedin only and apply the same for GitHub and leave the href, when the user "
         "hovers over them he still can click the link. \nfor the ai project also feel free to pick the best projects fit "
         "with the application and you can leave some that you see are necessary. feel free to search and put the best "
         "suitable project for the position.")
RUN_4 = ("in this case, you could remove ai projects and leave them only as projects and you can add that i have exteneded "
         "the rein bechmark of the data cleaning tool and built and end to end pipeline of data quality and manegement tool "
         "to test the data cleaning on machine learning algorithms downstream")
RUN_5 = ("i have told you explicitly to delete the AI from AI proejcts and add the what i have done in my thesis. \n"
         "which i have already told you in the previous request. \nwe should focus on data quality management. \n"
         "i have built an end to end pipeline that test the impact of data cleaning on machine learning.")

LINKEDIN = "\\href{https://www.linkedin.com/in/alex-example}{LinkedIn}"
GITHUB = "\\href{https://github.com/alex-example}{GitHub}"


def tex_of(client, version) -> str:
    return client.get(f"/api/cv-versions/{version['id']}/tex").text


def projects(version) -> list[str]:
    return [e["entry_id"] for e in version["draft"]["entries"] if e["entry_id"].startswith("projects-")]


def test_runs_3_4_and_5_of_the_siemens_job(client, deps):
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v2 = make_cv(client, lead_id, comment=COMMENT, language="en")
    assert "{linkedin.com/in/alex-example}" in tex_of(client, v2) and v2["outcome"]["not_done"] == []

    # ---- run 3: the link texts — and the search, asked again and carried out -----------------------------
    v3 = make_cv(client, lead_id, comment=RUN_3, language="en", parent_version_id=v2["id"])
    tex = tex_of(client, v3)
    assert LINKEDIN in tex and GITHUB in tex                                   # labels changed, the href left
    assert v3["layout"]["link_labels"] == {"linkedin": "LinkedIn", "github": "GitHub"}
    assert len(v3["outcome"]["applied"]) == 2 and "still opens https://www.linkedin.com" in v3["outcome"]["applied"][0]
    assert v3["outcome"]["not_done"] == []                                     # a request is never refused for want of evidence

    # ---- run 4: rename the section, add the thesis pipeline ---------------------------------------------
    v4 = make_cv(client, lead_id, comment=RUN_4, language="en", parent_version_id=v3["id"])
    tex = tex_of(client, v4)
    assert "\\begin{rSection}{Projects}" in tex and "\\begin{rSection}{AI Projects}" not in tex
    assert projects(v4) == projects(v2) == [TRIAGE, HABIT]                     # renamed, entries kept
    assert LINKEDIN in tex and GITHUB in tex                                   # what run 3 asked is still in force
    assert v4["outcome"]["not_done"] == []                                     # everything asked was doable
    [fact] = v4["outcome"]["proposed"]                                         # the pipeline fact, offered for the bank …
    assert fact["entry_id"] == BSC and fact["in_bank"] is False and fact["used"] is True
    for word in ("rein", "end to end pipeline", "machine learning algorithms downstream"):
        assert word in fact["text"].lower()
    assert "end to end pipeline" in tex                                        # … and allowed in this CV
    assert not [f for f in v4["notes"] if f["action"] == "reverted"]
    change = next(b for e in v4["changes"]["entries"] for b in e["bullets"] if b["source_id"] == fact["bullet_id"])
    assert change["from_comment"] is True

    # ---- run 5: the same requests again, impatiently -----------------------------------------------------
    v5 = make_cv(client, lead_id, comment=RUN_5, language="en", parent_version_id=v4["id"])
    tex = tex_of(client, v5)
    assert "\\begin{rSection}{Projects}" in tex and projects(v5) == [TRIAGE, HABIT]     # run 5 then deleted both
    assert LINKEDIN in tex and GITHUB in tex
    assert v5["outcome"]["not_done"] == []
    texts = [p["text"].lower() for p in v5["outcome"]["proposed"]]
    assert fact["bullet_id"] in [p["bullet_id"] for p in v5["outcome"]["proposed"]]     # the fact of run 4 did not fall out
    assert any("impact of data cleaning on machine learning" in t for t in texts)
    assert v5["layout"] == {"link_labels": {"linkedin": "LinkedIn", "github": "GitHub"},
                            "section_titles": {"AI Projects": "Projects"}, "contact": {}}

    # the feedback chain: every earlier comment reaches the model, the first one as the Comment
    user = provider.requests[-1].user
    assert f"<comment>\n{COMMENT}\n</comment>" in user
    feedback = user.split("<feedback>")[1].split("</feedback>")[0]
    assert "1. Change the link of LinkedIn" in feedback and "2. in this case" in feedback and "3. i have told you" in feedback
    assert "<comment_bullets>" in user and fact["bullet_id"] in user
    assert '"text": "LinkedIn"' in user and '"printed": "Projects"' in user    # and it is told what the page says now


def test_adding_the_fact_to_the_bank_makes_it_a_normal_bullet_for_the_next_cv(client, deps, cv_repo):
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment=RUN_4, language="en")
    [fact] = v1["outcome"]["proposed"]
    before = (cv_repo / "master_cv.tex").read_text()
    assert "end to end pipeline" not in before                                 # generating never writes the bank
    assert "end to end pipeline" not in provider.requests[-1].system

    # the user reads the proposal, corrects the spelling, and clicks "Add to bank"
    wording = "Extended the REIN benchmark and built an end-to-end data quality pipeline to test data cleaning on downstream ML algorithms."
    r = client.post("/api/bank/bullets", json={"entry_id": fact["entry_id"], "text": wording})
    assert r.status_code == 200, r.text
    added = load_profile(cv_repo, "technical").bullets[r.json()["bullet_id"]]
    assert (added.origin, added.entry_id, added.text) == ("bank", BSC, wording)

    make_cv(client, lead_id, comment="thesis first", language="en")            # any later CV: it is a bank bullet like the others
    assert wording in provider.requests[-1].system and r.json()["bullet_id"] in provider.requests[-1].system


def test_the_default_layout_of_settings_is_in_every_new_cv(client, deps):
    with_provider(deps)
    r = client.put("/api/settings", json={"cv_layout": {"link_labels": {"linkedin": "LinkedIn", "github": "GitHub"},
                                                        "section_titles": {"AI Projects": "Projects"}}})
    assert r.status_code == 200 and r.json()["cv_layout"]["section_titles"] == {"AI Projects": "Projects"}
    version = make_cv(client, lead_of(client, "Northwind AG")["id"], language="en")
    tex = tex_of(client, version)
    assert LINKEDIN in tex and GITHUB in tex and "\\begin{rSection}{Projects}" in tex
    assert version["layout"] == Layout().model_dump()                          # nothing of its own: the default did it


# ---- the second session: the projects panel --------------------------------------------------------------------------------

POSTING = ("Working Student Data Quality Management (m/f/d). You profile and validate data with Great Expectations and dbt, "
           "schedule checks with Airflow and write SQL. 20 hours per week, Berlin.")


def test_a_rename_an_own_project_and_a_search_in_one_comment_and_the_projects_panel(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    bank = (cv_repo / "master_cv.tex").read_bytes()

    # ---- the run: rename done, the pipeline a bullet of the B.Sc., the search carried out -----------------------
    v7 = make_cv(client, lead_id, comment=V7, language="en")
    tex = tex_of(client, v7)
    assert "\\begin{rSection}{Projects}" in tex and "\\begin{rSection}{AI Projects}" not in tex
    [fact] = v7["outcome"]["proposed"]
    assert fact["entry_id"] == BSC and "end to end pipeline" in fact["text"].lower() and fact["used"] is True
    assert v7["outcome"]["not_done"] == []                     # the search is asked again and carried out, never refused
    assert (cv_repo / "master_cv.tex").read_bytes() == bank

    # ---- 1. ideas: shown, and nowhere else -----------------------------------------------------------------------
    spent = budget_used(deps)
    ideas = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"]
    assert len(ideas) == 2 and budget_used(deps) == spent + 1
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
    assert len(provider.requests) == asked and [f for f in v9["notes"] if f["action"] == "reverted"] == []
    tex = tex_of(client, v9)
    assert "\\begin{rSubsection}{End-to-end pipeline}" in tex and tex.index("{Projects}") < tex.index("{End-to-end pipeline}")
    assert not [n for n in v9["outcome"]["not_done"] if n.get("projects")]                      # the request is settled
    make_cv(client, lead_id, comment="shorter summary", language="en", parent_version_id=v9["id"])
    cv_request = next(r for r in reversed(provider.requests) if r.task == "cv_draft")
    assert NEW in cv_request.system and NEW in cv_request.user                                  # bank entry, and in the draft revised

    # ---- 5. a suggestion nobody built is marked as such; only the click writes it -----------------------------------
    after = (cv_repo / "master_cv.tex").read_bytes()
    suggested = draft_of(client, lead_id, idea_id=ideas[1]["id"])
    assert suggested["source"] == "idea" and suggested["added"]
    assert client.post(f"/api/projects/drafts/{suggested['id']}/preview", json=TARGET).status_code == 200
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
