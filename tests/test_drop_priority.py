"""T197 — what goes when the page is full. Lead 584: to make room for projects that say "Planned … not yet built",
a real project, lines of the working-student job and a line of the degree were dropped — silently ("2 other bullets
were dropped"). Now a planned project is the first to go and never costs real content, and the note names what went."""
import pytest

from jobhunt import factcheck
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv, with_provider
from tests.test_api_projects import SAID, NEW, northwind
from tests.test_duplicate_fact import version_of
from tests.test_profile import TRIAGE
from tests.test_replace_project import ASKED, CAR, CAR_ID, GERMAN, GERMAN_ID, REJECTS, project_from_chat, projects_in, use, used


@pytest.fixture(autouse=True)
def as_in_the_app():
    factcheck.force(False)


@pytest.fixture
def full(paths, clock):
    """A job whose CV fills its one page exactly: 12 bullets on 12 lines."""
    deps = make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=12))
    client = make_client(deps)
    with_provider(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    assert len(ids(v1)) == 12 and projects_in(v1) == [TRIAGE]
    return client, deps, lead_id, v1


def ids(version) -> list[str]:
    return [b["source_id"] for e in version["draft"]["entries"] for b in e["bullets"]]


def applied(version) -> str:
    return "\n".join(version["outcome"]["applied"])


def test_a_planned_project_never_costs_real_content(full):
    client, _, lead_id, v1 = full
    german = project_from_chat(client, lead_id, ASKED, GERMAN)

    r = use(client, german, v1)                                        # the page is full of real work

    assert r.status_code == 409 and r.json()["error"]["code"] == "cannot_fit"
    message = r.json()["error"]["message"]
    assert "planned" in message and "RAG Assistant for German Public Documents" in message and "in the place of" in message
    assert len(client.get(f"/api/leads/{lead_id}").json()["versions"]) == 1
    v2 = used(client, german, v1, replaces=[TRIAGE])                   # the user's own choice: it takes that project's place
    assert projects_in(v2) == [GERMAN_ID] and v2["dropped"] == v1["dropped"]
    assert set(ids(v1)) - set(ids(v2)) == {b["source_id"] for e in v1["draft"]["entries"] if e["entry_id"] == TRIAGE for b in e["bullets"]}


def test_a_planned_project_goes_before_real_work_and_the_note_names_it(full):
    client, _, lead_id, v1 = full
    v2 = used(client, project_from_chat(client, lead_id, ASKED, GERMAN), v1, replaces=[TRIAGE])
    built = project_from_chat(client, lead_id, SAID, {"title": "End-to-end pipeline", "bullets": [
        "Built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN."]})

    v3 = used(client, built, v2, replaces=[])

    assert projects_in(v3) == [NEW]                                    # the plan made way, no line of real work did
    assert set(ids(v2)) - set(ids(v3)) == {i for i in ids(v2) if i.startswith(GERMAN_ID)}
    assert "Dropped to keep the CV on one page: “Planned a RAG assistant in Python" in applied(v3)
    assert "(RAG Assistant for German Public Documents — planned, not built yet)" in applied(v3)
    assert "other bullet" not in applied(v3)


def test_a_planned_project_that_is_too_long_is_cut_itself_and_the_outcome_says_so(full):
    client, _, lead_id, v1 = full
    v2 = used(client, project_from_chat(client, lead_id, ASKED, GERMAN), v1, replaces=[TRIAGE])

    v3 = used(client, project_from_chat(client, lead_id, REJECTS, CAR), v2)    # two bullets into the room of one

    assert projects_in(v3) == [CAR_ID]
    real = [i for i in ids(v2) if not i.startswith(GERMAN_ID)]
    assert [i for i in ids(v3) if not i.startswith(CAR_ID)] == real    # nothing real was cut
    assert len([i for i in ids(v3) if i.startswith(CAR_ID)]) == 1
    assert "(1 bullet, word for word)" in applied(v3)
    assert "Only 1 of the 2 bullets of “Car Recommendation and RAG Chatbot” fit" in applied(v3)
    assert "left out: “Designed a recommendation model" in applied(v3) and "nothing else was cut" in applied(v3)


def test_a_built_project_still_makes_room_and_the_note_names_what_went(full):
    client, _, lead_id, v1 = full
    built = project_from_chat(client, lead_id, SAID, {"title": "End-to-end pipeline", "bullets": [
        "Built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN."]})

    v2 = used(client, built, v1)

    [gone] = set(ids(v1)) - set(ids(v2))
    text = next(b["text"] for e in v1["draft"]["entries"] for b in e["bullets"] if b["source_id"] == gone)
    assert f"Dropped to keep the CV on one page: “{text.replace('**', '')[:40]}" in applied(v2)
    assert v2["dropped"][-1] == gone


def test_a_run_drops_a_planned_project_before_real_work(paths, clock):
    deps = make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=12))
    client = make_client(deps)
    with_provider(deps)
    lead_id = northwind(client)
    german = project_from_chat(client, lead_id, ASKED, GERMAN)
    plain = FakeProvider()

    def with_the_plan(req):                                             # the AI puts the planned project first, as its best bullet
        answer = plain._default(req)
        if req.task == "cv_draft":
            answer["entries"].append({"entry_id": GERMAN_ID, "bullets": [
                {"source_id": german["written"]["bullet_ids"][0], "text": GERMAN["bullets"][0], "priority": 1}]})
        return answer

    deps.provider_factory = lambda: FakeProvider(with_the_plan)
    version = make_cv(client, lead_id, language="en")
    assert len(ids(version)) == 12 and GERMAN_ID not in projects_in(version)
    assert version["dropped"][0] == german["written"]["bullet_ids"][0]                # the plan went first, priority 1 or not
