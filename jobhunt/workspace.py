"""The CV workspace — where the CV repo comes from (iteration 11).

One seam, three sources: `overleaf` (the project's own Git access, cloned into `<data dir>/workspace/`),
`github` (cloned the same way) and `local` (a folder on this Mac). The rest of the app sees one folder:
`Workspaces.folder()` is what `Deps.cv_repo()` returns. A config without a workspace is `local` at the
old `cv_repo` setting or the default folder — what an existing install has, nothing to migrate.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .config import ConfigStore, Paths
from .gitrepo import shown_remote

KINDS = ("overleaf", "github", "local")
CATEGORIES = ("technical", "hybrid", "business")
MAX_TEX_LISTED = 40
SKIP_DIRS = {"application_cvs", ".git", "alerts", "langdock", "node_modules"}

_OVERLEAF_PROJECT = re.compile(r"^https://(?:www\.)?overleaf\.com/(?:project|read)/([0-9a-zA-Z]+)/?$")
_GITHUB_SHORT = re.compile(r"^[\w.-]+/[\w.-]+$")
_SCP = re.compile(r"^[\w.-]+@[\w.-]+:[\w./~-]+$")


class WorkspaceError(Exception):
    """A workspace can not be used as asked. The message is for the user and never holds a secret."""


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def clean_remote(kind: str, given: str) -> str:
    """The address git is given for a workspace of `kind`, or WorkspaceError with what to paste instead.

    Overleaf: `https://git.overleaf.com/<project id>` — what Overleaf shows under Menu → Git (with or
    without `git clone` and the user name `git@`); the address of the project page is turned into it; any
    other https address is taken as a self-hosted Overleaf. GitHub: https, ssh, `owner/repo`. A user name
    with a password, or a token, in the address is refused: the address is written to `.git/config`."""
    url = (given or "").strip()
    url = re.sub(r"^git\s+clone\s+", "", url).strip().strip("'\"")
    if not url:
        raise WorkspaceError("Paste the Git address of your Overleaf project (https://git.overleaf.com/…)" if kind == "overleaf"
                             else "Paste the address of the repository")
    if url.startswith("-") or "::" in url or any(c.isspace() for c in url) or len(url) > 500:
        raise WorkspaceError("That is not a repository address")
    if url.startswith("file://") or url.startswith("/"):
        path = Path(url.removeprefix("file://"))
        if not path.is_dir():
            raise WorkspaceError("No repository at that path")
        return url
    project = _OVERLEAF_PROJECT.match(url)
    if kind == "overleaf" and project:
        return f"https://git.overleaf.com/{project.group(1)}"
    if kind == "github" and _GITHUB_SHORT.match(url):
        return f"https://github.com/{url.removesuffix('.git')}.git"
    if kind == "github" and _SCP.match(url):
        return url
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in ("https", "http", "ssh") or not host:
        raise WorkspaceError("That is not a repository address — it starts with https://")
    if parts.password or (parts.username and parts.scheme != "ssh" and parts.username != "git"):
        raise WorkspaceError("Leave the token out of the address — it has its own field and is kept apart from the repository")
    if parts.scheme == "http" and not _loopback(host):
        raise WorkspaceError("The address must start with https:// — http is not encrypted")
    if kind == "overleaf":
        if parts.scheme == "ssh":
            raise WorkspaceError("Overleaf's Git access works over https: https://git.overleaf.com/<project id>")
        if host.endswith("overleaf.com") and host != "git.overleaf.com":
            raise WorkspaceError("Use the Git address of the project: https://git.overleaf.com/<project id> (Overleaf → Menu → Git)")
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme}://{host}{port}{parts.path.rstrip('/')}"
    return url.rstrip("/") if parts.scheme != "ssh" else url


def has_bank(folder: Path) -> bool:
    """Is there a bullet bank in the app's format: `master_cv.tex` and a base CV per category?"""
    folder = Path(folder)
    return (folder / "master_cv.tex").is_file() and all(
        (folder / "application_cvs" / c / "base_cv.tex").is_file() for c in CATEGORIES)


def tex_files(folder: Path) -> list[str]:
    """The `.tex` files a CV could be imported from: relative paths, the likely main file first. The app's
    own folders are left out."""
    folder, found = Path(folder), []
    if not folder.is_dir():
        return []
    for path in sorted(folder.rglob("*.tex")):
        rel = path.relative_to(folder)
        if set(rel.parts[:-1]) & SKIP_DIRS or len(rel.parts) > 3:
            continue
        found.append(rel.as_posix())
        if len(found) >= MAX_TEX_LISTED:
            break
    rank = {"main.tex": 0, "cv.tex": 1, "resume.tex": 2}
    return sorted(found, key=lambda name: (rank.get(name.lower(), 5 + name.count("/")), name))


class Workspaces:
    """The configured CV workspace: which folder it is, and what state it is in."""

    def __init__(self, paths: Paths, config: ConfigStore):
        self.paths, self.config = paths, config

    @property
    def root(self) -> Path:
        return self.paths.data_dir / "workspace"

    def clone_folder(self, url: str) -> Path:
        """Where a clone of `url` lives: `<data dir>/workspace/<name>-<hash>` — a name made of the address's
        last part, never a path of it."""
        name = re.sub(r"[^A-Za-z0-9_-]+", "-", url.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]).strip("-")[:40]
        return self.root / f"{name or 'cv'}-{hashlib.sha1(url.encode()).hexdigest()[:8]}"

    def configured(self) -> dict[str, Any] | None:
        workspace = self.config.load().workspace
        return dict(workspace) if workspace else None

    def kind(self) -> str:
        if self.paths.cv_repo_pinned:
            return "local"
        workspace = self.configured()
        return workspace["kind"] if workspace else "local"

    def url(self) -> str | None:
        workspace = None if self.paths.cv_repo_pinned else self.configured()
        return workspace.get("url") if workspace else None

    def folder(self) -> Path:
        """The CV repo in use: JOBHUNT_CV_REPO if given, else the workspace's clone, else the folder of the
        settings, else the default."""
        if self.paths.cv_repo_pinned:
            return self.paths.cv_repo
        workspace = self.configured()
        if workspace and workspace["kind"] != "local" and workspace.get("url"):
            return self.clone_folder(workspace["url"])
        chosen = self.config.load().cv_repo
        return Path(chosen) if chosen else self.paths.cv_repo

    def state(self) -> str:
        folder = self.folder()
        if not folder.is_dir():
            return "not_found" if self.kind() == "local" else "not_cloned"
        return "ready" if has_bank(folder) else "needs_import"

    def status(self) -> dict[str, Any]:
        """What Settings and the wizard show. Never a secret: the remote is host and path only."""
        folder, kind, url = self.folder(), self.kind(), self.url()
        return {"kind": kind, "state": self.state(), "folder": str(folder), "remote": shown_remote(url),
                "configured": self.configured() is not None, "pinned": self.paths.cv_repo_pinned,
                "has_application_cvs": (folder / "application_cvs").is_dir(),
                "tex_files": tex_files(folder), "main_tex": (self.configured() or {}).get("main_tex")}
