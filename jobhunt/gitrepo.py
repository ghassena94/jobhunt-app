"""The CV repo's git: `git pull --ff-only` (Pull on start, Pull now) — the only git operation the app runs.

Argument lists only (no shell), a timeout on every command. It never commits, pushes or merges, and refuses a
folder that is not itself a git repository — so it can not act on a repository further up the tree. `pull_ff`
uses the access this Mac's git already has (an SSH key, or git's own GitHub sign-in).
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import urlsplit

TIMEOUT = 60


class GitError(Exception):
    """A git step failed. `step`: repository | remote | pull. `output` is what git printed."""

    def __init__(self, step: str, output: str):
        super().__init__(f"git {step} failed: {output}")
        self.step, self.output = step, output


_SCP = re.compile(r"^(?:[\w.-]+@)?([\w.-]+):(?!//)(.+)$")           # git@github.com:owner/repo.git


def shown_remote(url: str | None) -> str | None:
    """A remote URL as it is shown: host and path — `github.com/ghassena94/jobHunt`. A user name, a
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


class GitRepo(Protocol):
    """The git seam of the CV repo (real adapter: `SubprocessGitRepo`; tests use `FakeGitRepo`)."""

    def is_repo(self) -> bool: ...
    def remote(self) -> str | None: ...          # `origin`, host and path only — shown in Settings
    def pull_ff(self) -> str: ...


class FakeGitRepo:
    """Records every call; nothing touches a repository. `pull_error` makes `pull_ff` fail like git would."""

    def __init__(self, pull_error: Exception | None = None) -> None:
        self.calls: list[tuple] = []
        self.pull_error = pull_error

    def is_repo(self) -> bool:
        return True

    def remote(self) -> str | None:
        return None

    def pull_ff(self) -> str:
        self.calls.append(("pull_ff",))
        if self.pull_error is not None:
            raise self.pull_error
        return "Already up to date."


class SubprocessGitRepo:
    def __init__(self, cv_repo: Callable[[], Path], bin: str = "git", runner: Callable = subprocess.run,
                 timeout: int = TIMEOUT):
        self._cv_repo, self.bin, self.runner, self.timeout = cv_repo, bin, runner, timeout

    def _run(self, step: str, *args: str, check: bool = True) -> str:
        repo = Path(self._cv_repo())
        if not (repo / ".git").exists():
            raise GitError("repository", f"{repo} is not a git repository")
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}       # never wait for a password prompt
        env.pop("GIT_ASKPASS", None), env.pop("SSH_ASKPASS", None)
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
        """Where `pull` comes from: `origin` as `shown_remote` gives it, None without one. Reads the
        repository's own config — no network."""
        if not self.is_repo():
            return None
        try:
            return shown_remote(self._run("remote", "remote", "get-url", "origin", check=False))
        except GitError:
            return None

    def pull_ff(self) -> str:
        return self._run("pull", "pull", "--ff-only").strip()
