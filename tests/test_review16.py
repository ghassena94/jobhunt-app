"""Independent review of iteration 16 — the verified findings, with the reviewer's own inputs (each failed first)."""
import pytest

from jobhunt.cv.commentfacts import neutral_verb
from jobhunt.language import asked_in_comment, language_ish
from jobhunt.profile import load_profile
from jobhunt.today import _focus, _place_points
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import counted, northwind


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- 3: a neutral verb is lent only where the text says the thing was made ----------------------------------------

@pytest.mark.parametrize("said", [
    "I'm maintaining the ETL pipeline for the pricing team", "I've been testing the ETL pipeline for the pricing team",
    "We're using the ETL pipeline of the pricing team", "I worked on the ETL pipeline for the pricing team",
    "Shadowing the ETL pipeline team for pricing", "Reviewing pull requests for the ETL pipeline",
    "Mitarbeit an der ETL Pipeline für das Pricing", "I maintain the ETL pipeline", "I reviewed the ETL pipeline",
])
def test_a_weaker_action_lends_no_verb_of_making(profile, said):
    for verb in ("Designed", "Built", "Implemented", "entwickelt"):
        assert not neutral_verb(verb, [said]), (verb, said)


@pytest.mark.parametrize("said, verb", [
    ("my part was the validation rules", "Wrote"), ("I built the validation rules", "Developed"),
    ("an end to end pipeline to test the data cleaning on machine learning models", "Built"),
    ("a data quality dashboard, Grafana", "Built"), ("Ich habe die Regeln gebaut", "entwickelt"),
    ("I use SAP every day", "worked"), ("I worked on the ETL pipeline", "worked"),
])
def test_what_says_the_thing_was_made_still_lends_one(said, verb):
    assert neutral_verb(verb, [said]), (verb, said)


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
