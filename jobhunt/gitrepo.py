"""The real git adapter of the CV repo (the `GitRepo` seam of `applications`).

Argument lists only (no shell), a timeout on every command, explicit paths that git reads as they
are written (no wildcards). It never runs
`add -A`, never forces, and refuses a folder that is not itself a git repository — so it can not
act on a repository further up the tree.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

TIMEOUT = 60


class GitError(Exception):
    """A git step failed. `step`: repository | status | pull | add | commit | push. `output` is
    what git printed."""

    def __init__(self, step: str, output: str):
        super().__init__(f"git {step} failed: {output}")
        self.step, self.output = step, output


_SCP = re.compile(r"^(?:[\w.-]+@)?([\w.-]+):(?!//)(.+)$")           # git@github.com:owner/repo.git


def shown_remote(url: str | None) -> str | None:
    """A remote URL as it is shown (T85): host and path — `github.com/ghassena94/jobHunt`. A user name, a
    password or a token in the URL is never part of it; a local path is shown as it is; nothing → None."""
    url = (url or "").strip()
    if not url:
        return None
    scp = _SCP.match(url)
    if scp and "://" not in url:
        host, path = scp.group(1), scp.group(2)
    elif "://" in url:
        parts = urlsplit(url)
        host, path = (parts.hostname or ""), parts.path
        if not host:                                                  # file:///…
            return parts.path or None
    else:
        return url                                                    # a path on this Mac
    path = path.strip("/").removesuffix(".git")
    return f"{host}/{path}" if path else host


def remote_of(git) -> str | None:
    """`git.remote()` for any `GitRepo` — None when there is no git seam or it knows no remote."""
    remote = getattr(git, "remote", None)
    return remote() if remote else None


class SubprocessGitRepo:
    def __init__(self, cv_repo: Callable[[], Path], bin: str = "git", runner: Callable = subprocess.run,
                 timeout: int = TIMEOUT):
        self._cv_repo, self.bin, self.runner, self.timeout = cv_repo, bin, runner, timeout

    def _run(self, step: str, *args: str, check: bool = True) -> str:
        repo = Path(self._cv_repo())
        if not (repo / ".git").exists():
            raise GitError("repository", f"{repo} is not a git repository")
        # never wait for a password prompt; and a path is a path — an Application folder comes from tracker.md,
        # and `hybrid/*` as a pathspec would take every changed file under hybrid/ as the app's own (review 2)
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", "GIT_LITERAL_PATHSPECS": "1"}
        try:
            done = self.runner([self.bin, "-c", "core.quotepath=off", *args], cwd=repo, capture_output=True,
                               text=True, timeout=self.timeout, env=env, stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            raise GitError(step, "git is not installed") from None
        except subprocess.TimeoutExpired:
            raise GitError(step, f"no answer after {self.timeout} s") from None
        if check and done.returncode != 0:
            raise GitError(step, (done.stderr.strip() or done.stdout.strip() or f"exit code {done.returncode}")[-2000:])
        return done.stdout if done.returncode == 0 else ""

    def is_repo(self) -> bool:
        return (Path(self._cv_repo()) / ".git").exists()

    def remote(self) -> str | None:
        """Where `pull` and `push` go: `origin` as `shown_remote` gives it, None without one. Reads the
        repository's own config — no network."""
        if not self.is_repo():
            return None
        try:
            return shown_remote(self._run("remote", "remote", "get-url", "origin", check=False))
        except GitError:
            return None

    def status(self, paths: list[str]) -> list[str]:
        """Changed, deleted and new files under `paths` (relative to the CV repo), sorted."""
        if not paths:
            return []
        out = self._run("status", "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all",
                        "--", *paths)
        return sorted(entry[3:] for entry in out.split("\0") if len(entry) > 3)

    def unpushed(self) -> int:
        """Commits the upstream branch does not have yet (0 when there is no upstream)."""
        out = self._run("status", "rev-list", "--count", "@{upstream}..HEAD", check=False).strip()
        return int(out) if out.isdigit() else 0

    def pull_ff(self) -> str:
        return self._run("pull", "pull", "--ff-only").strip()

    def commit_push(self, paths: list[str], message: str) -> str:
        """pull --ff-only → add -- <paths> → commit -m <message> -- <paths> → push. A failing step
        stops the sequence (GitError). With no paths only pull and push run."""
        out = [self.pull_ff()]
        if paths:
            self._run("add", "add", "--", *paths)
            out.append(self._run("commit", "commit", "-m", message, "--", *paths).strip())
        self._run("push", "push")
        return "\n".join(part for part in out if part)
