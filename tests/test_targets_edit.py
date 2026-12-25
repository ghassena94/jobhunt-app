"""Changing the Targets: valid lists and their keys, what would move before it moves, what a deleted Target leaves behind,
and the AI's suggestion."""
import pytest

from jobhunt.targetedit import EVERYWHERE, TargetsRefused, build, same_sorting, suggest
from jobhunt.targets import FORMER_CATEGORIES, OTHER
from tests.helpers import add_job, make_cv, put, with_provider


def typed(name, *keywords, key=None, themes=()):
    return {"key": key, "name": name, "keywords": list(keywords), "themes": [{"key": None, "name": n, "keywords": [n]} for n in themes]}


def as_typed(targets):
    return [{k: v for k, v in t.items() if k in ("key", "name", "keywords", "themes")} for t in targets]


def test_a_new_target_gets_a_key_and_a_free_colour_and_keeps_both_when_it_is_renamed():
    first = build([typed("Tax & audit", "tax"), typed("Büro", "büro"), typed("法律", "recht"), typed("Other", "x")], ())
    assert [(t.key, t.color) for t in first] == [("tax-audit", 0), ("buro", 1), ("target", 2), ("other-2", 3)]
    second = build([typed("Office", "büro", key="buro"), typed("Tax audit", "tax")], first)       # the old key of another one is not given away
    assert [(t.key, t.name, t.color) for t in second] == [("buro", "Office", 1), ("tax-audit-2", "Tax audit", 0)]


def test_a_theme_keeps_its_key_and_one_without_themes_is_fine():
    first = build([typed("Tax", "tax", themes=["Audit", "Payroll"])], ())
    [again] = build([{"key": "tax", "name": "Tax", "keywords": ["tax"], "themes": [{"key": "payroll", "name": "Wages", "keywords": ["lohn"]}]}], first)
    assert [(t.key, t.name) for t in again.themes] == [("payroll", "Wages")]
    assert build([typed("Tax", "tax")], ())[0].themes == ()


@pytest.mark.parametrize("bad, says", [
    ([typed("", "tax")], "no name"), ([typed("Tax")], "at least one keyword"), ([typed("Tax", " ", "-")], "at least one keyword"),
    ([typed("Tax", "a"), typed("tax", "b")], "Two targets are called"), ([typed("n" * 41, "a")], "too long"),
    ([typed("Tax", "one long line without any comma in it at all")], "Separate keywords with commas"),
    ([typed(f"T{i}", "a") for i in range(6)], "at most 5"),
])
def test_what_is_wrong_is_said_in_a_sentence(bad, says):
    with pytest.raises(TargetsRefused, match=says):
        build(bad, ())


def test_the_former_categories_can_be_saved_as_they_are():
    assert build([t.model_dump() for t in FORMER_CATEGORIES], FORMER_CATEGORIES) == FORMER_CATEGORIES


def test_the_search_words_are_kept_unless_they_are_changed():
    first = build([typed("Tax", "tax"), {**typed("UX", "ux"), "search": "UX Design"}], ())
    assert [t.search for t in first] == ["Tax", "UX Design"]                                  # not said for a new one: its name
    assert [t.search for t in build([typed("Taxes", "tax", key="tax"), {**typed("UX", "ux", key="ux"), "search": ""}], first)] == ["Tax", ""]


def test_search_words_follow_the_name_only_while_they_are_the_name():
    first = build([typed("Tax", "tax"), {**typed("UX", "ux"), "search": "Interface Design"}], ())
    law, ux = build([{**typed("Law", "recht", key="tax"), "search": "Tax"}, {**typed("Design", "ux", key="ux"), "search": "Interface Design"}], first)
    assert (law.search, ux.search) == ("Law", "Interface Design")
    old = [first[0].model_copy(update={"search": ""})]                                       # saved before there were search words
    assert build([{**typed("Law", "recht", key="tax"), "search": ""}], old)[0].search == ""


def test_search_words_do_not_say_werkstudent_again():
    said = ["Werkstudent Steuern", "Werkstudent/in Recht", "working-student UX", "Student Assistant", "Werkstudent", "Lab " + "x" * 58]
    assert [build([{**typed("T", "tt"), "search": s}], ())[0].search for s in said] == ["Steuern", "Recht", "UX", "Student Assistant", "", "Lab"]


def test_only_words_and_order_change_the_sorting():
    a, b = build([typed("Tax", "tax", "steuer"), typed("UX", "ux")], ())
    assert same_sorting((a, b), (a.model_copy(update={"name": "Taxes", "keywords": ("Steuer", "tax")}), b))
    assert not same_sorting((a, b), (b, a)) and not same_sorting((a, b), (a,)) and not same_sorting((a,), (a.model_copy(update={"keywords": ("tax",)}),))


# ---- the routes ------------------------------------------------------------------------------------------------------

def place(client, lead) -> tuple:
    now = client.get(f"/api/leads/{lead['id']}").json()["lead"]
    return now["category"], now["by_hand"]


@pytest.fixture
def few(client, deps):
    """No Targets, and three Jobs of our own beside the seeded ones."""
    deps.config.update(targets=[])
    return [add_job(client, f"Contoso {n}", title=title, category=None) for n, title in enumerate(("Werkstudent Steuern", "Werkstudent UX", "Werkstudent Lager"))]


def test_saving_says_first_how_many_jobs_move_and_saves_after_a_yes(client, few):
    asked = client.put("/api/targets", json={"targets": [typed("Tax", "steuer")]}).json()
    assert (asked["saved"], asked["moves"], asked["by_group"]) == (False, 1, [{"from": "All jobs", "to": "Tax", "count": 1}])
    assert client.get("/api/meta").json()["targets"] == [] and place(client, few[0]) == (OTHER, False)
    assert client.put("/api/targets", json={"targets": [typed("Tax", "steuer")], "confirmed": 7}).json()["saved"] is False     # not the number that was shown
    done = client.put("/api/targets", json={"targets": [typed("Tax", "steuer")], "confirmed": 1}).json()
    assert done["saved"] is True and [t["key"] for t in done["targets"]] == ["tax"]
    assert [place(client, lead)[0] for lead in few] == ["tax", OTHER, OTHER]


def test_a_new_name_is_saved_at_once_and_moves_nothing_that_was_waiting(client, deps):
    """The jobs of an install from before Targets stay until the candidate sorts them, whatever else they change."""
    lead = add_job(client, "Contoso", title="Werkstudent Lager", category=None)
    deps.store.sort_leads({lead["id"]: "hybrid"}, keep=["hybrid"])
    now = as_typed(client.get("/api/meta").json()["targets"])
    now[0]["name"] = "Engineering"
    assert client.put("/api/targets", json={"targets": now}).json()["saved"] is True
    assert place(client, lead) == ("hybrid", False)
    asked = client.post("/api/targets/sort", json={}).json()
    assert asked["saved"] is False and {"from": "Hybrid", "to": "Other jobs"}.items() <= next(g for g in asked["by_group"] if g["to"] == "Other jobs").items()
    assert client.post("/api/targets/sort", json={"confirmed": asked["moves"]}).json()["saved"] is True
    assert place(client, lead) == (OTHER, False)
    assert client.post("/api/targets/sort", json={}).json()["moves"] == 0


def test_a_job_moved_by_hand_stays_until_its_target_is_deleted(client, few):
    both = [typed("Tax", "steuer"), typed("UX", "ux")]
    n = client.put("/api/targets", json={"targets": both}).json()["moves"]
    client.put("/api/targets", json={"targets": both, "confirmed": n})
    client.patch(f"/api/leads/{few[0]['id']}", json={"category": "ux"})
    client.patch(f"/api/leads/{few[1]['id']}", json={"category": OTHER})
    assert client.post("/api/targets/sort", json={}).json()["moves"] == 0
    tax = [{**typed("Tax", "steuer"), "key": "tax"}]
    asked = client.put("/api/targets", json={"targets": tax}).json()
    assert asked["by_group"] == [{"from": "UX", "to": "Tax", "count": 1}]
    assert client.put("/api/targets", json={"targets": tax, "confirmed": 1}).json()["saved"] is True
    assert place(client, few[0]) == ("tax", False)                # sorted like any other now
    assert place(client, few[1]) == (OTHER, True)                 # put outside all by hand: stays


def test_a_target_deleted_and_typed_again_is_the_same_one(client, few):
    both = [typed("Tax", "steuer"), typed("UX", "ux")]
    n = client.put("/api/targets", json={"targets": both}).json()["moves"]
    client.put("/api/targets", json={"targets": both, "confirmed": n})
    client.patch(f"/api/leads/{few[1]['id']}", json={"category": "tax"})
    again = client.put("/api/targets", json={"targets": [typed("UX", "ux"), typed("tax", "steuer")]}).json()         # no keys, another order
    assert again["saved"] and again["moves"] == 0 and [t["key"] for t in again["targets"]] == ["ux", "tax"]
    assert place(client, few[1]) == ("tax", True)


def test_deleting_every_target_deletes_nothing_else(client, few):
    client.put("/api/targets", json={"targets": [typed("Tax", "steuer")], "confirmed": 1})
    make_cv(client, few[0]["id"])
    put(client, few[0], status="applied")
    jobs = len(client.get("/api/leads").json()["leads"])
    assert client.put("/api/targets", json={"targets": [], "confirmed": 1}).json()["saved"] is True
    detail = client.get(f"/api/leads/{few[0]['id']}").json()
    assert len(client.get("/api/leads").json()["leads"]) == jobs and detail["lead"]["category"] == OTHER
    assert detail["versions"][0]["target_name"] == "Tax" and detail["application"]["status"] == "applied"


def test_a_wrong_list_changes_nothing(client, few):
    r = client.put("/api/targets", json={"targets": [typed("Tax")]})
    assert r.status_code == 422 and "at least one keyword" in r.json()["error"]["message"]
    assert client.get("/api/meta").json()["targets"] == []


# ---- the suggestion --------------------------------------------------------------------------------------------------

def test_the_ai_suggests_targets_from_the_cv_and_nothing_is_saved(client, deps):
    deps.config.update(targets=[])
    provider = with_provider(deps)
    r = client.post("/api/targets/suggest", json={})
    assert r.status_code == 200, r.text
    assert [t["name"] for t in r.json()["targets"]] == ["Data analyst", "Event planning", "Tax & audit"]
    assert r.json()["targets"][0]["keywords"] == ["data", "daten", "analyst"]                      # a word of every title is left out
    assert client.get("/api/meta").json()["targets"] == []
    [request] = provider.requests
    assert "2 or 3 targets" in request.system and "<bank>" in request.system and "<" + "have>" not in request.system
    assert client.put("/api/targets", json={"targets": r.json()["targets"], "confirmed": None}).status_code == 200      # it can be saved as it is


def test_the_suggestion_knows_the_targets_that_are_there(client, deps):
    provider = with_provider(deps)
    r = client.post("/api/targets/suggest", json={"have": ["A", "B", "Tax & audit", "C"]}).json()
    assert [t["name"] for t in r["targets"]] == ["Data analyst"]
    assert "A; B; Tax & audit; C" in provider.requests[0].system and "Suggest one target," in provider.requests[0].system
    assert client.post("/api/targets/suggest", json={"have": list("abcde")}).status_code == 409


def test_without_a_cv_the_suggestion_says_what_to_do(client, cv_repo):
    (cv_repo / "master_cv.tex").unlink()
    r = client.post("/api/targets/suggest", json={})
    assert r.status_code == 409 and "Upload your CV first" in r.json()["error"]["message"]


def test_keywords_that_would_take_every_job_or_none_are_cleaned():
    from jobhunt.targetedit import _words
    assert _words(["(m/w/d)", "Werkstudent (m/w/d)", "steuer*", "Steuer", "C++", "Student Assistant Lab", "‑"]) == ["steuer", "C++", "Student Assistant Lab"]


def test_the_names_on_the_page_are_short_and_compared_without_extra_spaces(client, deps):
    with_provider(deps)
    names = [t["name"] for t in client.post("/api/targets/suggest", json={"have": ["Tax  &  Audit"]}).json()["targets"]]
    assert names == ["Data analyst", "Event planning"]
    assert client.post("/api/targets/suggest", json={"have": ["x" * 41]}).status_code == 422


def test_a_dash_in_a_keyword_moves_no_job():
    assert same_sorting(build([typed("Web", "full stack")], ()), build([typed("Web", "full-stack")], ()))


def test_a_wild_answer_is_cleaned_up(cv_repo):
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.profile import load_profile
    answer = {"targets": [{"name": "  Law " + "x" * 60, "search": "Werkstudent Recht", "keywords": ["Recht", "recht", "working-student", "k" * 50, "x", *(f"word{i}" for i in range(40))],
                           "themes": [{"name": "Other roles", "keywords": ["a1"]}, {"name": "Empty", "keywords": ["student"]}, *({"name": f"T{i}", "keywords": [f"t{i}"]} for i in range(12))]},
                          {"name": "Nothing", "keywords": ["Werkstudent"], "themes": []}]}
    found, _ = suggest(load_profile(cv_repo, OTHER), FakeProvider([answer]))
    [law] = found
    assert law["search"] == "Recht" and len(law["name"]) <= 40 and law["keywords"][:2] == ["Recht", "word0"] and len(law["keywords"]) == 20
    assert [t["name"] for t in law["themes"]] == [f"T{i}" for i in range(8)]
    assert build(found, ())[0].key.startswith("law-")
