"""S9 — Commit & push against a temp git repo with a local bare remote (never a real remote);
S2 — the routes on top of it."""
import subprocess
from pathlib import Path

import pytest

from jobhunt.applications import NothingToPublish, publish, publishable_changes
from jobhunt.gitrepo import GitError, SubprocessGitRepo
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER

MESSAGE = "Add CV: Müller & Söhne GmbH – Werkstudent (m/w/d) KI/Agenten"
SAVED_FILES = [f"application_cvs/{FOLDER}/Example_Alex_CV_Mueller_Soehne.pdf", f"application_cvs/{FOLDER}/cv.pdf",   # T69: the recruiter-named copy
               f"application_cvs/{FOLDER}/cv.tex",
               f"application_cvs/{FOLDER}/job.md", "application_cvs/tracker.md"]


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.fixture
def remote(tmp_path, cv_repo, monkeypatch) -> Path:
    """The fixture CV repo as a git repository whose `origin` is a bare repo in the temp dir."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")         # the developer's git config plays no part
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(cv_repo, "init", "-q", "-b", "main")
    git(cv_repo, "config", "user.name", "Alex Example")
    git(cv_repo, "config", "user.email", "alex@example.com")
    git(cv_repo, "add", "-A")
    git(cv_repo, "commit", "-q", "-m", "CV repo")
    git(cv_repo, "remote", "add", "origin", str(bare))
    git(cv_repo, "push", "-q", "-u", "origin", "main")
    return bare


class Recorder:
    """The real subprocess runner, remembering every git command line."""

    def __init__(self):
        self.commands: list[list[str]] = []

    def __call__(self, argv, **kw):
        self.commands.append([a for a in argv[1:] if not a.startswith("core.") and a != "-c"])
        return subprocess.run(argv, **kw)


@pytest.fixture
def recorder() -> Recorder:
    return Recorder()


@pytest.fixture
def app(paths, clock, cv_repo, remote, recorder):
    deps = make_deps(paths, clock, git=SubprocessGitRepo(lambda: cv_repo, runner=recorder))
    return deps, make_client(deps)


def saved(client) -> dict:
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).status_code == 200
    return lead


def do_publish(deps, lead_id=None):
    return publish(lead_id, store=deps.store, cv_repo=deps.paths.cv_repo, git=deps.git, clock=deps.clock)


def other_clone_pushes(tmp_path: Path, remote: Path, file: str, text: str) -> None:
    clone = tmp_path / "elsewhere"
    git(tmp_path, "clone", "-q", str(remote), str(clone))
    git(clone, "config", "user.name", "Overleaf")
    git(clone, "config", "user.email", "overleaf@example.com")
    (clone / file).write_text(text)
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "Edited in Overleaf")
    git(clone, "push", "-q")


# ---- publish ------------------------------------------------------------------------------------

def test_publish_commits_the_application_folder_and_tracker_and_pushes(app, cv_repo, remote):
    deps, client = app
    lead = saved(client)
    result = do_publish(deps, lead["id"])
    assert result.message == MESSAGE and result.files == SAVED_FILES and result.pushed is True
    assert git(remote, "log", "-1", "--format=%s").strip() == MESSAGE
    assert sorted(git(remote, "show", "--name-only", "--format=", "HEAD").split()) == SAVED_FILES
    assert git(cv_repo, "status", "--porcelain") == ""
    assert [(e["kind"], e["detail"]) for e in deps.store.list_events(lead["id"])][-1] == ("pushed", MESSAGE)


def test_git_sequence_is_pull_add_commit_push_with_explicit_paths(app, recorder):
    deps, client = app
    lead = saved(client)
    recorder.commands.clear()
    do_publish(deps, lead["id"])
    changing = [c for c in recorder.commands if c[0] in ("pull", "add", "commit", "push", "fetch", "merge", "rebase", "reset")]
    assert changing == [
        ["pull", "--ff-only"],
        ["add", "--", *SAVED_FILES],
        ["commit", "-m", MESSAGE, "--", *SAVED_FILES],
        ["push"],
    ]
    flat = [arg for command in recorder.commands for arg in command]
    assert not {"-A", "--all", ".", "-f", "--force", "--force-with-lease", "-a"} & set(flat)


def test_files_outside_the_apps_own_paths_are_never_committed(app, cv_repo, remote):
    deps, client = app
    lead = saved(client)
    (cv_repo / "master_cv.tex").write_text((cv_repo / "master_cv.tex").read_text() + "% my own edit\n")
    git(cv_repo, "add", "master_cv.tex")                          # even when the user staged it himself
    leads = cv_repo / "application_cvs" / "job_leads.md"
    leads.write_text(leads.read_text() + "\nedited by the other workflow\n")
    (cv_repo / "application_cvs" / "hybrid" / "scratch.txt").write_text("not an application folder")
    assert publishable_changes(store=deps.store, cv_repo=cv_repo, git=deps.git) == SAVED_FILES
    do_publish(deps, lead["id"])
    assert sorted(git(remote, "show", "--name-only", "--format=", "HEAD").split()) == SAVED_FILES
    left = git(cv_repo, "status", "--porcelain", "--untracked-files=all").splitlines()
    assert sorted(left) == sorted(["M  master_cv.tex", " M application_cvs/job_leads.md",
                                   "?? application_cvs/hybrid/scratch.txt"])


def test_remote_changes_are_pulled_first(app, cv_repo, remote, tmp_path):
    deps, client = app
    lead = saved(client)
    other_clone_pushes(tmp_path, remote, "README.md", "edited in Overleaf\n")
    do_publish(deps, lead["id"])
    assert git(remote, "log", "--format=%s").splitlines() == [MESSAGE, "Edited in Overleaf", "CV repo"]
    assert (cv_repo / "README.md").read_text() == "edited in Overleaf\n"


def test_failing_pull_stops_before_anything_is_staged_and_shows_gits_output(app, cv_repo, remote, tmp_path, recorder):
    deps, client = app
    lead = saved(client)
    other_clone_pushes(tmp_path, remote, "README.md", "edited in Overleaf\n")
    (cv_repo / "notes.txt").write_text("a local commit the remote does not have")
    git(cv_repo, "add", "notes.txt")
    git(cv_repo, "commit", "-q", "-m", "Local work")              # diverged: --ff-only must refuse
    recorder.commands.clear()
    with pytest.raises(GitError) as failed:
        do_publish(deps, lead["id"])
    assert failed.value.step == "pull"
    assert "fast-forward" in failed.value.output.lower() or "diverg" in failed.value.output.lower()
    assert [c[0] for c in recorder.commands if c[0] in ("add", "commit", "push")] == []
    assert git(cv_repo, "diff", "--cached", "--name-only") == ""
    assert git(remote, "log", "-1", "--format=%s").strip() == "Edited in Overleaf"
    assert [e["kind"] for e in deps.store.list_events(lead["id"])] == ["cv_saved"]


def test_nothing_to_publish_is_said_plainly_and_runs_no_changing_command(app, recorder):
    deps, client = app
    recorder.commands.clear()
    with pytest.raises(NothingToPublish):
        do_publish(deps)
    assert [c[0] for c in recorder.commands if c[0] in ("pull", "add", "commit", "push")] == []


def test_commit_that_could_not_be_pushed_is_pushed_by_the_next_publish(app, cv_repo, remote, tmp_path):
    deps, client = app
    lead = saved(client)
    hidden = tmp_path / "remote-away.git"
    remote.rename(hidden)                                         # the remote is unreachable
    with pytest.raises(GitError) as failed:
        do_publish(deps, lead["id"])
    assert failed.value.step == "pull"
    hidden.rename(remote)
    git(cv_repo, "add", "--", *SAVED_FILES)
    git(cv_repo, "commit", "-q", "-m", MESSAGE)                   # committed, never pushed
    result = do_publish(deps, lead["id"])
    assert result.files == [] and result.pushed is True
    assert git(remote, "log", "-1", "--format=%s").strip() == MESSAGE


def test_message_without_a_lead_names_the_only_changed_application_or_counts_them(app, cv_repo):
    deps, client = app
    saved(client)
    assert do_publish(deps).message == MESSAGE
    client.put(f"/api/leads/{lead_of(client, 'Wingtip Consulting')['id']}/application", json={"status": "interview"})
    assert do_publish(deps).message == "Update application tracker"


def test_folder_that_is_not_a_git_repository_is_refused_without_touching_a_parent_repo(paths, clock, cv_repo, tmp_path, recorder, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    git(tmp_path, "init", "-q", "-b", "main")                     # the CV repo sits inside some other repository
    deps = make_deps(paths, clock, git=SubprocessGitRepo(lambda: cv_repo, runner=recorder))
    client = make_client(deps)
    saved(client)
    with pytest.raises(GitError) as failed:
        do_publish(deps)
    assert failed.value.step == "repository" and recorder.commands == []


# ---- routes -------------------------------------------------------------------------------------

def test_status_route_lists_what_a_publish_would_commit(app, cv_repo, remote):
    deps, client = app
    assert client.get("/api/git/status").json() == {"repo": True, "files": [], "unpushed": 0, "message": None,
                                                    "detail": "", "remote": str(remote)}       # T85: where the push goes
    lead = saved(client)
    (cv_repo / "master_cv.tex").write_text("% changed\n" + (cv_repo / "master_cv.tex").read_text())
    body = client.get(f"/api/git/status?lead_id={lead['id']}").json()
    assert body == {"repo": True, "files": SAVED_FILES, "unpushed": 0, "message": MESSAGE, "detail": "", "remote": str(remote)}


def test_commit_push_route_publishes_and_reminds_of_overleaf(app, remote):
    deps, client = app
    lead = saved(client)
    r = client.post("/api/git/commit-push", json={"lead_id": lead["id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["pushed"], body["files"], body["message"]) == (True, SAVED_FILES, MESSAGE)
    assert body["reminder"] == "Now in Overleaf: Menu → GitHub → Pull GitHub changes"
    assert git(remote, "log", "-1", "--format=%s").strip() == MESSAGE
    events = client.get(f"/api/leads/{lead['id']}").json()["events"]
    assert [e["kind"] for e in events] == ["cv_saved", "pushed"]
    again = client.post("/api/git/commit-push", json={"lead_id": lead["id"]}).json()
    assert again["pushed"] is False and again["files"] == [] and "Nothing to publish" in again["detail"]


def test_commit_push_route_reports_a_failed_step_with_gits_output(app, cv_repo, remote, tmp_path):
    deps, client = app
    lead = saved(client)
    remote.rename(tmp_path / "gone.git")
    r = client.post("/api/git/commit-push", json={"lead_id": lead["id"]})
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "git_failed" and error["message"].startswith("git pull failed")
    assert "gone.git" in error["message"] or "remote.git" in error["message"]


def test_routes_say_so_when_the_cv_repo_is_not_a_git_repository(client):
    assert client.get("/api/git/status").json()["repo"] is False
    r = client.post("/api/git/commit-push", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "git_failed"


def test_unknown_lead_in_commit_push_is_a_404(app):
    _, client = app
    assert client.post("/api/git/commit-push", json={"lead_id": 99999}).status_code == 404
