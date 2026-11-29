"""T58 — S10, pure: a German posting keyword against an English CV (and the other way round). A small
fixed table, no model: the same input gives the same answer. The fact-guard never sees the table."""
from pathlib import Path

import pytest

import jobhunt.cv.guard as guard
from jobhunt.analysis import bank_coverage, keyword_coverage
from jobhunt.bilingual import PAIRS, match, translations
from jobhunt.cv.ats import read_back
from jobhunt.profile import load_profile
from jobhunt.words import WordSet, text_words

from .test_ats import CLEAN, TEX

ENGLISH_CV = ("Built AI agents and workflow automation. Data analytics with Python. Process management for HR. "
              "B.Sc. in Information Systems. REST API integrations, quality assurance, software development.")
GERMAN_CV = ("Automatisierte Arbeitsabläufe mit KI-Agenten. Datenanalyse mit Python. Studium der Wirtschaftsinformatik. "
             "Schnittstellen zu ERP-Systemen, Qualitätssicherung.")


def how(keyword: str, text: str):
    return match(keyword, WordSet(text_words(text)))


@pytest.mark.parametrize("german, english", [
    ("Automatisierung", "automation"), ("Datenanalyse", "data analytics"), ("Prozessmanagement", "process management"),
    ("Wirtschaftsinformatik", "information systems"), ("KI", "ai"), ("Schnittstelle", "api"),
    ("Qualitätssicherung", "quality assurance"), ("Softwareentwicklung", "software development"),
    ("KI-Agenten", "ai agents"), ("Schnittstellen", "api"), ("Automatisierungen", "automation"),
])
def test_a_german_keyword_is_found_in_an_english_cv_as_a_translation(german, english):
    assert how(german, ENGLISH_CV) == ("translation", english)


@pytest.mark.parametrize("english, german", [
    ("automation", "automatisierung"), ("data analysis", "datenanalyse"), ("information systems", "wirtschaftsinformatik"),
    ("AI", "ki"), ("API", "schnittstelle"), ("workflows", "arbeitsabläufe"), ("quality assurance", "qualitätssicherung"),
])
def test_an_english_keyword_is_found_in_a_german_cv_as_a_translation(english, german):
    assert how(english, GERMAN_CV) == ("translation", german)


def test_a_compound_of_two_table_words_is_translated_by_its_parts():
    assert how("Datenqualität", "Improved data quality of nightly exports.") == ("translation", "data quality")
    assert how("Prozessautomatisierung", "Process automation with Odoo.") == ("translation", "process automation")
    assert "data quality" in translations("Datenqualität")


def test_a_keyword_that_is_there_as_it_stands_is_no_translation():
    assert how("automation", ENGLISH_CV) == ("exact", None)
    assert how("Datenanalyse", GERMAN_CV) == ("exact", None)
    assert how("Automatisierung", GERMAN_CV) == ("form", None)            # "Automatisierte": T53, not a translation


def test_what_the_table_does_not_know_stays_missing():
    assert how("Lagerverwaltung", ENGLISH_CV) == (None, None)
    assert how("Kubernetes", ENGLISH_CV) == (None, None)
    assert how("Automatisierung", "Wrote Python scripts.") == (None, None)
    assert translations("Kubernetes") == [] and translations("") == []


def test_a_translation_needs_all_its_words():
    assert how("Prozessmanagement", "Project management.") == (None, None)
    assert how("Prozessmanagement", "Managed the process.") == (None, None)
    assert how("Datenanalyse", "Analysis of requirements.") == (None, None)


def test_the_table_is_fixed_and_the_answer_is_always_the_same():
    assert len(PAIRS) == len({german.casefold() for german, _ in PAIRS}) >= 60
    assert all(english and all(e == e.strip() and e for e in english) for _, english in PAIRS)
    assert [translations("Datenanalyse") for _ in range(3)] == [translations("Datenanalyse")] * 3
    assert translations("Datenanalyse")[0] == "data analysis"


def test_the_fact_guard_does_not_know_the_table():
    source = Path(guard.__file__).read_text(encoding="utf-8")
    assert "bilingual" not in source
    import jobhunt.letters, jobhunt.pack, jobhunt.cv.pipeline, jobhunt.cv.draft
    for module in (jobhunt.letters, jobhunt.pack, jobhunt.cv.pipeline, jobhunt.cv.draft):
        assert "bilingual" not in Path(module.__file__).read_text(encoding="utf-8")


# ---- keyword coverage ---------------------------------------------------------------------------------

@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def test_coverage_counts_a_translation_as_covered_and_says_which_phrase(profile):
    cv = "Built AI agents with Claude Code to automate repetitive support workflows. Workflow automation in production."
    coverage = keyword_coverage(["Automatisierung", "KI-Agenten", "Datenanalyse", "Lagerverwaltung", "Python"], cv, profile)
    assert coverage["items"] == [
        {"keyword": "Automatisierung", "status": "in_cv", "translation": "automation"},
        {"keyword": "KI-Agenten", "status": "in_cv", "translation": "ai agents"},
        {"keyword": "Datenanalyse", "status": "in_bank_not_in_cv", "translation": "data analytics"},
        {"keyword": "Lagerverwaltung", "status": "not_in_bank"},
        {"keyword": "Python", "status": "in_bank_not_in_cv"},
    ]
    assert (coverage["in_cv"], coverage["in_bank_not_in_cv"], coverage["not_in_bank"]) == (2, 2, 1)


def test_coverage_of_exact_and_word_form_matches_is_unchanged(profile):
    coverage = keyword_coverage(["Python", "automation", "Docker"], "Python and automation.", profile)
    assert coverage["items"] == [{"keyword": "Python", "status": "in_cv"}, {"keyword": "automation", "status": "in_cv"},
                                 {"keyword": "Docker", "status": "in_bank_not_in_cv"}]


def test_bank_coverage_before_any_cv(profile):
    items = bank_coverage(["Automatisierung", "Lagerverwaltung"], profile)["items"]
    assert items == [{"keyword": "Automatisierung", "status": "in_bank", "translation": "automation"},
                     {"keyword": "Lagerverwaltung", "status": "not_in_bank"}]


# ---- the ATS check --------------------------------------------------------------------------------------

def test_the_ats_check_says_translation_and_which_phrase():
    report = read_back(CLEAN, TEX, ["quality assurance", "German", "Qualitätssicherung", "Kubernetes"])
    assert [(k.keyword, k.status, k.via) for k in report.keywords] == [
        ("quality assurance", "translation", "qualitätssicherung"), ("German", "translation", "deutsch"),
        ("Qualitätssicherung", "found", ""), ("Kubernetes", "not_in_cv", "")]
    assert report.ok and report.findings == []


def test_a_translation_that_the_pdf_garbled_is_unreadable():
    garbled = CLEAN.replace("Qualitäts-\nsicherung", "Qualitäts-\nsi\ufffderung")
    report = read_back(garbled, TEX, ["quality assurance"])
    assert [(k.keyword, k.status) for k in report.keywords] == [("quality assurance", "unreadable")]
