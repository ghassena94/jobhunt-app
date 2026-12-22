"""The closing of a letter is a closing line and the candidate's name; a further line ("Senior Data Engineer
at Acme Motors", "formerly at Siemens", "Dr.") is replaced by the plain closing."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter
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
