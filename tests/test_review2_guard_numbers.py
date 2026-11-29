"""Independent review 2 — a number written as a word (or hidden behind an underscore) passed the
fact-guard and reached a stored CV. S6 (`guard.check`)."""
import pytest

from jobhunt.cv.guard import check
from jobhunt.profile import load_profile
from tests.test_guard_normalise import reword
from tests.test_profile import ACME, INITECH



@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def draft(profile):
    return profile.base_draft.model_copy(deep=True)


def errors(report, where) -> list[tuple[str, str]]:
    return sorted((f.rule, f.excerpt.casefold()) for f in report.findings if f.where == where and f.severity == "error")


# ---- numbers written as words ---------------------------------------------------------------------

@pytest.mark.parametrize("text, excerpts", [
    ("Built AI agents with **Claude Code**, reducing manual effort by ninety percent and saving twenty hours a week.",
     ["ninety", "twenty"]),
    ("Built AI agents with **Claude Code** over five years, reducing manual effort by **50%**.", ["five"]),
    ("Built AI agents with **Claude Code** for a dozen teams, doubling throughput and reducing manual effort by **50%**.",
     ["doubling", "dozen"]),
    ("Built AI agents with **Claude Code** for hundreds of users, a tenfold gain, reducing manual effort by **50%**.",
     ["hundreds", "tenfold"]),
    ("Built AI agents with **Claude Code**, reducing manual effort by **50%** and tickets by ¾.", ["¾"]),
])
def test_a_number_written_as_a_word_that_the_source_bullet_does_not_have_is_an_error(profile, draft, text, excerpts):
    where = reword(draft, ACME, 0, text)
    assert errors(check(draft, profile), where) == [("number", e) for e in excerpts]


@pytest.mark.parametrize("text, excerpts", [
    ("KI-Agenten mit **Claude Code** entwickelt und zwanzig Mitarbeiter unterstützt, Aufwand um **50%** reduziert.", ["zwanzig"]),
    ("KI-Agenten mit **Claude Code** entwickelt, Durchsatz verdoppelt und Aufwand um **50%** reduziert.", ["verdoppelt"]),
    ("KI-Agenten mit **Claude Code** entwickelt, fünfundzwanzig Abläufe automatisiert, Aufwand um **50%** reduziert.",
     ["fünfundzwanzig"]),
])
def test_german_number_words_are_checked_too(profile, draft, text, excerpts):
    draft.language = "de"
    where = reword(draft, ACME, 0, text)
    assert errors(check(draft, profile), where) == [("number", e) for e in excerpts]


def test_a_number_word_for_a_number_of_the_source_bullet_is_clean(profile, draft):
    # the source says 50% and "Odoo 16 to Odoo 18"
    half = reword(draft, ACME, 0, "Built AI agents with **Claude Code**, cutting manual effort in half.")
    de = reword(draft, INITECH, 1, "Supported the migration from **Odoo sixteen to Odoo eighteen**, standardizing ERP processes.")
    report = check(draft, profile)
    assert errors(report, half) == [] and errors(report, de) == []


def test_a_number_word_in_the_summary_must_be_a_number_of_the_bank(profile, draft):
    draft.summary = "Computer Science Master student with ten years of experience and a team of twelve."
    assert errors(check(draft, profile), "summary") == [("number", "ten"), ("number", "twelve")]


def test_a_number_behind_an_underscore_is_still_a_number(profile, draft):
    where = reword(draft, ACME, 0, "Built AI agents with **Claude Code**, reducing manual effort by _90%.")
    assert errors(check(draft, profile), where) == [("number", "90%")]
