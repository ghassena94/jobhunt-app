"""S9 — save_version / set_status on a temp CV repo; S2 — the routes on top of them."""
import io
from datetime import datetime, timezone
from pathlib import Path

import pypdf
import pytest

from jobhunt.applications import FakeGitRepo, PathNotAllowed, folder_slug, save_version, set_status
from jobhunt.cv.compile import TectonicCompiler
from tests.conftest import TECTONIC, make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of

MUELLER = "Müller & Söhne GmbH"
FOLDER = "hybrid/2026-11_Mueller-Soehne-GmbH_Werkstudent-KI-Agenten"
TRACKER_HEAD = """# Applications Tracker

Status: `to-apply` · `applied` · `interview` · `offer` · `rejected` · `ghosted`

Category: `technical` · `hybrid` · `business`

| Date | Company | Role | Category | Folder | Status | Next step |
|------|---------|------|----------|--------|--------|-----------|
"""
WINGTIP_ROW = ("| 2026-11-20 | Wingtip Consulting | Working Student Solutions Engineering | hybrid | "
               "hybrid/2026-11_Wingtip-Consulting_Working-Student-Solutions-Engineering | applied | Follow up on 2026-11-27 |\n")
HUMONGOUS_ROW = "| 2026-11-10 | Humongous Insurance | Werkstudent Data Analytics | business | | rejected | |\n"
MUELLER_ROW = f"| 2026-11-28 | Müller & Söhne GmbH | Werkstudent (m/w/d) KI/Agenten | hybrid | {FOLDER} | to-apply | |\n"


def tracker(cv_repo: Path) -> str:
    return (cv_repo / "application_cvs" / "tracker.md").read_text()


def kw(deps) -> dict:
    return dict(store=deps.store, cv_repo=deps.paths.cv_repo, data_dir=deps.paths.data_dir, clock=deps.clock)


@pytest.fixture
def mueller(client, deps):
    """Lead + posting + a v1 made with the hybrid base CV."""
    lead = lead_of(client, MUELLER)
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "We build agents.\n## Notes / interview log\n| not | a | row |"})
    version = make_cv(client, lead["id"], comment="emphasize Odoo", category="hybrid")
    return lead, version


# ---- folder names -------------------------------------------------------------------------------

def test_folder_slug_is_ascii_words_joined_by_dashes():
    assert folder_slug("Müller & Söhne GmbH") == "Mueller-Soehne-GmbH"
    assert folder_slug("Werkstudent (m/w/d) KI/Agenten") == "Werkstudent-KI-Agenten"
    assert folder_slug("Straße Größe ÄÖÜ") == "Strasse-Groesse-AeOeUe"
    assert folder_slug("  C++ / .NET   Developer  ") == "C-NET-Developer"
    assert folder_slug("Working Student [Backend] (Python/Go) [f/m/d]") == "Working-Student-Backend-Python-Go"


def test_folder_slug_can_never_leave_its_directory():
    assert folder_slug("../../etc") == "etc"
    assert folder_slug("-rf") == "rf"
    assert folder_slug("..") == "x" and folder_slug("") == "x" and folder_slug("///") == "x"
    assert folder_slug("a" * 80) == "a" * 40
    assert folder_slug("Senior Engineer for Platform Reliability and Developer Productivity") == \
        "Senior-Engineer-for-Platform-Reliability"                 # cut at a word, at most 40 characters


# ---- save ---------------------------------------------------------------------------------------

def test_saving_v1_writes_the_application_folder(client, deps, cv_repo, mueller):
    lead, version = mueller
    folder = save_version(version["id"], **kw(deps))
    assert folder == cv_repo / "application_cvs" / FOLDER
    assert sorted(p.name for p in folder.iterdir()) == ["Example_Alex_CV_Mueller_Soehne.pdf", "cv.pdf", "cv.tex", "job.md"]   # T69
    assert (folder / "cv.tex").read_text() == client.get(f"/api/cv-versions/{version['id']}/tex").text
    assert (folder / "cv.pdf").read_bytes() == client.get(f"/api/cv-versions/{version['id']}/pdf").content
    job = (folder / "job.md").read_text()
    assert job.startswith("# Müller & Söhne GmbH — Werkstudent (m/w/d) KI/Agenten\n")
    assert "- **Link:** https://mueller-soehne.example/jobs/ki-agenten\n" in job
    assert "- **Location / Type:** Berlin, hybrid; 20 h\n" in job
    assert "- **Found via:** Company site, StepStone\n" in job
    assert "- **Applied on:** \n" in job and "- **Contact:** \n" in job
    headings = [line for line in job.splitlines() if line.startswith("## ")]
    assert headings == ["## Job description (pasted)", "## Key requirements → what I highlighted",
                        "## Notes / interview log"]                 # the posting cannot add a section
    assert "> We build agents.\n" in job and "> ## Notes / interview log\n" in job
    assert "fake" in job.split("## Key requirements")[1]           # the AI's rationale
    assert client.get(f"/api/cv-versions/{version['id']}").json()["saved_folder"] == FOLDER


def test_saving_adds_a_to_apply_application_and_one_tracker_row(client, deps, cv_repo, mueller):
    lead, version = mueller
    save_version(version["id"], **kw(deps))
    detail = client.get(f"/api/leads/{lead['id']}").json()
    app = detail["application"]
    assert (app["status"], app["folder"], app["applied_on"], app["created_on"]) == ("to-apply", FOLDER, None, "2026-11-28")
    assert [(e["kind"], e["detail"]) for e in detail["events"]] == [("cv_saved", f"v1 → {FOLDER}")]
    assert tracker(cv_repo) == TRACKER_HEAD + WINGTIP_ROW + HUMONGOUS_ROW + MUELLER_ROW
    assert lead_of(client, MUELLER)["application_status"] == "to-apply"


def test_saving_v2_overwrites_the_files_and_keeps_the_handwritten_notes(client, deps, cv_repo, mueller):
    lead, v1 = mueller
    folder = save_version(v1["id"], **kw(deps))
    job = folder / "job.md"
    job.write_text(job.read_text().replace("- **Contact:** \n", "- **Contact:** Sam (HR)\n")
                   + "Called Sam on Monday.\n\n- interview: 2026-12-03\n")
    v2 = make_cv(client, lead["id"], comment="[fake:long]", parent_version_id=v1["id"], category="technical")
    deps.clock.now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    assert save_version(v2["id"], **kw(deps)) == folder             # same folder, although month and category moved on
    assert (folder / "cv.tex").read_text() == client.get(f"/api/cv-versions/{v2['id']}/tex").text
    text = job.read_text()
    assert text.endswith("## Notes / interview log\n\nCalled Sam on Monday.\n\n- interview: 2026-12-03\n")
    assert "- **Contact:** Sam (HR)\n" in text
    assert tracker(cv_repo).count("Müller & Söhne GmbH") == 1
    kinds = [e["kind"] for e in client.get(f"/api/leads/{lead['id']}").json()["events"]]
    assert kinds == ["cv_saved", "cv_saved"]


def test_hostile_company_names_stay_inside_their_category_folder(client, deps, cv_repo):
    base = cv_repo / "application_cvs" / "technical"
    for i, company in enumerate(["../../etc", "-rf", "..", "a/b\\c\0d", "~root"]):
        lead_id, _ = deps.store.upsert_lead(
            {"company": company, "title": "../" * 3 + "passwd", "url": "", "category": "technical", "fit": "", "label": "",
             "location": "", "remote": "", "posted_date": None, "date_approx": False, "listing_status": "listed",
             "platforms": [], "origins": [{"list": "app", "num": 100 + i}]}, {f"ct:hostile{i}|x"}, "2026-11-28T12:00:00+00:00")
        version = make_cv(client, lead_id)
        folder = save_version(version["id"], **kw(deps))
        assert folder.parent == base and folder.resolve().is_relative_to(base.resolve())
        assert not folder.name.startswith(("-", ".")) and "/" not in folder.name and ".." not in folder.name
    assert not (cv_repo.parent / "etc").exists() and not (cv_repo / "etc").exists()
    assert sorted(p.name for p in base.iterdir() if p.is_dir()) == [
        "2026-11_a-b-c-d_passwd", "2026-11_etc_passwd", "2026-11_rf_passwd", "2026-11_root_passwd", "2026-11_x_passwd"]


def test_a_stored_folder_that_points_outside_is_refused(client, deps, cv_repo, mueller):
    lead, version = mueller
    deps.store.upsert_application(lead["id"], status="to-apply", folder="../../outside", now="2026-11-28T12:00:00+00:00",
                                  today="2026-11-28")
    with pytest.raises(PathNotAllowed):
        save_version(version["id"], **kw(deps))
    assert not (cv_repo.parent / "outside").exists()


def test_same_folder_name_for_another_lead_gets_a_suffix(client, deps, cv_repo, mueller):
    lead, version = mueller
    (cv_repo / "application_cvs" / FOLDER).mkdir(parents=True)      # taken by something that is not this lead
    (cv_repo / "application_cvs" / FOLDER / "cv.tex").write_text("someone else's")
    folder = save_version(version["id"], **kw(deps))
    assert folder.name == "2026-11_Mueller-Soehne-GmbH_Werkstudent-KI-Agenten-2"
    assert (cv_repo / "application_cvs" / FOLDER / "cv.tex").read_text() == "someone else's"


def test_saving_runs_no_git_command(paths, clock, cv_repo):
    git = FakeGitRepo()
    deps = make_deps(paths, clock, git=git)
    client = make_client(deps)
    git.calls.clear()                                              # the pull at start is not part of saving
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"])
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).status_code == 200
    client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied"})
    assert git.calls == [] and not (cv_repo / ".git").exists()


@pytest.mark.tectonic
def test_saved_cv_compiles_from_the_repo_root(paths, clock, cv_repo, tmp_path):
    import subprocess
    deps = make_deps(paths, clock, compiler=TectonicCompiler(TECTONIC or "tectonic", tmp_path / "build"))
    client = make_client(deps)
    version = make_cv(client, lead_of(client, MUELLER)["id"], category="hybrid")
    folder = save_version(version["id"], **kw(deps))
    assert len(pypdf.PdfReader(io.BytesIO((folder / "cv.pdf").read_bytes())).pages) == 1
    out = tmp_path / "out"
    out.mkdir()
    proc = subprocess.run([TECTONIC, "-Z", "search-path=.", "--outdir", str(out),
                           str(folder.relative_to(cv_repo) / "cv.tex")], cwd=cv_repo, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr[-800:]
    assert len(pypdf.PdfReader(str(out / "cv.pdf")).pages) == 1


# ---- status -------------------------------------------------------------------------------------

def test_mark_applied_sets_today_a_follow_up_in_a_week_and_the_tracker_row(client, deps, cv_repo, mueller):
    lead, version = mueller
    save_version(version["id"], **kw(deps))
    deps.clock.now = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
    app = set_status(lead["id"], "applied", store=deps.store, cv_repo=cv_repo, clock=deps.clock)
    assert (app["status"], app["applied_on"], app["follow_up_on"]) == ("applied", "2026-11-30", "2026-12-07")
    assert MUELLER_ROW.replace("2026-11-28", "2026-11-30").replace("to-apply", "applied") in tracker(cv_repo)
    assert tracker(cv_repo).count("Müller") == 1
    events = deps.store.list_events(lead["id"])
    assert [(e["kind"], e["detail"]) for e in events] == [("cv_saved", f"v1 → {FOLDER}"), ("status", "to-apply → applied")]


def test_given_dates_next_step_and_notes_are_kept(client, deps, cv_repo):
    lead = lead_of(client, "Fabrikam")                               # no CV saved: an application without a folder
    app = set_status(lead["id"], "interview", applied_on="2026-11-20", follow_up_on="2026-12-05",
                     next_step="Call with Sam | Tue", notes="Asked about Go.", store=deps.store, cv_repo=cv_repo,
                     clock=deps.clock)
    assert (app["status"], app["applied_on"], app["follow_up_on"], app["next_step"], app["notes"], app["folder"]) == (
        "interview", "2026-11-20", "2026-12-05", "Call with Sam | Tue", "Asked about Go.", None)
    assert ("| 2026-11-20 | Fabrikam | Working Student [Backend] (Python/Go) [f/m/d] | technical | | interview | "
            "Call with Sam / Tue |\n") in tracker(cv_repo)


def test_unknown_status_or_lead_is_rejected(deps, cv_repo, client):
    with pytest.raises(ValueError):
        set_status(lead_of(client, "Fabrikam")["id"], "hired", store=deps.store, cv_repo=cv_repo, clock=deps.clock)
    with pytest.raises(LookupError):
        set_status(9999, "applied", store=deps.store, cv_repo=cv_repo, clock=deps.clock)


def test_a_hand_edit_of_the_tracker_is_picked_up_before_the_app_rewrites_it(client, deps, cv_repo):
    path = cv_repo / "application_cvs" / "tracker.md"
    path.write_text(tracker(cv_repo).replace("| applied | Follow up on 2026-11-27 |", "| interview | Tech round 2026-12-01 |")
                    + "| 2026-11-27 | Lucerne Publishing | Werkstudent IT | business | | applied | |\n")
    set_status(lead_of(client, "Fabrikam")["id"], "applied", store=deps.store, cv_repo=cv_repo, clock=deps.clock)
    text = tracker(cv_repo)
    assert "| interview | Tech round 2026-12-01 |" in text and "Lucerne Publishing" in text      # not lost
    assert text.count("\n| 20") == 4
    assert lead_of(client, "Wingtip Consulting")["application_status"] == "interview"
    assert lead_of(client, "Lucerne Publishing")["application_status"] == "applied"


# ---- routes -------------------------------------------------------------------------------------

def test_save_route_returns_the_folder_and_the_application(client, cv_repo, mueller):
    lead, version = mueller
    r = client.post(f"/api/cv-versions/{version['id']}/save", json={})
    assert r.status_code == 200
    assert r.json()["folder"] == FOLDER and r.json()["application"]["status"] == "to-apply"
    assert r.json()["path"] == str(cv_repo / "application_cvs" / FOLDER)
    assert client.post("/api/cv-versions/9999/save", json={}).status_code == 404


def test_application_route_marks_applied_and_edits_the_fields(client, cv_repo):
    lead = lead_of(client, "Fabrikam")
    r = client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied"})
    assert r.status_code == 200
    assert (r.json()["application"]["applied_on"], r.json()["application"]["follow_up_on"]) == ("2026-11-28", "2026-12-05")
    assert r.json()["lead"]["application_status"] == "applied"
    r = client.put(f"/api/leads/{lead['id']}/application", json={"next_step": "Send references", "notes": "n"})
    assert (r.json()["application"]["status"], r.json()["application"]["next_step"]) == ("applied", "Send references")
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert [e["kind"] for e in detail["events"]] == ["status", "next_step", "note"] and detail["application"]["notes"] == "n"
    assert client.put(f"/api/leads/{lead['id']}/application", json={"status": "hired"}).status_code == 422
    assert client.put(f"/api/leads/{lead['id']}/application", json={"applied_on": "yesterday"}).status_code == 422
    assert client.put("/api/leads/9999/application", json={"status": "applied"}).status_code == 404
    other = lead_of(client, "Contoso Energy")
    r = client.put(f"/api/leads/{other['id']}/application", json={"notes": "no status yet"})
    assert r.status_code == 422                                      # a new application needs a status


def test_applications_list_has_the_tracker_rows_and_new_ones(client):
    lead = lead_of(client, "Fabrikam")
    client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied"})
    apps = client.get("/api/applications").json()["applications"]
    assert {(a["company"], a["status"]) for a in apps} == {
        ("Wingtip Consulting", "applied"), ("Humongous Insurance", "rejected"), ("Fabrikam", "applied")}
    wingtip = next(a for a in apps if a["company"] == "Wingtip Consulting")
    assert (wingtip["applied_on"], wingtip["next_step"], wingtip["category"]) == (
        "2026-11-20", "Follow up on 2026-11-27", "hybrid")
    assert wingtip["folder"] == "hybrid/2026-11_Wingtip-Consulting_Working-Student-Solutions-Engineering"
