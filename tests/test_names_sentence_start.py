"""Found by reading letter-language.png (iteration 7): "Bei Initech GmbH: …" got the finding "“Bei” looks like a
name" — the first word of a sentence is capitalised, and the company-suffix rule took it into the name. With
"Strict: treat new company names as errors" on, a true sentence about a real employer was removed."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check_text, named
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter
from jobhunt.profile import load_profile


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


@pytest.mark.parametrize("sentence, language, word, company", [
    ("Bei Initech GmbH habe ich ein Odoo-Modul entwickelt.", "de", "Bei", "Initech"),
    ("Mit Initech GmbH habe ich drei Abteilungen betreut.", "de", "Mit", "Initech"),
    ("Die Initech GmbH ist ein Softwarehaus.", "de", "Die", "Initech"),
    ("Seit 2023 arbeite ich. Für Initech GmbH war das neu.", "de", "Für", "Initech"),
    ("Ihre Siemens AG kenne ich aus dem Studium.", "de", "Ihre", "Siemens"),
    ("Während meiner Zeit war Unsere Initech GmbH klein.", "de", "Unsere", "Initech"),
    ("At Initech GmbH I engineered a custom module.", "en", "At", "Initech"),
    ("For Initech GmbH I built the module.", "en", "For", "Initech"),
    ("With Initech GmbH I learned to deliver.", "en", "With", "Initech"),
    ("The Globex Group was a client.", "en", "The", "Globex"),
])
def test_the_first_word_of_a_sentence_is_not_part_of_a_company_name(sentence, language, word, company):
    found = named(sentence, language)
    assert word not in found and company in found


def test_a_name_that_starts_a_sentence_is_still_a_name():
    assert named("Globex GmbH was my first employer.", "en") == ["Globex"]
    assert named("Siemens AG ist ein Konzern.", "de") == ["Siemens"]


def test_a_true_german_sentence_about_an_employer_of_the_bank_has_no_finding_and_survives_strict_mode(profile):
    sentence = "Bei Initech GmbH habe ich ein Odoo-Modul von der Konzeption bis zum Deployment entwickelt."
    assert check_text(sentence, profile, "letter", language="de", strict_names=True) == []
    answer = {"language": "de", "greeting": "Sehr geehrte Damen und Herren,", "paragraphs": [sentence],
              "closing": "Mit freundlichen Grüßen\nAlex Example"}
    lead = LeadInfo(company="Siemens AG", title="Werkstudent Data Quality Management (w/m/d)")
    result, _ = write_cover_letter(lead, "Wir suchen.", profile, "", "de", FakeProvider({"cover_letter": answer}), strict_names=True)
    assert sentence in result.text and result.findings == []
    # an employer nobody named is still found in the same place
    assert [f.excerpt for f in check_text("Bei Globex GmbH habe ich gearbeitet.", profile, "letter", language="de")] == ["Globex"]
