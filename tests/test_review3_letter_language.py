"""Independent review 3 — one application, one language.

A letter typed by hand was stored as English whatever it said, and an edit never changed the stored
language: a German text got "29 November 2026", "Application for …" and `…_Cover_Letter_….pdf`.
A comment that only mentions a language ("I am fluent in German") was read as "write it in German"."""
import pytest

from jobhunt.language import asked_in_comment
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER

GERMAN = ("Sehr geehrte Damen und Herren,\n\nmit großem Interesse habe ich Ihre Ausschreibung gelesen und bewerbe mich "
          "hiermit um die Stelle. In meiner Tätigkeit als Werkstudent habe ich Agenten entwickelt, die wiederkehrende "
          "Aufgaben im Support übernehmen, und ich möchte diese Erfahrung bei Ihnen einbringen. Über eine Einladung zu "
          "einem Gespräch würde ich mich sehr freuen.\n\nMit freundlichen Grüßen\nAlex Example")
ENGLISH = ("Dear Hiring Team,\n\nI am applying for the position because the work on agents for support teams is what I "
           "have been doing for the last two years, and I would like to bring this experience to your team. I would be "
           "glad to tell you more about it in a conversation with you.\n\nKind regards,\nAlex Example")


def test_a_letter_typed_in_german_is_a_german_letter(client):
    lead = lead_of(client, MUELLER)
    doc = client.put(f"/api/leads/{lead['id']}/cover-letter", json={"text": GERMAN}).json()["cover_letter"]
    assert doc["language"] == "de"
    pdf = client.post(f"/api/leads/{lead['id']}/cover-letter/pdf").json()["cover_letter"]["pdf"]
    assert "_Anschreiben_" in pdf["filename"]
    assert client.get(f"/api/leads/{lead['id']}").json()["upload"]["letter"] == pdf["filename"]


def test_an_edit_into_the_other_language_changes_the_letters_language(client):
    lead = lead_of(client, MUELLER)
    made = client.post(f"/api/leads/{lead['id']}/cover-letter", json={"language": "en"}).json()["cover_letter"]
    assert made["language"] == "en"
    doc = client.put(f"/api/leads/{lead['id']}/cover-letter", json={"text": GERMAN}).json()["cover_letter"]
    assert doc["language"] == "de"
    doc = client.put(f"/api/leads/{lead['id']}/cover-letter", json={"text": doc["text"] + "\n"}).json()["cover_letter"]
    assert doc["language"] == "de"
    assert client.put(f"/api/leads/{lead['id']}/cover-letter", json={"text": ENGLISH}).json()["cover_letter"]["language"] == "en"


def test_a_short_edit_keeps_the_language_the_letter_has(client):
    lead = lead_of(client, MUELLER)
    client.post(f"/api/leads/{lead['id']}/cover-letter", json={"language": "de"})
    doc = client.put(f"/api/leads/{lead['id']}/cover-letter", json={"text": "Hallo,\n\nkurz.\n\nAlex"}).json()["cover_letter"]
    assert doc["language"] == "de"


@pytest.mark.parametrize("comment", [
    "mention that I am fluent in German", "I studied in German universities", "my thesis was written in English",
    "Erwähne, dass ich fließend in Englisch kommuniziere",      # ("not in German please" asks for English since T128)
    "I speak C1 in German and English", "I worked in English-speaking teams",
])
def test_a_comment_that_mentions_a_language_does_not_ask_for_it(comment):
    assert asked_in_comment(comment) is None, comment


@pytest.mark.parametrize("comment,language", [
    ("in German please", "de"), ("bitte auf Deutsch", "de"), ("write it in English", "en"), ("German CV please", "de"),
    ("please write it in English", "en"), ("auf Englisch, und kürzer", "en"), ("Anschreiben auf Deutsch", "de"),
    ("mention that I am fluent in German. Write the letter in English", "en"), ("translate to German", "de"),
])
def test_a_comment_that_asks_for_a_language_still_does(comment, language):
    assert asked_in_comment(comment) == language, comment
