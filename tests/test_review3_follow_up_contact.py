"""A follow-up e-mail: what the AI writes stays, the day of the application is printed the way the language writes
it, and a subject that names a person nobody named falls back to the plain one."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_follow_up
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student Data Engineering", label="Data", location="Berlin")
APPLIED = date(2026, 11, 2)
ASK = "I applied for the position and would like to ask about the status."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def follow_up(profile, *paragraphs, subject="Application as Working Student Data Engineering", language="en"):
    mail, _ = write_follow_up(LEAD, APPLIED, profile, language, FakeProvider({"follow_up": {
        "language": language, "subject": subject, "greeting": "Dear Hiring Team,", "paragraphs": list(paragraphs),
        "closing": "Kind regards,\nAlex Example"}}))
    return mail


@pytest.mark.parametrize("language,claim", [
    ("en", "Following our interview on 2.11. I wanted to ask about the next steps."),
    ("en", "As discussed on the phone, I am still very interested."),
    ("en", "After 2 interviews I am still interested in the position."),
    ("en", "I applied 2 weeks ago and have not heard back."),
    ("en", "Thank you for the interview last week."),
    ("en", "We spoke briefly at the career fair."),
    ("de", "Wie telefonisch besprochen, bin ich weiterhin interessiert."),
    ("de", "Nach unserem Gespräch möchte ich mich nach dem Stand erkundigen."),
    ("de", "Vielen Dank für das Gespräch in der letzten Woche."),
])
def test_a_sentence_about_earlier_contact_stays(profile, language, claim):
    mail = follow_up(profile, ASK, claim, language=language)
    assert ASK in mail.text and not any(f.action == "removed" for f in mail.findings)


@pytest.mark.parametrize("language,sentence", [
    ("en", "I applied for the position on 2 November 2026."),
    ("en", "I applied on November 2nd, 2026 and am still interested."),
    ("en", "I sent my application on 2026-11-02."),
    ("en", "I would be glad to tell you more in an interview."),
    ("de", "Ich habe mich am 02.11.2026 beworben."),
    ("de", "Ich habe mich am 2. November bei Ihnen beworben."),
    ("de", "Über ein persönliches Gespräch würde ich mich freuen."),
])
def test_the_day_of_the_application_and_a_wish_stay(profile, language, sentence):
    mail = follow_up(profile, sentence, language=language)
    # the sentence stays — a day written "2026-11-02" is printed the way the language writes it
    assert sentence.replace("2026-11-02", "2 November 2026") in mail.text and mail.findings == []


def test_a_subject_names_no_person(profile):
    mail = follow_up(profile, ASK, subject="Application — as discussed with Mr. Schmidt")
    assert mail.subject == "Application as Working Student Data Engineering — follow-up"
    assert {f.where for f in mail.findings} == {"subject"}
