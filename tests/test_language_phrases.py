"""T120 — the ways a comment asks for a language (the independent tester's list), in both languages and any case;
what merely mentions a language asks for none; a request that names both goes to the yellow box."""
import pytest

from jobhunt.language import asked_in_comment, unclear_request
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of


@pytest.mark.parametrize("comment, language", [
    ("make it English", "en"), ("Make it german", "de"), ("make the cv german", "de"), ("make this CV English please", "en"),
    ("in english please", "en"), ("IN ENGLISH PLEASE", "en"), ("auf Deutsch bitte", "de"), ("AUF DEUTSCH BITTE", "de"),
    ("German version", "de"), ("german version please", "de"), ("Englische Version bitte", "en"), ("deutsche Fassung", "de"),
    ("write it in German", "de"), ("Write the CV in german.", "de"), ("schreib es auf Englisch", "en"), ("bitte auf Englisch", "en"),
    ("English please", "en"), ("english, please", "en"), ("Deutsch bitte", "de"), ("bitte Deutsch", "de"), ("German pls", "de"),
    ("translate it into German", "de"), ("translate to English", "en"), ("switch to German", "de"), ("übersetze es ins Deutsche", "de"),
    ("use German", "de"), ("I prefer English", "en"), ("language: German", "de"), ("Sprache: Englisch", "en"),
    ("the language should be German", "de"), ("change the language to English", "en"), ("English", "en"), ("Deutsch!", "de"),
    ("shorter summary. make it English. thesis first", "en"), ("emphasize SAP and make it German", "de"),
])
def test_a_comment_that_asks_for_a_language(comment, language):
    assert asked_in_comment(comment) == language and unclear_request(comment) is None


@pytest.mark.parametrize("comment", [
    "English (C1)", "German (native), English (C1)", "German company", "they are a German company", "my German is B2",
    "emphasize my German skills", "I speak English and German", "the German market", "English-speaking team",
    "worked for a German startup", "use the english posting keywords", "use German keywords", "I prefer German companies",
    "mention my English certificate", "German and English are in my skills", "language skills: German and English",
    "make it shorter", "translate nothing", "English teacher for two years",
])
def test_a_comment_that_mentions_a_language_asks_for_none(comment):
    assert asked_in_comment(comment) is None and unclear_request(comment) is None


@pytest.mark.parametrize("comment", [
    "German or English?", "in English or German, whatever fits", "make it English and German", "auf Deutsch oder Englisch",
    "English version. German version", "in german please. no, make it english",
])
def test_a_request_that_names_both_languages_is_unclear(comment):
    assert asked_in_comment(comment) is None
    assert unclear_request(comment)


def test_an_unclear_language_request_is_in_the_yellow_box(client):
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id, comment="in English or German, whatever fits")
    [undone] = [n for n in version["outcome"]["not_done"] if n["kind"] == "language"]
    assert undone["source"] == "app" and "English or German" in undone["request"]
    assert "English" in undone["reason"] and "EN" in undone["how_to_fix"] and "DE" in undone["how_to_fix"]
    clear = make_cv(client, lead_id, comment="in German please")
    assert clear["language"] == "de" and not [n for n in clear["outcome"]["not_done"] if n["kind"] == "language"]
    chosen = make_cv(client, lead_id, comment="German or English?", language="de")
    assert not [n for n in chosen["outcome"]["not_done"] if n["kind"] == "language"]      # the button decided
