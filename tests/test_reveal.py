"""T78 — "Show in Finder" for a saved application (IDEAS #86). S2: the route; the injected `reveal` records
what would be run — no test opens a Finder window."""
import os

import pytest

from jobhunt.reveal import FinderReveal, RecordingReveal, command
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER

CV_NAME = "Example_Alex_CV_Mueller_Soehne.pdf"


@pytest.fixture
def reveal():
    return RecordingReveal()


@pytest.fixture
def saved(paths, clock, reveal):
    deps = make_deps(paths, clock, reveal=reveal)
    client = make_client(deps)
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save").status_code == 200
    return client, deps.paths.cv_repo / "application_cvs" / FOLDER


def ask(client, path):
    return client.post("/api/applications/reveal", json={"path": path})


def test_the_folder_of_a_saved_application_is_shown_with_the_upload_cv_selected(saved, reveal):
    client, folder = saved
    r = ask(client, FOLDER)
    assert r.status_code == 200, r.text
    assert reveal.calls == [folder / CV_NAME]                       # the file a portal wants, inside the folder
    assert r.json() == {"revealed": f"application_cvs/{FOLDER}/{CV_NAME}", "dry_run": True}


def test_a_file_of_the_folder_is_shown_itself(saved, reveal):
    client, folder = saved
    assert ask(client, f"{FOLDER}/job.md").status_code == 200
    assert reveal.calls == [folder / "job.md"]


def test_a_folder_without_pdfs_is_shown_as_the_folder(saved, reveal):
    client, folder = saved
    for pdf in folder.glob("*.pdf"):
        pdf.unlink()
    assert ask(client, FOLDER).status_code == 200
    assert reveal.calls == [folder]


def test_the_command_is_open_dash_r_and_one_argument_whatever_the_name_says():
    assert command("/Users/a b/application_cvs/hybrid/x; rm -rf ~") == ["open", "-R", "/Users/a b/application_cvs/hybrid/x; rm -rf ~"]
    ran = []
    FinderReveal(platform="darwin", runner=lambda argv, **kw: ran.append((argv, kw)))("/tmp/a b")
    assert ran[0][0] == ["open", "-R", "/tmp/a b"] and ran[0][1].get("shell") in (None, False)


@pytest.mark.parametrize("path", [
    "", "hybrid", "../..", "hybrid/..", "hybrid/../../master_cv.tex", "/etc", "/etc/passwd", "~", "hybrid/.git",
    "hybrid/-R", "nowhere/2026-11_X_Y", FOLDER + "/../../..", FOLDER + "/sub/file.pdf", FOLDER + "/.hidden",
    FOLDER + "/..", "..\\..", "hybrid/2026-11_Missing_Folder", FOLDER + "/missing.pdf", "tracker.md", "_template/job.md",
])
def test_nothing_outside_the_applications_own_folders_is_shown(saved, reveal, path):
    client, _ = saved
    r = ask(client, path)
    assert r.status_code in (400, 404, 422), (path, r.status_code)
    assert reveal.calls == []


def test_a_link_that_leaves_the_folder_is_refused(saved, reveal, tmp_path):
    client, folder = saved
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.pdf").write_bytes(b"%PDF")
    os.symlink(outside / "secret.pdf", folder / "link.pdf")
    os.symlink(outside, folder.parent / "2026-11_Linked_Folder")
    assert ask(client, f"{FOLDER}/link.pdf").status_code == 400
    assert ask(client, "hybrid/2026-11_Linked_Folder").status_code == 400
    assert reveal.calls == []


def test_not_on_a_mac_the_answer_says_where_the_folder_is(paths, clock):
    deps = make_deps(paths, clock, reveal=FinderReveal(platform="linux", runner=lambda *a, **k: pytest.fail("ran a command")))
    client = make_client(deps)
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    client.post(f"/api/cv-versions/{version['id']}/save")
    r = ask(client, FOLDER)
    assert r.status_code == 501 and FOLDER in r.json()["error"]["message"]


def test_a_finder_that_fails_is_an_error_with_the_path(saved, paths, clock):
    client, folder = saved
    def broken(argv, **kw):
        raise OSError("no open here")
    client.app.state.deps.reveal = FinderReveal(platform="darwin", runner=broken)
    r = ask(client, FOLDER)
    assert r.status_code == 500 and FOLDER in r.json()["error"]["message"]


def test_the_switch_for_scripts_runs_nothing(paths, clock):
    from dataclasses import replace
    from jobhunt.app import Deps
    deps = Deps.for_paths(replace(paths, no_reveal=True), clock=clock, provider_override="fake")
    assert isinstance(deps.reveal, RecordingReveal)
