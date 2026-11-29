"""T92 — connect a CV workspace: validate → check → clone → remember. Overleaf is a local bare repository
(and, for the token, the Basic-auth server of tests/git_http.py); nothing leaves the machine."""
import json
import subprocess

import pytest

from jobhunt.config import ConfigStore
from tests.conftest import make_client, make_deps
from tests.git_http import GitHttpServer, http_backend_available
from tests.test_git_publish import git

TOKEN = "olp_TestTokenTestTokenTestToken1234"
MODERNCV = (__import__("pathlib").Path(__file__).parent / "fixtures" / "import" / "moderncv.tex")


def seed_bare(tmp_path, name="project.git", branch="master", files=None):
    bare = tmp_path / name
    git(tmp_path, "init", "-q", "--bare", "-b", branch, str(bare))
    seed = tmp_path / f"seed-{name}"
    seed.mkdir()
    git(seed, "init", "-q", "-b", branch)
    for rel, text in (files or {"main.tex": "\\documentclass{article}\n\\begin{document}\nJane Doe\n\\end{document}\n"}).items():
        (seed / rel).parent.mkdir(parents=True, exist_ok=True)
        (seed / rel).write_text(text)
    git(seed, "add", "-A")
    git(seed, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-q", "-m", "first")
    git(seed, "push", "-q", str(bare), branch)
    return bare


@pytest.fixture
def fresh(paths, clock, tmp_path, monkeypatch):
    """A new install: no CV repo anywhere, no config."""
    import dataclasses
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    paths = dataclasses.replace(paths, cv_repo=tmp_path / "no-such-folder")
    deps = make_deps(paths, clock)
    return deps, make_client(deps)


def test_a_new_install_is_not_connected(fresh):
    _, client = fresh
    ws = client.get("/api/workspace").json()
    assert (ws["kind"], ws["state"], ws["configured"]) == ("local", "not_found", False)
    assert ws["token"] == {"stored": False, "hint": None, "where": None}


def test_connect_overleaf_clones_into_the_data_dir(fresh, tmp_path):
    deps, client = fresh
    bare = seed_bare(tmp_path)
    r = client.post("/api/workspace/connect", json={"kind": "overleaf", "address": str(bare), "token": TOKEN})
    assert r.status_code == 200, r.text
    ws = r.json()
    assert (ws["kind"], ws["state"], ws["tex_files"]) == ("overleaf", "needs_import", ["main.tex"])
    folder = deps.cv_repo()
    assert folder.parent == deps.paths.data_dir / "workspace" and (folder / "main.tex").is_file()
    assert ws["token"] == {"stored": True, "hint": "olp_…1234", "where": "config"}
    assert TOKEN not in r.text and TOKEN not in client.get("/api/workspace").text and TOKEN not in client.get("/api/settings").text
    assert TOKEN not in git(folder, "config", "--list")
    assert git(folder, "config", "user.email").strip() == "jobhunt@localhost"       # a commit needs an author
    saved = json.loads((deps.paths.home / "config.json").read_text())
    assert saved["workspace"] == {"kind": "overleaf", "url": str(bare), "main_tex": None}


def test_connecting_again_pulls_what_changed_in_overleaf(fresh, tmp_path):
    deps, client = fresh
    bare = seed_bare(tmp_path)
    body = {"kind": "overleaf", "address": str(bare), "token": TOKEN}
    assert client.post("/api/workspace/connect", json=body).status_code == 200
    other = tmp_path / "overleaf-editor"
    git(tmp_path, "clone", "-q", str(bare), str(other))
    (other / "skills.tex").write_text("Python\n")
    git(other, "add", "-A")
    git(other, "-c", "user.name=A", "-c", "user.email=a@example.com", "commit", "-q", "-m", "edited in Overleaf")
    git(other, "push", "-q")
    again = client.post("/api/workspace/connect", json={"kind": "overleaf", "address": str(bare)})    # the token is kept
    assert again.status_code == 200 and again.json()["pull"]["ok"] is True
    assert (deps.cv_repo() / "skills.tex").is_file()
    assert again.json()["token"]["stored"] is True


def test_overleaf_needs_a_token_and_a_failure_saves_nothing(fresh, tmp_path):
    deps, client = fresh
    no_token = client.post("/api/workspace/connect", json={"kind": "overleaf", "address": "https://git.overleaf.com/0123456789abcdef01234567"})
    assert no_token.status_code == 409 and "Git authentication token" in no_token.json()["error"]["message"]
    gone = client.post("/api/workspace/connect", json={"kind": "overleaf", "address": str(tmp_path), "token": TOKEN})
    assert gone.status_code == 409 and TOKEN not in gone.text
    assert not (deps.paths.home / "config.json").exists()
    assert not (deps.paths.data_dir / "workspace").exists() or not list((deps.paths.data_dir / "workspace").iterdir())
    assert client.get("/api/workspace").json()["token"]["stored"] is False


def test_a_token_in_the_address_is_refused_without_repeating_it(fresh):
    _, client = fresh
    r = client.post("/api/workspace/connect", json={"kind": "overleaf", "token": TOKEN,
                    "address": "https://git:olp_SECRETinTHEurl1234567@git.overleaf.com/0123456789abcdef01234567"})
    assert r.status_code == 409 and "SECRET" not in r.text and "Leave the token out" in r.json()["error"]["message"]


def test_a_bad_request_never_echoes_the_token(fresh):
    _, client = fresh
    r = client.post("/api/workspace/connect", json={"kind": "dropbox", "address": "x", "token": TOKEN})
    assert r.status_code == 422 and TOKEN not in r.text


def test_local_folder_and_the_owners_setup(paths, clock, cv_repo, tmp_path):
    deps = make_deps(paths, clock)
    client = make_client(deps)
    before = client.get("/api/workspace").json()
    assert (before["kind"], before["state"], before["configured"]) == ("local", "ready", False)      # zero migration
    empty = tmp_path / "my-cv"
    empty.mkdir()
    r = client.post("/api/workspace/connect", json={"kind": "local", "address": str(empty)})
    assert r.status_code == 200 and r.json()["state"] == "needs_import" and deps.cv_repo() == empty
    back = client.post("/api/workspace/connect", json={"kind": "local", "address": str(cv_repo)})
    assert back.json()["state"] == "ready" and client.get("/api/settings/health").json()["cv_repo"]["ok"] is True
    assert client.post("/api/workspace/connect", json={"kind": "local", "address": str(tmp_path / "nope")}).status_code == 409


def test_the_old_settings_path_field_still_switches_to_a_folder(fresh, tmp_path, cv_repo):
    deps, client = fresh
    assert client.post("/api/workspace/connect", json={"kind": "overleaf", "address": str(seed_bare(tmp_path)), "token": TOKEN}).status_code == 200
    assert client.put("/api/settings", json={"cv_repo": str(cv_repo)}).status_code == 200
    assert deps.cv_repo() == cv_repo and client.get("/api/workspace").json()["kind"] == "local"


def test_another_folder_in_the_way_is_never_overwritten(fresh, tmp_path):
    deps, client = fresh
    bare = seed_bare(tmp_path)
    folder = deps.workspaces.clone_folder(str(bare))
    folder.mkdir(parents=True)
    (folder / "mine.txt").write_text("keep")
    r = client.post("/api/workspace/connect", json={"kind": "overleaf", "address": str(bare), "token": TOKEN})
    assert r.status_code == 409 and "in the way" in r.json()["error"]["message"]
    assert (folder / "mine.txt").read_text() == "keep"


def test_forget_the_token(fresh, tmp_path):
    _, client = fresh
    client.post("/api/workspace/connect", json={"kind": "overleaf", "address": str(seed_bare(tmp_path)), "token": TOKEN})
    assert client.delete("/api/workspace/token").json()["token"]["stored"] is False


def test_pinned_cv_repo_can_not_be_reconnected(paths, clock, tmp_path):
    import dataclasses
    deps = make_deps(dataclasses.replace(paths, cv_repo_pinned=True), clock)
    r = make_client(deps).post("/api/workspace/connect", json={"kind": "local", "address": str(tmp_path)})
    assert r.status_code == 409 and "JOBHUNT_CV_REPO" in r.json()["error"]["message"]


@pytest.mark.skipif(not http_backend_available(), reason="git http-backend is not installed")
def test_check_then_connect_then_commit_and_push_goes_straight_to_overleaf(fresh, tmp_path):
    """The whole path with a server that demands the token: check (wrong, right), connect, pull on Sync, push."""
    deps, client = fresh
    root = tmp_path / "server"
    root.mkdir()
    seed_bare(root, name="abc123")
    with GitHttpServer(root, token=TOKEN) as server:
        url = f"{server.url}/abc123"
        wrong = client.post("/api/workspace/check", json={"kind": "overleaf", "address": url, "token": "olp_WrongWrongWrongWrongWrong"})
        assert wrong.json()["ok"] is False and "did not accept the token" in wrong.json()["message"]
        assert "olp_Wrong" not in wrong.text
        right = client.post("/api/workspace/check", json={"kind": "overleaf", "address": url, "token": TOKEN})
        assert right.json() == {"ok": True, "remote": "127.0.0.1/abc123", "branches": ["master"]}
        assert client.get("/api/workspace").json()["configured"] is False             # a check saves nothing

        assert client.post("/api/workspace/connect", json={"kind": "overleaf", "address": url, "token": TOKEN}).status_code == 200
        folder = deps.cv_repo()
        pulled = client.post("/api/import", json={"pull": True}).json()["pull"]
        assert pulled["ok"] is True, pulled
        tracker = folder / "application_cvs" / "tracker.md"
        tracker.parent.mkdir()
        tracker.write_text("# Tracker\n")
        deps.git.commit_push(["application_cvs/tracker.md"], "Update application tracker")
        assert "Update application tracker" in git(root / "abc123", "log", "--format=%s", "master")
        assert [p for p in folder.rglob("*") if p.is_file() and TOKEN.encode() in p.read_bytes()] == []
        assert set(server.seen) <= {f"git:{TOKEN}", "git:olp_WrongWrongWrongWrongWrong"}
