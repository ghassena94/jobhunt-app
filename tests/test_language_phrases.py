"""The ways a comment asks for a language (the list a tester typed), in both languages and any case;
what merely mentions a language asks for none; a request that names both goes to the yellow box."""
import pytest

from jobhunt.language import asked_in_comment, language_ish, resolve, unclear_request
from tests.helpers import lead_of, make_cv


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


# ---- a language asked for in other words ---------------------------------------------------------------------------

@pytest.mark.parametrize("comment, language", [
    ("write in english even though the posting is german", "en"), ("make the CV english even if the job ad is in German", "en"),
    ("Write it in English although the company is German", "en"), ("Although the posting is German, write it in English", "en"),
    ("Schreib es auf Deutsch, obwohl die Anzeige englisch ist", "de"), ("German posting, but write English", "en"),
    ("dont do german", "en"), ("don't do German please", "en"), ("do not do it in German", "en"),
    ("EN please", "en"), ("en", "en"), ("DE bitte", "de"), ("in EN", "en"), ("in DE please", "de"), ("EN version", "en"), ("DE CV", "de"),
    ("write English", "en"), ("do German", "de"), ("shorter summary. EN please", "en"),
])
def test_a_language_asked_for_in_other_words(comment, language):
    assert asked_in_comment(comment) == language, comment
    assert unclear_request(comment) is None


@pytest.mark.parametrize("comment, language", [
    ("German posting, but English please", "en"), ("although the posting is english please write german", "de"),
    ("despite the English posting I want German", None), ("trotz englischer Anzeige bitte deutsch", "de"),
    ("the cv should be english though the posting is german", "en"), ("write English", "en"), ("please write German", "de"),
    ("dont do german", "en"), ("in DE please", "de"), ("EN please", "en"), ("in EN", "en"),
])
def test_a_concession_without_a_comma_does_not_swallow_the_request(comment, language):
    assert asked_in_comment(comment) == language, comment


def test_a_concession_about_the_posting_decides_nothing_by_itself():
    assert resolve("auto", comment="even though the posting is german", posting_language="de").reason == "posting"


@pytest.mark.parametrize("comment, language", [
    ("ohne Foto auf Deutsch", "de"), ("without summary in German", "de"), ("not too long and in German", "de"),
    ("no changes except: in German", "de"), ("don't forget to write it in German", "de"), ("don't hesitate to use German", "de"),
    ("no problem to write it in German", "de"), ("there is no reason not to write it in German", "de"),
    ("I am not German", None), ("I'm not German, so mention my work permit", None), ("My last employer was not German", None),
])
def test_a_negation_elsewhere_in_the_clause_refuses_no_language(comment, language):
    assert asked_in_comment(comment) == language, comment


def test_why_not_in_german_does_not_choose_english():
    for comment in ("Why not in German?", "why is it not in German?"):
        assert asked_in_comment(comment) != "en"
        assert resolve("auto", comment=comment, posting_language="de").language == "de"


@pytest.mark.parametrize("comment", [
    "dont write it in german", "I dont want it in German", "skip the German version", "German? no, English",
    "don't write it in German", "do not write it in german", "not in German please", "no German version", "bitte nicht auf Deutsch",
    "kein deutscher Lebenslauf", "never in German", "I do not want a German CV", "please avoid a German CV", "not German",
    "make it English, not German", "instead of German, use English", "English please, but keep German job titles", "in English pls",
    "in english plz", "English, not German", "use English instead of German", "rather than German, make it English",
    "auf Englisch, nicht auf Deutsch", "English version, not the German version",
])
def test_a_refused_german_is_english(comment):
    assert asked_in_comment(comment) == "en", comment
    assert unclear_request(comment) is None, comment
    assert resolve("auto", comment=comment, posting_language="de").language == "en"


@pytest.mark.parametrize("comment", ["dont write it in english", "not in English, please", "Deutsch, nicht Englisch", "skip the English version",
                                     "make it German, not English", "English? nein, Deutsch"])
def test_a_refused_english_is_german(comment):
    assert asked_in_comment(comment) == "de", comment
    assert resolve("auto", comment=comment, posting_language="en").language == "de"


# ---- what asks for no language -------------------------------------------------------------------------------------

@pytest.mark.parametrize("comment", [
    "I can write German", "I write English documentation every day", "we do German tax reports", "de facto standard tools",
    "en route to a data role", "Emphasize the dbt work en detail", "mention the de-duplication job",
    "even though the posting is German I have no German certificate",
])
def test_what_asks_for_no_language(comment):
    assert asked_in_comment(comment) is None, comment


@pytest.mark.parametrize("comment", [
    "emphasize German, please", "add German please", "add German, please", "mention German, please", "my languages: German please",
    "emphasise that I learned German, please", "add: tutored German please", "German, please add it to languages",
    "tutoring English, please emphasize", "The role needs English please emphasize it", "put English please under languages",
    "use German for the dates", "use English for the tool names", "language: German, English", "the working language is English",
    "working language: English", "Team language is English", "the posting language is German", "I have it in German already",
    "insert into German market experience", "I moved into German SAP consulting", "translate my German job title into English",
    "the cv should mention German and English", "add German and English to the languages section of the cv",
    "list German and English in the CV", "write German/English under languages", "make the languages line: German and English",
])
def test_a_mention_of_a_language_is_neither_a_request_nor_unclear(comment):
    assert asked_in_comment(comment) is None and unclear_request(comment) is None, comment


def test_a_mention_does_not_decide_the_language_of_a_cv():
    assert resolve("auto", comment="the working language is English", posting_language="de").reason == "posting"
    assert resolve("auto", comment="add German, please", posting_language="en").language == "en"


@pytest.mark.parametrize("comment", [
    "I moved to DE in 2020", "I interned in DE.", "Kunden in DE", "Standort in DE", "I also write German", "I had to write German",
    "Customers write German", "I often do German", "I never write German", "They write English", "The team will write English",
    "Students do English",
])
def test_a_statement_about_a_language_asks_for_none(comment):
    assert asked_in_comment(comment) is None, comment


@pytest.mark.parametrize("comment", ["I speak no German", "not fluent in German", "my German is not good", "I have no English certificate",
                                     "the posting is not in German", "do not mention my German level"])
def test_a_denial_about_a_language_skill_asks_for_nothing(comment):
    assert asked_in_comment(comment) is None, comment


# ---- a language request the app could not read is said, never silently ignored -------------------------------------

@pytest.mark.parametrize("comment, language, mentions", [
    ("german is fine", "en", True), ("the posting is German", "en", True), ("change language", "en", True), ("other language please", "de", True),
    ("language should match the posting", "en", True), ("bitte übersetzen", "en", True), ("translate it", "de", True),
    ("german is fine", "de", False),                                     # the CV is in the language it mentions: nothing to say
    ("Emphasize my German skills", "en", False), ("I speak German C1", "en", False), ("add German to my languages", "en", False),
    ("the working language is English", "de", False), ("I know several programming languages", "en", False),
    ("shorter summary please", "en", False), ("write in english even though the posting is german", "en", False), ("", "en", False),
])
def test_a_comment_that_talks_about_the_language_without_a_request_the_app_reads(comment, language, mentions):
    assert bool(language_ish(comment, language)) is mentions, comment


@pytest.mark.parametrize("comment", [
    "I do German tutoring", "emphasize that I do German customer support", "focus on the german market", "I built a translation tool",
])
def test_a_fact_that_names_a_language_is_no_unread_language_request(comment):
    assert language_ish(comment, "en") is None, comment


def test_what_is_still_said_as_unread():
    for comment in ("german is fine", "change language", "bitte übersetzen", "the posting is German"):
        assert language_ish(comment, "en"), comment


def test_a_language_the_app_could_not_read_is_said_on_the_cv(client, deps):
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id, comment="shorter summary. german is fine")
    assert version["language"] == "en"
    [undone] = [n for n in version["outcome"]["not_done"] if n["kind"] == "language"]
    assert undone["request"] == "german is fine" and "English" in undone["reason"] and "DE" in undone["how_to_fix"]
    # the button decides: nothing is left open
    chosen = make_cv(client, lead_id, comment="german is fine", language="de")
    assert chosen["language"] == "de" and [n for n in chosen["outcome"]["not_done"] if n["kind"] == "language"] == []
    asked = make_cv(client, lead_id, comment="write in english even though the posting is german")
    assert asked["language"] == "en" and asked["outcome"]["language"]["reason"] == "comment" and asked["outcome"]["not_done"] == []
