""""Projects for this job" over HTTP: ideas are stored per job and only ever advice; the user's own project is
reformulated (one request), the words it says beyond their text are marked, and it is written into master_cv.tex
only on the click."""
import sqlite3

from jobhunt.ai import AIUnavailable
from jobhunt.ai.fake import FakeProvider
from jobhunt.profile import load_profile
from jobhunt.store import MIGRATIONS, Store
from tests.conftest import make_client
from tests.helpers import BSC, NEW, SAID, app, bank_bytes, budget_used, counted, draft_of, git, lead_of, make_cv, northwind, recorder, remote, with_provider  # noqa: F401 — fixtures: the CV repo as a git repository

POSTING = "Working student data quality management: Great Expectations, dbt, Airflow, Kubernetes and SQL."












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
    assert store.list_project_drafts(1) == []
    assert store.get_lead(1)["company"] == "A"                         # what was there is still there


def test_the_daily_budget_stops_a_draft_and_nothing_is_sent(client, deps):
    provider = counted(deps)
    client.put("/api/settings", json={"ai_daily_budget": 1})
    lead_id = northwind(client)
    assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID}).status_code == 200
    asked = len(provider.requests)
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID})
    assert r.status_code == 429 and r.json()["error"]["code"] == "budget_reached" and len(provider.requests) == asked


def test_a_provider_problem_is_an_error_envelope_and_stores_nothing(client, deps):
    provider = FakeProvider({"project_entry": AIUnavailable("down")})
    deps.provider_factory = lambda: provider
    lead_id = northwind(client)
    assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID}).status_code == 502
    view = client.get(f"/api/leads/{lead_id}/projects").json()
    assert view["drafts"] == []


# ---- the user's own project ---------------------------------------------------------------------------------

def test_the_users_text_becomes_a_draft_with_one_request_and_nothing_is_written(client, deps, cv_repo):
    provider = counted(deps)
    lead_id = northwind(client)
    before, count = bank_bytes(cv_repo), budget_used(deps)
    draft = draft_of(client, lead_id, said=SAID)
    assert budget_used(deps) == count + 1 and provider.requests[-1].task == "project_entry"
    assert (draft["said"], draft["source"], draft["added"], draft["written"]) == (SAID, "said", [], None)
    assert draft["project"]["title"] == "End-to-end pipeline" and len(draft["project"]["bullets"]) == 1
    assert bank_bytes(cv_repo) == before
    assert client.get(f"/api/leads/{lead_id}/projects").json()["drafts"] == [draft]


def test_without_a_text_no_request_is_spent(client, deps):
    lead_id = northwind(client)
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": "  "})
    assert r.status_code == 422 and "what you built" in r.json()["error"]["message"] and budget_used(deps) == 0
    assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": SAID, "idea_id": 1}).status_code == 422   # ideas are gone


def test_words_the_ai_added_are_marked_and_the_user_decides(client, deps, cv_repo):
    with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID + " [fake:embellish]")
    assert [f["field"] for f in draft["added"]] == ["bullets.0"]
    assert draft["added"][0]["words"] == ["Kubernetes", "datasets", "senior", "researcher", "40"]
    before = bank_bytes(cv_repo)
    target = {"target": "entry", "section": "AI Projects"}
    preview = client.post(f"/api/projects/drafts/{draft['id']}/preview", json=target)
    assert preview.status_code == 200 and "Kubernetes" in preview.json()["diff"] and bank_bytes(cv_repo) == before

    # the user removes them …
    bullet = draft["project"]["bullets"][0].replace(" on Kubernetes for 40 datasets as senior researcher", "")
    edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "bullets": [bullet], "said": draft["said"]})
    assert edited.status_code == 200 and edited.json()["draft"]["added"] == []
    # … or states them: then nothing is marked
    stated = client.put(f"/api/projects/drafts/{draft['id']}", json={
        **draft["project"], "said": SAID + ", deployed on Kubernetes for 40 datasets, as senior researcher"})
    assert stated.json()["draft"]["added"] == []
    # … or keeps them as they are: marked, and written on the click all the same
    again = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": SAID}).json()["draft"]
    assert again["added"]
    written = client.post(f"/api/projects/drafts/{draft['id']}/write", json=target)
    assert written.status_code == 200 and "Kubernetes" in (cv_repo / "master_cv.tex").read_text()


def test_an_edit_costs_no_request_and_is_checked_again(client, deps):
    provider = with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID)
    asked = len(provider.requests)
    r = client.put(f"/api/projects/drafts/{draft['id']}", json={
        "said": SAID, "title": "Image Sorting Pipeline", "subtitle": "Data Quality / ML", "link": "",
        "bullets": ["Built an end-to-end pipeline that tests image sorting impact on ML models.", "Extended ORBIT with Spark."]})
    edited = r.json()["draft"]
    assert len(provider.requests) == asked
    assert {f["field"]: f["words"] for f in edited["added"]} == {"subtitle": ["Data", "Quality"], "bullets.1": ["Spark"]}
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


# ---- written on this Mac only ------------------------------------------------------------------------------

def test_a_project_the_app_wrote_changes_the_bank_and_is_never_committed(app, cv_repo, remote, recorder):
    deps, client = app
    with_provider(deps)
    draft = draft_of(client, northwind(client), said=SAID)
    head = git(remote, "rev-parse", "main")
    recorder.commands.clear()
    assert client.post(f"/api/projects/drafts/{draft['id']}/write", json={"target": "entry", "section": "AI Projects"}).status_code == 200
    assert "\\begin{rSubsection}{End-to-end pipeline}" in (cv_repo / "master_cv.tex").read_text()
    assert git(cv_repo, "status", "--porcelain").splitlines() == [" M master_cv.tex"]
    assert git(remote, "rev-parse", "main") == head
    assert not [c for c in recorder.commands if c and c[0] in ("add", "commit", "push")]


def test_every_field_is_marked_where_it_says_more_than_the_users_text(client, deps, cv_repo):
    with_provider(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said=SAID)
    clean = draft["project"]
    for change in ({"title": "Kubernetes Platform"}, {"subtitle": "Spark"}, {"link": "github.com/x/y"},
                   {"bullets": [clean["bullets"][0], "Led a team of 12 engineers."]},
                   {"bullets": ["Deployed on Kubernetes."]}):
        edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**clean, **change, "said": SAID}).json()["draft"]
        assert edited["added"], change
