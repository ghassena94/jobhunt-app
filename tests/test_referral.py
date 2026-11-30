"""T77 — a referral nobody stated (REVIEW I3-10): "Your colleague Anna Weber recommended this position to me",
"auf Empfehlung von Herrn Müller" are an exchange that has taken place, like a call or an interview."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import earlier_contact, write_cover_letter
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student Data Engineering", label="Data", location="Berlin")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


@pytest.mark.parametrize("sentence", [
    "Your colleague Anna Weber recommended this position to me.",
    "I was referred by Thomas Müller from your data team.",
    "I am applying on the recommendation of Ms. Weber.",
    "Anna Weber suggested that I apply for this role.",
    "I was recommended to you by Thomas Müller.",
    "Auf Empfehlung von Herrn Müller bewerbe ich mich bei Ihnen.",
    "Ihre Kollegin Anna Weber hat mir die Stelle empfohlen.",
    "Die Stelle wurde mir von Thomas Müller empfohlen.",
    "Durch die Empfehlung eines Mitarbeiters bin ich auf Ihr Unternehmen gestoßen.",
])
def test_a_referral_is_an_exchange_nobody_stated(sentence):
    assert [f.rule for f in earlier_contact(sentence, "paragraph 1")] == ["contact"]


@pytest.mark.parametrize("sentence", [
    "I can recommend process changes on the basis of data.",
    "My plugin recommends tasks to automate.",
    "I would be glad to provide references.",
    "The posting suggests that you value clear communication.",
    "Ich empfehle mich für diese Aufgabe durch meine Erfahrung mit Odoo.",
    "Ich habe Empfehlungen für die Automatisierung von Abläufen erarbeitet.",
    "Mein Plugin empfiehlt Aufgaben, die sich automatisieren lassen.",
    "Ihre Stellenanzeige hat mich auf Ihr Unternehmen aufmerksam gemacht.",
    "I came across your posting on LinkedIn.",
    # true sentences that the first version of the rule took for a referral — and what it therefore does not see:
    # "a former colleague encouraged me to apply", "Thomas Müller hat mich auf die Stelle aufmerksam gemacht"
    "My results at Flavora encouraged me to apply for a role with more client contact.",
    "The thesis pointed me to data quality as a field.",
])
def test_recommending_something_is_no_referral(sentence):
    assert earlier_contact(sentence, "paragraph 1") == []


def test_the_users_comment_may_state_the_referral():
    said = "Your colleague Anna Weber recommended this position to me."
    assert earlier_contact(said, "paragraph 1", ("Anna Weber from their data team recommended me",)) == []
    assert earlier_contact("Auf Empfehlung von Herrn Müller bewerbe ich mich.", "p", ("Empfehlung von Herrn Müller erwähnen",)) == []


def test_the_letter_loses_the_invented_referral_and_keeps_the_rest(profile):
    answer = {"language": "en", "greeting": "Dear Hiring Team,",
              "paragraphs": ["I am applying for the Working Student Data Engineering position at Globex GmbH. "
                             "Your colleague Anna Weber recommended this position to me."],
              "closing": "Kind regards,\nAlex Example"}
    letter, _ = write_cover_letter(LEAD, None, profile, "", "en", FakeProvider({"cover_letter": answer}), today=date(2026, 11, 29))
    assert "Anna Weber" not in letter.text and "I am applying" in letter.text
    assert [(f.rule, f.action) for f in letter.findings if f.rule == "contact"] == [("contact", "removed")]
    kept, _ = write_cover_letter(LEAD, None, profile, "Anna Weber recommended the job to me", "en",
                                 FakeProvider({"cover_letter": answer}), today=date(2026, 11, 29),
                                 stated=["Anna Weber recommended the job to me"])
    assert "Anna Weber recommended this position to me." in kept.text
