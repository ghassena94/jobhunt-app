"""Independent review 2 — the folder of an application is read from tracker.md and was handed to git
as a pathspec, where `*`, `?` and `[` are wildcards: a row whose folder is `hybrid/*` (a hand edit, or
a row that came with a pull) made "Commit & push" take every changed file under `hybrid/` — the Base
CV, a scratch file — as the app's own. S9 with a real git repository and a local bare remote."""
from jobhunt.applications import publishable_changes
from jobhunt.clock import stamp
from tests.test_git_publish import SAVED_FILES, app, do_publish, git, recorder, remote, saved   # noqa: F401 — fixtures


def test_a_wildcard_in_a_folder_of_tracker_md_publishes_nothing_but_that_folder(app, cv_repo, remote):
    deps, client = app
    lead = saved(client)
    base = cv_repo / "application_cvs" / "hybrid" / "base_cv.tex"
    base.write_text(base.read_text() + "% an edit of my own that is not finished\n")
    (cv_repo / "application_cvs" / "hybrid" / "scratch.txt").write_text("not an application folder")
    other = next(l for l in client.get("/api/leads").json()["leads"] if l["id"] != lead["id"] and not l["application_status"])
    deps.store.upsert_application(other["id"], status="to-apply", folder="hybrid/*", now=stamp(deps.clock()))

    assert publishable_changes(store=deps.store, cv_repo=cv_repo, git=deps.git) == SAVED_FILES
    do_publish(deps, lead["id"])
    assert sorted(git(remote, "show", "--name-only", "--format=", "HEAD").split()) == SAVED_FILES
    left = git(cv_repo, "status", "--porcelain", "--untracked-files=all").splitlines()
    assert sorted(left) == sorted([" M application_cvs/hybrid/base_cv.tex", "?? application_cvs/hybrid/scratch.txt"])


def test_git_reads_every_path_as_it_is_written(app, recorder, monkeypatch):
    deps, _ = app
    seen = {}
    real = deps.git.runner

    def spy(argv, **kw):
        seen.update(kw["env"])
        return real(argv, **kw)

    monkeypatch.setattr(deps.git, "runner", spy)
    deps.git.status(["application_cvs/tracker.md"])
    assert seen["GIT_LITERAL_PATHSPECS"] == "1"
