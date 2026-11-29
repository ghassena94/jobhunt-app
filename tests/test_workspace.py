"""T89 — the CV workspace: one seam for where the CV repo comes from (Overleaf Git, GitHub, a local folder).

A config without a workspace is the folder it always was — the owner's `../jobHunt` needs no migration."""
from pathlib import Path

import pytest

from jobhunt.config import ConfigStore
from jobhunt.workspace import WorkspaceError, Workspaces, clean_remote


def spaces(paths, pinned=False):
    import dataclasses
    return Workspaces(dataclasses.replace(paths, cv_repo_pinned=pinned), ConfigStore(paths.home))


def test_no_workspace_in_the_config_is_the_default_local_folder(paths, cv_repo):
    ws = spaces(paths)
    assert ws.folder() == cv_repo
    status = ws.status()
    assert (status["kind"], status["state"], status["configured"]) == ("local", "ready", False)
    assert not (paths.home / "config.json").exists()               # reading migrates nothing


def test_the_old_cv_repo_setting_is_a_local_workspace(paths, tmp_path):
    other = tmp_path / "elsewhere"
    (other / "application_cvs").mkdir(parents=True)
    ConfigStore(paths.home).update(cv_repo=str(other))
    ws = spaces(paths)
    assert ws.folder() == other
    assert ws.status()["kind"] == "local"
    assert ws.status()["state"] == "needs_import"                  # a folder, but no bullet bank in it


def test_a_cloned_workspace_lives_under_the_data_dir(paths):
    ConfigStore(paths.home).update(workspace={"kind": "overleaf", "url": "https://git.overleaf.com/0123456789abcdef01234567"})
    ws = spaces(paths)
    folder = ws.folder()
    assert folder.parent == paths.data_dir / "workspace"
    assert "0123456789abcdef01234567" in folder.name
    status = ws.status()
    assert (status["kind"], status["state"]) == ("overleaf", "not_cloned")
    assert status["remote"] == "git.overleaf.com/0123456789abcdef01234567"


def test_two_projects_never_share_a_folder(paths):
    ws = spaces(paths)
    a = ws.clone_folder("https://git.overleaf.com/aaaaaaaaaaaaaaaaaaaaaaaa")
    b = ws.clone_folder("https://git.overleaf.com/bbbbbbbbbbbbbbbbbbbbbbbb")
    assert a != b and a.parent == b.parent == paths.data_dir / "workspace"
    assert ws.clone_folder("https://github.com/x/../../../etc").parent == paths.data_dir / "workspace"


def test_jobhunt_cv_repo_wins_over_a_configured_workspace(paths, cv_repo):
    ConfigStore(paths.home).update(workspace={"kind": "overleaf", "url": "https://git.overleaf.com/0123456789abcdef01234567"})
    ws = spaces(paths, pinned=True)
    assert ws.folder() == cv_repo
    assert ws.status()["pinned"] is True


def test_a_missing_folder_is_not_found(paths, tmp_path):
    ConfigStore(paths.home).update(cv_repo=str(tmp_path / "nowhere"))
    assert spaces(paths).status()["state"] == "not_found"


def test_status_lists_the_tex_files_of_the_folder(paths, cv_repo):
    files = spaces(paths).status()["tex_files"]
    assert "main.tex" in files and "master_cv.tex" in files
    assert all(not f.startswith("application_cvs/") for f in files)     # the app's own output is no CV to import


@pytest.mark.parametrize("given, cleaned", [
    ("https://git.overleaf.com/0123456789abcdef01234567", "https://git.overleaf.com/0123456789abcdef01234567"),
    ("  https://git.overleaf.com/0123456789abcdef01234567/ ", "https://git.overleaf.com/0123456789abcdef01234567"),
    ("https://git@git.overleaf.com/0123456789abcdef01234567", "https://git.overleaf.com/0123456789abcdef01234567"),
    ("git clone https://git@git.overleaf.com/0123456789abcdef01234567", "https://git.overleaf.com/0123456789abcdef01234567"),
    ("https://www.overleaf.com/project/0123456789abcdef01234567", "https://git.overleaf.com/0123456789abcdef01234567"),
    ("https://overleaf.com/project/0123456789abcdef01234567/", "https://git.overleaf.com/0123456789abcdef01234567"),
    ("https://overleaf.example.edu/git/abc123", "https://overleaf.example.edu/git/abc123"),      # a self-hosted Overleaf
])
def test_overleaf_addresses_that_are_accepted(given, cleaned):
    assert clean_remote("overleaf", given) == cleaned


@pytest.mark.parametrize("given, cleaned", [
    ("https://github.com/ghassena94/jobHunt.git", "https://github.com/ghassena94/jobHunt.git"),
    ("git@github.com:ghassena94/jobHunt.git", "git@github.com:ghassena94/jobHunt.git"),
    ("ghassena94/jobHunt", "https://github.com/ghassena94/jobHunt.git"),
    ("ssh://git@github.com/ghassena94/jobHunt.git", "ssh://git@github.com/ghassena94/jobHunt.git"),
])
def test_github_addresses_that_are_accepted(given, cleaned):
    assert clean_remote("github", given) == cleaned


@pytest.mark.parametrize("kind, given", [
    ("overleaf", ""),
    ("overleaf", "https://git:olp_SECRETSECRETSECRET@git.overleaf.com/0123456789abcdef01234567"),   # a token never goes into the address
    ("overleaf", "https://olp_SECRETSECRETSECRET@git.overleaf.com/0123456789abcdef01234567"),
    ("overleaf", "http://git.overleaf.com/0123456789abcdef01234567"),                              # not encrypted
    ("overleaf", "git@github.com:a/b.git"),                                                        # the token needs https
    ("github", "--upload-pack=touch /tmp/x"),
    ("github", "ext::sh -c 'touch /tmp/x'"),
    ("github", "https://alex:ghp_SECRETTOKEN123@github.com/a/b.git"),
    ("github", "ftp://example.com/a.git"),
    ("github", "relative/path/../x y"),
])
def test_addresses_that_are_refused(kind, given):
    with pytest.raises(WorkspaceError) as err:
        clean_remote(kind, given)
    assert "SECRET" not in str(err.value)                           # the refusal never repeats a secret


def test_a_local_bare_repository_is_an_address_too(tmp_path):
    bare = tmp_path / "remote.git"
    bare.mkdir()
    assert clean_remote("overleaf", str(bare)) == str(bare)         # how tests and the smoke script stand in for Overleaf
    assert clean_remote("github", f"file://{bare}") == f"file://{bare}"
