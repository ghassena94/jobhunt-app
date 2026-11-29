"""T111 — "Projects for this job" over HTTP: ideas are stored per job and only ever advice; the user's own project
is reformulated (one request), checked against their text, and written into master_cv.tex only on the click —
with an explicit confirmation when the entry says more than they wrote (SPEC D-40)."""
import sqlite3

from jobhunt.ai import AIUnavailable
from jobhunt.ai.fake import FakeProvider
from jobhunt.profile import load_profile
from jobhunt.store import MIGRATIONS, Store
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv, with_provider
from tests.test_api_leads import lead_of
from tests.test_git_publish import app, git, recorder, remote      # noqa: F401 — fixtures: the CV repo as a git repository
from tests.test_profile import BSC

SAID = ("built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN, "
        "Python, scikit-learn")
NEW = "projects-end-to-end-pipeline"
POSTING = "Working student data quality management: Great Expectations, dbt, Airflow, Kubernetes and SQL."


def northwind(client) -> int:
    return lead_of(client, "Northwind AG")["id"]


def used(deps) -> int:
    return deps.budget.usage()["used"]


def counted(deps) -> FakeProvider:
    """A fake provider the test can read, behind the daily budget like the app's own."""
    from jobhunt.budget import BudgetedProvider
    provider = FakeProvider()
    deps.provider_factory = lambda: BudgetedProvider(provider, deps.budget)
    return provider


def draft_of(client, lead_id, **body) -> dict:
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json=body)
    assert r.status_code == 200, r.text
    return r.json()["draft"]


def bank_bytes(cv_repo) -> bytes:
    return (cv_repo / "master_cv.tex").read_bytes()


# ---- the store ------------------------------------------------------------------------------------------

def test_the_store_migrates_a_database_of_the_version_before(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:9]:
        db.executescript(sql)
    db.execute("INSERT INTO leads(id, company, title, category, first_seen_at, last_seen_at) VALUES (1,'A','B','technical','x','x')")
    db.execute("PRAGMA user_version = 9")
    db.commit()
    db.close()
    store = Store(path)
    assert sqlite3.connect(path).execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS) >= 10
    assert store.list_project_ideas(1) == [] and store.list_project_drafts(1) == []
    assert store.get_lead(1)["company"] == "A"                         # what was there is still there


# ---- ideas ------------------------------------------------------------------------------------------------

def test_a_job_has_no_ideas_until_they_are_asked_for(client, deps):
    lead_id = northwind(client)
    view = client.get(f"/api/leads/{lead_id}/projects").json()
    assert view["ideas"] == [] and view["drafts"] == []
    assert [s["title"] for s in view["targets"]["sections"]] == ["AI Projects"]
    assert BSC in [e["id"] for e in view["targets"]["entries"]]
    assert used(deps) == 0 and client.get("/api/leads/999999/projects").status_code == 404


def test_ideas_cost_one_request_are_stored_and_are_not_asked_for_again(client, deps, cv_repo):
    provider = with_provider(deps)
    lead_id = northwind(client)
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    before, asked = bank_bytes(cv_repo), len(provider.requests)
    r = client.post(f"/api/leads/{lead_id}/projects/ideas", json={})
    assert r.status_code == 200, r.text
    ideas = r.json()["ideas"]
    assert len(ideas) == 2 and r.json()["added"] == 2
    assert set(ideas[0]) >= {"id", "title", "what_to_build", "tools", "shows", "effort_hours", "why_it_fits", "created_at"}
    assert [req.task for req in provider.requests[asked:]] == ["project_ideas"] and "Great Expectations" in provider.requests[-1].user
    assert client.get(f"/api/leads/{lead_id}/projects").json()["ideas"] == ideas       # read again: no request
    assert len(provider.requests) == asked + 1
    assert bank_bytes(cv_repo) == before                                               # an idea is never in the bank


def test_more_ideas_is_one_more_request_and_brings_other_ideas(client, deps):
    provider = counted(deps)
    lead_id = northwind(client)
    first = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"]
    count = used(deps)
    more = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()
    assert used(deps) == count + 1
    assert [i["title"] for i in more["ideas"][:2]] == [i["title"] for i in first] and len(more["ideas"]) == 4
    assert len({i["title"] for i in more["ideas"]}) == 4
    for idea in first:
        assert f"- {idea['title']}" in provider.requests[-1].user                      # it is told what there was


def test_ideas_never_reach_a_cv_or_a_prompt_of_a_cv(client, deps, cv_repo):
    provider = with_provider(deps)
    lead_id = northwind(client)
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    ideas = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"]
    version = make_cv(client, lead_id, comment="search for some data quality projects that could fit here and add them")
    cv_request = next(r for r in provider.requests if r.task == "cv_draft")
    tex = client.get(f"/api/cv-versions/{version['id']}/tex").text
    for idea in ideas:
        assert idea["title"] not in tex and idea["title"] not in cv_request.system and idea["title"] not in cv_request.user
        assert idea["what_to_build"] not in tex
    assert idea["title"] not in (cv_repo / "master_cv.tex").read_text()


def test_the_daily_budget_stops_ideas_and_nothing_is_sent(client, deps):
    provider = counted(deps)
    client.put("/api/settings", json={"ai_daily_budget": 1})
    lead_id = northwind(client)
    assert client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).status_code == 200
    asked = len(provider.requests)
    r = client.post(f"/api/leads/{lead_id}/projects/ideas", json={})
    assert r.status_code == 429 and r.json()["error"]["code"] == "budget_reached" and len(provider.requests) == asked
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID})
    assert r.status_code == 429 and len(provider.requests) == asked


def test_a_provider_problem_is_an_error_envelope_and_stores_nothing(client, deps):
    provider = FakeProvider({"project_ideas": AIUnavailable("down"), "project_entry": AIUnavailable("down")})
    deps.provider_factory = lambda: provider
    lead_id = northwind(client)
    assert client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["error"]["code"] == "provider_unavailable"
    assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID}).status_code == 502
    view = client.get(f"/api/leads/{lead_id}/projects").json()
    assert view["ideas"] == [] and view["drafts"] == []


# ---- the user's own project ---------------------------------------------------------------------------------

def test_the_users_text_becomes_a_draft_with_one_request_and_nothing_is_written(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = northwind(client)
    before, count = bank_bytes(cv_repo), used(deps)
    draft = draft_of(client, lead_id, said=SAID)
    assert used(deps) == count + 1 and provider.requests[-1].task == "project_entry"
    assert (draft["said"], draft["source"], draft["added"], draft["written"]) == (SAID, "said", [], None)
    assert draft["project"]["title"] == "End-to-end pipeline" and len(draft["project"]["bullets"]) == 1
    assert bank_bytes(cv_repo) == before
    assert client.get(f"/api/leads/{lead_id}/projects").json()["drafts"] == [draft]


def test_without_a_text_no_request_is_spent(client, deps):
    lead_id = northwind(client)
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": "  "})
    assert r.status_code == 422 and "what you built" in r.json()["error"]["message"] and used(deps) == 0
    assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID, "idea_id": 999}).status_code == 404


def test_words_the_ai_added_are_listed_and_need_the_users_confirmation(client, deps, cv_repo):
    with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID + " [fake:embellish]")
    assert [f["field"] for f in draft["added"]] == ["bullets.0"]
    assert draft["added"][0]["words"] == ["Kubernetes", "datasets", "senior", "researcher", "40"]
    before = bank_bytes(cv_repo)
    target = {"target": "entry", "section": "AI Projects"}
    for step in ("preview", "write"):
        r = client.post(f"/api/projects/drafts/{draft['id']}/{step}", json=target)
        assert r.status_code == 409 and r.json()["error"]["code"] == "added_words", r.text
        assert "Kubernetes" in r.json()["error"]["message"]
    assert bank_bytes(cv_repo) == before

    # the user removes them …
    bullet = draft["project"]["bullets"][0].replace(" on Kubernetes for 40 datasets as senior researcher", "")
    edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "bullets": [bullet], "said": draft["said"]})
    assert edited.status_code == 200 and edited.json()["draft"]["added"] == []
    assert client.post(f"/api/projects/drafts/{draft['id']}/preview", json=target).status_code == 200
    # … or states them: then they are theirs
    stated = client.put(f"/api/projects/drafts/{draft['id']}", json={
        **draft["project"], "said": SAID + ", deployed on Kubernetes for 40 datasets, as senior researcher"})
    assert stated.json()["draft"]["added"] == []
    # … or confirms what is left, knowingly (D-40)
    again = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": SAID}).json()["draft"]
    assert again["added"] and client.post(f"/api/projects/drafts/{draft['id']}/preview", json=target).status_code == 409
    confirmed = client.post(f"/api/projects/drafts/{draft['id']}/preview", json={**target, "accept_added": True})
    assert confirmed.status_code == 200 and "Kubernetes" in confirmed.json()["diff"]
    assert bank_bytes(cv_repo) == before                                               # a preview never writes


def test_an_edit_costs_no_request_and_is_checked_again(client, deps):
    provider = with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID)
    asked = len(provider.requests)
    r = client.put(f"/api/projects/drafts/{draft['id']}", json={
        "said": SAID, "title": "Data Cleaning Pipeline", "subtitle": "Data Quality / ML", "link": "",
        "bullets": ["Built an end-to-end pipeline that tests data cleaning impact on ML models.", "Extended REIN with Spark."]})
    edited = r.json()["draft"]
    assert len(provider.requests) == asked
    assert {f["field"]: f["words"] for f in edited["added"]} == {"subtitle": ["Quality"], "bullets.1": ["Spark"]}
    bad = client.put(f"/api/projects/drafts/{draft['id']}", json={"said": SAID, "title": "", "subtitle": "", "link": "", "bullets": []})
    assert bad.status_code == 422


def test_the_entry_is_written_only_by_the_click_and_is_then_a_bank_entry(client, deps, cv_repo):
    provider = with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID)
    before = bank_bytes(cv_repo)
    target = {"target": "entry", "section": "AI Projects"}
    preview = client.post(f"/api/projects/drafts/{draft['id']}/preview", json=target).json()
    assert preview["entry_id"] == NEW and preview["created"] is True and preview["file"] == "master_cv.tex"
    assert "+\\begin{rSubsection}{End-to-end pipeline}{}{}{}" in preview["diff"] and bank_bytes(cv_repo) == before
    done = client.post(f"/api/projects/drafts/{draft['id']}/write", json=target)
    assert done.status_code == 200, done.text
    written = done.json()["draft"]["written"]
    assert (written["entry_id"], written["target"], written["section"]) == (NEW, "entry", "AI Projects")
    profile = load_profile(cv_repo, "technical")
    assert [b.text for b in profile.entry(NEW).bullets] == draft["project"]["bullets"]
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json=target).status_code == 409      # once
    assert client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": SAID}).status_code == 409

    make_cv(client, lead_id, comment="projects first")                  # the next CV: the AI sees it as a bank entry
    cv_request = next(r for r in reversed(provider.requests) if r.task == "cv_draft")
    assert NEW in cv_request.system and draft["project"]["bullets"][0] in cv_request.system


def test_a_project_can_be_added_as_bullets_of_an_entry_the_bank_has(client, deps, cv_repo):
    with_provider(deps)
    draft = draft_of(client, northwind(client), said=SAID)
    target = {"target": "bullets", "entry_id": BSC}
    preview = client.post(f"/api/projects/drafts/{draft['id']}/preview", json=target).json()
    assert preview["created"] is False and "rSubsection" not in "".join(l for l in preview["diff"].splitlines() if l.startswith("+"))
    written = client.post(f"/api/projects/drafts/{draft['id']}/write", json=target).json()["draft"]["written"]
    assert written["entry_id"] == BSC and written["bullet_ids"][0] in load_profile(cv_repo, "technical").bullets
    assert client.post(f"/api/projects/drafts/{draft['id']}/preview", json={"target": "entry", "section": "Nope"}).status_code == 409


def test_what_can_not_be_written_is_refused_with_the_file_untouched(client, deps, cv_repo):
    with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID)
    before = bank_bytes(cv_repo)
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "entry", "section": "Education"}).status_code == 404
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "bullets", "entry_id": "nope"}).status_code == 404
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "entry"}).status_code == 422
    assert client.post("/api/projects/drafts/99999/write", json={"target": "entry", "section": "AI Projects"}).status_code == 404
    assert bank_bytes(cv_repo) == before
    again = draft_of(client, lead_id, said="I built a Helpdesk Triage Agent")       # the bank has an entry of this name
    r = client.post(f"/api/projects/drafts/{again['id']}/write", json={"target": "entry", "section": "AI Projects"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_in_bank" and bank_bytes(cv_repo) == before


def test_a_write_needs_the_apps_own_header(deps, cv_repo):
    with_provider(deps)
    client = make_client(deps)
    draft = draft_of(client, northwind(client), said=SAID)
    before = bank_bytes(cv_repo)
    bare = make_client(deps)
    bare.headers.pop("X-JobHunt")
    for method, path, body in [("post", f"/api/projects/drafts/{draft['id']}/write", {"target": "entry", "section": "AI Projects"}),
                               ("post", f"/api/leads/{draft['lead_id']}/projects/ideas", {}),
                               ("post", f"/api/leads/{draft['lead_id']}/projects/drafts", {"said": SAID}),
                               ("put", f"/api/projects/drafts/{draft['id']}", {**draft["project"], "said": SAID}),
                               ("delete", f"/api/projects/drafts/{draft['id']}", None)]:
        r = getattr(bare, method)(path, json=body) if body is not None else getattr(bare, method)(path)
        assert r.status_code == 403 and r.json()["error"]["code"] == "csrf", (method, path)
    assert bank_bytes(cv_repo) == before
    foreign = client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "entry", "section": "AI Projects"},
                          headers={"Origin": "http://evil.example"})
    assert foreign.status_code == 403 and bank_bytes(cv_repo) == before


def test_a_draft_can_be_discarded_until_it_is_written(client, deps):
    with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID)
    assert client.delete(f"/api/projects/drafts/{draft['id']}").status_code == 200
    assert client.get(f"/api/leads/{lead_id}/projects").json()["drafts"] == []
    assert client.delete(f"/api/projects/drafts/{draft['id']}").status_code == 404


# ---- a suggestion is not the user's statement (D-40: it needs their explicit yes) -----------------------------

def test_a_suggestion_alone_is_not_the_users_fact_and_is_saved_only_with_their_explicit_yes(client, deps, cv_repo):
    with_provider(deps)
    lead_id = northwind(client)
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    before = bank_bytes(cv_repo)
    target = {"target": "entry", "section": "AI Projects"}
    for said in ("", idea["what_to_build"]):                       # nothing typed, or the suggestion pasted back
        draft = draft_of(client, lead_id, said=said, idea_id=idea["id"])
        assert draft["source"] == "idea" and draft["idea"]["title"] == idea["title"]
        assert {f["field"] for f in draft["added"]} >= {"title", "bullets.0"}          # none of it is something they wrote
        for step in ("preview", "write"):
            r = client.post(f"/api/projects/drafts/{draft['id']}/{step}", json=target)
            assert r.status_code == 409 and r.json()["error"]["code"] == "added_words"
            assert "suggestion" in r.json()["error"]["message"]
        assert bank_bytes(cv_repo) == before
    done = client.post(f"/api/projects/drafts/{draft['id']}/write", json={**target, "accept_added": True})
    assert done.status_code == 200 and done.json()["draft"]["written"]["confirmed_added"] is True
    assert idea["title"] in (cv_repo / "master_cv.tex").read_text()


def test_an_idea_with_the_users_own_text_is_their_statement(client, deps):
    provider = with_provider(deps)
    lead_id = northwind(client)
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    draft = draft_of(client, lead_id, said=SAID, idea_id=idea["id"])
    assert (draft["source"], draft["added"]) == ("said", []) and "<idea>" in provider.requests[-1].user
    assert idea["title"] not in " ".join([draft["project"]["title"], *draft["project"]["bullets"]])


# ---- Commit & push -----------------------------------------------------------------------------------------

def test_a_project_the_app_wrote_is_offered_by_the_next_commit_and_push(app, cv_repo, remote):
    deps, client = app
    with_provider(deps)
    draft = draft_of(client, northwind(client), said=SAID)
    assert client.get("/api/git/status").json()["files"] == []
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "entry", "section": "AI Projects"}).status_code == 200
    assert client.get("/api/git/status").json()["files"] == ["master_cv.tex"]
    pushed = client.post("/api/git/commit-push", json={}).json()
    assert pushed["pushed"] is True and pushed["files"] == ["master_cv.tex"]
    assert "\\begin{rSubsection}{End-to-end pipeline}" in git(remote, "show", "main:master_cv.tex")


# ---- found by the independent review -----------------------------------------------------------------------------

def test_the_users_yes_is_for_the_words_they_saw(client, deps, cv_repo):
    """The tick was sent as a bare yes: words typed after it were written as "confirmed"."""
    with_provider(deps)
    draft = draft_of(client, northwind(client), said=SAID + " [fake:embellish]")
    seen = [w for f in draft["added"] for w in f["words"]]
    target = {"target": "entry", "section": "AI Projects", "accept_added": True}
    edited = client.put(f"/api/projects/drafts/{draft['id']}", json={
        **draft["project"], "said": draft["said"], "bullets": [draft["project"]["bullets"][0], "Led a team of 12 senior engineers."]}).json()["draft"]
    assert "engineers" in [w for f in edited["added"] for w in f["words"]]
    before = bank_bytes(cv_repo)
    for step in ("preview", "write"):
        r = client.post(f"/api/projects/drafts/{draft['id']}/{step}", json={**target, "accepted": seen})
        assert r.status_code == 409 and r.json()["error"]["code"] == "added_words" and "engineers" in r.json()["error"]["message"]
    assert bank_bytes(cv_repo) == before
    now = [w for f in edited["added"] for w in f["words"]]
    assert client.post(f"/api/projects/drafts/{draft['id']}/preview", json={**target, "accepted": now}).status_code == 200


def test_the_entry_of_a_suggestion_pasted_into_you_said_is_still_the_suggestion(client, deps, cv_repo):
    with_provider(deps)
    lead_id = northwind(client)
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    draft = draft_of(client, lead_id, idea_id=idea["id"])
    pasted = " ".join([draft["project"]["title"], *draft["project"]["bullets"]])
    edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": pasted}).json()["draft"]
    assert edited["source"] == "idea" and edited["added"]
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "entry", "section": "AI Projects"}).status_code == 409
    own = client.put(f"/api/projects/drafts/{draft['id']}", json={
        **draft["project"], "said": pasted + " I built this in March on the NYC taxi data and published it."}).json()["draft"]
    assert own["source"] == "said"                                   # something of their own: their statement
