"""T198 — a version does not say "no project could be added" when a project was added in that very step. Lead 584:
v5 and v6 were made by "Use in this CV" and still carried the note of the run before."""
import pytest

from jobhunt import factcheck
from jobhunt.ai.fake import FakeProvider
from tests.test_api_cv import make_cv
from tests.test_api_projects import northwind
from tests.test_replace_project import ASKED, GERMAN, project_from_chat, used

NONE_ADDED = {"request": "Projects for this job", "kind": "other",
              "reason": "The posting asks for RAG systems, LLM evaluation and monitoring, and MLOps, and neither your bank nor your "
                        "comment has a project on these, so none could be added to the CV truthfully.",
              "how_to_fix": "Build one and add it to your bank: (1) a RAG assistant in Python over public German documents with an "
                            "evaluation set and simple monitoring; or (2) a small MLOps pipeline."}
SUGGEST = {"request": "Suggest projects I have done that fit this role", "kind": "other",
           "reason": "Your bank has only the two projects, both of which are in the CV, and I cannot invent projects.",
           "how_to_fix": "See “Projects for this job” below the CV for suggestions, or describe a project in a comment."}
FONT = {"request": "bigger font", "reason": "The font is fixed.", "how_to_fix": "Change resume.cls.", "kind": "layout"}


@pytest.fixture(autouse=True)
def as_in_the_app():
    factcheck.force(False)


def scripted(deps, **extras) -> FakeProvider:
    """The fake's own answer plus the given request fields — also when the app asks it to carry out what it refused
    (15 Dec 2026): these notes are about what a later version does with a note the AI keeps, however it came."""
    plain = FakeProvider()

    def respond(req):
        answer = plain._default(req)
        return {**answer, **extras} if req.task in ("cv_draft", "cv_carry_out") else answer

    provider = FakeProvider(respond)
    deps.provider_factory = lambda: provider
    return provider


def test_the_note_that_no_project_could_be_added_ends_when_one_is_added(client, deps):
    scripted(deps, not_done=[NONE_ADDED, SUGGEST, FONT])
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, comment="suggest projects that fit and make the font bigger", language="en")
    assert [n["request"] for n in v1["outcome"]["not_done"]] == ["Projects for this job", SUGGEST["request"], "bigger font"]
    assert [n["projects"] for n in v1["outcome"]["not_done"]] == [True, True, False]       # … each with the way to the panel

    v2 = used(client, project_from_chat(client, lead_id, ASKED, GERMAN), v1)

    assert [n["request"] for n in v2["outcome"]["not_done"]] == ["bigger font"]             # what is still true stays
    assert any(line.startswith("Added “RAG Assistant for German Public Documents”") for line in v2["outcome"]["applied"])


def test_taking_a_project_out_does_not_end_the_note(client, deps):
    scripted(deps, not_done=[NONE_ADDED])
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    r = client.post(f"/api/cv-versions/{v1['id']}/edit", json={"op": "delete_entry", "entry_id": v1["project_entries"][0]["entry_id"]})
    v2 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert [n["request"] for n in v2["outcome"]["not_done"]] == ["Projects for this job"]
