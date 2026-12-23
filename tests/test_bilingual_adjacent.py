"""S10, pure: a translated phrase stands together. "Prozessmanagement ≈ process management"
is covered only where the CV says the two words next to each other, in that order — not when "process" is in
one bullet and "management" in another."""
import pytest

from jobhunt.analysis import keyword_coverage
from jobhunt.bilingual import match
from jobhunt.profile import load_profile
from jobhunt.words import WordSet, text_words


def how(keyword: str, text: str):
    return match(keyword, WordSet(text_words(text), [text]))


@pytest.mark.parametrize("cv", [
    "Process management for HR.", "Introduced process-management tooling.", "Lean Process Management in two teams.",
    "process/management", "Responsible for\nprocess management and reporting."])
def test_the_two_words_next_to_each_other_are_a_translation(cv):
    assert how("Prozessmanagement", cv) == ("translation", "process management")


@pytest.mark.parametrize("cv", [
    "Improved the release process.\nProject management for three teams.",          # two bullets
    "Improved the release process. Management of stakeholders.",                   # two sentences
    "Process optimisation and project management.",                                # one bullet, other words between
    "Management of the ordering process.",                                         # the other order
    "Documented every process, management included.",                              # a comma between
    "Process\nmanagement",                                                         # a skill list: two items on two lines
])
def test_the_two_words_apart_are_not(cv):
    assert how("Prozessmanagement", cv) == (None, None)


def test_other_pairs_follow_the_same_rule():
    assert how("Datenanalyse", "Data analysis with Python.") == ("translation", "data analysis")
    assert how("Datenanalyse", "Analysis of sensor data.") == (None, None)
    assert how("KI-Agenten", "Built AI agents for support.") == ("translation", "ai agents")
    assert how("KI-Agenten", "AI-driven tools for travel agents.") == (None, None)
    assert how("Softwareentwicklung", "Software development in a team of five.") == ("translation", "software development")
    assert how("Softwareentwicklung", "Development of internal software.") == (None, None)


def test_a_german_phrase_for_an_english_keyword_stands_together_too():
    assert how("AI agents", "Entwicklung von KI-Agenten für den Support.") == ("translation", "ki agents")   # "Agenten" as a word form
    assert how("AI agents", "KI im Einsatz; Agenten für Reisen.") == (None, None)


def test_one_word_translations_and_keywords_as_written_are_as_before():
    assert how("Automatisierung", "Workflow automation.") == ("translation", "automation")
    assert how("Qualitätssicherung", "Quality assurance of exports.") == ("translation", "quality assurance")
    assert how("quality assurance", "Qualitätssicherung der Exporte.") == ("translation", "qualitätssicherung")
    assert how("quality assurance", "Sicherung der Qualität.")[0] == "translation"          # a compound by its parts, as for German word forms
    # a keyword that is in the CV in its own language keeps the rule every keyword has: its words, anywhere
    assert how("process management", "Management of the ordering process.") == ("exact", None)


def test_a_word_set_without_its_text_keeps_the_old_rule():
    """Callers that only have words (no order) are not broken: all words of the phrase, anywhere."""
    assert match("Prozessmanagement", WordSet(text_words("Management of the process."))) == ("translation", "process management")


def test_same_input_same_answer():
    assert [how("Prozessmanagement", "Process management.") for _ in range(3)] == [("translation", "process management")] * 3


def test_coverage_does_not_call_a_phrase_covered_whose_words_come_from_two_bullets(cv_repo):
    profile = load_profile(cv_repo, "hybrid")
    apart = "Improved the release process.\nProject management for three teams."
    together = "Process management for three teams."
    status = lambda cv: keyword_coverage(["Prozessmanagement"], cv, profile)["items"][0]
    assert status(together) == {"keyword": "Prozessmanagement", "status": "in_cv", "translation": "process management"}
    assert status(apart)["status"] != "in_cv"
