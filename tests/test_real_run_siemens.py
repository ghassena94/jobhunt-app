"""T105 — the owner's real session replayed: lead 3 (Siemens, "Data Quality Management"), CV runs 3, 4 and 5 of
data/jobhunt.db, with the comments exactly as they were typed. Then the AI could do almost none of it and, on
the third try, deleted both projects. Now: the link texts change (the address stays), the section is renamed
with its entries kept, the thesis fact is in the CV and offered for the bank, nothing doable is "not done"."""
from jobhunt.cv.layout import Layout
from jobhunt.profile import load_profile
from tests.test_api_cv import make_cv, with_provider
from tests.test_api_leads import lead_of
from tests.test_profile import BSC, HABIT, TRIAGE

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

    # ---- run 3: the link texts — and a search the AI cannot do, said as such ----------------------------
    v3 = make_cv(client, lead_id, comment=RUN_3, language="en", parent_version_id=v2["id"])
    tex = tex_of(client, v3)
    assert LINKEDIN in tex and GITHUB in tex                                   # labels changed, the href left
    assert v3["layout"]["link_labels"] == {"linkedin": "LinkedIn", "github": "GitHub"}
    assert len(v3["outcome"]["applied"]) == 2 and "still opens https://www.linkedin.com" in v3["outcome"]["applied"][0]
    assert [(n["kind"], "search" in n["request"]) for n in v3["outcome"]["not_done"]] == [("bank", True)]   # only the search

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
    assert v4["guard"]["ok"] and not [f for f in v4["guard"]["findings"] if f["severity"] == "error"]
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
    assert v5["guard"]["ok"]
    assert v5["layout"] == {"link_labels": {"linkedin": "LinkedIn", "github": "GitHub"},
                            "section_titles": {"AI Projects": "Projects"}}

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
