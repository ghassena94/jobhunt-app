"""Pull on start and Pull now — the only git the app runs — against a temp git repo with a local bare remote (never
a real remote). The app never adds, commits or pushes; the routes of the old publish action are gone."""
import subprocess
from pathlib import Path

import pytest

from jobhunt.app import create_app
from jobhunt.gitrepo import GitError, SubprocessGitRepo
from tests.conftest import make_client, make_deps
from tests.helpers import app, git, recorder, remote      # noqa: F401 — fixtures












def other_clone_pushes(tmp_path: Path, remote: Path, file: str, text: str) -> None:
    """Someone pushes to the CV repo's GitHub from another computer."""
    clone = tmp_path / "elsewhere"
    git(tmp_path, "clone", "-q", str(remote), str(clone))
    git(clone, "config", "user.name", "Elsewhere")
    git(clone, "config", "user.email", "elsewhere@example.com")
    (clone / file).write_text(text)
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "Edited elsewhere")
    git(clone, "push", "-q")


CHANGING = ("add", "commit", "push", "merge", "rebase", "reset", "fetch", "clone")


def test_pull_now_brings_the_change_and_runs_nothing_but_a_fast_forward_pull(app, cv_repo, remote, tmp_path, recorder):
    _, client = app
    other_clone_pushes(tmp_path, remote, "master_cv.tex", (cv_repo / "master_cv.tex").read_text() + "% edited elsewhere\n")
    r = client.post("/api/cv-repo/pull")
    assert r.status_code == 200 and r.json()["last_pull"]["ok"] is True and r.json()["error"] is None
    assert (cv_repo / "master_cv.tex").read_text().endswith("% edited elsewhere\n")
    assert ["pull", "--ff-only"] in recorder.commands
    assert not [c for c in recorder.commands if c[0] in CHANGING]


def test_a_failed_pull_is_reported_with_gits_output_and_changes_nothing(app, cv_repo, remote, tmp_path):
    _, client = app
    remote.rename(tmp_path / "gone.git")
    before = git(cv_repo, "rev-parse", "HEAD")
    r = client.post("/api/cv-repo/pull")
    assert r.status_code == 200
    pull = r.json()["last_pull"]
    assert pull["ok"] is False and ("remote.git" in pull["output"] or "does not appear" in pull["output"])
    assert git(cv_repo, "rev-parse", "HEAD") == before


def test_pull_on_start_pulls_once_when_the_app_starts(paths, clock, cv_repo, remote, tmp_path, recorder):
    other_clone_pushes(tmp_path, remote, "README.md", "edited elsewhere\n")
    deps = make_deps(paths, clock, git=SubprocessGitRepo(lambda: cv_repo, runner=recorder))
    app = create_app(deps)
    assert app.state.last_pull["ok"] is True and (cv_repo / "README.md").read_text() == "edited elsewhere\n"
    assert [c for c in recorder.commands if c[0] == "pull"] == [["pull", "--ff-only"]]
    assert not [c for c in recorder.commands if c[0] in CHANGING]


def test_without_pull_on_start_nothing_runs_at_start(paths, clock, cv_repo, remote, recorder):
    deps = make_deps(paths, clock, git=SubprocessGitRepo(lambda: cv_repo, runner=recorder))
    deps.config.update(pull_on_start=False)
    assert create_app(deps).state.last_pull is None and recorder.commands == []


def test_a_folder_that_is_not_a_git_repository_is_refused_without_touching_a_parent_repo(paths, clock, cv_repo, tmp_path,
                                                                                           recorder, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    git(tmp_path, "init", "-q", "-b", "main")                     # the CV repo sits inside some other repository
    repo = SubprocessGitRepo(lambda: cv_repo, runner=recorder)
    with pytest.raises(GitError) as failed:
        repo.pull_ff()
    assert failed.value.step == "repository" and recorder.commands == []
    client = make_client(make_deps(paths, clock, git=repo))
    assert client.post("/api/cv-repo/pull").status_code == 409 and recorder.commands == []


def test_the_publish_routes_are_gone(app):
    _, client = app
    assert client.get("/api/git/status").status_code == 404
    assert client.post("/api/git/commit-push", json={}).status_code in (404, 405)
    assert client.post("/api/workspace/import/publish", json={}).status_code in (404, 405)
