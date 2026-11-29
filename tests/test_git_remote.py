"""T85 (UX W-06) — which GitHub repository the CV repo pulls from and pushes to, shown before a click.

The repository was renamed (`ghassena94/jobHunt`); "pushed to GitHub" did not say where. Pure for the shown form,
a temp repository for `remote()` (no network: `git remote get-url` only reads the local config), S2 for the routes."""
import pytest

from jobhunt.gitrepo import SubprocessGitRepo, shown_remote
from tests.test_git_publish import app, git, recorder, remote      # noqa: F401 — fixtures


@pytest.mark.parametrize("url, shown", [
    ("https://github.com/ghassena94/jobHunt.git", "github.com/ghassena94/jobHunt"),
    ("https://github.com/ghassena94/jobHunt", "github.com/ghassena94/jobHunt"),
    ("git@github.com:ghassena94/jobHunt.git", "github.com/ghassena94/jobHunt"),
    ("ssh://git@github.com/ghassena94/jobHunt.git", "github.com/ghassena94/jobHunt"),
    ("https://git.overleaf.com/0123456789abcdef", "git.overleaf.com/0123456789abcdef"),
    ("/Users/alex/remote.git", "/Users/alex/remote.git"),
    ("  https://github.com/a/b.git\n", "github.com/a/b"),
])
def test_remote_is_shown_as_host_and_path(url, shown):
    assert shown_remote(url) == shown


@pytest.mark.parametrize("url", [
    "https://alex:ghp_SECRETTOKEN123@github.com/ghassena94/jobHunt.git",
    "https://ghp_SECRETTOKEN123@github.com/ghassena94/jobHunt.git",
    "https://x-access-token:ghp_SECRETTOKEN123@github.com/ghassena94/jobHunt",
])
def test_credentials_in_the_url_are_never_shown(url):
    assert shown_remote(url) == "github.com/ghassena94/jobHunt"


@pytest.mark.parametrize("url", ["", None, "   "])
def test_no_remote_is_none(url):
    assert shown_remote(url) is None


def test_remote_of_a_repository_is_read_from_its_config_only(cv_repo, remote, recorder):
    repo = SubprocessGitRepo(lambda: cv_repo, runner=recorder)
    assert repo.remote() == str(remote)
    assert recorder.commands == [["remote", "get-url", "origin"]]              # nothing that talks to the network
    git(cv_repo, "remote", "set-url", "origin", "https://alex:ghp_SECRETTOKEN123@github.com/ghassena94/jobHunt.git")
    assert repo.remote() == "github.com/ghassena94/jobHunt"


def test_repository_without_origin_and_a_plain_folder_have_no_remote(cv_repo, remote, tmp_path):
    git(cv_repo, "remote", "remove", "origin")
    assert SubprocessGitRepo(lambda: cv_repo).remote() is None
    assert SubprocessGitRepo(lambda: tmp_path).remote() is None                # not a repository: no error either


def test_sync_status_and_publish_preview_name_the_repository(app, cv_repo):
    _, client = app
    git(cv_repo, "remote", "set-url", "origin", "https://alex:ghp_SECRETTOKEN123@github.com/ghassena94/jobHunt.git")
    answers = [client.get(path) for path in ("/api/import/status", "/api/git/status", "/api/settings/health")]
    assert answers[0].json()["git"]["remote"] == "github.com/ghassena94/jobHunt"
    assert answers[1].json()["remote"] == "github.com/ghassena94/jobHunt"
    assert answers[2].json()["cv_repo"]["remote"] == "github.com/ghassena94/jobHunt"
    assert not any("ghp_SECRETTOKEN123" in a.text for a in answers)


def test_fake_and_missing_git_have_no_remote(client):
    assert client.get("/api/import/status").json()["git"]["remote"] is None
    assert client.get("/api/settings/health").json()["cv_repo"]["remote"] is None
