"""T26 — posting from the browser (S2): the bookmarklet's hand-over route. Nothing is fetched."""
import json
import stat
from urllib.parse import unquote

import pytest

from tests.conftest import make_client, make_deps
from tests.test_api_leads import lead_of

TEXT = ("Working Student (f/m/d) - AI agent development. You build agents with us, 16-20 hours per week during the "
        "semester. You are enrolled at a university in Berlin and know Python.")


@pytest.fixture
def fetched(deps):
    calls = []
    deps.fetch_posting = lambda url: calls.append(url)
    return calls


@pytest.fixture
def token(client):
    return client.get("/api/postings/inbox/bookmarklet").json()["token"]


def hand_over(client, token, url, text=TEXT):
    return client.post("/api/postings/inbox", json={"token": token, "url": url, "text": text})


def test_text_for_a_known_linkedin_job_lands_on_that_lead_with_the_working_student_check(client, token, fetched):
    lead = lead_of(client, "Blue Yonder Labs")
    r = hand_over(client, token, "https://www.linkedin.com/jobs/view/4000000021/?trk=public_jobs&refId=abc")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["matched"] is True and body["lead"]["id"] == lead["id"]
    posting = client.get(f"/api/leads/{lead['id']}").json()["posting"]
    assert posting["text"] == TEXT and posting["source"] == "browser"
    assert posting["url"] == "https://www.linkedin.com/jobs/view/4000000021/?trk=public_jobs&refId=abc"
    assert posting["ws_check"] == {"ok": True, "reasons": [], "hours": "16–20 h/week"}
    assert fetched == []                                                     # the app requested nothing


@pytest.mark.parametrize("url", [
    "https://www.linkedin.com/jobs/search/?currentJobId=4000000021&keywords=werkstudent",
    "https://www.linkedin.com/jobs/collections/recommended/?currentJobId=4000000021",
    "https://de.linkedin.com/jobs/view/working-student-ai-agent-development-at-blue-yonder-labs-4000000021",
])
def test_linkedin_pages_that_show_the_job_in_another_url_shape_are_matched_too(client, token, url):
    r = hand_over(client, token, url)
    assert r.json()["matched"] is True and r.json()["lead"]["company"] == "Blue Yonder Labs"


def test_unknown_page_is_offered_as_a_new_job_and_nothing_is_stored(client, deps, token, fetched):
    before = len(client.get("/api/leads").json()["leads"])
    r = hand_over(client, token, "https://careers.unknown.example/jobs/77")
    assert r.status_code == 200 and r.json() == {"matched": False, "url": "https://careers.unknown.example/jobs/77",
                                                 "lead": None, "posting": None, "auto_analysis": False}
    assert len(client.get("/api/leads").json()["leads"]) == before and fetched == []


def test_without_the_right_token_nothing_is_accepted(client, token):
    lead = lead_of(client, "Blue Yonder Labs")
    url = "https://www.linkedin.com/jobs/view/4000000021/"
    for wrong in ("", "nope", token + "x", token[:-1]):
        r = hand_over(client, wrong, url)
        assert r.status_code == 403 and r.json()["error"]["code"] == "bad_token"
    r = client.post("/api/postings/inbox", json={"url": url, "text": TEXT})
    assert r.status_code in (403, 422)
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"] is None


def test_the_token_does_not_open_the_route_to_other_origins(client, token):
    body = {"token": token, "url": "https://www.linkedin.com/jobs/view/4000000021/", "text": TEXT}
    r = client.post("/api/postings/inbox", json=body, headers={"Origin": "https://www.linkedin.com"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf"
    bare = make_client(client.app.state.deps)
    del bare.headers["X-JobHunt"]
    assert bare.post("/api/postings/inbox", json=body).status_code == 403


def test_empty_or_oversized_text_and_non_http_urls_are_refused(client, token):
    assert hand_over(client, token, "https://www.linkedin.com/jobs/view/4000000021/", text="   ").status_code == 422
    assert hand_over(client, token, "https://www.linkedin.com/jobs/view/4000000021/", text="x" * 200_001).status_code == 422
    assert hand_over(client, token, "javascript:alert(1)").status_code == 422
    assert hand_over(client, token, "file:///etc/passwd").status_code == 422


def test_token_is_made_once_per_install_and_kept_private(client, deps, paths, clock, token):
    assert len(token) >= 20
    again = make_client(make_deps(paths, clock))
    assert again.get("/api/postings/inbox/bookmarklet").json()["token"] == token      # survives a restart
    file = paths.home / "inbox_token"
    assert file.read_text().strip() == token and stat.S_IMODE(file.stat().st_mode) == 0o600
    assert token not in json.dumps(client.get("/api/settings").json())


def test_bookmarklet_opens_the_app_with_the_selection_and_requests_nothing_itself(client, token):
    code = client.get("/api/postings/inbox/bookmarklet").json()["bookmarklet"]
    assert code.startswith("javascript:")
    script = unquote(code)
    assert "http://127.0.0.1:8765/#/inbox/" in script and token in script
    assert "getSelection" in script and "location.href" in script and "window.open" in script
    assert "fetch(" not in script and "XMLHttpRequest" not in script
