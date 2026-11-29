"""The real git adapter of the CV repo (the `GitRepo` seam of `applications`).

Argument lists only (no shell), a timeout on every command, explicit paths that git reads as they
are written (no wildcards). It never runs
`add -A`, never forces, and refuses a folder that is not itself a git repository — so it can not
act on a repository further up the tree.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import uuid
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


# The token reaches git through the environment of one process and this helper — never through a URL,
# `.git/config` or an argument (T91). `get` is the only operation answered: nothing is stored or erased.
CREDENTIAL_HELPER = ("!f() { test \"$1\" = get && printf 'username=%s\\npassword=%s\\n' "
                     "\"$JOBHUNT_GIT_USER\" \"$JOBHUNT_GIT_PASSWORD\"; }; f")
NETWORK = {"clone", "pull", "push", "ls-remote", "fetch"}
CLONE_TIMEOUT = 180


def explain(exc: GitError, kind: str = "local") -> str:
    """A git failure in the user's words, by what git printed. `kind` is the workspace's (`overleaf`,
    `github`, `local`). What is not recognised is given as git said it."""
    out = exc.output
    low = out.lower()
    denied = ("authentication failed" in low or "error: 401" in low or "error: 403" in low or "could not read username" in low
              or "could not read password" in low or "permission denied" in low or "invalid credentials" in low)
    if "not possible to fast-forward" in low or "non-fast-forward" in low or "fetch first" in low or "diverg" in low:
        where = "Overleaf" if kind == "overleaf" else "the repository"
        return (f"The project changed in both places — in {where} and in this app's copy — and git will not mix them by itself. "
                "Nothing was changed. Open the workspace folder (Settings → CV workspace) in a terminal and run: git pull --rebase")
    if "not found" in low or "error: 404" in low or "does not appear to be a git repository" in low:
        return ("No project at that address. Copy it again from Overleaf → Menu → Git (https://git.overleaf.com/…)."
                if kind == "overleaf" else "No repository at that address — or this Mac's git has no access to it.")
    if denied:
        if kind == "overleaf":
            return ("Overleaf did not accept the token. Check three things: the token is pasted whole (Overleaf → Account settings → "
                    "Git integration → Git authentication tokens — it is shown once, when it is made); it has not expired or been "
                    "deleted; and your Overleaf plan includes Git access — a paid plan or one of your university (the free plan has none).")
        return ("GitHub did not let git in. This app uses the access your Mac's git already has (an SSH key or the GitHub sign-in of "
                "git): try `git ls-remote <address>` in a terminal — when that works, this works.")
    if "could not resolve host" in low or "failed to connect" in low or "couldn't connect" in low or "network is unreachable" in low \
            or "no answer after" in low or "timed out" in low:
        return "Could not reach the server — are you online? Nothing was changed."
    return out


class SubprocessGitRepo:
    """`credentials` (T91): () → (user, token) or None. With credentials, every command that talks to the
    remote gets them from an inline helper for that one process, and the Mac's own credential helpers are off."""

    def __init__(self, cv_repo: Callable[[], Path], bin: str = "git", runner: Callable = subprocess.run,
                 timeout: int = TIMEOUT, credentials: Callable[[], tuple[str, str] | None] | None = None):
        self._cv_repo, self.bin, self.runner, self.timeout = cv_repo, bin, runner, timeout
        self._credentials = credentials

    def _git(self, step: str, args: tuple[str, ...], cwd: Path, check: bool = True, timeout: int | None = None) -> str:
        # never wait for a password prompt; and a path is a path — an Application folder comes from tracker.md,
        # and `hybrid/*` as a pathspec would take every changed file under hybrid/ as the app's own (review 2)
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", "GIT_LITERAL_PATHSPECS": "1"}
        env.pop("GIT_ASKPASS", None), env.pop("SSH_ASKPASS", None)
        options = ["-c", "core.quotepath=off"]
        secret = None
        credentials = self._credentials() if self._credentials is not None and args and args[0] in NETWORK else None
        if credentials:
            user, secret = credentials
            env.update(JOBHUNT_GIT_USER=user, JOBHUNT_GIT_PASSWORD=secret)
            options += ["-c", "credential.helper=", "-c", f"credential.helper={CREDENTIAL_HELPER}"]

        def masked(text: str) -> str:
            return text.replace(secret, "***") if secret else text

        try:
            done = self.runner([self.bin, *options, *args], cwd=cwd, capture_output=True,
                               text=True, timeout=timeout or self.timeout, env=env, stdin=subprocess.DEVNULL)
        except FileNotFoundError:
            raise GitError(step, "git is not installed") from None
        except subprocess.TimeoutExpired:
            raise GitError(step, f"no answer after {timeout or self.timeout} s") from None
        if check and done.returncode != 0:
            raise GitError(step, masked(done.stderr.strip() or done.stdout.strip() or f"exit code {done.returncode}")[-2000:])
        return masked(done.stdout) if done.returncode == 0 else ""

    def _run(self, step: str, *args: str, check: bool = True) -> str:
        repo = Path(self._cv_repo())
        if not (repo / ".git").exists():
            raise GitError("repository", f"{repo} is not a git repository")
        return self._git(step, args, repo, check)

    def check_remote(self, url: str) -> list[str]:
        """The branches of the repository at `url` (`git ls-remote` — nothing is written). GitError when it can
        not be reached or does not let us in."""
        out = self._git("check", ("ls-remote", "--heads", "--", url), Path(tempfile.gettempdir()))
        return sorted(line.split("refs/heads/", 1)[1] for line in out.splitlines() if "refs/heads/" in line)

    def clone(self, url: str) -> Path:
        """Clone `url` into the folder of this repo. The folder must not exist; the clone is made beside it and
        moved into place, so a failure leaves nothing behind."""
        dest = Path(self._cv_repo())
        if dest.exists():
            raise GitError("clone", f"{dest} is already there")
        dest.parent.mkdir(parents=True, exist_ok=True)
        staging = dest.parent / f".{dest.name}.cloning-{uuid.uuid4().hex[:8]}"
        try:
            self._git("clone", ("clone", "--quiet", "--", url, str(staging)), dest.parent, timeout=CLONE_TIMEOUT)
            os.replace(staging, dest)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        return dest

    def ensure_identity(self, name: str = "JobHunt", email: str = "jobhunt@localhost") -> None:
        """A commit needs an author: when git knows none for this repository, one is set in the repository only."""
        if not self._run("config", "config", "user.email", check=False).strip():
            self._run("config", "config", "user.email", email)
        if not self._run("config", "config", "user.name", check=False).strip():
            self._run("config", "config", "user.name", name)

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
