"""T91 — git with a token at call time: the token reaches the server and nothing else. Against a git HTTP
server on 127.0.0.1 that demands Basic auth (tests/git_http.py — loopback only, SPEC D-33)."""
import subprocess
from pathlib import Path

import pytest

from jobhunt.gitrepo import GitError, SubprocessGitRepo, explain
from tests.git_http import GitHttpServer, http_backend_available
from tests.test_git_publish import git

TOKEN = "olp_TestTokenTestTokenTestToken1234"
pytestmark = pytest.mark.skipif(not http_backend_available(), reason="git http-backend is not installed")


@pytest.fixture
def overleaf(tmp_path, monkeypatch):
    """A project `abc123` on the stand-in server, holding one main.tex on `master` (Overleaf's branch)."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "server"
    root.mkdir()
    git(root, "init", "-q", "--bare", "-b", "master", "abc123")
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q", "-b", "master")
    (seed / "main.tex").write_text("\\documentclass{article}\\begin{document}Hello\\end{document}\n")
    git(seed, "add", "-A")
    git(seed, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-q", "-m", "first")
    git(seed, "push", "-q", str(root / "abc123"), "master")
    with GitHttpServer(root, token=TOKEN) as server:
        yield server


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), dict(kw.get("env") or {})))
        return subprocess.run(argv, **kw)


def repo_at(folder: Path, token: str | None, recorder=None) -> SubprocessGitRepo:
    return SubprocessGitRepo(lambda: folder, runner=recorder or subprocess.run,
                             credentials=(lambda: ("git", token)) if token else None)


def files_holding(folder: Path, needle: str) -> list[str]:
    return [str(p.relative_to(folder)) for p in folder.rglob("*")
            if p.is_file() and needle.encode() in p.read_bytes()]


def test_clone_pull_commit_push_with_the_token(overleaf, tmp_path):
    work, recorder = tmp_path / "data" / "workspace" / "abc123", Recorder()
    repo = repo_at(work, TOKEN, recorder)
    assert repo.check_remote(f"{overleaf.url}/abc123") == ["master"]
    repo.clone(f"{overleaf.url}/abc123")
    assert (work / "main.tex").is_file()
    assert overleaf.seen and set(overleaf.seen) == {f"git:{TOKEN}"}            # user "git", the token as password

    git(work, "config", "user.name", "Alex Example")
    git(work, "config", "user.email", "alex@example.com")
    (work / "application_cvs").mkdir()
    (work / "application_cvs" / "tracker.md").write_text("# Tracker\n")
    repo.commit_push(["application_cvs/tracker.md"], "Update application tracker")
    assert "Update application tracker" in git(overleaf.root / "abc123", "log", "--format=%s", "master")
    assert repo.unpushed() == 0
    assert repo.pull_ff() is not None

    # the token: in no argument, in no file of the workspace, not in git's config
    assert not any(TOKEN in arg for argv, _ in recorder.calls for arg in argv)
    assert files_holding(work, TOKEN) == []
    assert TOKEN not in git(work, "config", "--list", "--show-origin")
    assert repo.remote() == "127.0.0.1/abc123"
    # … and only in the environment of the commands that talk to the server
    with_token = [argv for argv, env in recorder.calls if TOKEN in env.values()]
    assert with_token and all(set(argv) & {"clone", "pull", "push", "ls-remote", "fetch"} for argv in with_token)


def test_without_a_token_the_failure_is_explained(overleaf, tmp_path):
    repo = repo_at(tmp_path / "w", None)
    with pytest.raises(GitError) as err:
        repo.check_remote(f"{overleaf.url}/abc123")
    said = explain(err.value, "overleaf")
    assert "token" in said and "Git integration" in said and "plan" in said


def test_a_wrong_token_is_explained_and_never_repeated(overleaf, tmp_path):
    wrong = "olp_WrongWrongWrongWrongWrongWrong99"
    repo = repo_at(tmp_path / "w", wrong)
    with pytest.raises(GitError) as err:
        repo.clone(f"{overleaf.url}/abc123")
    assert wrong not in err.value.output and wrong not in str(err.value)
    assert "did not accept the token" in explain(err.value, "overleaf")
    assert not (tmp_path / "w").exists()                                        # a failed clone leaves nothing behind
    assert not list(tmp_path.glob("*.cloning*"))


def test_a_project_that_does_not_exist(overleaf, tmp_path):
    with pytest.raises(GitError) as err:
        repo_at(tmp_path / "w", TOKEN).check_remote(f"{overleaf.url}/nothing-here")
    assert "No project at that address" in explain(err.value, "overleaf")


def test_the_macs_own_credential_helpers_are_switched_off(overleaf, tmp_path, monkeypatch):
    """A helper of the user's git config (osxkeychain) would copy the token into a second store."""
    stored = tmp_path / "stored-by-helper"
    config = tmp_path / "gitconfig"
    config.write_text(f"[credential]\n\thelper = store --file={stored}\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    work = tmp_path / "w"
    repo_at(work, TOKEN).clone(f"{overleaf.url}/abc123")
    assert (work / "main.tex").is_file() and not stored.exists()


def test_a_clone_never_replaces_a_folder_that_is_there(overleaf, tmp_path):
    work = tmp_path / "w"
    work.mkdir()
    (work / "mine.txt").write_text("keep")
    with pytest.raises(GitError):
        repo_at(work, TOKEN).clone(f"{overleaf.url}/abc123")
    assert (work / "mine.txt").read_text() == "keep"


@pytest.mark.parametrize("output, kind, expected", [
    ("fatal: Authentication failed for 'https://git.overleaf.com/abc/'", "overleaf", "did not accept the token"),
    ("fatal: unable to access 'https://git.overleaf.com/abc/': The requested URL returned error: 403", "overleaf", "plan"),
    ("fatal: could not read Username for 'https://git.overleaf.com': terminal prompts disabled", "overleaf", "token"),
    ("remote: Repository not found.\nfatal: repository 'https://github.com/a/b.git/' not found", "github", "No repository at that address"),
    ("fatal: Authentication failed for 'https://github.com/a/b.git/'", "github", "GitHub did not let git in"),
    ("git@github.com: Permission denied (publickey).", "github", "GitHub did not let git in"),
    ("fatal: unable to access 'https://git.overleaf.com/abc/': Could not resolve host: git.overleaf.com", "overleaf", "Could not reach"),
    ("fatal: Not possible to fast-forward, aborting.", "overleaf", "changed in both places"),
    (" ! [rejected]        master -> master (fetch first)", "overleaf", "changed in both places"),
    ("something nobody has seen", "overleaf", "something nobody has seen"),
])
def test_git_failures_in_the_users_words(output, kind, expected):
    assert expected in explain(GitError("pull", output), kind)
