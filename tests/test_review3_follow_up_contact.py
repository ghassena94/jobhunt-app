"""Independent review 3 — a follow-up e-mail (and a letter) must not invent an interview, a call or an
earlier exchange, and the day of the application is a date, not a free number: its "2" let "after 2
interviews" and "2 weeks ago" pass, and a subject could name a person nobody named."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter, write_follow_up
from jobhunt.pack import write_form_answers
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
        "closing": "Kind regards,\nAlex Example"}}), today=date(2026, 11, 29))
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
def test_an_invented_contact_or_count_costs_the_sentence(profile, language, claim):
    mail = follow_up(profile, ASK, claim, language=language)
    assert claim not in mail.text and ASK in mail.text
    assert any(f.action == "removed" for f in mail.findings)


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
    # T181: the sentence stays — a day written "2026-11-02" is printed the way the language writes it
    assert sentence.replace("2026-11-02", "2 November 2026") in mail.text and mail.findings == []


def test_a_subject_names_no_person(profile):
    mail = follow_up(profile, ASK, subject="Application — as discussed with Mr. Schmidt")
    assert mail.subject == "Application as Working Student Data Engineering — follow-up"
    assert {f.where for f in mail.findings} == {"subject"}


def letter(profile, sentence, comment=""):
    answer = {"language": "en", "greeting": "Dear Globex team,", "closing": "Kind regards,\nAlex Example",
              "paragraphs": ["I am applying for the position.", sentence]}
    return write_cover_letter(LEAD, "We hire.", profile, comment, "en", FakeProvider({"cover_letter": answer}), stated=[comment] if comment else ())[0]


def test_a_letter_does_not_invent_a_call_but_may_repeat_the_comment(profile):
    claim = "As discussed on the phone, I am sending you my application."
    assert claim not in letter(profile, claim).text
    assert claim in letter(profile, claim, comment="I spoke to their recruiter on the phone last week").text


def test_an_answer_does_not_invent_a_call_either(profile):
    answers, _ = write_form_answers(LEAD, None, profile, [], "", "en", FakeProvider({"form_answers": {
        "language": "en", "answers": ["As discussed with your recruiter, I would like to join. I build agents.", "", ""]}}))
    assert answers.answers[0].answer == "I build agents."
