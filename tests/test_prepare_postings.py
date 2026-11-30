"""T152 — "Prepare all five" does not tailor to a job title alone unless the user says so.

Three AI requests per job were spent on jobs without a posting: the CV, the letter and the answers were then written
from the title only. Now the offer says how many of the five have no posting; the click first tries to read them
from the job pages (LinkedIn is never read); what still has none is asked about — skip (and paste the posting later)
or, on an explicit choice, prepare from the title only."""
import pytest

from jobhunt.posting import PostingBlocked, PostingText
from tests.conftest import make_client, make_deps
from tests.test_api_projects import counted, used
from tests.test_best_five import best, clear
from tests.test_today import add_job, today

POSTING = "Werkstudent AI Agents (m/w/d). You build agents with Python. 20 hours per week, Berlin."


def fetcher(readable):
    seen = []

    def fetch(url):
        seen.append(url)
        if url in readable:
            return PostingText(text=POSTING, url=url)
        raise PostingBlocked("blocked")

    fetch.seen = seen
    return fetch


@pytest.fixture
def setup(paths, clock):
    """Five jobs: two with a posting, one whose page can be read, one whose page is blocked, one on LinkedIn only."""
    fetch = fetcher({"https://readable.example/job"})
    deps = make_deps(paths, clock, fetch_posting=fetch)
    client = make_client(deps)
    counted(deps)
    clear(client)
    job = lambda company, **more: add_job(client, company, fit="high", location="Berlin", title="Werkstudent AI Agents", **more)["id"]
    ids = {"has1": job("Has One"), "has2": job("Has Two"), "readable": job("Readable", url="https://readable.example/job"),
           "blocked": job("Blocked", url="https://blocked.example/job"), "linkedin": job("Linked", url="https://www.linkedin.com/jobs/view/1")}
    for key in ("has1", "has2"):
        assert client.put(f"/api/leads/{ids[key]}/posting", json={"text": POSTING}).status_code == 200
    client.post("/api/today/seen", json={})
    assert {i["lead_id"] for i in best(client)} == set(ids.values())
    return client, deps, ids, fetch


def offer(client):
    return next(s for s in today(client)["sections"] if s["key"] == "best5")["prepare"]


def queue(client):
    return client.get("/api/pack-queue").json()["queue"]


def test_the_offer_says_how_many_of_the_five_have_no_posting(setup):
    client, deps, ids, fetch = setup
    made = offer(client)
    assert made["jobs"] == 5 and made["no_posting"] == 3
    assert made["requests"] == 6                       # what is certain: three requests for each job that has its posting
    assert fetch.seen == []                            # the list itself reads no job page


def test_the_click_reads_the_postings_first_and_asks_about_the_rest(setup):
    client, deps, ids, fetch = setup
    spent = used(deps)
    r = client.post("/api/today/best5/prepare", json={})
    assert r.status_code == 200, r.text
    ask = r.json()["ask"]
    assert fetch.seen == ["https://readable.example/job", "https://blocked.example/job"]          # LinkedIn is never read
    assert ask["with_posting"] == 3 and ask["requests"] == 9 and ask["requests_title_only"] == 6
    missing = {m["lead_id"]: m for m in ask["missing"]}
    assert set(missing) == {ids["blocked"], ids["linkedin"]}
    assert "LinkedIn" in missing[ids["linkedin"]]["why"] and "blocked.example" in missing[ids["blocked"]]["why"]
    assert missing[ids["blocked"]]["href"] == f"#/lead/{ids['blocked']}/posting"
    # nothing was spent, saved or queued by asking
    assert used(deps) == spent and queue(client)["status"] == "idle"
    assert not any(l["saved"] for l in client.get("/api/leads").json()["leads"])
    assert client.get(f"/api/leads/{ids['readable']}").json()["posting"]["source"] == "fetched"


def test_skip_prepares_only_the_jobs_with_a_posting(setup):
    client, deps, ids, fetch = setup
    client.post("/api/today/best5/prepare", json={})
    r = client.post("/api/today/best5/prepare", json={"without_posting": "skip"})
    assert r.status_code == 202, r.text
    assert {i["lead_id"] for i in queue(client)["items"]} == {ids["has1"], ids["has2"], ids["readable"]}
    assert {m["lead_id"] for m in r.json()["skipped"]} == {ids["blocked"], ids["linkedin"]}
    leads = {l["id"]: l for l in client.get("/api/leads").json()["leads"]}
    assert not leads[ids["blocked"]]["saved"] and leads[ids["blocked"]]["cv_versions"] == 0
    assert leads[ids["has1"]]["saved"] and leads[ids["has1"]]["cv_versions"] == 1
    assert len(fetch.seen) == 2                         # the answer to the question does not read the pages again


def test_title_only_is_an_explicit_choice(setup):
    client, deps, ids, fetch = setup
    client.post("/api/today/best5/prepare", json={})                 # the question comes first
    r = client.post("/api/today/best5/prepare", json={"without_posting": "title_only"})
    assert r.status_code == 202, r.text
    assert {i["lead_id"] for i in queue(client)["items"]} == set(ids.values()) and r.json()["skipped"] == []
    assert client.post("/api/today/best5/prepare", json={"without_posting": "sure"}).status_code == 422


def test_five_jobs_with_their_postings_are_prepared_on_the_click(setup):
    client, deps, ids, fetch = setup
    for key in ("readable", "blocked", "linkedin"):
        client.put(f"/api/leads/{ids[key]}/posting", json={"text": POSTING})
    assert offer(client)["no_posting"] == 0 and offer(client)["requests"] == 15
    r = client.post("/api/today/best5/prepare", json={})
    assert r.status_code == 202 and len(queue(client)["items"]) == 5 and fetch.seen == []


def test_skip_with_no_posting_at_all_prepares_nothing(paths, clock):
    deps = make_deps(paths, clock, fetch_posting=fetcher(set()))
    client = make_client(deps)
    counted(deps)
    clear(client)
    for n in range(2):
        add_job(client, f"Company {n}", fit="high", location="Berlin", title="Werkstudent AI Agents")
    client.post("/api/today/seen", json={})
    spent = used(deps)
    ask = client.post("/api/today/best5/prepare", json={}).json()["ask"]
    assert ask["with_posting"] == 0 and len(ask["missing"]) == 2 and "no link" in ask["missing"][0]["why"]
    r = client.post("/api/today/best5/prepare", json={"without_posting": "skip"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_postings"
    assert used(deps) == spent and queue(client)["status"] == "idle"


# ---- review 17: the answer is about the jobs the question named; a posting read at the click can rule a job out ----------

FULL_TIME = "Data Engineer. Vollzeit, 40 Stunden pro Woche. Unbefristete Festanstellung."


def test_title_only_prepares_the_jobs_the_question_named_and_no_others(paths, clock):
    urls = {f"https://full{n}.example/job" for n in range(4)}

    def fetch(url):
        if url in urls:
            return PostingText(text=FULL_TIME, url=url)
        raise PostingBlocked("blocked")

    deps = make_deps(paths, clock, fetch_posting=fetch)
    client = make_client(deps)
    counted(deps)
    clear(client)
    for n in range(4):                       # four jobs whose page says: full-time — no job for a working student
        add_job(client, f"Full {n}", fit="high", location="Berlin", title="Werkstudent AI Agents", url=f"https://full{n}.example/job")
    blocked = add_job(client, "Blocked", fit="high", location="Berlin", title="Werkstudent AI Agents", url="https://blocked.example/job")["id"]
    for n in range(4):
        add_job(client, f"Sixth {n}", fit="med", location="Berlin", title="Werkstudent AI Agents")
    client.post("/api/today/seen", json={})
    spent = used(deps)
    ask = client.post("/api/today/best5/prepare", json={}).json()["ask"]
    assert [m["lead_id"] for m in ask["missing"]] == [blocked] and ask["jobs"] == 1 and ask["with_posting"] == 0
    assert len(ask["ruled_out"]) == 4 and "Full 0" in {r["company"] for r in ask["ruled_out"]}
    r = client.post("/api/today/best5/prepare", json={"without_posting": "title_only"})
    assert r.status_code == 202, r.text
    assert [i["lead_id"] for i in queue(client)["items"]] == [blocked]            # not the four that moved up meanwhile
    assert used(deps) - spent <= 3


def test_a_job_whose_posting_rules_it_out_is_not_prepared_at_the_click(paths, clock):
    deps = make_deps(paths, clock, fetch_posting=lambda url: PostingText(text=FULL_TIME, url=url))
    client = make_client(deps)
    counted(deps)
    clear(client)
    add_job(client, "Only", fit="high", location="Berlin", title="Werkstudent AI Agents", url="https://only.example/job")
    client.post("/api/today/seen", json={})
    spent = used(deps)
    r = client.post("/api/today/best5/prepare", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_prepare", r.text
    assert "full-time" in r.json()["error"]["message"] or "posting" in r.json()["error"]["message"]
    assert used(deps) == spent and queue(client)["status"] == "idle"


def test_an_answer_without_a_question_is_refused(setup):
    client, deps, ids, fetch = setup
    r = client.post("/api/today/best5/prepare", json={"without_posting": "title_only"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "ask_first"
    assert queue(client)["status"] == "idle" and fetch.seen == []
