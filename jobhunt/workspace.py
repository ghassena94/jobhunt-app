"""The CV repo folder — where the candidate's CV is, and what state it is in.

The CV repo is the folder `data/cv_repo` (JOBHUNT_CV_REPO moves it, for tests and the smoke run). The app reads it;
it writes there only when the candidate uploads and imports a CV or clicks "Add to bank".
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .config import ConfigStore, Paths

CATEGORIES = ("technical", "hybrid", "business")
MAX_TEX_LISTED = 40
SKIP_DIRS = {"application_cvs", ".git", "alerts", "langdock", "node_modules"}


def has_bank(folder: Path) -> bool:
    """Is there a bullet bank in the app's format: `master_cv.tex` and a base CV per category?"""
    folder = Path(folder)
    return (folder / "master_cv.tex").is_file() and all(
        (folder / "application_cvs" / c / "base_cv.tex").is_file() for c in CATEGORIES)


def is_cv_repo(folder: Path) -> bool:
    """A folder the app has set up: a bullet bank, or at least its `application_cvs/`. Only such a folder is pulled."""
    folder = Path(folder)
    return (folder / "master_cv.tex").is_file() or (folder / "application_cvs").is_dir()


def looks_like_a_cv_folder(folder: Path) -> bool:
    """A folder that can be the CV repo: the app's own files, or a `.tex` file at its top (a CV still to import)."""
    folder = Path(folder)
    if not folder.is_dir():
        return False
    if is_cv_repo(folder):
        return True
    try:
        return any(entry.is_file() and entry.name.endswith(".tex") for entry in os.scandir(folder))
    except OSError:
        return False


def tex_files(folder: Path, max_depth: int = 3) -> list[str]:
    """The `.tex` files a CV could be imported from: relative paths, the likely main file first. The app's own
    folders and hidden folders are left out; the walk goes `max_depth` folders deep and stops at the cap."""
    folder, found = Path(folder), []
    if not folder.is_dir():
        return []
    for root, dirs, files in os.walk(folder):
        depth = len(Path(root).relative_to(folder).parts)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")) if depth + 1 < max_depth else []
        for name in sorted(files):
            if name.endswith(".tex"):
                found.append((Path(root) / name).relative_to(folder).as_posix())
                if len(found) >= MAX_TEX_LISTED:
                    break
        if len(found) >= MAX_TEX_LISTED:
            break
    rank = {"main.tex": 0, "cv.tex": 1, "resume.tex": 2}
    return sorted(found, key=lambda name: (rank.get(name.lower(), 5 + name.count("/")), name))


class CvFolder:
    """The CV repo in use: which folder it is, and what state it is in."""

    def __init__(self, paths: Paths, config: ConfigStore | None = None):
        self.paths = paths

    def folder(self) -> Path:
        return self.paths.cv_repo

    def state(self) -> str:
        folder = self.folder()
        if not folder.is_dir():
            return "not_found"
        return "ready" if has_bank(folder) else "needs_import"

    def status(self) -> dict[str, Any]:
        """What Settings and the import show."""
        folder = self.folder()
        return {"state": self.state(), "folder": str(folder),
                "has_application_cvs": (folder / "application_cvs").is_dir(), "tex_files": tex_files(folder)}
