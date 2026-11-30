"""Review 3 (T57) — can an invented fact reach a cover letter, a form answer or a follow-up e-mail?

`guard.check_text` had the `number` rule for digits and the `term` rule; the CV's rules for numbers
written as words and for titles of rank (review 2) were never applied to free text, and every word of
the job title was allowed anywhere — also in "I have used Kubernetes in production"."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import check_letter, write_cover_letter, write_follow_up
from jobhunt.pack import write_form_answers
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student DevOps (Kubernetes, Terraform)", label="DevOps",
                location="Berlin")
OPENING = "I am applying for the Working Student DevOps (Kubernetes, Terraform) position at Globex GmbH."
AGENTS = ("At Acme Motors I built AI agents with Claude Code that automate repetitive support workflows and "
          "reduced manual effort by 50%.")
MOTIVE = "I would like to bring this experience to your team."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def letter(profile, *paragraphs, greeting="Dear Globex team,", comment="", posting="We are hiring a working student.",
           lead=LEAD, language="en"):
    answer = {"language": language, "greeting": greeting, "paragraphs": list(paragraphs), "closing": "Kind regards,\nAlex Example"}
    result, _ = write_cover_letter(lead, posting, profile, comment, language, FakeProvider({"cover_letter": answer}), stated=[comment] if comment else ())
    return result


def rules(result):
    return [(f.rule, f.severity, f.excerpt, f.action) for f in result.findings]


# ---- R3-1: a number written as a word ---------------------------------------------------------------

@pytest.mark.parametrize("claim,excerpt", [
    ("I bring ten years of experience in software development.", "ten"),
    ("My automations doubled the throughput of the support team.", "doubled"),
    ("I have supported a dozen teams with internal tooling.", "dozen"),
    ("My scripts saved the company thousands of hours.", "thousands"),
])
def test_a_number_written_as_a_word_costs_the_sentence(profile, claim, excerpt):
    result = letter(profile, OPENING, f"{AGENTS} {claim}", MOTIVE)
    assert claim not in result.text and AGENTS in result.text
    assert ("number", "error", excerpt, "removed") in rules(result)


def test_a_number_word_the_bank_states_in_digits_stays(profile):
    result = letter(profile, OPENING, "At Acme Motors my agents cut manual effort in half.",
                    "At Initech GmbH my Odoo module reduced manual data entry by ninety percent.")
    assert result.findings == [] and "in half" in result.text and "ninety percent" in result.text


def test_number_words_in_german_and_in_an_answer_and_in_a_follow_up(profile):
    answers, _ = write_form_answers(LEAD, None, profile, [], "", "de", FakeProvider({"form_answers": {
        "language": "de", "answers": ["Ich habe zwanzig Mitarbeiter geschult.", "", ""]}}))
    assert answers.answers[0].answer == "" and [(f.rule, f.excerpt) for f in answers.findings] == [("number", "zwanzig")]
    mail, _ = write_follow_up(LEAD, date(2026, 11, 2), profile, "en", FakeProvider({"follow_up": {
        "language": "en", "subject": "Application as Working Student DevOps", "greeting": "Dear Globex team,",
        "paragraphs": ["I applied on 2 November 2026.", "In seven years I have tripled every metric."],
        "closing": "Kind regards,\nAlex Example"}}))
    assert "seven years" not in mail.text and "I applied on 2 November 2026." in mail.text


def test_an_edited_letter_is_told_and_nothing_is_removed(profile):
    found = check_letter("I bring ten years of experience.", profile, LEAD)
    assert [(f.rule, f.excerpt, f.action) for f in found] == [("number", "ten", "flagged")]


def test_check_text_keeps_its_old_answers(profile):
    assert check_text("I built AI agents with Claude Code and cut manual effort by 50%.", profile, "letter") == []
