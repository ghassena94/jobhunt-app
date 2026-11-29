"""Review 3 (T57) — interview prep: `talking_points` is AI text about the candidate that nothing checked.
"Mention your 7 years with Kubernetes" is advice the user may repeat in the interview. It is advice, so
nothing is removed: what the Bank does not state is listed with the question (`unverified`)."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.prep import interview_prep
from jobhunt.profile import load_profile
from tests.conftest import make_client, make_deps
from tests.test_api_leads import lead_of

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


def test_what_the_bank_does_not_state_is_listed_with_the_question(profile):
    sheet = ask(profile, "Mention the 7 years you worked with Kubernetes as a senior engineer.",
                "Start with the support workflow you automated with Claude Code and the 50% less manual effort.")
    assert sheet.questions[0].unverified == ["7", "Kubernetes", "senior"]
    assert sheet.questions[0].talking_points.startswith("Mention the 7 years")        # advice: nothing is removed
    assert sheet.questions[1].unverified == []


def test_only_the_talking_points_are_about_the_candidate(profile):
    sheet = ask(profile, "Explain how your Docker work compares to Kubernetes, which is new to you.")
    assert sheet.questions[0].unverified == []           # naming the job's technology is no claim
    assert sheet.gaps[0].topic == "Kubernetes" and sheet.questions_to_ask          # the employer's facts are not checked


def test_the_ai_is_not_asked_for_the_new_field(profile):
    provider = FakeProvider()
    interview_prep(LEAD, None, profile, provider)
    question = provider.requests[0].schema["properties"]["questions"]["items"]["properties"]
    assert set(question) == {"question", "why", "bullet_ids", "talking_points"}


def test_the_route_stores_and_shows_it(paths, clock):
    deps = make_deps(paths, clock)
    deps.provider_factory = lambda: FakeProvider({"interview_prep": {"questions": [
        {"question": "Why?", "why": "", "bullet_ids": [], "talking_points": "Say you doubled revenue with Rust."}],
        "questions_to_ask": [], "gaps": []}})
    with make_client(deps) as client:
        lead = lead_of(client, "Müller & Söhne GmbH")
        made = client.post(f"/api/leads/{lead['id']}/interview-prep", json={}).json()["interview_prep"]
        assert made["questions"][0]["unverified"] == ["doubled", "Rust"]
        shown = client.get(f"/api/leads/{lead['id']}").json()["docs"]["interview_prep"]
        assert shown["questions"][0]["unverified"] == ["doubled", "Rust"]
