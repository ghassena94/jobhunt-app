"""Over HTTP: the first-run setup (`GET /api/meta` → `setup`, `/api/setup`) — connect an AI → upload your CV → your
profile → set up job alerts → fetch new jobs (the AI first: a PDF or Word CV is read with it). A new candidate gets from an empty data/ folder to their first Jobs without
help; every step can be skipped and done later; the card on Home is gone when every step is done or skipped."""
import dataclasses
import sys
from urllib.parse import parse_qs, urlsplit

import pytest

from jobhunt.config import Paths
from tests.conftest import make_client, make_deps
from tests.helpers import LINKEDIN_TEXT, FakeImap, _raw, cli_client, docx_of, setup, steps

KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"
PASSWORD = "abcdabcdabcdabcd"
KEYS = ["ai", "cv", "targets", "profile", "alerts", "fetch"]


def new_install(tmp_path, clock, provider=None, **kw):
    """A fresh clone: an empty data/ folder, no AI, nothing in the database. `tectonic` is any program that exists, so
    the test does not depend on the real one being installed."""
    paths = dataclasses.replace(Paths.from_env({}, app_root=tmp_path / "jobhunt-app"), tectonic_bin=sys.executable)
    deps = make_deps(paths, clock, provider_override=provider, **kw)
    return deps, make_client(deps)


@pytest.fixture
def fresh(tmp_path, clock):
    return new_install(tmp_path, clock)


def student_cv() -> bytes:
    return docx_of([("Mia Student", False), ("mia@student.example", False), ("## Education", False),
                    ("B.Sc. Business Informatics|2023 – 2026|Example University|Munich", False),
                    ("Built a dashboard for the student council in Python.", True),
                    ("## Experience", False), ("Tutor|2024 – 2025|Example University|Munich", False),
                    ("Explained SQL to 40 first-year students each week.", True),
                    ("## Skills", False), ("Tools: Python, SQL, Excel", False)])


def test_a_fresh_data_folder_opens_the_flow_with_six_steps_in_order(fresh):
    deps, client = fresh
    view = setup(client)
    assert view["needed"] is True and view["done"] == 0
    assert [(s["key"], s["title"], s["done"], s["skipped"]) for s in view["steps"]] == [
        ("ai", "Connect an AI", False, False), ("cv", "Upload your CV", False, False), ("targets", "Your targets", False, False), ("profile", "Your profile", False, False),
        ("alerts", "Set up job alerts", False, False), ("fetch", "Fetch new jobs", False, False)]
    first = view["steps"][0]
    assert first["action"] == {"label": "Connect an AI", "href": "#/setup/ai"}
    assert steps(client)["cv"]["action"] == {"label": "Upload your CV", "href": "#/connect/import"}
    assert client.get("/api/meta").json()["workspace"]["state"] in ("not_found", "needs_import")
    assert client.get("/api/setup").json() == view
    ai = steps(client)["ai"]
    assert "docker compose exec jobhunt claude" in ai["detail"] and "docker compose exec jobhunt codex login" in ai["detail"]


def test_uploading_a_student_cv_leads_to_a_saved_bank_kept_in_data(tmp_path, clock):
    deps, client = new_install(tmp_path, clock, provider="fake")
    cv = student_cv()                    # built once: a .docx carries the time it was made, to the second
    read = client.post("/api/workspace/import/read?name=Mia CV.docx", content=cv,
                       headers={"Content-Type": "application/octet-stream"})
    assert read.status_code == 200, read.text
    proposed = client.post("/api/workspace/import/propose", json={"source_id": read.json()["source_id"]}).json()
    proposal = {**proposed["proposal"], "summary": "Built a dashboard for the student council in Python."}
    wrote = client.post("/api/workspace/import/write", json={"source_id": read.json()["source_id"], "proposal": proposal})
    assert wrote.status_code == 200, wrote.text
    cv_repo = tmp_path / "jobhunt-app" / "data" / "cv_repo"
    assert (cv_repo / "master_cv.tex").is_file() and (cv_repo / "Mia_CV.docx").read_bytes() == cv
    assert "Mia_CV.docx" in wrote.json()["written"]
    step = steps(client)["cv"]
    assert step["done"] is True and step["action"] is None and "bullets" in step["detail"]
    assert client.get("/api/meta").json()["workspace"]["state"] == "ready"


def test_the_same_upload_twice_is_kept_once_and_another_file_of_that_name_beside_it(tmp_path):
    from jobhunt.cvimport.service import keep_upload
    assert keep_upload(tmp_path, "cv.pdf", b"one") == "cv.pdf"
    assert keep_upload(tmp_path, "cv.pdf", b"one") is None
    assert keep_upload(tmp_path, "../../etc/cv.pdf", b"two") == "cv-2.pdf"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["cv-2.pdf", "cv.pdf"]


def test_saving_the_profile_finishes_step_two(fresh):
    _, client = fresh
    assert "a Master student anywhere" in steps(client)["profile"]["detail"]
    client.put("/api/settings", json={"alert_places": ["Munich"], "alert_remote": True, "max_hours": 16})
    profile = steps(client)["profile"]
    assert profile["done"] is True and profile["detail"].startswith(
        "Working-student jobs for a Master student in Munich, or remote in Germany, at most 16 h")
    client.put("/api/settings", json={"student_level": "Bachelor"})
    assert "for a Bachelor student" in steps(client)["profile"]["detail"]
    client.put("/api/settings", json={"weekly_goal": 3})
    assert steps(client)["profile"]["done"] is True


def test_a_saved_api_key_is_not_yet_a_connected_ai_and_the_card_never_carries_the_key(fresh):
    _, client = fresh
    client.put("/api/settings", json={"provider": "anthropic", "anthropic_api_key": KEY})
    ai = steps(client)["ai"]
    assert ai["done"] is False and "Test connection" in ai["detail"]
    assert "TESTKEY" not in client.get("/api/meta").text + client.get("/api/setup").text


def test_choosing_a_subscription_that_is_not_logged_in_leaves_the_ai_step_open(paths, clock, monkeypatch, tmp_path):
    """The CLI is in the image, so it always answers `--version`: only a test that went through connects the AI."""
    client = cli_client(paths, clock, monkeypatch, tmp_path, mode="auth")
    assert client.get("/api/meta").json()["provider"]["connected"] is True          # the CLI is there …
    assert client.post("/api/settings/test", json={}).json()["ok"] is False         # … but not logged in
    ai = steps(client)["ai"]
    assert ai["done"] is False and ai["action"] == {"label": "Connect an AI", "href": "#/setup/ai"}
    assert "docker compose exec jobhunt claude" in ai["detail"]
    client.post("/api/setup/steps/ai/skip")
    assert steps(client)["ai"]["skipped"] is True and setup(client)["needed"] is True


def test_a_test_that_went_through_connects_the_ai_and_another_provider_opens_the_step_again(paths, clock, monkeypatch, tmp_path):
    client = cli_client(paths, clock, monkeypatch, tmp_path)
    assert steps(client)["ai"]["done"] is False
    assert client.post("/api/settings/test", json={}).json()["ok"] is True
    ai = steps(client)["ai"]
    assert ai["done"] is True and ai["detail"] == "Connected: your Claude subscription · claude-opus-5-5"
    client.put("/api/settings", json={"provider": "anthropic", "anthropic_api_key": KEY})
    assert steps(client)["ai"]["done"] is False


def test_every_step_can_be_skipped_and_taken_up_again_and_the_card_goes_when_all_are_done_or_skipped(fresh):
    _, client = fresh
    for key in KEYS[:-1]:
        r = client.post(f"/api/setup/steps/{key}/skip")
        assert r.status_code == 200 and next(s for s in r.json()["steps"] if s["key"] == key)["skipped"] is True
    assert setup(client)["needed"] is True
    assert client.post("/api/setup/steps/fetch/skip").json()["needed"] is False
    assert setup(client)["needed"] is False and setup(client)["done"] == 0
    back = client.delete("/api/setup/steps/alerts/skip").json()
    assert back["needed"] is True and next(s for s in back["steps"] if s["key"] == "alerts")["skipped"] is False
    assert client.post("/api/setup/steps/nope/skip").status_code == 404


def test_the_alert_guide_links_name_the_profiles_cities(fresh):
    _, client = fresh
    client.put("/api/settings", json={"alert_places": ["Munich", "Augsburg"], "alert_remote": True, "remote_country": "Germany"})
    guide = client.get("/api/setup/alert-guide").json()
    names = [p["name"] for p in guide["platforms"]]
    assert names[:2] == ["LinkedIn", "Indeed"] and set(names) == {"LinkedIn", "Indeed", "StepStone", "Glassdoor"}
    linkedin = next(p for p in guide["platforms"] if p["name"] == "LinkedIn")
    query = [parse_qs(urlsplit(link["url"]).query) for link in linkedin["searches"][0]["links"]]
    assert [(q["keywords"], q["location"]) for q in query[:2]] == [(["Werkstudent"], ["Munich"]), (["Werkstudent"], ["Augsburg"])]
    assert query[2]["location"] == ["Germany"] and query[2]["f_WT"] == ["2"]                  # remote
    indeed = next(p for p in guide["platforms"] if p["name"] == "Indeed")
    assert [parse_qs(urlsplit(l["url"]).query)["l"][0] for l in indeed["searches"][0]["links"]] == ["Munich", "Augsburg", "Germany"]
    assert all(urlsplit(l["url"]).hostname == "de.indeed.com" for l in indeed["searches"][0]["links"])
    stepstone = next(p for p in guide["platforms"] if p["name"] == "StepStone")
    assert stepstone["optional"] is True and [l["url"] for l in stepstone["searches"][0]["links"]] == [
        "https://www.stepstone.de/jobs/werkstudent/in-muenchen", "https://www.stepstone.de/jobs/werkstudent/in-augsburg"]
    assert all("alert" in p["how"].lower() or "jobagent" in p["how"].lower() for p in guide["platforms"])
    assert [len(p["searches"]) for p in guide["platforms"]] == [1, 1, 1, 1] and guide["without_search"] == []        # no targets yet
    assert guide["label"] == "Job Alerts" and any("Skip the Inbox" in s for s in guide["gmail"])
    assert any("apppasswords" in s for s in guide["gmail"])


def test_a_city_with_an_umlaut_is_spelled_for_stepstone(fresh):
    _, client = fresh
    client.put("/api/settings", json={"alert_places": ["München", "Köln"]})
    stepstone = next(p for p in client.get("/api/setup/alert-guide").json()["platforms"] if p["name"] == "StepStone")
    assert [l["url"].rsplit("/", 1)[1] for l in stepstone["searches"][0]["links"]] == ["in-muenchen", "in-koeln"]


def test_test_mailbox_says_it_works_or_why_not(fresh):
    deps, client = fresh
    assert client.post("/api/alerts/test").json() == {
        "ok": False, "code": "not_connected", "message": "Connect the mailbox first: your Gmail address and the app password."}
    box = FakeImap([_raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", "Thu, 03 Dec 2026 07:00:00 +0100",
                         text=LINKEDIN_TEXT, ident="<li-1@linkedin.com>")], password=PASSWORD)
    deps.mail_connect = box
    assert client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": PASSWORD}).status_code == 200
    ok = client.post("/api/alerts/test").json()
    assert ok["ok"] is True and "the label “Job Alerts” is there (1 e-mail in it)" in ok["message"]
    assert box.readonly is True and PASSWORD not in str(ok)
    assert steps(client)["alerts"]["done"] is True

    box.password = "zzzzzzzzzzzzzzzz"                     # the app password was revoked in Google
    wrong = client.post("/api/alerts/test").json()
    assert wrong["ok"] is False and wrong["message"].startswith("Wrong password") and PASSWORD not in str(wrong)
    box.password, box.label = PASSWORD, False             # the Gmail filter's label was deleted
    missing = client.post("/api/alerts/test").json()
    assert missing["ok"] is False and "There is no Gmail label “Job Alerts”" in missing["message"]


def test_the_first_fetch_finishes_the_last_step(fresh):
    deps, client = fresh
    deps.mail_connect = FakeImap([_raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", "Thu, 03 Dec 2026 07:00:00 +0100",
                                       text=LINKEDIN_TEXT, ident="<li-1@linkedin.com>")], password=PASSWORD)
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": PASSWORD})
    assert steps(client)["fetch"]["done"] is False
    assert client.post("/api/alerts/fetch").json()["new"] >= 1
    assert steps(client)["fetch"]["done"] is True and steps(client)["fetch"]["action"] is None


def test_a_bank_that_does_not_parse_and_a_missing_tectonic_are_said(paths, clock, cv_repo):
    client = make_client(make_deps(dataclasses.replace(paths, tectonic_bin="no-such-tectonic-binary"), clock))
    assert steps(client)["cv"]["detail"] == "tectonic not found — start JobHunt with Docker (it is in the image), or install tectonic for ./run.sh"
    assert steps(client)["cv"]["done"] is False
    bank = cv_repo / "master_cv.tex"
    bank.write_text(bank.read_text(encoding="utf-8").replace(r"\begin{document}", r"\begin{dokument}"), encoding="utf-8")
    detail = steps(client)["cv"]["detail"]
    assert detail.startswith("Your bullet bank could not be read: ") and "master_cv.tex" in detail


def test_test_mailbox_says_why_when_gmail_answers_with_an_error_after_the_login(fresh):
    import imaplib
    deps, client = fresh
    box = FakeImap([], password=PASSWORD)

    def broken(*a, **kw):
        raise imaplib.IMAP4.error("LIST failed: connection dropped")
    box.list = broken
    deps.mail_connect = box
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": PASSWORD})
    r = client.post("/api/alerts/test")
    assert r.status_code == 200 and r.json()["ok"] is False and "Gmail answered with an error" in r.json()["message"]


def test_the_alert_guide_has_a_search_for_every_target_with_search_words(fresh):
    _, client = fresh
    client.put("/api/settings", json={"alert_places": ["Berlin", "Köln"], "alert_remote": True, "remote_country": "Germany"})
    client.put("/api/targets", json={"targets": [{"name": "Tax & audit", "keywords": ["steuer"], "search": "Steuern"},
                                                 {"name": "UX design", "keywords": ["ux"]}, {"name": "Lab", "keywords": ["labor"], "search": ""}]})
    guide = client.get("/api/setup/alert-guide").json()
    linkedin, indeed, stepstone, glassdoor = guide["platforms"]
    assert [(s["name"], s["keyword"]) for s in linkedin["searches"]] == [
        ("", "Werkstudent"), ("Tax & audit", "Werkstudent Steuern"), ("UX design", "Werkstudent UX design")]        # a new target without the words: its name
    assert guide["without_search"] == ["Lab"]
    query = [parse_qs(urlsplit(link["url"]).query) for link in linkedin["searches"][1]["links"]]
    assert [(q["keywords"], q["location"]) for q in query] == [(["Werkstudent Steuern"], [p]) for p in ("Berlin", "Köln", "Germany")]
    assert parse_qs(urlsplit(indeed["searches"][1]["links"][2]["url"]).query)["q"] == ["Werkstudent Steuern remote"]
    assert [link["url"] for link in stepstone["searches"][2]["links"]] == [
        "https://www.stepstone.de/jobs/werkstudent-ux-design/in-berlin", "https://www.stepstone.de/jobs/werkstudent-ux-design/in-koeln"]
    assert "“Werkstudent Steuern”" in glassdoor["how"]


def test_search_words_stepstone_can_not_spell_have_no_link_there():
    from jobhunt.alertguide import alert_guide
    from jobhunt.candidate import CandidateProfile
    from jobhunt.targets import Target
    targets = [Target(key=k, name=k, keywords=["word"], search=s) for k, s in (("a", "Ingénierie"), ("b", "Кадры"))]
    linkedin, _, stepstone, _ = alert_guide(CandidateProfile(places=("Berlin",), remote_country="Germany"), targets)["platforms"]
    assert [s["name"] for s in linkedin["searches"]] == ["", "a", "b"] and [s["name"] for s in stepstone["searches"]] == ["", "a"]
    assert stepstone["searches"][1]["links"][0]["url"].endswith("/jobs/werkstudent-ingenierie/in-berlin")
