"""T48 — REVIEW SEC-7 (S9): nothing is written through a symbolic link in the CV repo; REVIEW STD-6
(S2): a CV file that is there but can not be read is the user's `profile_error`, not `internal`."""
import shutil

import pytest

from jobhunt.applications import PathNotAllowed, save_cover_letter, save_version
from tests.test_api_cv import start
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER, kw, mueller  # noqa: F401  (fixture)


def test_a_symlinked_category_folder_is_refused_and_nothing_lands_outside(client, deps, cv_repo, mueller, tmp_path):  # noqa: F811
    lead, version = mueller
    outside = tmp_path / "elsewhere"
    shutil.move(str(cv_repo / "application_cvs" / "hybrid"), str(outside))
    (cv_repo / "application_cvs" / "hybrid").symlink_to(outside, target_is_directory=True)
    before = sorted(p.name for p in outside.iterdir())
    with pytest.raises(PathNotAllowed):
        save_version(version["id"], **kw(deps))
    assert sorted(p.name for p in outside.iterdir()) == before
    assert deps.store.get_application(lead["id"]) is None


def test_an_application_folder_that_became_a_symlink_is_refused(client, deps, cv_repo, mueller, tmp_path):  # noqa: F811
    lead, version = mueller
    folder = save_version(version["id"], **kw(deps))
    outside = tmp_path / "elsewhere"
    shutil.move(str(folder), str(outside))
    folder.symlink_to(outside, target_is_directory=True)
    (outside / "cv.tex").write_text("untouched", encoding="utf-8")
    with pytest.raises(PathNotAllowed):
        save_version(version["id"], **kw(deps))
    with pytest.raises(PathNotAllowed):
        save_cover_letter(lead["id"], "Dear team,\n\nHello.", store=deps.store, cv_repo=deps.paths.cv_repo, clock=deps.clock)
    assert (outside / "cv.tex").read_text(encoding="utf-8") == "untouched"
    assert not (outside / "cover_letter.md").exists()


@pytest.mark.parametrize("name", ["cv.tex", "cv.pdf", "job.md"])
def test_a_file_of_the_folder_that_is_a_symlink_is_not_written_through(client, deps, cv_repo, mueller, tmp_path, name):  # noqa: F811
    lead, version = mueller
    folder = save_version(version["id"], **kw(deps))
    secret = tmp_path / "secret.txt"
    secret.write_text("untouched", encoding="utf-8")
    (folder / name).unlink()
    (folder / name).symlink_to(secret)
    with pytest.raises(PathNotAllowed):
        save_version(version["id"], **kw(deps))
    assert secret.read_text(encoding="utf-8") == "untouched"


def test_a_symlink_named_cover_letter_is_not_written_through(client, deps, cv_repo, mueller, tmp_path):  # noqa: F811
    lead, version = mueller
    folder = save_version(version["id"], **kw(deps))
    secret = tmp_path / "secret.txt"
    secret.write_text("untouched", encoding="utf-8")
    (folder / "cover_letter.md").symlink_to(secret)
    with pytest.raises(PathNotAllowed):
        save_cover_letter(lead["id"], "Dear team,\n\nHello.", store=deps.store, cv_repo=deps.paths.cv_repo, clock=deps.clock)
    assert secret.read_text(encoding="utf-8") == "untouched"


def test_the_save_route_says_path_not_allowed(client, deps, cv_repo, mueller, tmp_path):  # noqa: F811
    lead, version = mueller
    outside = tmp_path / "elsewhere"
    shutil.move(str(cv_repo / "application_cvs" / "hybrid"), str(outside))
    (cv_repo / "application_cvs" / "hybrid").symlink_to(outside, target_is_directory=True)
    r = client.post(f"/api/cv-versions/{version['id']}/save")
    assert r.status_code == 400 and r.json()["error"]["code"] == "path_not_allowed"


# ---- STD-6 -----------------------------------------------------------------------------------------

def test_a_bank_that_is_there_but_can_not_be_read_fails_the_run_as_profile_error(client, cv_repo):
    bank = cv_repo / "master_cv.tex"
    bank.unlink()
    bank.mkdir()                                                   # exists, and reading it is an OSError
    run = client.get(f"/api/cv-runs/{start(client, lead_of(client, 'Northwind AG')['id'])}").json()
    assert (run["status"], run["error"]["code"]) == ("failed", "profile_error")
    assert "master_cv.tex" in run["error"]["message"]


def test_a_bank_that_is_not_utf8_is_a_profile_error_for_the_analysis_too(client, cv_repo):
    (cv_repo / "master_cv.tex").write_bytes(b"\\documentclass{resume}\n\xff\xfe broken \xe4\n")
    lead = lead_of(client, "Northwind AG")
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent Python, 20 h/Woche"})
    r = client.post(f"/api/leads/{lead['id']}/analysis")
    assert r.status_code == 409 and r.json()["error"]["code"] == "profile_error"


def test_a_bank_without_read_permission_is_a_profile_error(client, cv_repo):
    import os
    bank = cv_repo / "master_cv.tex"
    bank.chmod(0)
    if os.access(bank, os.R_OK):                                   # running as root: permissions do not bind
        pytest.skip("cannot make a file unreadable here")
    try:
        run = client.get(f"/api/cv-runs/{start(client, lead_of(client, 'Northwind AG')['id'])}").json()
    finally:
        bank.chmod(0o644)
    assert (run["status"], run["error"]["code"]) == ("failed", "profile_error")
    assert "can not be read" in run["error"]["message"]
