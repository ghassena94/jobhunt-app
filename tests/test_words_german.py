"""T53 — S10, pure: German word forms and compounds in keyword matching (`words`), and what keyword
coverage and the ATS check make of them. No dictionary, no model: the same input gives the same answer."""
import pytest

from jobhunt.analysis import keyword_coverage
from jobhunt.cv.ats import read_back
from jobhunt.profile import load_profile
from jobhunt.words import WordSet, german_stem, keyword_words, text_words


def match(keyword: str, text: str) -> str | None:
    return WordSet(text_words(text)).match(keyword_words(keyword))


@pytest.mark.parametrize("a, b", [
    ("Automatisierung", "automatisiert"), ("Automatisierung", "automatisieren"), ("Automatisierungen", "automatisierte"),
    ("Analyse", "analysieren"), ("Optimierung", "optimiert"), ("Entwicklung", "entwickeln"),
    ("Qualität", "Qualitäten"), ("Schnittstelle", "Schnittstellen"), ("Prozess", "Prozesse"), ("Lösung", "Lösungen"),
])
def test_two_forms_of_one_german_word_have_one_stem(a, b):
    assert german_stem(a) == german_stem(b)


@pytest.mark.parametrize("a, b", [("Entwicklung", "Entwurf"), ("Java", "JavaScript"), ("Daten", "Datum"),
                                   ("Beratung", "Bewertung"), ("Python", "Pythagoras"), ("Test", "Text")])
def test_different_words_keep_different_stems(a, b):
    assert german_stem(a) != german_stem(b)


def test_a_keyword_in_the_text_as_it_stands_is_exact_and_another_form_is_form():
    text = "Support-Workflows mit KI-Agenten automatisiert; Python und SQL."
    assert match("Python", text) == "exact" and match("Workflows", text) == "exact"
    assert match("Automatisierung", text) == "form"
    assert match("Automation", text) is None and match("Kubernetes", text) is None
    assert match("Workflow-Automatisierung", text) == "form"               # every word, one of them by its form
    assert match("Kubernetes-Automatisierung", text) is None
    assert match("Agent", text) == "form" and match("Agenten", "ein Agent") == "form"


def test_a_compound_is_covered_by_its_parts_and_only_by_all_of_them():
    text = "Verantwortlich für die Sicherung der Qualität von Daten und die Analyse der Prozesse."
    assert match("Qualitätssicherung", text) == "form"                      # linking -s-
    assert match("Datenanalyse", text) == "form" and match("Prozessanalyse", text) == "form"
    assert match("Datenqualität", text) == "form"
    assert match("Qualitätsmanagement", text) is None                       # "Management" is nowhere
    assert match("Datenbank", text) is None


def test_short_parts_do_not_make_a_compound():
    assert match("JavaScript", "Java and shell script") is None
    assert match("TypeScript", "type hints, a script") is None
    assert match("Java", "JavaScript") is None


def test_matching_is_deterministic():
    text = "Sicherung der Qualität; Prozesse automatisiert"
    answers = {(match("Qualitätssicherung", text), match("Automatisierung", text), match("Prozess", text)) for _ in range(20)}
    assert answers == {("form", "form", "form")}


# ---- keyword coverage ---------------------------------------------------------------------------------

def test_coverage_says_when_a_keyword_is_in_the_cv_or_the_bank_only_in_another_form(cv_repo):
    profile = load_profile(cv_repo, "technical")
    cv = "Support-Workflows mit KI-Agenten automatisiert. Python, Docker."
    result = keyword_coverage(["Python", "Automatisierung", "Kubernetes", "Agent"], cv, profile)
    assert result["items"] == [{"keyword": "Python", "status": "in_cv"},
                               {"keyword": "Automatisierung", "status": "in_cv", "form": True},
                               {"keyword": "Kubernetes", "status": "not_in_bank"},
                               {"keyword": "Agent", "status": "in_cv", "form": True}]
    assert (result["in_cv"], result["in_bank_not_in_cv"], result["not_in_bank"]) == (3, 0, 1)
    assert keyword_coverage(["Agenten"], "", profile)["items"] == [
        {"keyword": "Agenten", "status": "in_bank_not_in_cv", "form": True}]              # the bank says "agents"


# ---- the ATS check --------------------------------------------------------------------------------------

TEX = r"""\documentclass{resume}
\name{Alex Example}
\begin{document}
\begin{rSection}{Berufserfahrung}
\begin{rSubsection}{Acme}{2024}{Werkstudent}{Berlin}
\item Support-Workflows mit KI-Agenten automatisiert und die Sicherung der Qualität übernommen.
\end{rSubsection}
\end{rSection}
\end{document}
"""
READ = "Alex Example\nBerufserfahrung\nAcme 2024\nWerkstudent Berlin\nSupport-Workflows mit KI-Agenten automatisiert und die Sicherung der Qualität übernommen.\n"


def test_the_ats_check_tells_a_word_form_from_the_word_itself():
    report = read_back(READ, TEX, keywords=["Workflows", "Automatisierung", "Qualitätssicherung", "Kubernetes"])
    assert {k.keyword: k.status for k in report.keywords} == {
        "Workflows": "found", "Automatisierung": "word_form", "Qualitätssicherung": "word_form", "Kubernetes": "not_in_cv"}
    assert report.ok and not [f for f in report.findings if f.rule == "keywords"]       # a word form is no error


def test_a_word_form_that_the_pdf_garbles_is_unreadable():
    garbled = READ.replace("automatisiert", "au toma�tisiert")
    report = read_back(garbled, TEX, keywords=["Automatisierung"])
    assert [k.status for k in report.keywords] == ["unreadable"]
