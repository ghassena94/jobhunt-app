"""After "Use in this CV" a fact can stand in the CV twice: as the bullet of the comment (under a degree)
and as the project the user then wrote for the bank. The app says so and one click keeps only the project — found
and done without the AI."""
import pytest

from jobhunt.cv.commentfacts import adopt
from jobhunt.cv.draft import ProposedBullet
from jobhunt.profile import load_profile
from jobhunt.projects import duplicates, same_fact
from tests.helpers import ACME, BSC, PIPELINE, SECTION, TARGET, V7, bank_bytes, counted, draft_of, lead_of, make_cv, version_of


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
    assert v9["duplicates"] == [] and v9["n"] == v8["n"] + 1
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


# ---- other content words, tools or numbers are another fact; the same fact in German is the same fact --------------

@pytest.mark.parametrize("one, other", [
    ("Built data pipelines with Spark.", "Built data pipelines with Kafka and Flink."),
    ("Reduced the report runtime by 30%.", "Reduced the report runtime by 80%."),
    ("Built data pipelines with Spark for 30 customers.", "Built data pipelines with Kafka and Flink for 500 customers."),
])
def test_another_tool_or_number_is_another_fact(one, other):
    assert not same_fact(one, other)


@pytest.mark.parametrize("one, other", [
    ("Built a churn dashboard for sales with Power BI.", "Built a churn dashboard for HR with Power BI."),
    ("Automated the weekly report for the pricing team.", "Automated the weekly report for the marketing team."),
    ("Built a forecasting model for the sales department in Python.", "Built a forecasting model for the finance department in Python."),
    ("Trained a model that classifies invoices.", "Trained a model that classifies contracts."),
])
def test_another_content_word_is_another_fact(one, other):
    assert not same_fact(one, other) and not same_fact(other, one)


@pytest.mark.parametrize("one, other", [
    ("Built a churn dashboard for sales with Power BI.", "Built a churn dashboard for the sales team with Power BI."),
    ("Built an end-to-end pipeline to test data cleaning on ML models.", "Built an end-to-end pipeline that tests data cleaning on machine learning models."),
    ("Automated the weekly report for the pricing team.", "Automated weekly reports for the pricing team."),
])
def test_the_same_fact_in_other_words_is_still_found(one, other):
    assert same_fact(one, other)


@pytest.mark.parametrize("german, english", [
    ("Automatisierung der Datenanalyse für den Vertrieb mit Python.", "Automated the data analysis for sales with Python."),
    ("Entwicklung von KI-Agenten zur Automatisierung von Arbeitsabläufen.", "Developed AI agents for the automation of workflows."),
    ("Ich habe ein Dashboard für Kennzahlen im Vertrieb mit Power BI gebaut.", "Built a dashboard for sales KPIs with Power BI."),
])
def test_a_german_comment_and_an_english_bank_bullet_are_one_fact(german, english):
    assert same_fact(german, english) and same_fact(english, german)


def test_a_german_fact_about_something_else_is_not_the_english_bullet():
    assert not same_fact("Automatisierung der Datenanalyse für den Vertrieb mit Python.", "Automated the data analysis for finance with Python.")
    assert not same_fact("Entwicklung von KI-Agenten zur Automatisierung von Arbeitsabläufen.", "Built a dashboard for sales KPIs with Power BI.")


# ---- one fact twice in a CV ----------------------------------------------------------------------------------------

@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def test_a_fact_in_the_bank_under_its_own_id_is_no_duplicate_of_itself(profile):
    known = profile.with_bullets([(ACME, "Painted zebra crossings for 30 llamas.")])
    [fact] = [b for b in known.bullets.values() if b.origin == "comment"]
    fact.origin = "bank"                                   # "Add to bank" with the same words: the same id, now the bank's
    draft = {"entries": [{"entry_id": ACME, "bullets": [{"source_id": fact.id, "text": fact.text}]}]}
    assert duplicates(draft, [{"bullet_id": fact.id, "entry_id": ACME, "text": fact.text}], known) == []


def test_the_same_sentence_again_is_the_fact_already_there(profile):
    first = "Painted zebra crossings for 30 llamas."
    known = profile.with_bullets([(ACME, first)])
    [old] = [b for b in known.bullets.values() if b.origin == "comment"]
    for entry_id, text in ((BSC, first), (ACME, "Painted zebra crossings for 30 llamas"), (BSC, "painted  zebra crossings for 30 llamas.")):
        ids, accepted, refused = adopt([ProposedBullet(id="new-1", entry_id=entry_id, text=text)], known)
        assert (ids, accepted, refused) == ({"new-1": old.id}, [], []), text
    # … another wording is another proposal: the newer one may be the better one
    for text in ("Painted zebra crossings for 30 llamas in Python.", "Painted 30 zebra crossings for llamas."):
        ids, accepted, _ = adopt([ProposedBullet(id="new-1", entry_id=ACME, text=text)], known)
        assert len(accepted) == 1 and ids["new-1"] != old.id


def test_a_comment_fact_that_repeats_a_bank_bullet_of_its_entry(profile):
    from jobhunt.projects import duplicates
    entry = profile.entry(ACME)
    bank_bullet = entry.bullets[0]
    again = bank_bullet.text.rstrip(".") + "."
    known = profile.with_bullets([(ACME, "Again: " + again)])
    [fact] = [b for b in known.bullets.values() if b.origin == "comment"]
    draft = {"entries": [{"entry_id": ACME, "bullets": [{"source_id": bank_bullet.id, "text": bank_bullet.text},
                                                         {"source_id": fact.id, "text": fact.text}]}]}
    [twice] = duplicates(draft, [{"bullet_id": fact.id, "entry_id": ACME, "text": fact.text}], known)
    assert twice["kind"] == "entry" and twice["either"] is False
    assert (twice["bullet_id"], twice["project_bullet_id"]) == (fact.id, bank_bullet.id)


LLAMAS = "I have painted zebra crossings for 30 llamas"


def chain(client, deps):
    counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment=LLAMAS, language="en")
    v2 = make_cv(client, lead_id, comment="I painted zebra crossings for 30 llamas in Python", language="en", parent_version_id=v1["id"])
    return lead_id, v1, v2


def test_one_fact_twice_from_two_comments_is_said_and_one_click_keeps_one(client, deps, cv_repo):
    lead_id, v1, v2 = chain(client, deps)
    old, new = v1["outcome"]["proposed"][0], [p for p in v2["outcome"]["proposed"] if "Python" in p["text"]][0]
    assert len(v2["outcome"]["proposed"]) == 2
    [twice] = v2["duplicates"]
    assert twice["kind"] == "comment" and twice["either"] is True
    assert {twice["bullet_id"], twice["project_bullet_id"]} == {old["bullet_id"], new["bullet_id"]}
    before, spent = bank_bytes(cv_repo), deps.budget.usage()["used"]
    r = client.post(f"/api/cv-versions/{v2['id']}/duplicates/drop", json={"bullet_id": old["bullet_id"]})      # keep the newer one
    assert r.status_code == 200, r.text
    v3 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    printed = [b["text"] for e in v3["draft"]["entries"] for b in e["bullets"]]
    assert new["text"] in printed and old["text"] not in printed
    assert [p["bullet_id"] for p in v3["outcome"]["proposed"]] == [new["bullet_id"]]          # one "Add to bank"
    assert v3["duplicates"] == []
    assert deps.budget.usage()["used"] == spent and bank_bytes(cv_repo) == before
    v4 = make_cv(client, lead_id, comment="shorter summary", language="en", parent_version_id=v3["id"])
    assert [p["bullet_id"] for p in v4["outcome"]["proposed"]] == [new["bullet_id"]]          # it does not come back


def test_the_other_one_of_the_two_can_be_kept_as_well(client, deps):
    _, v1, v2 = chain(client, deps)
    old, new = v1["outcome"]["proposed"][0], [p for p in v2["outcome"]["proposed"] if "Python" in p["text"]][0]
    r = client.post(f"/api/cv-versions/{v2['id']}/duplicates/drop", json={"bullet_id": new["bullet_id"]})
    v3 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert [p["bullet_id"] for p in v3["outcome"]["proposed"]] == [old["bullet_id"]] and v3["duplicates"] == []


def test_a_bullet_that_can_not_be_taken_out_is_not_said_to_be(client, deps, cv_repo):
    """The comment's bullet as the only bullet of a degree that has no other in the bank: the drop put it back,
    stored an identical version with the note "taken out" and recorded the fact as in the bank — on every click."""
    counted(deps)
    only = "\\item Focus on \\textbf{data-driven business systems, applied AI, and digital product development}.\n"
    for tex in cv_repo.rglob("*.tex"):                        # the M.Sc. entry has no bullet of its own
        if only in tex.read_text():
            tex.write_text(tex.read_text().replace(only, ""))
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="I have painted zebra crossings for 30 llamas", language="en")
    [fact] = v1["outcome"]["proposed"]
    project = draft_of(client, lead_id, said="painted zebra crossings for 30 llamas in Python")
    assert client.post(f"/api/projects/drafts/{project['id']}/write", json=SECTION).status_code == 200
    used = client.post(f"/api/projects/drafts/{project['id']}/use", json={"version_id": v1["id"]})
    v2 = client.get(f"/api/cv-versions/{used.json()['version_id']}").json()
    assert [d["bullet_id"] for d in v2["duplicates"]] == [fact["bullet_id"]]
    assert [b["source_id"] for e in v2["draft"]["entries"] if e["entry_id"] == fact["entry_id"] for b in e["bullets"]] == [fact["bullet_id"]]
    versions = len(client.get(f"/api/leads/{lead_id}").json()["versions"])
    r = client.post(f"/api/cv-versions/{v2['id']}/duplicates/drop", json={"bullet_id": fact["bullet_id"]})
    assert r.status_code == 409 and "only one" in r.json()["error"]["message"], r.text
    assert len(client.get(f"/api/leads/{lead_id}").json()["versions"]) == versions          # no version that says "taken out"
    again = client.get(f"/api/cv-versions/{v2['id']}").json()
    assert again["outcome"]["proposed"][0]["in_bank"] is False


# ---- "New from your comment" lists a text once ---------------------------------------------------------------------

def test_new_from_your_comment_lists_a_text_once(client, deps):
    """A stored version of before: the same sentence proposed under two entries of the chain."""
    import json
    lead_id, v1, _ = chain(client, deps)
    fact = v1["outcome"]["proposed"][0]
    with deps.store._tx() as db:
        outcome = json.loads(db.execute("SELECT outcome FROM cv_versions WHERE id=?", (v1["id"],)).fetchone()["outcome"])
        outcome["proposed"].append({**outcome["proposed"][0], "bullet_id": "other-entry-" + fact["bullet_id"], "entry_id": BSC, "used": False})
        db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome), v1["id"]))
    shown = client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"]
    assert [p["text"] for p in shown] == [fact["text"]] and shown[0]["bullet_id"] == fact["bullet_id"] and shown[0]["used"] is True


def test_one_text_listed_once_keeps_that_it_is_in_the_bank(client, deps):
    import json
    counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="I have painted zebra crossings for 30 llamas", language="en")
    fact = v1["outcome"]["proposed"][0]
    bank_id = next(b["source_id"] for e in v1["draft"]["entries"] for b in e["bullets"] if b["source_id"] != fact["bullet_id"])
    with deps.store._tx() as db:
        outcome = json.loads(db.execute("SELECT outcome FROM cv_versions WHERE id=?", (v1["id"],)).fetchone()["outcome"])
        outcome["proposed"].append({**outcome["proposed"][0], "bullet_id": "other-" + fact["bullet_id"], "added_as": bank_id, "used": False})
        db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome), v1["id"]))
    [shown] = client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"]
    assert shown["in_bank"] is True
