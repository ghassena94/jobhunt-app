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


# ---- R3-5: a contact person nobody named ------------------------------------------------------------

def test_a_contact_person_the_posting_does_not_name_is_not_greeted(profile):
    result = letter(profile, OPENING, AGENTS, greeting="Dear Ms. Schneider,")
    assert result.text.startswith("Dear Hiring Team,\n\n")
    assert [(f.rule, f.where, f.excerpt, f.action) for f in result.findings] == [("contact", "greeting", "Schneider", "removed")]


def test_a_contact_person_of_the_posting_is_greeted(profile):
    result = letter(profile, OPENING, AGENTS, greeting="Dear Ms. Schneider,",
                    posting="Questions? Ask Anna Schneider, our recruiter.")
    assert result.text.startswith("Dear Ms. Schneider,") and result.findings == []
    german = letter(profile, OPENING, AGENTS, greeting="Sehr geehrte Frau Dr. Schneider,", language="de",
                    posting="Ihre Ansprechpartnerin: Dr. Anna Schneider")
    assert german.text.startswith("Sehr geehrte Frau Dr. Schneider,") and german.findings == []


@pytest.mark.parametrize("greeting", ["Dear Globex team,", "Dear Hiring Team,", "Hello Globex GmbH team,",
                                      "Sehr geehrte Damen und Herren,", "Guten Tag,", "Liebes Globex-Team,",
                                      "Dear Sir or Madam,", "To whom it may concern,"])
def test_a_greeting_without_a_person_is_kept(profile, greeting):
    assert letter(profile, OPENING, AGENTS, greeting=greeting).text.startswith(greeting)


def test_a_follow_up_never_greets_a_person(profile):
    mail, _ = write_follow_up(LEAD, date(2026, 11, 2), profile, "en", FakeProvider({"follow_up": {
        "language": "en", "subject": "Application as Working Student DevOps", "greeting": "Dear Mr. Weber,",
        "paragraphs": ["I applied on 2 November 2026."], "closing": "Kind regards,\nAlex Example"}}))
    assert mail.text.startswith("Dear Hiring Team,") and [f.rule for f in mail.findings] == ["contact"]


def test_a_person_the_comment_names_is_greeted(profile):
    result = letter(profile, OPENING, AGENTS, greeting="Dear Ms Weber,", comment="address it to Ms Weber")
    assert result.text.startswith("Dear Ms Weber,") and result.findings == []
