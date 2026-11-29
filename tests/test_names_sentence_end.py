"""Found in the real German run of iteration 8 (VERIFICATION §11): the summary "… Bachelorarbeit zum Benchmarking
von Datenqualitäts-Tools. Praktische Erfahrung mit …" got the warning "“Praktische” looks like a name" — the
run of capitalised words after "von" went on past the full stop into the next sentence. With strict names
on, a true summary would have been reverted."""
import pytest

from jobhunt.cv.guard import check_text, named
from jobhunt.profile import load_profile


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


@pytest.mark.parametrize("text, language, wrong", [
    ("Bachelorarbeit zum Benchmarking von Datenqualitäts-Tools. Praktische Erfahrung mit Datenanalyse.", "de", "Praktische"),
    ("Ich arbeite bei Initech. Dort habe ich ein Modul entwickelt.", "de", "Dort"),
    ("Agenten für Supportteams! Stark darin, Anforderungen zu übersetzen.", "de", "Stark"),
    ("I built agents for Initech. Strong at translating requirements.", "en", "Strong"),
    ("Worked at Acme Motors? Yes, since 2024.", "en", "Yes"),
])
def test_a_name_does_not_run_past_the_end_of_a_sentence(text, language, wrong):
    assert wrong not in named(text, language)


def test_names_before_the_full_stop_and_names_with_dots_are_still_found():
    assert named("Ich arbeite bei Initech. Dort habe ich ein Modul entwickelt.", "de") == ["Initech"]
    assert named("I worked for Globex Inc. Systems in Berlin.", "en")[:1] == ["Globex"]
    assert named("A talk with Ms. Weber and Dr. Jane Doe.", "en") == ["Weber", "Jane", "Doe"] or \
        set(named("A talk with Ms. Weber and Dr. Jane Doe.", "en")) >= {"Weber"}
    assert "Example" in named("I worked for J. Example Consulting GmbH.", "en")


def test_the_real_summary_has_no_name_finding(profile):
    summary = ("Masterstudent Informatik an der Example University mit B.Sc. und Bachelorarbeit zum Benchmarking von "
               "Datenvalidierungs-Tools. Praktische Erfahrung mit Workflow-Automatisierung. Stark darin, Anforderungen zu übersetzen.")
    for strict in (False, True):
        found = check_text(summary, profile, "summary", language="de", strict_names=strict)
        assert [f.excerpt for f in found if f.rule == "new-capitalised"] == []


def test_the_first_part_of_a_hyphenated_compound_is_an_ordinary_noun():
    from jobhunt.cv.guard import ordinary_german_noun
    assert all(ordinary_german_noun(w) for w in ("Datenvalidierungs", "Qualitäts", "Sicherheits", "Automatisierungs", "Integrations"))
    assert not any(ordinary_german_noun(w) for w in ("Globex", "Siemens", "Telekom", "Bosch"))


def test_what_one_does_beim_is_no_company(profile):
    """ "beim Aufbau einer Web-App" — "beim" stands before a company ("beim Kunden") and before an activity."""
    text = "Leitung eines studentischen Teams beim Aufbau einer Web-App, beim Umstieg auf React und beim Entwurf der Datenbank."
    found = check_text(text, profile, "paragraph 1", language="de")
    assert [f.excerpt for f in found if f.rule == "new-capitalised"] == []
    assert "Globex" in [f.excerpt for f in check_text("Ich war beim Globex tätig.", profile, "p", language="de") if f.rule == "new-capitalised"]
