"""The independent review of iteration 17 — each verified finding with the reviewer's own inputs, red first."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobhunt.cv.commentfacts import NotYourText, hint, refusal, sentences, tickable, ticked
from jobhunt.profile import load_profile
from jobhunt.today import Twins

ENTRY = "projects-helpdesk-triage-agent"
JS = Path(__file__).parent.parent / "jobhunt" / "web" / "js"


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def clean(text) -> list[str]:
    """The pieces a user could tick without any warning: tickable and without a hint."""
    return [p["text"] for p in tickable(text) if p["tickable"] and not p["hint"]]


# ---- 1: a "not" is never dropped from beside the sentence it denies ------------------------------------------------

@pytest.mark.parametrize("text", [
    "Not that I built the Kafka pipeline.", "Nicht, dass ich Kafka benutzt habe.", "In no case, I used Kafka.", "Not, I used Kafka at Acme.",
])
def test_a_denial_stays_with_what_it_denies(text):
    assert clean(text) == [], tickable(text)


@pytest.mark.parametrize("text", ["I built the Kafka pipeline. Not.", "I built the Kafka pipeline! Not!", "Ich habe Kafka benutzt. Nein.",
                                  "Ich habe Kafka benutzt. Nicht."])
def test_a_denial_of_its_own_is_a_row_the_user_sees(text):
    rows = tickable(text)
    assert len(rows) == 2 and rows[1]["tickable"] is False, rows


# ---- 2: "that I …" is cut off only from an instruction to add it ---------------------------------------------------------

@pytest.mark.parametrize("text", [
    "It is not true that I built the Kafka pipeline with Spark.", "I never said that I built the Kafka pipeline.",
    "I can't say that I built the Kafka pipeline.", "It is false that we used Kafka.",
    "Es stimmt nicht, dass ich die Kafka Pipeline gebaut habe.", "The plan is that I build a Kafka pipeline.",
    "Der Plan ist, dass ich Kafka lerne.", "The posting requires that I know Kubernetes and Terraform.",
])
def test_a_that_clause_stays_with_the_clause_that_denies_or_plans_it(text, profile):
    assert clean(text) == [], tickable(text)
    assert len(sentences(text)) == 1


def test_add_that_still_hands_the_statement_over():
    assert sentences("please add that I built a dashboard at Flavity") == ["I built a dashboard at Flavity"]
    assert sentences("erwähne, dass ich ein Dashboard gebaut habe") == ["ich ein Dashboard gebaut habe"]


# ---- 3: a hard line break does not cut the "not" off ---------------------------------------------------------------------

@pytest.mark.parametrize("text", ["I did not\nbuild the Kafka pipeline.", "I have never\nbuilt a Kafka pipeline.", "Ich habe nie\nmit Kafka gearbeitet."])
def test_a_line_that_ends_in_not_goes_on_in_the_next_line(text):
    assert clean(text) == [] and len(sentences(text)) == 1, tickable(text)
    piece, = tickable(text)
    assert " ".join(text[piece["start"]:piece["end"]].split()) == piece["text"]


# ---- 4: the user's part and another person's, in more words ---------------------------------------------------------------

@pytest.mark.parametrize("text, mine", [
    ("I built the API with FastAPI, Tom the frontend in React.", "I built the API with FastAPI"),
    ("I built the API and Tom the React frontend.", "I built the API"),
    ("I built the API and Tom also built the React frontend.", "I built the API"),
    ("I built the API and Tom then built the React frontend.", "I built the API"),
    ("Ich habe die API gebaut und Anna schrieb das Frontend in React.", "Ich habe die API gebaut"),
    ("Ich habe die API gebaut und Anna das Frontend in React.", "Ich habe die API gebaut"),
])
def test_another_persons_part_is_its_own_piece_in_more_words(text, mine, profile):
    assert clean(text) == [mine], tickable(text)
    assert refusal("Built the API and the frontend in React.", ENTRY, profile, [mine]) is not None


@pytest.mark.parametrize("text", [
    "I built the API and the React frontend was built by Tom.", "Ich habe die API gebaut und das Frontend in React wurde von Anna gebaut.",
    "I built the API and Tom's team built the React frontend.", "The Kafka pipeline was Tom's work.",
])
def test_work_by_a_named_person_is_at_least_hinted(text):
    assert clean(text) == [], tickable(text)


# ---- 5: denials and exceptions in other words -----------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "I built neither the Kafka pipeline nor the React frontend.", "Ich habe weder die API noch das Frontend gebaut.",
    "except the Kafka pipeline.", "I built nothing with Kafka.", "Ich habe nichts mit Kafka gebaut.", "Ich habe kaum Kafka benutzt.",
    "I hardly used Kafka", "I have zero experience with Kafka.", "I lack Kafka experience.",
])
def test_denials_in_other_words_are_hinted(text):
    assert hint(text) == "not"


@pytest.mark.parametrize("text", ["I was supposed to build the pipeline.", "I almost built the pipeline.", "I tried to build the pipeline.",
                                  "I am about to build the pipeline.", "I'm learning Kafka.", "Ich lerne gerade Kafka.", "Ich soll die Pipeline bauen."])
def test_more_plans_are_hinted(text):
    assert hint(text) == "plan"


# ---- 10: the tick of the user's part refuses the other person's tools — for the right reason -----------------------------

@pytest.mark.parametrize("text, mine, bullet, named", [
    ("I built the API with FastAPI and Tom built the React frontend.", "I built the API with FastAPI", "Built the React frontend for the API with FastAPI.", "React"),
    ("I helped, but Tom built the Kafka pipeline with Spark.", "I helped", "Helped build the Kafka pipeline with Spark.", "Kafka"),
    ("I led the project and Tom wrote the Terraform modules.", "I led the project", "Led the project and wrote the Terraform modules.", "Terraform"),
])
def test_the_refusal_names_the_other_persons_tool(profile, text, mine, bullet, named):
    assert mine in sentences(text)
    assert named in (refusal(bullet, ENTRY, profile, [mine]) or "")
    assert refusal(bullet, ENTRY, profile, sentences(text)) is None or named not in refusal(bullet, ENTRY, profile, sentences(text))


# ---- 8, 9: twins ---------------------------------------------------------------------------------------------------------

def lead(id, **more):
    return {"id": id, "company": "Siemens", "title": "Werkstudent (w/m/d) Softwareentwicklung", "location": "Berlin", "hidden": False, "saved": False,
            "gone": False, "scopes": ["berlin"], "application_status": None, "cv_versions": 0, "posting_facts": None, **more}


def test_the_same_title_in_another_city_is_another_job():
    munich, berlin = lead(17, company="Siemens AG", location="München", hidden=True), lead(18)
    twins = Twins([munich, berlin])
    assert twins.stands_for(berlin) and not twins.put_away(berlin)
    same = Twins([lead(3, company="Siemens AG", location="Berlin (also Düsseldorf, Hamburg)", cv_versions=7), lead(403)])
    assert not same.stands_for(lead(403)) and same.touched(lead(403))


def test_a_lead_that_is_gone_does_not_stand_for_one_that_is_listed():
    old, new = lead(1, gone=True, scopes=[]), lead(2)
    twins = Twins([old, new])
    assert twins.stands_for(new) and not twins.stands_for(old)


# ---- 12, 14: the page's rules ----------------------------------------------------------------------------------------------

def node(script: str):
    out = subprocess.run(["node", "--input-type=module", "-e", f"import * as T from '{JS / 'tickcore.js'}';\n{script}"],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


@needs_node
def test_rewording_after_an_emoji_changes_the_right_piece():
    text = "🚀 I built X. I built X with Y. I built X"
    items = tickable(text)
    assert items[-1]["text"] == "I built X"
    out = node(f"const t = {{items: {json.dumps(items)}, on: []}}; console.log(JSON.stringify(T.reword(t, t.items[2], 'I made Z', {json.dumps(text)})))")
    assert out == "🚀 I built X. I built X with Y. I made Z"


@needs_node
def test_all_of_this_is_done_says_so_when_every_row_has_a_hint():
    items = tickable("Next step is to deploy it on AWS. Tom built the frontend.")
    out = node(f"const t = {{items: {json.dumps(items)}, on: []}}; const left = T.tickAll(t, true);"
               "console.log(JSON.stringify({on: t.on, left, note: T.leftNote(t)}))")
    assert out == {"on": [], "left": 2, "note": 2}
    out = node(f"const t = {{items: {json.dumps(items)}, on: []}}; console.log(JSON.stringify(T.leftNote(t)))")
    assert out == 0                                             # nothing is said before the user asks for "all"


# ---- 18: a tick stored under the older rule is checked again when its chain is revised --------------------------------------

def test_a_stored_tick_that_is_no_piece_is_no_fact_of_a_later_revision(client, deps):
    from tests.test_api_cv import make_cv
    from tests.test_api_leads import lead_of
    lead_id = lead_of(client, "Northwind AG")["id"]
    comment = "I have painted zebra crossings for 30 llamas but not the signs."
    v1 = make_cv(client, lead_id, comment=comment, stated=["I have painted zebra crossings for 30 llamas"], language="en")
    run = deps.store.get_run(v1["run_id"])
    import sqlite3
    db = sqlite3.connect(deps.store.db_path)                   # as iteration 16 could store it: a stretch that leaves its "not" behind
    db.execute("UPDATE cv_runs SET stated = ? WHERE id = ?", (json.dumps(["I have painted zebra crossings for 30 llamas but not"]), run["id"]))
    db.commit()
    db.close()
    said = client.get(f"/api/cv-versions/{v1['id']}").json()["said"]
    assert [s["ticked"] for s in said] == [False, False]
    _, _, stated = client.app.state.runs._previous({**run, "parent_version_id": v1["id"], "comment": "", "stated": []})
    assert stated == []
