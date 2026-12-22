"""T196 — a project that takes the place of another one in a CV. Lead 584: the user added a planned project to
the CV, then said in the project chat that the idea has no value and asked for another one instead — the new one was
added and the rejected one stayed. Now "Use in this CV" swaps: the new version has the new project and not the
replaced one — made by the app, no AI request, the bank untouched."""
import pytest

from jobhunt import factcheck
from jobhunt.projects import rejected_projects
from tests.test_api_cv import make_cv
from tests.test_api_projects import bank_bytes, counted, draft_of, northwind
from tests.test_duplicate_fact import version_of
from tests.test_profile import BSC, HABIT, TRIAGE

SECTION = {"target": "entry", "section": "AI Projects"}
GERMAN = {"title": "RAG Assistant for German Public Documents", "subtitle": "Applied AI / RAG (Planned)",
          "bullets": ["Planned a **RAG assistant** in Python over public German documents, with an evaluation set and simple "
                      "monitoring, containerized with **Docker** and deployed on **Kubernetes**; not yet built."]}
CAR = {"title": "Car Recommendation and RAG Chatbot", "subtitle": "Data Science / RAG (Planned)",
       "bullets": ["Planned a **RAG chatbot** in Python that guides users of a used-car platform and answers their questions "
                   "from vehicle listings, with an evaluation set and monitoring; not yet built.",
                   "Designed a **recommendation model** that suggests the best-matching cars for each user from preferences "
                   "and listing data, covering data analysis, model training, and evaluation."]}
ASKED = "could you maybe suggest some projects that fulfill the requirements of this job position."
REJECTS = ("maybe make another data science project related to caronsale and include something related to cars that suggest "
           "the best cars for this user or a chatbot the guide users and replies to their questions. \nwhat do you think. \n"
           "does the german public documents brings value, i dont think so. \nmaybe you could seek a better idea for a RAG system")
GERMAN_ID, CAR_ID = "projects-rag-assistant-for-german-public-documents", "projects-car-recommendation-and-rag-chatbot"


@pytest.fixture(autouse=True)
def as_in_the_app():
    """Since T190 the app blocks no word of a project: the entry may say more than the chat (lead 584's did)."""
    factcheck.force(False)


def project_from_chat(client, lead_id, chat: str, project: dict) -> dict:
    """What the project chat ends in: the user's message, the entry made from it, written into the bank."""
    draft = draft_of(client, lead_id, said=chat)
    r = client.put(f"/api/projects/drafts/{draft['id']}", json={"said": chat, "stated": draft["stated"], **project})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/drafts/{draft['id']}/write", json=SECTION)
    assert r.status_code == 200, r.text
    return r.json()["draft"]


def use(client, draft, version, **body):
    return client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": version["id"], **body})


def used(client, draft, version, **body) -> dict:
    r = use(client, draft, version, **body)
    assert r.status_code == 200, r.text
    return version_of(client, r.json()["version_id"])


def projects_in(version) -> list[str]:
    return [p["entry_id"] for p in version["project_entries"]]


def test_the_chat_rejects_the_earlier_project_and_the_new_one_takes_its_place(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    v2 = used(client, project_from_chat(client, lead_id, ASKED, GERMAN), v1)
    assert projects_in(v2) == [TRIAGE, HABIT, GERMAN_ID]
    car = project_from_chat(client, lead_id, REJECTS, CAR)
    assert car["rejects"] == [GERMAN_ID]                               # what the chat turned down, for the button
    asked, bank = len(provider.requests), bank_bytes(cv_repo)

    v3 = used(client, car, v2)                                         # as lead 584 did it: the plain "Use in this CV"

    assert projects_in(v3) == [TRIAGE, HABIT, CAR_ID]
    assert len(provider.requests) == asked and bank_bytes(cv_repo) == bank
    assert v3["outcome"]["applied"][0].startswith("Replaced “RAG Assistant for German Public Documents” with “Car Recommendation "
                                                  "and RAG Chatbot”") and "no AI request" in v3["outcome"]["applied"][0]
    assert "German Public Documents" not in client.get(f"/api/cv-versions/{v3['id']}/tex").text
    assert projects_in(version_of(client, v2["id"])) == [TRIAGE, HABIT, GERMAN_ID]         # v2 is untouched


def test_the_user_chooses_what_is_replaced_or_that_both_stay(client, deps):
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    german = project_from_chat(client, lead_id, ASKED, GERMAN)
    assert german["rejects"] == []
    v2 = used(client, german, v1, replaces=[HABIT])                    # "Use in this CV, replacing Habit-Learning …"
    assert projects_in(v2) == [TRIAGE, GERMAN_ID]
    assert any(line.startswith("Replaced “Habit-Learning Assistant Plugin” with") for line in v2["outcome"]["applied"])
    v3 = used(client, project_from_chat(client, lead_id, REJECTS, CAR), v2, replaces=[])    # "next to it": nothing goes
    assert projects_in(v3) == [TRIAGE, GERMAN_ID, CAR_ID]
    assert v3["outcome"]["applied"][0].startswith("Added “Car Recommendation and RAG Chatbot”")


def test_only_a_project_of_that_cv_can_be_replaced(client, deps):
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    german = project_from_chat(client, lead_id, ASKED, GERMAN)
    for wrong in (BSC, "no-such-entry", GERMAN_ID):
        r = use(client, german, v1, replaces=[wrong])
        assert r.status_code == 409 and r.json()["error"]["code"] == "entry_refused", wrong
    assert len(client.get(f"/api/leads/{lead_id}").json()["versions"]) == 1


def test_a_version_says_which_of_its_projects_are_only_planned(client, deps):
    lead_id = northwind(client)
    v2 = used(client, project_from_chat(client, lead_id, ASKED, GERMAN), make_cv(client, lead_id, language="en"))
    assert [(p["entry_id"], p["planned"]) for p in v2["project_entries"]] == [(TRIAGE, False), (HABIT, False), (GERMAN_ID, True)]


def test_what_a_chat_turns_down():
    known = [(GERMAN_ID, GERMAN["title"]), (TRIAGE, "Helpdesk Triage Agent"), (HABIT, "Habit-Learning Assistant Plugin")]
    assert rejected_projects(REJECTS, known, own=CAR["title"]) == [GERMAN_ID]
    assert rejected_projects(ASKED, known) == []
    assert rejected_projects("I built a RAG assistant for German public documents with Docker", known) == []       # no "instead"
    assert rejected_projects("replace the helpdesk triage agent, it does not fit", known) == [TRIAGE]
    assert rejected_projects("I built a helpdesk triage dashboard. It does not use AI and has no other parts", known) == []
    assert rejected_projects("statt dem Habit-Learning Assistant lieber etwas mit Autos", known) == [HABIT]
    assert rejected_projects("another helpdesk triage agent, a better one", known, own="Helpdesk Triage Agent 2") == []
