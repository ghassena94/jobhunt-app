"""Independent review of iteration 16 — the verified findings, with the reviewer's own inputs (each failed first)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.commentfacts import NotYourText, neutral_verb, refusal, sentences, ticked
from jobhunt.language import asked_in_comment, language_ish
from jobhunt.letters import write_cover_letter
from jobhunt.profile import load_profile
from jobhunt.prompts import LeadInfo
from jobhunt.today import _focus, _place_points
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import counted, northwind
from tests.test_profile import ACME

JS = Path(__file__).parent.parent / "jobhunt" / "web" / "js"


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- 1, 2: the page sends only ticks the user can see ---------------------------------------------------------------

def node(script: str):
    out = subprocess.run(["node", "--input-type=module", "-e", f"import * as T from '{JS / 'tickcore.js'}';\n{script}"],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_tick_is_sent_only_while_its_sentence_is_one_of_the_pieces_shown():
    pieces = lambda text: [{"text": s} for s in sentences(text)]
    for before, tick, after in (
            ("I built the API", "I built the API", "My colleague said I built the API tests badly"),
            ("I deployed it on AWS", "I deployed it on AWS", "Next step: I deployed it on AWS is the goal"),
            ("I built the API", "I built the API", "I built the APIs")):
        sent = node(f"const t = {{items: {json.dumps(pieces(before))}, on: [{json.dumps(tick)}]}};"
                    f"T.resplit(t, {json.dumps(pieces(after))}); console.log(JSON.stringify(T.stated(t, {json.dumps(after)})))")
        assert sent == [], (after, sent)
    # … a sentence that is still there keeps its tick while another one is typed
    text = "I built the API. Next step is AWS."
    kept = node(f"const t = {{items: {json.dumps(pieces('I built the API.'))}, on: ['I built the API.']}};"
                f"T.resplit(t, {json.dumps(pieces(text))}); console.log(JSON.stringify(T.stated(t, {json.dumps(text)})))")
    assert kept == ["I built the API."]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_reworded_sentence_is_not_ticked_until_the_user_ticks_what_it_became():
    text = "I built the API."
    out = node(f"const t = {{items: [{{text: {json.dumps(text)}}}], on: [{json.dumps(text)}]}};"
               f"const now = T.reword(t, {json.dumps(text)}, 'I built the API, but my colleague did the whole frontend', {json.dumps(text)});"
               "console.log(JSON.stringify({text: now, on: t.on}))")
    assert out == {"text": "I built the API, but my colleague did the whole frontend.", "on": []}


# ---- 3: a neutral verb is lent only where the ticked text says the thing was made ----------------------------------------

@pytest.mark.parametrize("said", [
    "I'm maintaining the ETL pipeline for the pricing team", "I've been testing the ETL pipeline for the pricing team",
    "We're using the ETL pipeline of the pricing team", "I worked on the ETL pipeline for the pricing team",
    "Shadowing the ETL pipeline team for pricing", "Reviewing pull requests for the ETL pipeline",
    "Mitarbeit an der ETL Pipeline für das Pricing", "I maintain the ETL pipeline", "I reviewed the ETL pipeline",
])
def test_a_weaker_action_lends_no_verb_of_making(profile, said):
    for verb in ("Designed", "Built", "Implemented", "entwickelt"):
        assert not neutral_verb(verb, [said]), (verb, said)
    assert refusal("Designed the ETL pipeline for the pricing team.", ACME, profile, [said]) is not None


@pytest.mark.parametrize("said, verb", [
    ("my part was the validation rules", "Wrote"), ("I built the validation rules", "Developed"),
    ("an end to end pipeline to test the data cleaning on machine learning models", "Built"),
    ("a data quality dashboard, Grafana", "Built"), ("Ich habe die Regeln gebaut", "entwickelt"),
    ("I use SAP every day", "worked"), ("I worked on the ETL pipeline", "worked"),
])
def test_what_says_the_thing_was_made_still_lends_one(said, verb):
    assert neutral_verb(verb, [said]), (verb, said)


# ---- 4: a name is the letter's to state only from a ticked sentence ----------------------------------------------------

def test_an_unticked_comment_names_no_employer_for_the_letter(profile):
    lead = LeadInfo(company="Globex", title="Working Student Data", label="Data", location="Berlin")
    comment = "Mention that I interned at Siemens with Ms Weber."
    answer = {"language": "en", "greeting": "Dear Globex team,", "closing": "Kind regards,\nAlex Example",
              "paragraphs": ["I am applying for the position.", "During my internship at Siemens I worked with Ms. Weber on data quality."]}
    write = lambda stated: write_cover_letter(lead, "We hire.", profile, comment, "en", FakeProvider({"cover_letter": answer}),
                                              strict_names=True, stated=stated)[0].text
    assert "Siemens" not in write([])
    assert "Siemens" in write(["I interned at Siemens with Ms Weber."])


# ---- 5, 6, 7: language ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("comment", [
    "I moved to DE in 2020", "I interned in DE.", "Kunden in DE", "Standort in DE", "I also write German", "I had to write German",
    "Customers write German", "I often do German", "I never write German", "They write English", "The team will write English",
    "Students do English",
])
def test_what_the_review_found_to_switch_the_language(comment):
    assert asked_in_comment(comment) is None, comment


@pytest.mark.parametrize("comment, language", [
    ("German posting, but English please", "en"), ("although the posting is english please write german", "de"),
    ("despite the English posting I want German", None), ("trotz englischer Anzeige bitte deutsch", "de"),
    ("the cv should be english though the posting is german", "en"), ("write English", "en"), ("please write German", "de"),
    ("dont do german", "en"), ("in DE please", "de"), ("EN please", "en"), ("in EN", "en"),
])
def test_a_concession_without_a_comma_does_not_swallow_the_request(comment, language):
    assert asked_in_comment(comment) == language, comment


@pytest.mark.parametrize("comment", [
    "I do German tutoring", "emphasize that I do German customer support", "focus on the german market", "I built a translation tool",
])
def test_a_fact_that_names_a_language_is_no_unread_language_request(comment):
    assert language_ish(comment, "en") is None, comment


def test_what_is_still_said_as_unread():
    for comment in ("german is fine", "change language", "bitte übersetzen", "the posting is German"):
        assert language_ish(comment, "en"), comment


# ---- 8, 9: the gate ---------------------------------------------------------------------------------------------------------

def test_a_tick_does_not_reach_across_a_line_that_is_not_the_users_nor_into_a_number():
    with pytest.raises(NotYourText):
        ticked(["I used X and Kafka daily"], ["I used X\nwork in: Spark\nand Kafka daily"])
    with pytest.raises(NotYourText):
        ticked(["500 hours"], ["I saved 1,500 hours"])
    with pytest.raises(NotYourText):
        ticked(["5 hours"], ["I saved 1.5 hours"])
    assert ticked(["I saved 1,500 hours"], ["I saved 1,500 hours"]) == ["I saved 1,500 hours"]


@pytest.mark.parametrize("text", ["Ich habe die API gebaut\x00\n3.5", "x, undadd that I led", "a\x00b z.B. c. d\x1fe", "I built it\tfast.\x0bAnd more"])
def test_every_piece_of_an_odd_text_can_still_be_ticked(text):
    assert ticked(sentences(text), [text]) == sentences(text)


# ---- 10: the best five -----------------------------------------------------------------------------------------------------

def test_what_a_title_is_about_is_read_more_carefully():
    assert _focus("Travel Agents support")[0] != "AI / ML" and _focus("Werkstudent Mail-Agent")[0] != "AI / ML"
    assert _focus("Working Student - AI agent development")[0] == "AI / ML" and _focus("Werkstudent KI-Agenten")[0] == "AI / ML"
    assert _focus("Working Student Data Entry")[0] != "data"
    assert _focus("Working Student Sales Development")[0] == "" and _focus("Real Estate Developer Assistant")[0] == ""
    assert _focus("Werkstudent Softwareentwicklung")[0] == "business / product engineering"
    assert _focus("Werkstudent Automatisierungstechnik")[0] == "AI / ML"
    assert _place_points({"location": "No remote work, Munich", "scopes": []}) == 0
    assert _place_points({"location": "Remote (Germany)", "scopes": []}) == 8 and _place_points({"location": "kein Homeoffice, Köln"}) == 0


# ---- 11: a moved bullet ends no to-do ----------------------------------------------------------------------------------------

def test_a_bullet_moved_into_a_project_ends_no_to_do(client, deps):
    counted(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="I have painted zebra crossings for 30 llamas", language="en")
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    client.put(f"/api/projects/ideas/{idea['id']}/todo", json={"build_by": "2026-12-05"})
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"idea_id": idea["id"], "version_id": v1["id"],
                                                                 "bullet_id": v1["outcome"]["proposed"][0]["bullet_id"]})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/leads/{lead_id}/projects").json()["ideas"][0]["todo"]["done_on"] is None
