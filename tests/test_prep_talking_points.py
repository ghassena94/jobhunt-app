"""Interview prep: `talking_points` is advice about the candidate, kept as the AI wrote it."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.prep import interview_prep
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student DevOps (Kubernetes)", label="DevOps")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def ask(profile, *talking_points):
    answer = {"questions": [{"question": f"Question {n}?", "why": "They use Kubernetes with 300 engineers.", "bullet_ids": [],
                             "talking_points": text} for n, text in enumerate(talking_points, 1)],
              "questions_to_ask": ["How many of your 300 engineers are on call?"],
              "gaps": [{"topic": "Kubernetes", "how_to_prepare": "Read up on pods; you have 0 years with it."}]}
    return interview_prep(LEAD, "We run Kubernetes.", profile, FakeProvider({"interview_prep": answer}))[0]


def test_talking_points_are_kept_as_written(profile):
    sheet = ask(profile, "Mention the 7 years you worked with Kubernetes as a senior engineer.")
    assert sheet.questions[0].talking_points.startswith("Mention the 7 years")
    assert "unverified" not in sheet.questions[0].model_dump()


def test_the_ai_is_asked_for_the_four_fields(profile):
    provider = FakeProvider()
    interview_prep(LEAD, None, profile, provider)
    question = provider.requests[0].schema["properties"]["questions"]["items"]["properties"]
    assert set(question) == {"question", "why", "bullet_ids", "talking_points"}
