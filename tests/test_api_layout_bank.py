"""Over HTTP: the layout of a CV version (per CV and the default of Settings), what a version
tells about the requests of its comment, and "Add to my bullet bank"."""

from jobhunt.profile import bullet_id, load_profile
from jobhunt.store import Store
from tests.helpers import ACME, BSC, app, git, lead_of, make_cv, recorder, remote, scripted_provider  # noqa: F401 — fixtures: the CV repo as a git repository

FACT = "Built a data quality pipeline that validates nightly exports."


def northwind(client) -> int:
    return lead_of(client, "Northwind AG")["id"]




# ---- what a version tells ---------------------------------------------------------------------------

def test_a_version_carries_its_layout_its_outcome_and_why_it_is_in_its_language(client):
    version = make_cv(client, northwind(client))
    assert version["layout"] == {"link_labels": {}, "section_titles": {}, "contact": {}}
    assert version["outcome"]["not_done"] == [] and version["outcome"]["proposed"] == [] and version["outcome"]["applied"] == []
    assert version["outcome"]["language"]["language"] == version["language"] == "en"
    assert version["outcome"]["language"]["text"].startswith("English — ")
    links = version["layout_view"]["links"]
    assert [(l["target"], l["label"], l["source"]) for l in links] == [
        ("linkedin", "linkedin.com/in/alex-example", "cv_file"), ("github", "github.com/alex-example", "cv_file")]
    assert {"title": "AI Projects", "printed": "AI Projects", "inherited": "AI Projects", "source": "cv_file"} in version["layout_view"]["sections"]


def test_a_german_cv_says_why_it_is_german(client):
    lead_id = northwind(client)
    german = "Wir suchen eine Werkstudentin oder einen Werkstudenten für unser Team. Du unterstützt uns bei der Arbeit mit Daten und bringst Erfahrung mit Python mit. Wir bieten dir flexible Arbeitszeiten und ein gutes Team."
    assert client.put(f"/api/leads/{lead_id}/posting", json={"text": german}).status_code == 200
    version = make_cv(client, lead_id)
    assert version["language"] == "de"
    assert version["outcome"]["language"] == {"language": "de", "reason": "posting", "text": "German — the posting is German"}


def test_a_version_made_before_the_columns_existed_reads_like_one_without_requests(client, deps):
    version = make_cv(client, northwind(client))
    with deps.store._tx() as db:
        db.execute("UPDATE cv_versions SET layout=NULL, outcome=NULL WHERE id=?", (version["id"],))
    old = client.get(f"/api/cv-versions/{version['id']}").json()
    assert old["layout"] == {"link_labels": {}, "section_titles": {}}
    assert old["outcome"] == {"not_done": [], "proposed": [], "applied": [], "language": None}


def test_the_store_migrates_a_database_of_the_version_before(tmp_path):
    import sqlite3

    from jobhunt.store import MIGRATIONS
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:8]:
        db.executescript(sql)
    db.execute("PRAGMA user_version = 8")
    db.commit()
    db.close()
    Store(path)
    columns = {row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(cv_versions)")}
    assert {"layout", "outcome"} <= columns


# ---- layout of one CV, without an AI request ----------------------------------------------------------

def test_the_layout_of_a_version_is_changed_without_an_ai_request(client, deps):
    provider = scripted_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="emphasize Salesforce")
    asked = len(provider.requests)
    r = client.post(f"/api/cv-versions/{v1['id']}/layout", json={"link_labels": {"linkedin": "LinkedIn"},
                                                                  "section_titles": {"AI Projects": "Projects"}})
    assert r.status_code == 200, r.text
    v2 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert len(provider.requests) == asked                                   # the app did it
    assert (v2["n"], v2["parent_version_id"], v2["comment"]) == (2, v1["id"], "")
    tex = client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert "{LinkedIn}" in tex and "\\begin{rSection}{Projects}" in tex and "{github.com/alex-example}" in tex
    assert v2["draft"] == v1["draft"] and v2["changes"] == v1["changes"]
    assert client.get(f"/api/cv-versions/{v2['id']}/pdf").status_code == 200
    assert {"title": "AI Projects", "printed": "Projects", "inherited": "AI Projects", "source": "this_cv"} in v2["layout_view"]["sections"]
    assert client.get(f"/api/cv-versions/{v1['id']}").json()["layout"] == {"link_labels": {}, "section_titles": {}, "contact": {}}


def test_a_regenerate_keeps_the_layout_and_the_first_comment_and_a_new_cv_starts_from_settings(client, deps):
    provider = scripted_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="emphasize Salesforce")
    v2_id = client.post(f"/api/cv-versions/{v1['id']}/layout", json={"section_titles": {"AI Projects": "Projects"}}).json()["version_id"]
    v3 = make_cv(client, lead_id, comment="shorter summary", parent_version_id=v2_id)
    assert v3["layout"]["section_titles"] == {"AI Projects": "Projects"}
    user = provider.requests[-1].user
    assert "<comment>\nemphasize Salesforce\n</comment>" in user and "<feedback>\n1. shorter summary\n</feedback>" in user
    v4 = make_cv(client, lead_id, comment="again")                           # "Generate new": the starting CV and Settings
    assert "\\begin{rSection}{AI Projects}" in client.get(f"/api/cv-versions/{v4['id']}/tex").text


def test_a_layout_that_is_not_plain_text_or_names_nothing_is_refused(client, deps):
    v1 = make_cv(client, northwind(client))
    for body in ({"link_labels": {"linkedin": "\\textbf{x}"}}, {"section_titles": {"Hobbies": "Interests"}},
                 {"link_labels": {"linkedin": "Senior Engineer"}}, {"other": 1}):
        r = client.post(f"/api/cv-versions/{v1['id']}/layout", json=body)
        assert r.status_code == 422, (body, r.text)
    assert client.post("/api/cv-versions/999/layout", json={}).status_code == 404
    assert len(client.get(f"/api/leads/{northwind(client)}").json()["versions"]) == 1


def test_the_default_layout_is_a_setting_and_is_checked(client):
    view = client.get("/api/settings/layout").json()
    assert [l["target"] for l in view["links"]] == ["linkedin", "github"]
    assert "Skills" in [s["title"] for s in view["sections"]]                # the business CV's title is offered too
    r = client.put("/api/settings", json={"cv_layout": {"link_labels": {"github": "GitHub"}}})
    assert r.status_code == 200 and r.json()["cv_layout"] == {"link_labels": {"github": "GitHub"}, "section_titles": {}, "contact": {}}
    assert client.get("/api/settings/layout").json()["links"][1] == {
        "target": "github", "name": "GitHub", "url": "https://github.com/alex-example", "original": "github.com/alex-example",
        "label": "GitHub", "inherited": "GitHub", "source": "default"}
    for bad in ({"link_labels": {"github": "{x}"}}, {"link_labels": {"github": "Best coder"}},
                {"section_titles": {"Nope": "Projects"}}, {"link_labels": "x"}):
        assert client.put("/api/settings", json={"cv_layout": bad}).status_code == 422, bad
    assert client.get("/api/settings").json()["cv_layout"]["link_labels"] == {"github": "GitHub"}


# ---- not done, as data --------------------------------------------------------------------------------

def test_what_was_not_done_is_part_of_the_version(client, deps):
    scripted_provider(deps, not_done=[{"request": "a two-column layout", "reason": "The template has one column.",
                              "how_to_fix": "Change the class file.", "kind": "layout"}],
             layout_requests=[{"kind": "link_label", "target": "xing", "label": "Xing"}])
    version = make_cv(client, northwind(client), comment="two columns, and a Xing link")
    assert [(n["request"], n["kind"], n["source"]) for n in version["outcome"]["not_done"]] == [
        ("a two-column layout", "layout", "ai"), ("Link text: “Xing”", "layout", "app")]


def test_a_revision_is_told_what_the_version_before_left_undone(client, deps):
    provider = scripted_provider(deps, not_done=[{"request": "a two-column layout", "reason": "The template has one column.",
                                         "how_to_fix": "Change the class file.", "kind": "layout"}])
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="two columns")
    make_cv(client, lead_id, comment="i told you", parent_version_id=v1["id"])
    assert "<previous_not_done>\n- a two-column layout — The template has one column.\n</previous_not_done>" in provider.requests[-1].user


# ---- add to my bullet bank ----------------------------------------------------------------------------

def test_the_entries_a_bullet_can_be_added_to(client):
    entries = client.get("/api/bank/entries").json()["entries"]
    assert {"id": ACME, "title": "Working Student Web Support", "subtitle": "Acme Motors", "section": "work"} in entries
    assert len(entries) == 7


def test_the_preview_shows_the_diff_and_writes_nothing(client, cv_repo):
    before = (cv_repo / "master_cv.tex").read_text()
    r = client.post("/api/bank/bullets/preview", json={"entry_id": ACME, "text": FACT + " It is **90%** done & tested."})
    assert r.status_code == 200, r.text
    preview = r.json()
    assert preview["file"] == "master_cv.tex" and preview["entry"] == "Working Student Web Support · Acme Motors"
    assert "+\\item Built a data quality pipeline that validates nightly exports. It is \\textbf{90\\%} done \\& tested." in preview["diff"]
    assert preview["bullet_id"] == bullet_id(ACME, FACT + " It is **90%** done & tested.")
    assert (cv_repo / "master_cv.tex").read_text() == before


def test_add_to_bank_writes_one_item_into_the_entry_and_nothing_else(client, cv_repo):
    before = (cv_repo / "master_cv.tex").read_text().splitlines()
    r = client.post("/api/bank/bullets", json={"entry_id": ACME, "text": FACT})
    assert r.status_code == 200, r.text
    after = (cv_repo / "master_cv.tex").read_text().splitlines()
    added = [line for line in after if line not in before]
    assert added == ["\\item " + FACT] and len(after) == len(before) + 1
    at = after.index("\\item " + FACT)
    assert after[at + 1] == "% --- alternatives ---"                       # a bullet of the entry, before its alternatives
    assert after[at - 1].startswith("\\item Answered questions from dealers")
    profile = load_profile(cv_repo, "technical")
    bullet = profile.bullets[r.json()["bullet_id"]]
    assert (bullet.entry_id, bullet.text, bullet.alternative, bullet.origin) == (ACME, FACT, False, "bank")
    assert client.get("/api/settings/health").json()["profiles"][0]["ok"] is True


def test_an_entry_without_alternatives_gets_the_bullet_at_its_end(client, cv_repo):
    assert client.post("/api/bank/bullets", json={"entry_id": "projects-helpdesk-triage-agent", "text": FACT}).status_code == 200
    lines = (cv_repo / "master_cv.tex").read_text().splitlines()
    at = lines.index("\\item " + FACT)
    assert lines[at + 1] == "\\end{rSubsection}" and "handling about" in lines[at - 1]


def test_what_cannot_be_added_is_refused_and_the_file_is_untouched(client, cv_repo):
    before = (cv_repo / "master_cv.tex").read_bytes()
    existing = load_profile(cv_repo, "technical").entry(ACME).bullets[0].text
    for body, status in (({"entry_id": "work-nowhere", "text": FACT}, 404), ({"entry_id": ACME, "text": "  "}, 422),
                         ({"entry_id": ACME, "text": "x" * 301}, 422), ({"entry_id": ACME, "text": "two\nlines"}, 422),
                         ({"entry_id": ACME, "text": existing}, 409)):
        for path in ("/api/bank/bullets", "/api/bank/bullets/preview"):
            r = client.post(path, json=body)
            assert r.status_code == status, (path, body, r.text)
    assert (cv_repo / "master_cv.tex").read_bytes() == before


def test_latex_typed_into_the_bullet_is_text_not_a_command(client, cv_repo):
    r = client.post("/api/bank/bullets", json={"entry_id": ACME, "text": "Used \\input{/etc/passwd} and 100% of $x_1$"})
    assert r.status_code == 200
    tex = (cv_repo / "master_cv.tex").read_text()
    assert "\\item Used \\textbackslash{}input\\{/etc/passwd\\} and 100\\% of \\$x\\_1\\$" in tex
    assert load_profile(cv_repo, "technical").bullets[r.json()["bullet_id"]].text == "Used \\input{/etc/passwd} and 100% of $x_1$"


def test_a_proposed_bullet_is_in_the_bank_only_after_the_click(client, deps, cv_repo):
    text = "Built an end to end pipeline to test image sorting."
    scripted_provider(deps, proposed_bank_bullets=[{"id": "new-1", "entry_id": BSC, "text": text}])
    lead_id = northwind(client)
    bank = (cv_repo / "master_cv.tex").read_bytes()
    v1 = make_cv(client, lead_id, comment="add that i built an end to end pipeline to test image sorting")
    [proposed] = v1["outcome"]["proposed"]
    assert (proposed["text"], proposed["in_bank"], proposed["entry"]) == (text, False, "Example University · B.Sc. Computer Science")
    assert (cv_repo / "master_cv.tex").read_bytes() == bank                 # a run never writes the bank
    assert client.post("/api/bank/bullets", json={"entry_id": BSC, "text": text}).status_code == 200
    assert client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"][0]["in_bank"] is True


def test_add_to_bank_changes_the_file_on_this_mac_and_never_commits_or_pushes(app, cv_repo, remote, recorder):
    """The bullet is written into master_cv.tex; nothing is added, committed or pushed."""
    deps, client = app
    head = git(remote, "rev-parse", "main")
    recorder.commands.clear()
    assert client.post("/api/bank/bullets", json={"entry_id": ACME, "text": FACT}).status_code == 200
    assert "\\item " + FACT in (cv_repo / "master_cv.tex").read_text()
    assert git(cv_repo, "status", "--porcelain").splitlines() == [" M master_cv.tex"]
    assert git(remote, "rev-parse", "main") == head
    assert not [c for c in recorder.commands if c and c[0] in ("add", "commit", "push")]


def test_the_cover_letter_has_the_header_of_the_cv(client, deps):
    """One application, one header: the link texts of Settings and of the job's CV are the letter's too."""
    lead_id = northwind(client)
    client.put("/api/settings", json={"cv_layout": {"link_labels": {"linkedin": "LinkedIn"}}})
    v1 = make_cv(client, lead_id)
    assert client.post(f"/api/cv-versions/{v1['id']}/layout", json={"link_labels": {"github": "GitHub"}}).status_code == 200
    assert client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": "en", "comment": ""}).status_code == 200
    assert client.post(f"/api/leads/{lead_id}/cover-letter/pdf").status_code == 200
    letter = deps.compiler.calls[-1]
    assert "\\href{https://www.linkedin.com/in/alex-example}{LinkedIn}" in letter
    assert "\\href{https://github.com/alex-example}{GitHub}" in letter and "\\begin{rSection}" not in letter


# ---- found in review -------------------------------------------------------------------------------

def test_a_file_with_windows_line_ends_gets_one_line_more_and_keeps_the_others(client, cv_repo):
    path = cv_repo / "master_cv.tex"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    before = path.read_bytes()
    preview = client.post("/api/bank/bullets/preview", json={"entry_id": ACME, "text": FACT}).json()
    assert sum(1 for l in preview["diff"].splitlines() if l.startswith("+") and not l.startswith("+++")) == 1
    assert client.post("/api/bank/bullets", json={"entry_id": ACME, "text": FACT}).status_code == 200
    after = path.read_bytes()
    assert after.count(b"\r\n") == before.count(b"\r\n") + 1 and after.count(b"\n") == after.count(b"\r\n")


def test_a_linked_bank_file_stays_a_link(client, cv_repo, tmp_path):
    real = tmp_path / "elsewhere.tex"
    (cv_repo / "master_cv.tex").rename(real)
    (cv_repo / "master_cv.tex").symlink_to(real)
    assert client.post("/api/bank/bullets", json={"entry_id": ACME, "text": FACT}).status_code == 200
    assert (cv_repo / "master_cv.tex").is_symlink() and "\\item " + FACT in real.read_text()


def test_a_proposal_added_in_other_words_counts_as_added_and_is_not_carried_twice(client, deps):
    text = "Built an end to end pipeline to test image sorting."
    scripted_provider(deps, proposed_bank_bullets=[{"id": "new-1", "entry_id": BSC, "text": text}])
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="add that i built an end to end pipeline to test image sorting")
    edited = "Built an **end-to-end pipeline** to test image sorting."
    r = client.post("/api/bank/bullets", json={"entry_id": BSC, "text": edited, "version_id": v1["id"],
                                               "proposed_id": v1["outcome"]["proposed"][0]["bullet_id"]})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"][0]["in_bank"] is True
    provider = scripted_provider(deps)
    v2 = make_cv(client, lead_id, comment="shorter", parent_version_id=v1["id"])
    assert "<comment_bullets>" not in provider.requests[-1].user
    assert [p for p in v2["outcome"]["proposed"] if not p["in_bank"]] == []


def test_a_layout_change_that_changes_nothing_makes_no_version_and_keeps_what_was_not_done(client, deps):
    scripted_provider(deps, not_done=[{"request": "bigger font", "reason": "The font is fixed.", "how_to_fix": "Change resume.cls.", "kind": "layout"}])
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="bigger font")
    r = client.post(f"/api/cv-versions/{v1['id']}/layout", json={"link_labels": {"linkedin": "linkedin.com/in/alex-example"}})
    assert r.status_code == 422 and "nothing" in r.json()["error"]["message"].lower()
    v2_id = client.post(f"/api/cv-versions/{v1['id']}/layout", json={"link_labels": {"linkedin": "LinkedIn"}}).json()["version_id"]
    assert [n["request"] for n in client.get(f"/api/cv-versions/{v2_id}").json()["outcome"]["not_done"]] == ["bigger font"]


def test_apply_prints_a_default_of_settings_set_after_the_cv_was_made(client, deps):
    """The user, 15 Dec 2026: link texts set in Settings after a CV was made showed in its panel as "Settings",
    but the CV still printed the addresses — and Apply answered "Nothing would change"."""
    v1 = make_cv(client, northwind(client))
    assert client.put("/api/settings", json={"cv_layout": {"link_labels": {"linkedin": "LinkedIn", "github": "Github"}}}).status_code == 200
    assert "{linkedin.com/in/alex-example}" in client.get(f"/api/cv-versions/{v1['id']}/tex").text      # made before: unchanged
    view = client.get(f"/api/cv-versions/{v1['id']}").json()["layout_view"]
    assert [(l["label"], l["printed"]) for l in view["links"]] == [("LinkedIn", "linkedin.com/in/alex-example"), ("Github", "github.com/alex-example")]
    r = client.post(f"/api/cv-versions/{v1['id']}/layout", json={})
    assert r.status_code == 200, r.text
    tex = client.get(f"/api/cv-versions/{r.json()['version_id']}/tex").text
    assert "{LinkedIn}" in tex and "{Github}" in tex and "alex-example}{github.com" not in tex
    v2 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert [(l["label"], l["printed"]) for l in v2["layout_view"]["links"]] == [("LinkedIn", "LinkedIn"), ("Github", "Github")]
    again = client.post(f"/api/cv-versions/{v2['id']}/layout", json={})                 # now it does print exactly that
    assert again.status_code == 422 and "nothing" in again.json()["error"]["message"].lower()


# ---- address and phone number (issue #64) -------------------------------------------------------------

NEW_CONTACT = {"address": "Neue Str. 5, 10117 Berlin", "phone": "+49 151 1234567"}


def test_address_and_phone_are_settings_and_are_checked(client):
    view = client.get("/api/settings/layout").json()
    assert view["contact"] == [{"field": "name", "name": "Name", "original": "ALEX EXAMPLE", "value": ""},
                               {"field": "address", "name": "Address", "original": "Musterstr. 1, 10115 Berlin", "value": ""},
                               {"field": "phone", "name": "Phone", "original": "+49 30 0000000", "value": ""},
                               {"field": "email", "name": "E-mail", "original": "alex@example.com", "value": ""}]
    assert client.put("/api/settings", json={"cv_layout": {"contact": NEW_CONTACT}}).status_code == 200
    assert {c["field"]: c["value"] for c in client.get("/api/settings/layout").json()["contact"] if c["value"]} == NEW_CONTACT
    for bad in ({"contact": {"phone": "ring me"}}, {"contact": {"address": "\\input{x}"}}, {"contact": {"email": "a@b"}}, {"contact": {"street": "x"}}):
        assert client.put("/api/settings", json={"cv_layout": bad}).status_code == 422, bad
    assert client.get("/api/settings").json()["cv_layout"]["contact"] == NEW_CONTACT


def test_new_address_and_phone_reach_new_cvs_the_letter_and_an_older_cv_with_apply(client, deps):
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id)
    client.put("/api/settings", json={"cv_layout": {"contact": NEW_CONTACT}})
    assert "Musterstr. 1" in client.get(f"/api/cv-versions/{v1['id']}/tex").text          # a CV made before keeps its header …
    r = client.post(f"/api/cv-versions/{v1['id']}/layout", json={})                          # … until Apply
    assert r.status_code == 200, r.text
    v2 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    tex = client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert "\\address{Neue Str. 5, 10117 Berlin}" in tex and "+49 151 1234567 \\ \\href{mailto:alex@example.com}" in tex
    assert any("reads “+49 151 1234567”" in line for line in v2["outcome"]["applied"])      # shown as changed by the app
    v3 = make_cv(client, lead_id)
    assert "Neue Str. 5" in client.get(f"/api/cv-versions/{v3['id']}/tex").text
    assert client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": "en", "comment": ""}).status_code == 200
    assert client.post(f"/api/leads/{lead_id}/cover-letter/pdf").status_code == 200
    letter = deps.compiler.calls[-1]
    assert "\\address{Neue Str. 5, 10117 Berlin}" in letter and "+49 30 0000000" not in letter


# ---- the header of one CV (issue #108) ------------------------------------------------------------------

def set_layout(client, version_id, **body) -> dict:
    r = client.post(f"/api/cv-versions/{version_id}/layout", json=body)
    assert r.status_code == 200, r.text
    return client.get(f"/api/cv-versions/{r.json()['version_id']}").json()


def test_name_and_email_of_one_cv_reach_its_letter_and_are_named_in_what_changed(client, deps):
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id)
    v2 = set_layout(client, v1["id"], contact={"name": "Alexandra Example", "email": "alexandra@uni.example"})
    tex = client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert "\\name{\\Large Alexandra Example}" in tex and "\\href{mailto:alexandra@uni.example}{alexandra@uni.example}" in tex
    assert v2["since_previous"]["count"] == 2
    assert v2["since_previous"]["layout"] == [{"what": "Name", "before": "ALEX EXAMPLE", "after": "Alexandra Example"},
                                              {"what": "E-mail", "before": "alex@example.com", "after": "alexandra@uni.example"}]
    shown = {c["field"]: (c["printed"], c["source"]) for c in v2["layout_view"]["contact"]}
    assert shown["name"] == ("Alexandra Example", "this_cv") and shown["phone"] == ("+49 30 0000000", "cv_file")
    v3 = make_cv(client, lead_id, comment="shorter summary", parent_version_id=v2["id"])              # a revision keeps the header
    assert "Alexandra Example" in client.get(f"/api/cv-versions/{v3['id']}/tex").text
    client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": "en", "comment": ""})
    made = client.post(f"/api/leads/{lead_id}/cover-letter/pdf")
    assert made.status_code == 200 and "Example_Alexandra" in made.json()["cover_letter"]["pdf"]["filename"]
    assert "alexandra@uni.example" in deps.compiler.calls[-1] and "Alexandra Example" in made.json()["cover_letter"]["text"]
    assert client.post(f"/api/cv-versions/{v1['id']}/save", json={}).status_code == 200                # … v1 is the one that is sent
    client.post(f"/api/leads/{lead_id}/cover-letter/pdf")
    assert "alex@example.com" in deps.compiler.calls[-1] and "alexandra@" not in deps.compiler.calls[-1]


def test_a_cv_can_go_back_to_the_title_of_its_file_over_a_default_of_settings(client):
    client.put("/api/settings", json={"cv_layout": {"section_titles": {"AI Projects": "Projects"}, "link_labels": {"github": "GitHub"}}})
    v1 = make_cv(client, northwind(client), language="en")
    v2 = set_layout(client, v1["id"], section_titles={"AI Projects": "AI Projects"}, link_labels={"github": "github.com/alex-example"})
    tex = client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert "\\begin{rSection}{AI Projects}" in tex and "{github.com/alex-example}" in tex


def test_a_german_title_typed_in_a_german_cv_is_still_right_in_english(client):
    v1 = make_cv(client, northwind(client), language="de")
    v2 = set_layout(client, v1["id"], section_titles={"AI Projects": "Projekte"})
    assert v2["layout"]["section_titles"] == {"AI Projects": "Projects"}
    assert "\\begin{rSection}{Projekte}" in client.get(f"/api/cv-versions/{v2['id']}/tex").text
