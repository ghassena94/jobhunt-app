"""The CV repo folder: data/cv_repo (JOBHUNT_CV_REPO moves it for tests) and what state it is in."""
import dataclasses

from jobhunt.workspace import CvFolder, has_bank, tex_files


def folder_of(paths):
    return CvFolder(paths)


def test_the_folder_is_the_one_of_the_paths(paths, cv_repo):
    cv = folder_of(paths)
    assert cv.folder() == cv_repo
    status = cv.status()
    assert status["state"] == "ready"
    assert set(status) == {"state", "folder", "has_application_cvs", "tex_files"}
    assert not (paths.home / "config.json").exists()               # reading writes nothing


def test_a_folder_without_a_bank_needs_an_import(paths, tmp_path):
    other = tmp_path / "elsewhere"
    (other / "application_cvs").mkdir(parents=True)
    assert folder_of(dataclasses.replace(paths, cv_repo=other)).status()["state"] == "needs_import"


def test_a_missing_folder_is_not_found(paths, tmp_path):
    cv = folder_of(dataclasses.replace(paths, cv_repo=tmp_path / "nowhere"))
    assert cv.status()["state"] == "not_found" and cv.status()["tex_files"] == []


def test_status_lists_the_tex_files_of_the_folder(paths, cv_repo):
    files = folder_of(paths).status()["tex_files"]
    assert "main.tex" in files and "master_cv.tex" in files
    assert files[0] == "main.tex"                                       # the likely main file first
    assert all(not f.startswith("application_cvs/") for f in files)     # the app's own output is no CV to import
    assert tex_files(cv_repo) == files


def test_a_bank_needs_the_master_file_and_a_starting_cv(cv_repo):
    assert has_bank(cv_repo)
    for category in ("technical", "hybrid", "business"):
        assert has_bank(cv_repo)                                # one of the former three is enough
        (cv_repo / "application_cvs" / category / "base_cv.tex").unlink()
    assert not has_bank(cv_repo)
    (cv_repo / "application_cvs" / "base_cv.tex").write_text("x")
    assert has_bank(cv_repo)
