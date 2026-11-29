"""Independent review 3 — two places the fact check did not read.

The closing of a letter is a closing line and the candidate's name; a further line ("Senior Data Engineer
at Acme Motors", "formerly at Siemens", "Dr.") was kept when no single word of it was an error.
The prep sheet checked `talking_points` only; a gap's `how_to_prepare` ("what related experience to offer
from the bank instead") speaks about the candidate too. `why` stays the employer's (review 3, T57)."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter
from jobhunt.prep import interview_prep, with_bullets
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student Data Engineering", label="Data", location="Berlin")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def closing_of(profile, closing, language="en"):
    answer = {"language": language, "greeting": "Dear Globex team,", "closing": closing,
              "paragraphs": ["I am applying for the position."]}
    letter, _ = write_cover_letter(LEAD, "We hire.", profile, "", language, FakeProvider({"cover_letter": answer}))
    return letter.text.split("\n\n")[-1], letter.findings


@pytest.mark.parametrize("closing", [
    "Kind regards,\nDr. Alex Example",
    "Kind regards,\nAlex Example\nData Engineer at Acme Motors",
    "Kind regards,\nAlex Example\nformerly at Siemens",
    "Kind regards,\nAlex Example, Head of Data",
    "Kind regards,\nAlex Example\nP.S. Your colleague Anna Weber recommended me.",
    "Kind regards from your next data engineer who already knows your CTO well,\nAlex Example",
])
def test_a_closing_is_a_closing_line_and_the_name(profile, closing):
    text, findings = closing_of(profile, closing)
    assert text == "Kind regards,\nAlex Example"
    # one finding, or two since T77: the P.S. with the invented referral is also a `contact` finding
    assert findings and {(f.where, f.action) for f in findings} == {("closing", "removed")}


@pytest.mark.parametrize("language,closing", [
    ("en", "Kind regards,\nAlex Example"), ("en", "Best,\nALEX EXAMPLE"), ("en", "Yours sincerely,\nAlex Example"),
    ("en", "Best regards,"), ("de", "Mit freundlichen Grüßen\nAlex Example"), ("de", "Viele Grüße aus Berlin\nAlex Example"),
])
def test_an_ordinary_closing_stays(profile, language, closing):
    text, findings = closing_of(profile, closing, language)
    assert text == closing and findings == []


def test_the_gaps_of_a_prep_sheet_are_checked(profile):
    sheet, _ = interview_prep(LEAD, "We want Kubernetes and Python.", profile, FakeProvider({"interview_prep": {
        "questions": [{"question": "How do you work in a team?", "why": "Because you led 20 engineers as a senior developer.",
                       "bullet_ids": [], "talking_points": "Say you have used Python."}],
        "questions_to_ask": ["How is the team set up?"],
        "gaps": [{"topic": "Kubernetes", "how_to_prepare": "Mention your 8 years of Kubernetes at Siemens as a Senior Engineer."},
                 {"topic": "Airflow", "how_to_prepare": "Read the Airflow tutorial and offer your Python scripts for nightly "
                                                        "data exports instead."}]}}))
    assert {"8", "Senior"} <= set(sheet.gaps[0].unverified) and "Kubernetes" not in sheet.gaps[0].unverified
    assert sheet.gaps[1].unverified == []
    assert with_bullets(sheet.model_dump(), profile)["gaps"][0]["unverified"] == sheet.gaps[0].unverified
