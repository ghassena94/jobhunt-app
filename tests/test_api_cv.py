"""S2 — Make CV over HTTP: runs, progress, versions, PDF, posting, error mapping."""
import io

import pypdf
import pytest

from jobhunt.ai.fake import INVENTED, FakeProvider
from jobhunt.cv.runs import HeldExecutor
from tests.conftest import make_client, make_deps
from tests.test_api_leads import lead_of


def start(client, lead_id, **body):
    """Starts a run."""
    r = client.post(f"/api/leads/{lead_id}/cv-runs", json=body)
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


def make_cv(client, lead_id, **body) -> dict:
    run = client.get(f"/api/cv-runs/{start(client, lead_id, **body)}").json()
    assert run["status"] == "done", run
    return client.get(f"/api/cv-versions/{run['version_id']}").json()


def with_provider(deps) -> FakeProvider:
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    return provider


def test_make_cv_ends_in_a_version_with_a_one_page_pdf_and_reports(client):
    lead = lead_of(client, "Northwind AG")
    run_id = start(client, lead["id"], comment="emphasize Odoo")
    run = client.get(f"/api/cv-runs/{run_id}").json()
    assert (run["status"], run["stage"], run["error"]) == ("done", "done", None)
    version = client.get(f"/api/cv-versions/{run['version_id']}").json()
    assert (version["n"], version["lead_id"], version["category"]) == (1, lead["id"], lead["category"])
    assert version["model"] == "fake-1" and version["fallback_used"] is False
    assert version["notes"] == [] and "guard" not in version and "said" not in version
    assert version["changes"]["summary"]["status"] == "kept"
    assert version["dropped"] == [] and version["comment"] == "emphasize Odoo"
    assert version["draft"]["rationale"] == "fake" and version["saved_folder"] is None
    pdf = client.get(f"/api/cv-versions/{version['id']}/pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")
    assert len(pypdf.PdfReader(io.BytesIO(pdf.content)).pages) == 1
    tex = client.get(f"/api/cv-versions/{version['id']}/tex")
    assert tex.headers["content-type"].startswith("text/plain") and "\\begin{document}" in tex.text


def test_lead_detail_and_card_show_the_versions(client):
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id)
    detail = client.get(f"/api/leads/{lead_id}").json()
    assert [(v["id"], v["n"]) for v in detail["versions"]] == [(version["id"], 1)]
    assert detail["active_run"] is None
    assert lead_of(client, "Northwind AG")["cv_versions"] == 1


def test_regenerate_with_feedback_adds_v2_and_leaves_v1_alone(client, deps):
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="emphasize Odoo")
    v1_pdf = client.get(f"/api/cv-versions/{v1['id']}/pdf").content
    v2 = make_cv(client, lead_id, comment="shorter summary", parent_version_id=v1["id"])
    assert (v2["n"], v2["parent_version_id"]) == (2, v1["id"])
    user = provider.requests[-1].user
    assert "<feedback>\n1. shorter summary\n</feedback>" in user and "<previous_draft>" in user
    assert "<comment>\nemphasize Odoo\n</comment>" in user          # the first Comment still applies
    v3 = make_cv(client, lead_id, comment="lead with agents", parent_version_id=v2["id"])
    assert "<feedback>\n1. shorter summary\n2. lead with agents\n</feedback>" in provider.requests[-1].user
    assert v3["n"] == 3
    assert client.get(f"/api/cv-versions/{v1['id']}").json() == v1
    assert client.get(f"/api/cv-versions/{v1['id']}/pdf").content == v1_pdf
    assert [v["n"] for v in client.get(f"/api/leads/{lead_id}").json()["versions"]] == [1, 2, 3]


def test_pasted_posting_is_stored_and_reaches_the_prompt(client, deps):
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    r = client.put(f"/api/leads/{lead_id}/posting", json={"text": "We need Odoo and Python skills."})
    assert r.status_code == 200 and r.json()["posting"]["source"] == "pasted"
    posting = client.get(f"/api/leads/{lead_id}").json()["posting"]
    assert (posting["text"], posting["fetched_at"]) == ("We need Odoo and Python skills.", "2026-11-28T12:00:00+00:00")
    make_cv(client, lead_id)
    assert "<posting>\nWe need Odoo and Python skills.\n</posting>" in provider.requests[0].user
    assert "company: Northwind AG" in provider.requests[0].user
    assert client.put(f"/api/leads/{lead_id}/posting", json={"text": "  "}).json()["posting"] is None
    assert client.get(f"/api/leads/{lead_id}").json()["posting"] is None


def test_a_bullet_the_bank_does_not_support_stays_in_the_cv_and_shows_in_what_changed(client):
    """The app checks no facts: what the comment asks for is carried out, nothing is reverted, and the review
    shows it under What changed."""
    version = make_cv(client, lead_of(client, "Northwind AG")["id"], comment="[fake:invent]")
    assert [f for f in version["notes"] if f["action"] == "reverted"] == []
    tex = client.get(f"/api/cv-versions/{version['id']}/tex").text
    assert "Increased revenue by 300\\%" in tex
    shown = [b for e in version["changes"]["entries"] for b in e["bullets"] if INVENTED in (b.get("after") or "")]
    assert len(shown) == 1 and shown[0]["status"] in ("added", "reworded")


def test_run_without_a_provider_fails_with_no_provider(paths, clock):
    client = make_client(make_deps(paths, clock, provider_override=None))
    run = client.get(f"/api/cv-runs/{start(client, lead_of(client, 'Northwind AG')['id'])}").json()
    assert (run["status"], run["version_id"]) == ("failed", None)
    assert run["error"] == {"code": "no_provider", "message": "No AI connected — open Settings"}


def test_refusal_fails_the_run_with_provider_refused(client):
    lead_id = lead_of(client, "Northwind AG")["id"]
    run = client.get(f"/api/cv-runs/{start(client, lead_id, comment='[fake:refuse]')}").json()
    assert run["status"] == "failed" and run["error"]["code"] == "provider_refused"
    assert client.get(f"/api/leads/{lead_id}").json()["versions"] == []


def test_compile_failure_is_mapped_and_a_cv_that_is_too_long_is_kept_with_its_page_count(paths, clock):
    from jobhunt.cv.compile import FakeCompiler
    client = make_client(make_deps(paths, clock, compiler=FakeCompiler(fail_with="! Undefined control sequence.")))
    lead_id = lead_of(client, "Northwind AG")["id"]
    run = client.get(f"/api/cv-runs/{start(client, lead_id)}").json()
    assert run["error"]["code"] == "compile_failed" and "Undefined control sequence" in run["error"]["message"]
    client = make_client(make_deps(paths, clock, compiler=FakeCompiler(lines_per_page=3)))
    version = make_cv(client, lead_id)                                 # T199: nothing is cut, nothing fails
    assert version["pages"] == 5 and version["dropped"] == []
    assert any("5 pages long" in line and "nothing was cut" in line for line in version["outcome"]["applied"])


def test_broken_bank_fails_the_run_with_profile_error(client, cv_repo):
    (cv_repo / "master_cv.tex").write_text("\\begin{document}\n\\unknownmacro{x}\n\\end{document}\n")
    run = client.get(f"/api/cv-runs/{start(client, lead_of(client, 'Northwind AG')['id'])}").json()
    assert run["status"] == "failed" and run["error"]["code"] == "profile_error"


def test_second_run_for_the_same_lead_while_one_is_active_is_a_conflict(paths, clock):
    held = HeldExecutor()
    client = make_client(make_deps(paths, clock, executor=held))
    lead_id, other_id = lead_of(client, "Northwind AG")["id"], lead_of(client, "Fabrikam")["id"]
    run_id = start(client, lead_id)
    assert client.get(f"/api/cv-runs/{run_id}").json()["status"] == "queued"
    assert client.get(f"/api/leads/{lead_id}").json()["active_run"] == run_id
    r = client.post(f"/api/leads/{lead_id}/cv-runs", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "run_conflict"
    start(client, other_id)                                       # another lead is free to run
    held.run_all()
    assert client.get(f"/api/cv-runs/{run_id}").json()["status"] == "done"
    start(client, lead_id)                                        # and the lead is free again


def test_unknown_lead_run_and_version_are_404(client):
    for r in (client.post("/api/leads/9999/cv-runs", json={}), client.get("/api/cv-runs/9999"),
              client.get("/api/cv-versions/9999"), client.get("/api/cv-versions/9999/pdf"),
              client.get("/api/cv-versions/9999/tex"), client.put("/api/leads/9999/posting", json={"text": "x"})):
        assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    lead_id, other_id = lead_of(client, "Northwind AG")["id"], lead_of(client, "Fabrikam")["id"]
    version = make_cv(client, other_id)
    r = client.post(f"/api/leads/{lead_id}/cv-runs", json={"parent_version_id": version["id"]})
    assert r.status_code == 404                                   # a version of another lead is not a parent


def test_category_in_the_request_selects_that_base_cv(client, cv_repo):
    lead = lead_of(client, "Northwind AG")
    assert lead["category"] == "technical"
    version = make_cv(client, lead["id"], category="business")
    assert version["category"] == "business"
    tex = client.get(f"/api/cv-versions/{version['id']}/tex").text
    business = (cv_repo / "application_cvs/business/base_cv.tex").read_text()
    summary_start = business.split("\\begin{rSection}{Professional Summary}")[1].strip()[:60]
    assert summary_start in tex
    r = client.post(f"/api/leads/{lead['id']}/cv-runs", json={"category": "sales"})
    assert r.status_code == 422


def test_language_of_the_request_is_the_language_of_the_version(client):
    lead = lead_of(client, "Northwind AG")
    version = make_cv(client, lead["id"], language="de")
    assert version["language"] == "de"
    assert client.get(f"/api/leads/{lead['id']}").json()["versions"][0]["language"] == "de"
    assert client.post(f"/api/leads/{lead['id']}/cv-runs", json={"language": "fr"}).status_code == 422


def test_run_left_running_is_failed_as_interrupted_after_restart(paths, clock):
    held = HeldExecutor()
    client = make_client(make_deps(paths, clock, executor=held))
    lead_id = lead_of(client, "Northwind AG")["id"]
    run_id = start(client, lead_id)                               # never executed: the process "dies"
    client = make_client(make_deps(paths, clock))
    run = client.get(f"/api/cv-runs/{run_id}").json()
    assert run["status"] == "failed" and run["error"]["code"] == "interrupted"
    make_cv(client, lead_id)                                      # the lead is not blocked by the dead run


def test_versions_and_pdf_survive_app_recreation(client, deps, paths, clock):
    version = make_cv(client, lead_of(client, "Northwind AG")["id"])
    again = make_client(make_deps(paths, clock))
    assert again.get(f"/api/cv-versions/{version['id']}").json() == version
    assert again.get(f"/api/cv-versions/{version['id']}/pdf").content[:5] == b"%PDF-"


def test_meta_says_whether_an_ai_provider_is_connected(client, paths, clock):
    assert client.get("/api/meta").json()["provider"] == {"connected": True, "name": "fake", "model": "fake-1",
                                                         "detail": "Fake provider (no AI is called)"}
    none = make_client(make_deps(paths, clock, provider_override=None))
    assert none.get("/api/meta").json()["provider"] == {"connected": False, "name": None, "model": None,
                                                       "detail": "No AI connected — open Settings"}


@pytest.mark.parametrize("stored", [
    {"ok": True, "findings": [
        {"rule": "number", "severity": "error", "where": "acme#1", "excerpt": "70%", "message": "70% is not in the bank.",
         "action": "reverted"},
        {"rule": "variant", "severity": "warning", "where": "bsc#2", "excerpt": "", "message": "A variant of another bullet.",
         "action": "removed"},
        {"rule": "term", "severity": "warning", "where": "acme#2", "excerpt": "Rust", "message": "Rust is not in the bank.",
         "action": "flagged"},
        {"rule": "margin", "severity": "warning", "where": "acme#3", "excerpt": "", "message": "A line sticks 12 pt out.",
         "action": "flagged"}]},
    {},
])
def test_a_version_made_by_the_old_fact_check_is_read_through_its_notes(client, deps, stored):
    """Versions stored while the app still checked facts keep their report in `cv_versions.guard`: what the app did
    to them (a revert, a variant taken out) and a line past the margin are shown; a mere warning is not."""
    import json
    import sqlite3
    version = make_cv(client, lead_of(client, "Northwind AG")["id"])
    with sqlite3.connect(deps.paths.db_path) as db:
        db.execute("UPDATE cv_versions SET guard = ? WHERE id = ?", (json.dumps(stored), version["id"]))
    read = client.get(f"/api/cv-versions/{version['id']}")
    assert read.status_code == 200, read.text
    notes = [(f["rule"], f["action"]) for f in read.json()["notes"]]
    assert notes == ([("number", "reverted"), ("variant", "removed"), ("margin", "flagged")] if stored else [])
    assert "guard" not in read.json()
