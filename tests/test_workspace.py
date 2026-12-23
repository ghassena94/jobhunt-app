"""The CV repo folder: which folder it is (JOBHUNT_CV_REPO, else the Settings path, else the default) and what state
it is in. A config without a chosen path is the folder it always was — the owner's `../jobHunt` needs no migration."""
import dataclasses

from jobhunt.config import ConfigStore
from jobhunt.workspace import CvFolder, has_bank, tex_files


def folder_of(paths, pinned=False):
    return CvFolder(dataclasses.replace(paths, cv_repo_pinned=pinned), ConfigStore(paths.home))


def test_no_path_in_the_config_is_the_default_folder(paths, cv_repo):
    cv = folder_of(paths)
    assert cv.folder() == cv_repo
    status = cv.status()
    assert (status["state"], status["configured"], status["pinned"]) == ("ready", False, False)
    assert set(status) == {"state", "folder", "configured", "pinned", "has_application_cvs", "tex_files"}
    assert not (paths.home / "config.json").exists()               # reading migrates nothing


def test_the_settings_path_is_the_folder(paths, tmp_path):
    other = tmp_path / "elsewhere"
    (other / "application_cvs").mkdir(parents=True)
    ConfigStore(paths.home).update(cv_repo=str(other))
    cv = folder_of(paths)
    assert cv.folder() == other and cv.configured() is True
    assert cv.status()["state"] == "needs_import"                  # a folder, but no bullet bank in it


def test_jobhunt_cv_repo_wins_over_the_settings_path(paths, cv_repo, tmp_path):
    ConfigStore(paths.home).update(cv_repo=str(tmp_path))
    cv = folder_of(paths, pinned=True)
    assert cv.folder() == cv_repo
    assert cv.status()["pinned"] is True and cv.configured() is True


def test_a_missing_folder_is_not_found(paths, tmp_path):
    ConfigStore(paths.home).update(cv_repo=str(tmp_path / "nowhere"))
    assert folder_of(paths).status()["state"] == "not_found"
    assert folder_of(paths).status()["tex_files"] == []


def test_status_lists_the_tex_files_of_the_folder(paths, cv_repo):
    files = folder_of(paths).status()["tex_files"]
    assert "main.tex" in files and "master_cv.tex" in files
    assert files[0] == "main.tex"                                       # the likely main file first
    assert all(not f.startswith("application_cvs/") for f in files)     # the app's own output is no CV to import
    assert tex_files(cv_repo) == files


def test_a_bank_needs_the_master_file_and_a_base_cv_per_category(cv_repo):
    assert has_bank(cv_repo)
    (cv_repo / "application_cvs" / "business" / "base_cv.tex").unlink()
    assert not has_bank(cv_repo)
