"""T122 — interview prep for one CV version, line by line: for every bullet the CV prints, the question it invites
and the STAR story the candidate must be able to tell — and a bullet that comes from a comment (not in the bank) is
marked "be ready to explain". Advice for the user's eyes; one AI request; nothing reaches a CV or the bank."""
import pytest

from jobhunt.ai import strict_schema
from jobhunt.ai.fake import FakeProvider
from jobhunt.prep import AskedCvPrep, CvLine, cv_prep
from jobhunt.profile import load_profile
from jobhunt.prompts import LeadInfo
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import counted, used
from tests.test_projects import SUPPORTED, UNSUPPORTED, _schemas
from tests.test_real_run_v7 import V7

LEAD = LeadInfo(company="Globex", title="Working Student Data", label="Data", location="Berlin")
LINES = [CvLine(bullet_id="a#1", entry="Acme Motors", text="Built AI agents with **Claude Code** to automate support workflows."),
         CvLine(bullet_id="b#2", entry="B.Sc.", text="Built an end-to-end pipeline to test data cleaning.", from_comment=True),
         CvLine(bullet_id="c#3", entry="Initech", text="Gathered requirements from sales, HR and finance.")]


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def story(bullet_id, **changes) -> dict:
    return {"bullet_id": bullet_id, "question": "How did you build it?", "follow_up": "What would you do differently?",
            "situation": "Support repeated the same steps by hand.", "task": "Automate them.",
            "action": "Say what you built yourself.", "result": "Have ready: what changed afterwards.", **changes}


def test_every_line_of_the_cv_gets_its_question_and_its_story(profile):
    provider = FakeProvider({"cv_prep": {"stories": [
        story("a#1"), story("a#1", question="again"), story("invented#9"), story("b#2", question="  "),
        story("c#3", result="You cut the backlog by 73% for 4000 tickets.")]}})
    sheet, result = cv_prep(LEAD, "We hire a working student.", profile, LINES, provider, language="en")
    assert [s.bullet_id for s in sheet.stories] == ["a#1", "b#2", "c#3"]                # the CV's lines, in its order, each once
    first, second, third = sheet.stories
    assert first.question == "How did you build it?" and first.text == LINES[0].text and first.entry == "Acme Motors"
    assert (first.situation, first.task, first.action, first.result) == (
        "Support repeated the same steps by hand.", "Automate them.", "Say what you built yourself.", "Have ready: what changed afterwards.")
    assert first.from_comment is False and first.unverified == []
    assert second.from_comment is True and second.question                              # no usable answer: the app's own question
    assert "situation" in second.situation.lower() or second.situation
    assert set(third.unverified) >= {"73%", "4000"}                                      # what the bank does not state is shown as such
    [req] = provider.requests
    assert req.task == "cv_prep" and "<bank>" in req.system and "<language>en</language>" in req.user
    for line in LINES:
        assert line.bullet_id in req.user and line.text.replace("**", "") in req.user.replace("**", "")
    assert result.model == "fake-1"


def test_the_fake_provider_answers_for_every_line(profile):
    sheet, _ = cv_prep(LEAD, None, profile, LINES, FakeProvider(), language="de")
    assert [s.bullet_id for s in sheet.stories] == ["a#1", "b#2", "c#3"] and sheet.language == "de"
    assert all(s.question and s.situation and s.task and s.action and s.result for s in sheet.stories)


def test_a_cv_without_bullets_costs_no_request(profile):
    provider = FakeProvider()
    with pytest.raises(ValueError):
        cv_prep(LEAD, None, profile, [], provider)
    assert provider.requests == []


def test_the_schema_is_valid_for_structured_output():
    schema = strict_schema(AskedCvPrep)
    for node in _schemas(schema):
        assert not set(node) & UNSUPPORTED and set(node) <= SUPPORTED, node
        if node["type"] == "object":
            assert node["additionalProperties"] is False and node["required"] == list(node["properties"])
    from anthropic import transform_schema
    assert transform_schema(schema) == schema


# ---- over HTTP ---------------------------------------------------------------------------------------------

def test_prep_for_a_cv_version_costs_one_request_and_marks_the_fact_of_a_comment(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id, comment=V7, language="en")
    [fact] = version["outcome"]["proposed"]
    assert client.get(f"/api/cv-versions/{version['id']}/interview-prep").json() == {"prep": None}
    spent, bank = used(deps), (cv_repo / "master_cv.tex").read_bytes()
    r = client.post(f"/api/cv-versions/{version['id']}/interview-prep", json={})
    assert r.status_code == 200, r.text
    prep = r.json()["prep"]
    assert used(deps) == spent + 1 and provider.requests[-1].task == "cv_prep"
    printed = [b["source_id"] for e in version["draft"]["entries"] for b in e["bullets"]]
    assert [s["bullet_id"] for s in prep["stories"]] == printed and (prep["version_id"], prep["version_n"]) == (version["id"], version["n"])
    explain = [s for s in prep["stories"] if s["from_comment"]]
    assert [s["bullet_id"] for s in explain] == [fact["bullet_id"]] and explain[0]["text"] == fact["text"]
    assert prep["language"] == "en" and prep["model"]
    assert client.get(f"/api/cv-versions/{version['id']}/interview-prep").json()["prep"] == prep       # stored: reading costs nothing
    assert used(deps) == spent + 1 and (cv_repo / "master_cv.tex").read_bytes() == bank
    # another version of the job has its own sheet
    other = make_cv(client, lead_id, comment="shorter", language="en", parent_version_id=version["id"])
    assert client.get(f"/api/cv-versions/{other['id']}/interview-prep").json() == {"prep": None}


def test_prep_for_a_cv_version_refuses_what_it_must(client, deps):
    provider = counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id, language="en")
    assert client.post("/api/cv-versions/99999/interview-prep", json={}).status_code == 404
    assert client.get("/api/cv-versions/99999/interview-prep").status_code == 404
    foreign = client.post(f"/api/cv-versions/{version['id']}/interview-prep", json={}, headers={"Origin": "http://evil.example"})
    assert foreign.status_code == 403
    client.put("/api/settings", json={"ai_daily_budget": 1})
    asked = len(provider.requests)
    r = client.post(f"/api/cv-versions/{version['id']}/interview-prep", json={})
    assert r.status_code == 429 and len(provider.requests) == asked
