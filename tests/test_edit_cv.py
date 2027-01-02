"""The user edits a CV version directly: every edit is a new version made by the app at once — no AI request,
the bank untouched. What is edited or added lives in that CV only, until "Save to bank". (The ✕ of a project,
is one of these edits now.) The next AI run starts from the edited version."""
import pytest

from tests.helpers import ACME, BSC, HABIT, MSC, TRIAGE, bank_bytes, counted, make_cv, northwind, version_of


@pytest.fixture
def cv(client, deps, cv_repo):
    """A CV version, and a check that an edit asked the AI nothing and left the bank alone."""
    provider = counted(deps)
    v1 = make_cv(client, northwind(client), language="en")
    asked, bank = len(provider.requests), bank_bytes(cv_repo)

    def untouched() -> bool:
        return len(provider.requests) == asked and bank_bytes(cv_repo) == bank

    return v1, untouched, provider


def post(client, version, **op):
    return client.post(f"/api/cv-versions/{version['id']}/edit", json=op)


def edit(client, version, **op) -> dict:
    r = post(client, version, **op)
    assert r.status_code == 200, r.text
    new = version_of(client, r.json()["version_id"])
    assert (new["n"], new["parent_version_id"]) == (version["n"] + 1, version["id"])
    return new


def entry(version, entry_id) -> dict:
    return next(e for e in version["draft"]["entries"] if e["entry_id"] == entry_id)


def texts(version, entry_id) -> list[str]:
    return [b["text"] for b in entry(version, entry_id)["bullets"]]


def entry_ids(version) -> list[str]:
    return [e["entry_id"] for e in version["draft"]["entries"]]


def tex(client, version) -> str:
    return client.get(f"/api/cv-versions/{version['id']}/tex").text


def test_delete_a_bullet(client, cv):
    v1, untouched, _ = cv
    first = entry(v1, ACME)["bullets"][0]
    v2 = edit(client, v1, op="delete_bullet", bullet_id=first["source_id"])
    assert texts(v2, ACME) == texts(v1, ACME)[1:] and untouched()
    assert tex(client, v2).count("\\item ") == tex(client, v1).count("\\item ") - 1
    assert any(line.startswith("Removed the bullet “") and "no AI request" in line for line in v2["outcome"]["applied"])
    assert texts(version_of(client, v1["id"]), ACME) == texts(v1, ACME)                        # v1 is what it was


def test_delete_any_entry_a_project_or_a_degree(client, cv):
    v1, untouched, _ = cv
    v2 = edit(client, v1, op="delete_entry", entry_id=HABIT)
    assert HABIT not in entry_ids(v2) and HABIT not in [p["entry_id"] for p in v2["project_entries"]]
    assert any(line.startswith("Removed “Habit-Learning Assistant Plugin”") and "no AI request" in line for line in v2["outcome"]["applied"])
    v3 = edit(client, v2, op="delete_entry", entry_id=MSC)
    assert MSC not in entry_ids(v3) and "M.Sc. Computer Science" not in tex(client, v3) and untouched()


def test_delete_a_whole_section(client, cv):
    v1, untouched, _ = cv
    v2 = edit(client, v1, op="delete_section", section="projects:AI Projects")
    assert not v2["project_entries"] and "AI Projects" not in tex(client, v2)
    v3 = edit(client, v2, op="delete_section", section="summary")
    assert v3["draft"]["summary"] == "" and "Professional Summary" not in tex(client, v3)
    v4 = edit(client, v3, op="delete_section", section="skills")
    assert v4["draft"]["skills"] == [] and "Technical Skills" not in tex(client, v4)
    v5 = edit(client, v4, op="delete_section", section="education")
    assert not [i for i in entry_ids(v5) if i.startswith("education-")] and "\\begin{rSection}{Education}" not in tex(client, v5)
    assert untouched()


def test_edit_the_text_of_a_bullet_and_of_the_summary(client, cv):
    v1, untouched, _ = cv
    bullet = entry(v1, ACME)["bullets"][0]
    v2 = edit(client, v1, op="edit_bullet", bullet_id=bullet["source_id"], text="  Ran the **on-call** rota for 3 teams & wrote the handbook.\n")
    assert texts(v2, ACME)[0] == "Ran the **on-call** rota for 3 teams & wrote the handbook."
    assert "\\item Ran the \\textbf{on-call} rota for 3 teams \\& wrote the handbook." in tex(client, v2)
    assert entry(v2, ACME)["bullets"][0]["source_id"] == bullet["source_id"]                 # the same bullet, in other words
    v3 = edit(client, v2, op="edit_summary", text="Engineer who likes clear CVs.")
    assert v3["draft"]["summary"] == "Engineer who likes clear CVs." and "Engineer who likes clear CVs." in tex(client, v3)
    assert texts(v3, ACME)[0] == texts(v2, ACME)[0] and untouched()


def test_rename_the_heading_of_an_entry(client, cv):
    v1, untouched, _ = cv
    v2 = edit(client, v1, op="rename_entry", entry_id=TRIAGE, title="Support Ticket Agent", right="Applied AI")
    assert "\\begin{rSubsection}{Support Ticket Agent}{Applied AI}{}{}" in tex(client, v2) and "Helpdesk Triage Agent" not in tex(client, v2)
    assert [p["title"] for p in v2["project_entries"]] == ["Support Ticket Agent", "Habit-Learning Assistant Plugin"]
    assert texts(v2, TRIAGE) == texts(v1, TRIAGE) and untouched()


def test_add_a_bullet(client, cv):
    v1, untouched, _ = cv
    v2 = edit(client, v1, op="add_bullet", entry_id=ACME, text="Wrote the runbook for the night shift.")
    assert texts(v2, ACME) == texts(v1, ACME) + ["Wrote the runbook for the night shift."]
    assert "#cv-" in entry(v2, ACME)["bullets"][-1]["source_id"] and "\\item Wrote the runbook for the night shift." in tex(client, v2)
    assert untouched()


def test_add_an_entry_to_a_section_or_to_a_new_one(client, cv):
    v1, untouched, _ = cv
    v2 = edit(client, v1, op="add_entry", section="projects", section_title="AI Projects", title="Recipe Recommendation System",
              right="Data Science", bullets=["Designed a **recommendation model** for used cars."])
    new = v2["project_entries"][-1]
    assert new["title"] == "Recipe Recommendation System" and new["entry_id"].startswith("cv-")
    assert texts(v2, new["entry_id"]) == ["Designed a **recommendation model** for used cars."]
    assert "\\begin{rSubsection}{Recipe Recommendation System}{Data Science}{}{}" in tex(client, v2)
    v3 = edit(client, v2, op="add_entry", section="projects", section_title="Open Source", title="pandas", bullets=["Fixed a bug in read_csv."])
    assert "\\begin{rSection}{Open Source}" in tex(client, v3)
    v4 = edit(client, v3, op="add_entry", section="work", title="Tutor", right="2022", line2_left="Example University", line2_right="Berlin")
    assert "\\begin{rSubsection}{Tutor}{2022}{Example University}{Berlin}" in tex(client, v4)             # a heading without a bullet
    assert untouched()


def test_move_a_bullet_and_an_entry(client, cv):
    v1, untouched, _ = cv
    a, b, *rest = [x["source_id"] for x in entry(v1, ACME)["bullets"]]
    v2 = edit(client, v1, op="move_bullet", bullet_id=a, direction="down")
    assert [x["source_id"] for x in entry(v2, ACME)["bullets"]] == [b, a, *rest]
    v3 = edit(client, v2, op="move_bullet", bullet_id=a, direction="up")
    assert entry(v3, ACME) == entry(v1, ACME)
    v4 = edit(client, v3, op="move_entry", entry_id=HABIT, direction="up")
    assert [p["entry_id"] for p in v4["project_entries"]] == [HABIT, TRIAGE]
    assert tex(client, v4).index("Habit-Learning") < tex(client, v4).index("Helpdesk Triage")
    assert untouched()


def test_an_edit_that_can_not_be_made_is_refused_and_makes_no_version(client, cv):
    v1, untouched, _ = cv
    first = entry(v1, ACME)["bullets"][0]["source_id"]
    for op in ({"op": "delete_bullet", "bullet_id": "nope"}, {"op": "delete_entry", "entry_id": "nope"},
               {"op": "delete_section", "section": "hobbies"}, {"op": "edit_bullet", "bullet_id": first, "text": "   "},
               {"op": "add_bullet", "entry_id": "nope", "text": "x"}, {"op": "add_entry", "section": "projects", "title": " "},
               {"op": "move_bullet", "bullet_id": first, "direction": "up"}, {"op": "move_entry", "entry_id": MSC, "direction": "up"},
               {"op": "rename_entry", "entry_id": BSC, "title": ""}):
        r = post(client, v1, **op)
        assert r.status_code == 409 and r.json()["error"]["code"] == "edit_refused", op
    assert post(client, v1, op="paint_it_red").status_code == 422
    assert client.post("/api/cv-versions/99999/edit", json={"op": "delete_entry", "entry_id": MSC}).status_code == 404
    assert version_of(client, v1["id"])["n"] == 1 and untouched()
    assert len(client.get(f"/api/leads/{v1['lead_id']}").json()["versions"]) == 1


def test_the_editor_shows_the_cv_as_it_is_printed(client, cv):
    v1, _, _ = cv
    v2 = edit(client, v1, op="add_bullet", entry_id=TRIAGE, text="Wrote the runbook.")
    editor = v2["editor"]
    assert [s["key"] for s in editor["sections"]] == ["education", "work", "projects:AI Projects"]
    triage = editor["sections"][2]["entries"][0]
    assert (triage["entry_id"], triage["title"], triage["local"]) == (TRIAGE, "Helpdesk Triage Agent", False)
    assert [(b["text"], b["local"]) for b in triage["bullets"]][-1] == ("Wrote the runbook.", True)
    assert editor["summary"] == v2["draft"]["summary"] and editor["summary_title"] == {"title": "Professional Summary", "layout_key": "Professional Summary"}
    assert [s["layout_key"] for s in editor["sections"]] == ["Education", "Work Experience", "AI Projects"]
    assert [g["id"] for g in editor["skills"]] == [g["group_id"] for g in v2["draft"]["skills"]]


def test_the_next_ai_run_starts_from_the_edited_version(client, cv):
    v1, _, provider = cv
    v2 = edit(client, v1, op="add_bullet", entry_id=ACME, text="Wrote the runbook for the night shift.")
    v2 = edit(client, v2, op="delete_entry", entry_id=HABIT)
    make_cv(client, v1["lead_id"], comment="shorter summary", parent_version_id=v2["id"])
    sent = provider.requests[-1].user
    previous = sent.split("<previous_draft>")[1].split("</previous_draft>")[0]
    assert "Wrote the runbook for the night shift." in previous and HABIT not in previous
    assert "with everything they changed in it by hand" in sent


def test_a_project_of_the_cv_can_be_saved_to_the_bank(client, cv, cv_repo):
    v1, untouched, _ = cv
    v2 = edit(client, v1, op="add_entry", section="projects", section_title="AI Projects", title="Recipe Recommendation System",
              right="Data Science", bullets=["Designed a **recommendation model** for used cars."])
    new = v2["project_entries"][-1]["entry_id"]
    assert untouched()
    r = client.post(f"/api/cv-versions/{v2['id']}/entries/bank", json={"entry_id": new})
    assert r.status_code == 200, r.text
    bank = (cv_repo / "master_cv.tex").read_text()
    assert "\\begin{rSubsection}{Recipe Recommendation System}{Data Science}{}{}" in bank and "\\item Designed a \\textbf{recommendation model} for used cars." in bank
    again = client.post(f"/api/cv-versions/{v2['id']}/entries/bank", json={"entry_id": new})
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_in_bank"
    assert client.post(f"/api/cv-versions/{v2['id']}/entries/bank", json={"entry_id": TRIAGE}).status_code == 409    # it is the bank's
    assert version_of(client, v2["id"])["pages"] == 1                                         # the version still opens


def test_a_heading_added_by_hand_stays_when_a_project_is_put_in_afterwards(client, cv):
    from tests.helpers import ASKED, GERMAN_ID, GERMAN_PROJECT, project_from_chat, used_version
    v1, _, _ = cv
    v2 = edit(client, v1, op="add_entry", section="work", title="Tutor", right="2022", line2_left="Example University", line2_right="Berlin")
    v3 = used_version(client, project_from_chat(client, v1["lead_id"], ASKED, GERMAN_PROJECT), v2)
    assert GERMAN_ID in entry_ids(v3) and "\\begin{rSubsection}{Tutor}{2022}{Example University}{Berlin}" in tex(client, v3)


# ---- skill groups (issue #108) --------------------------------------------------------------------------

def groups(version) -> list[tuple[str, list[str]]]:
    return [(g["label"], g["items"]) for g in version["editor"]["skills"]]


def test_the_skills_of_a_group_and_its_name_are_changed(client, cv):
    v1, untouched, _ = cv
    first = v1["editor"]["skills"][0]
    v2 = edit(client, v1, op="edit_skills", group_id=first["id"], title="Languages & Tools:", text="Python,  Rust (async, tokio), Python, C_lib")
    assert groups(v2)[0] == ("Languages & Tools", ["Python", "Rust (async, tokio)", "C_lib"]) and groups(v2)[1:] == groups(v1)[1:]
    assert "\\textbf{Languages \\& Tools:} Python, Rust (async, tokio), C\\_lib" in tex(client, v2) and untouched()
    change = v2["since_previous"]["skills"][0]
    assert (change["renamed_from"], change["added"]) == (first["label"], ["Rust (async, tokio)", "C_lib"])
    assert post(client, v2, op="edit_skills", group_id=first["id"], title="Languages & Tools", text="Python, Rust (async, tokio), C_lib").status_code == 409
    for bad in (dict(title="", text="Python"), dict(title="X", text=" , "), dict(title="x" * 61, text="Python")):
        assert post(client, v2, op="edit_skills", group_id=first["id"], **bad).status_code == 409, bad
    assert post(client, v2, op="edit_skills", group_id="nope", title="X", text="Y").status_code == 409


def test_a_skill_group_is_added_moved_and_deleted(client, cv):
    v1, untouched, _ = cv
    n = len(groups(v1))
    v2 = edit(client, v1, op="add_skills", title="Hardware", text="CAN bus, Arduino")
    new = v2["editor"]["skills"][-1]
    assert (new["label"], new["local"]) == ("Hardware", True) and "\\textbf{Hardware:} CAN bus, Arduino" in tex(client, v2)
    v3 = edit(client, v2, op="move_skills", group_id=new["id"], direction="up")
    assert [l for l, _ in groups(v3)].index("Hardware") == n - 1
    assert v3["since_previous"]["skills"][0]["label"] == "Order of the groups"
    assert post(client, v2, op="move_skills", group_id=new["id"], direction="down").status_code == 409
    v4 = edit(client, v3, op="delete_skills", group_id=new["id"])
    assert groups(v4) == groups(v1) and "cv_skill_groups" not in v4["draft"] and untouched()


def test_a_cv_without_skills_gets_the_section_back_with_a_group(client, cv):
    v1, _, _ = cv
    v2 = edit(client, v1, op="delete_section", section="skills")
    assert v2["editor"]["skills"] == []
    v3 = edit(client, v2, op="add_skills", title="Tools", text="Git")
    assert "\\begin{rSection}{Technical Skills}\n\\textbf{Tools:} Git" in tex(client, v3)


def test_what_the_user_did_not_touch_in_a_german_skill_line_stays_as_stored(client):
    v1 = make_cv(client, northwind(client), language="de")
    shown = next(g for g in v1["editor"]["skills"] if g["id"] == "languages")
    stored = next(g["items"] for g in v1["draft"]["skills"] if g["group_id"] == "languages")
    assert shown["label"] == "Sprachen" and shown["items"] != stored
    v2 = edit(client, v1, op="edit_skills", group_id="languages", title=shown["label"], text=", ".join([*shown["items"], "Latein"]))
    assert next(g["items"] for g in v2["draft"]["skills"] if g["group_id"] == "languages") == [*stored, "Latein"]
    assert "cv_skill_groups" not in v2["draft"]                              # "Sprachen" is the printed "Languages", no new name

