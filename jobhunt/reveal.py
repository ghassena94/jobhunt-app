"""Show a saved application in Finder (T78, IDEAS #86).

A portal's file dialog starts somewhere else and the folder's name is long; one click selects the PDF in
Finder. `target` decides what may be shown — only an Application folder of the CV repo
(`application_cvs/<category>/<folder>`) or one file directly inside it, never through a symbolic link;
`FinderReveal` runs macOS `open -R <absolute path>` as an argument list (no shell: the path is one
argument whatever it contains, and it starts with "/" so it can not be read as an option).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from .applications import PathNotAllowed, _confined
from .uploadnames import is_upload_name


class RevealUnsupported(Exception):
    """Not macOS: there is no Finder to show the folder in."""


def command(path: Path | str) -> list[str]:
    return ["open", "-R", str(path)]


class FinderReveal:
    """The real one. `runner` is `subprocess.run` (tests pass a recorder)."""

    def __init__(self, platform: str = sys.platform, runner: Callable[..., Any] = subprocess.run):
        self.platform, self.runner = platform, runner

    def __call__(self, path: Path | str) -> None:
        if self.platform != "darwin":
            raise RevealUnsupported(self.platform)
        self.runner(command(path), check=True, timeout=10, stdin=subprocess.DEVNULL, capture_output=True)


class RecordingReveal:
    """Runs nothing; `calls` are the paths that would have been shown (tests, smoke — JOBHUNT_NO_REVEAL)."""

    dry_run = True

    def __init__(self) -> None:
        self.calls: list[Path] = []

    def __call__(self, path: Path | str) -> None:
        self.calls.append(Path(path))


def target(cv_repo: Path, relative: str) -> Path:
    """What to select in Finder for `relative` (`<category>/<folder>` or `<category>/<folder>/<file>`, relative to
    `application_cvs/`): the file; for a folder the CV under its upload name, else `cv.pdf`, else the folder.
    Raises PathNotAllowed (not an Application folder of the app, a link, a path) or FileNotFoundError."""
    if not isinstance(relative, str) or "\\" in relative or "\x00" in relative or relative.startswith(("/", "~")):
        raise PathNotAllowed(relative)
    parts = Path(relative).parts
    if len(parts) not in (2, 3):
        raise PathNotAllowed(relative)
    folder = _confined(Path(cv_repo), "/".join(parts[:2]))
    if not folder.is_dir():
        raise FileNotFoundError(relative)
    if len(parts) == 3:
        name = parts[2]
        file = folder / name
        if name in ("", ".", "..") or name.startswith((".", "-")) or file.is_symlink():
            raise PathNotAllowed(relative)
        if not file.is_file():
            raise FileNotFoundError(relative)
        if file.resolve().parent != folder.resolve():
            raise PathNotAllowed(relative)
        return file
    own = sorted(p for p in folder.iterdir() if p.is_file() and not p.is_symlink() and p.suffix == ".pdf")
    named = [p for p in own if is_upload_name(p.name, "cv") and not is_upload_name(p.name, "letter")] or [p for p in own if p.name == "cv.pdf"]
    return named[0] if named else folder
