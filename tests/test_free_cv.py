"""The AI can build the CV the comment asks for. Lead 584 (runs 23 / 24): "in the section project delete
everything and only add these two, separate them into two different projects" was answered with "Project headings
come from the bank" — an entry could only be an entry of the Bank. Now a CV version can have entries and bullets of
its own (ids "cv-…"): made by the AI on request, stored with that version, never written to the Bank."""
import json

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from tests.conftest import make_client, make_deps
from tests.helpers import ACME, ASKED, BSC, CAR, HABIT, MSC, TRIAGE, bank_bytes, make_cv, northwind, project_from_chat

SPLIT = ("in the section project delete everything and only add these two, separate them into two different projects\n"
         + "\n".join(CAR["bullets"]))
CHATBOT = {"entry_id": "new-entry-1", "section": "projects", "section_title": "AI Projects", "title": "RAG Chatbot for Used-Car Buyers",
           "right": "Applied AI / RAG", "line2_left": "", "line2_right": ""}
RECOMMENDER = {**CHATBOT, "entry_id": "new-entry-2", "title": "Recipe Recommendation System", "right": "Data Science"}


def answering(deps, change) -> FakeProvider:
    """A provider that answers a CV request with the draft it was given, changed by `change(draft, request)`."""
    plain = FakeProvider()

    def respond(req):
        answer = plain._default(req)
        if req.task == "cv_draft":
            previous = req.user.split("<previous_draft>\n")[1].split("\n</previous_draft>")[0] if "<previous_draft>" in req.user else None
            answer = {**answer, **(json.loads(previous) if previous else {})}
            change(answer, req)
        return answer

    provider = FakeProvider(respond)
    deps.provider_factory = lambda: provider
    return provider


def split_in_two(car_bullets):
    def change(draft, req):
        if SPLIT.splitlines()[0] not in req.user:
            return
        draft["entries"] = [e for e in draft["entries"] if not e["entry_id"].startswith("projects-")]
        draft["cv_entries"] = [CHATBOT, RECOMMENDER]
        draft["entries"] += [
            {"entry_id": "new-entry-1", "bullets": [{"source_id": car_bullets[0], "text": CAR["bullets"][0], "priority": 1}]},
            {"entry_id": "new-entry-2", "bullets": [{"source_id": "new-1", "text": CAR["bullets"][1], "priority": 1}]}]
    return change


def projects_of(version) -> list[dict]:
    wanted = {p["entry_id"]: p["title"] for p in version["project_entries"]}
    return [{"id": e["entry_id"], "title": wanted[e["entry_id"]], "bullets": [b["text"] for b in e["bullets"]]}
            for e in version["draft"]["entries"] if e["entry_id"] in wanted]


def test_delete_the_projects_and_make_two_new_ones_of_the_two_bullets(paths, clock, cv_repo):
    deps = make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=12))      # a page the result does not fit on
    client = make_client(deps)
    lead_id = northwind(client)
    car = project_from_chat(client, lead_id, ASKED, CAR)                          # the project is in the bank, both bullets in one entry
    provider = answering(deps, split_in_two(car["written"]["bullet_ids"]))
    v1 = make_cv(client, lead_id, language="en")
    assert [p["id"] for p in projects_of(v1)] == [TRIAGE, HABIT]
    bank = bank_bytes(cv_repo)

    v2 = make_cv(client, lead_id, comment=SPLIT, parent_version_id=v1["id"])

    assert [(p["title"], p["bullets"]) for p in projects_of(v2)] == [
        ("RAG Chatbot for Used-Car Buyers", [CAR["bullets"][0]]), ("Recipe Recommendation System", [CAR["bullets"][1]])]
    assert all(p["id"].startswith("cv-") for p in projects_of(v2))               # entries of this CV, not of the bank
    assert bank_bytes(cv_repo) == bank
    assert v2["outcome"]["not_done"] == [] and v2["dropped"] == [] and v2["pages"] == 2      # nothing was cut to fit
    work = lambda v: [e for e in v["draft"]["entries"] if not e["entry_id"].startswith(("projects-", "cv-"))]
    assert work(v2) == work(v1)                                                   # education and work are untouched
    tex = client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert "\\begin{rSubsection}{RAG Chatbot for Used-Car Buyers}{Applied AI / RAG}{}{}" in tex
    assert "Helpdesk Triage Agent" not in tex and tex.count("\\begin{rSection}{AI Projects}") == 1
    applied = "\n".join(v2["outcome"]["applied"])                                 # … and what left is named
    assert "Taken out in this version: “" in applied and "(Helpdesk Triage Agent)" in applied
    assert client.get(f"/api/cv-versions/{v2['id']}/pdf").status_code == 200
    assert len(provider.requests) == 2


def test_what_a_cv_has_of_its_own_stays_through_the_next_revision(client, deps, cv_repo):
    lead_id = northwind(client)
    car = project_from_chat(client, lead_id, ASKED, CAR)

    def change(draft, req):
        if "rename the chatbot" not in req.user.split("<feedback>")[-1]:
            split_in_two(car["written"]["bullet_ids"])(draft, req)
        else:
            entry = next(c for c in draft["cv_entries"] if c["title"].startswith("RAG Chatbot"))
            draft["cv_entries"] = [{**entry, "title": "Used-Car RAG Chatbot"}]     # only the heading that changes is named

    answering(deps, change)
    v1 = make_cv(client, lead_id, language="en")
    v2 = make_cv(client, lead_id, comment=SPLIT, parent_version_id=v1["id"])
    v3 = make_cv(client, lead_id, comment="rename the chatbot project to Used-Car RAG Chatbot", parent_version_id=v2["id"])
    assert [p["id"] for p in projects_of(v3)] == [p["id"] for p in projects_of(v2)]            # the ids are stable
    assert [p["title"] for p in projects_of(v3)] == ["Used-Car RAG Chatbot", "Recipe Recommendation System"]
    assert [p["bullets"] for p in projects_of(v3)] == [p["bullets"] for p in projects_of(v2)]
    assert projects_of(client.get(f"/api/cv-versions/{v2['id']}").json()) == projects_of(v2)   # v2 is what it was


def test_any_structure_the_comment_asks_for_is_kept_as_the_ai_built_it(client, deps):
    def change(draft, req):
        draft["entries"] = [e for e in draft["entries"] if e["entry_id"] not in (MSC, HABIT)]      # a degree and a project go
        draft["entries"].reverse()                                                                # another order
        draft["summary"] = ""                                                                      # no summary
        acme = next(e for e in draft["entries"] if e["entry_id"] == ACME)
        acme["bullets"].append({"source_id": "new-1", "text": "Ran the weekly on-call handover.", "priority": 2})
        draft["cv_entries"] = [{"entry_id": ACME, "section": "work", "section_title": "", "title": "Engineering Support (Working Student)",
                                "right": "Nov 2024 -- Present", "line2_left": "Acme Motors", "line2_right": "Berlin"}]

    answering(deps, change)
    v1 = make_cv(client, northwind(client), comment="no summary, drop the M.Sc. and the plugin, projects first", language="en")
    ids = [e["entry_id"] for e in v1["draft"]["entries"]]
    assert MSC not in ids and HABIT not in ids and ids.index(TRIAGE) < ids.index(BSC)
    acme = next(e for e in v1["draft"]["entries"] if e["entry_id"] == ACME)
    assert acme["bullets"][-1]["text"] == "Ran the weekly on-call handover." and "#cv-" in acme["bullets"][-1]["source_id"]
    tex = client.get(f"/api/cv-versions/{v1['id']}/tex").text
    assert "Professional Summary" not in tex and "{Engineering Support (Working Student)}" in tex and "M.Sc." not in tex


# ---- skill groups of one CV (issue #108) ----------------------------------------------------------------

def test_a_revision_keeps_the_skill_groups_and_names_of_the_user_and_can_add_one_on_request(client, deps):
    def change(draft, req):
        draft.pop("cv_skill_groups", None)                                   # the AI does not repeat the names …
        if "add a group for hardware" in req.user:
            draft["skills"].append({"group_id": "new-group-1", "items": ["Arduino"]})
            draft["cv_skill_groups"] = [{"group_id": "new-group-1", "label": "Hardware"}]

    provider = answering(deps, change)
    v1 = make_cv(client, northwind(client), language="en")
    edit = lambda v, **op: client.get(f"/api/cv-versions/{client.post(f'/api/cv-versions/{v['id']}/edit', json=op).json()['version_id']}").json()
    first = v1["editor"]["skills"][0]
    v2 = edit(edit(v1, op="edit_skills", group_id=first["id"], title="Code", text="Python, Rust"), op="add_skills", title="Cloud Labs", text="Terraform")
    shown = lambda v: [(g["label"], g["items"]) for g in v["editor"]["skills"]]
    v3 = make_cv(client, v1["lead_id"], comment="shorter summary", parent_version_id=v2["id"])
    assert '"cv_skill_groups"' in provider.requests[-1].user and "`cv_skill_groups`" in provider.requests[-1].system
    assert shown(v3) == shown(v2) and shown(v3)[0] == ("Code", ["Python", "Rust"]) and shown(v3)[-1] == ("Cloud Labs", ["Terraform"])      # … and they stay
    v4 = make_cv(client, v1["lead_id"], comment="add a group for hardware", parent_version_id=v3["id"])
    assert shown(v4) == [*shown(v3), ("Hardware", ["Arduino"])] and v4["draft"]["skills"][-1]["group_id"] == "cv-hardware"
    v5 = make_cv(client, v1["lead_id"], comment="from scratch")              # a new CV starts from the starting CV
    assert shown(v5) == shown(v1)
