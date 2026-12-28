"""Library — the CV documents of the CV repo as PDFs.

`list_cvs` names every document the user may want to look at: the general CV, the bullet bank, the
starting CV and the Targets' own ones. `cv_pdf` gives the PDF of one: a compile on demand that is cached in `data/cv/base/`
until the `.tex` (or `resume.cls`) changes. Nothing is written into the CV repo. A tailored CV is a CV
version of its job, with its PDF in the app's data folder (the CV tab).

A document is only ever addressed by a name from the listing — no path comes from a request.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .cv.compile import CompileError, Compiler
from .locks import named, write_whole
from .clock import stamp
from .targets import KEY, OTHER, Target, name_of, starting_cv, starting_cvs

class UnknownDocument(LookupError):
    pass


@dataclass(frozen=True)
class CvDoc:
    name: str
    kind: str                   # "general" | "bank" | "base"
    title: str
    description: str
    category: str | None
    tex: Path

    def public(self, cv_repo: Path) -> dict:
        return {"name": self.name, "kind": self.kind, "title": self.title, "description": self.description,
                "category": self.category, "path": self.tex.relative_to(cv_repo).as_posix(),
                "updated_at": _iso(self.tex.stat().st_mtime), "pdf_url": f"/api/cvs/{self.name}/pdf"}


def _iso(mtime: float) -> str:
    return stamp(datetime.fromtimestamp(mtime, timezone.utc))


def list_cvs(cv_repo: Path, targets: Sequence[Target] = ()) -> list[CvDoc]:
    cv_repo = Path(cv_repo)
    documents = [("general", "general", "General CV", "main.tex", "Default one-page CV", None),
                 ("bank", "bank", "Bullet bank", "master_cv.tex", "Every bullet and variant — tailored CVs pick from here", None)]
    for key, relative in starting_cvs(cv_repo, targets):
        if key == OTHER:
            documents.append(("base", "base", "Starting CV", relative, "Every tailored CV starts from it", None))
        else:
            documents.append((f"base-{key}", "base", f"{name_of(targets, key)} base", relative, "The starting CV of this target", key))
    return [CvDoc(name, kind, title, description, category, cv_repo / relative)
            for name, kind, title, relative, description, category in documents if (cv_repo / relative).is_file()]


def starting_document(key: str, cv_repo: Path, targets: Sequence[Target] = ()) -> str:
    """The listed document a new CV for a job of this Target starts from (its own starting CV, else the general one).
    Raises UnknownDocument for a key that is no Target key, or when the CV repo has no starting CV at all."""
    if not KEY.fullmatch(key):
        raise UnknownDocument(key)
    cv_repo = Path(cv_repo)
    path = starting_cv(cv_repo, key)
    for doc in list_cvs(cv_repo, targets):
        if doc.kind == "base" and doc.tex == cv_repo / path:
            return doc.name
    raise UnknownDocument(key)


def cv_pdf(name: str, *, cv_repo: Path, data_dir: Path, compiler: Compiler, targets: Sequence[Target] = ()) -> Path:
    """The PDF of a listed document. Raises UnknownDocument, CompileError."""
    cv_repo = Path(cv_repo)
    doc = next((d for d in list_cvs(cv_repo, targets) if d.name == name), None)
    if doc is None:
        raise UnknownDocument(name)
    changed = doc.tex.stat().st_mtime_ns
    cls = cv_repo / "resume.cls"
    version = f"{changed}-{cls.stat().st_mtime_ns if cls.is_file() else 0}"     # either one changing is a new PDF
    cache = Path(data_dir) / "cv" / "base"
    cached = cache / f"{doc.name}-{version}.pdf"
    if cached.is_file():
        return cached
    # One request compiles a document, the others wait and take its file. Before, each compiled, all wrote one
    # `.{pid}.part`, and the cleanup of one deleted the PDF another was being served from (a 500 now and then).
    with named(f"cv_pdf:{cache.resolve()}:{doc.name}"):
        if cached.is_file():                              # made while this request waited
            return cached
        result = compiler.compile(doc.tex.read_text(encoding="utf-8"), cv_repo)
        if not result.ok or not result.pdf:
            raise CompileError(f"{doc.tex.name} did not compile.", result.log[-1500:])
        cache.mkdir(parents=True, exist_ok=True)
        write_whole(cached, result.pdf)
        for old in cache.glob(f"{doc.name}-*.pdf"):       # older versions of this document — never the one just made
            if old != cached and re.fullmatch(rf"{re.escape(doc.name)}-\d+-\d+\.pdf", old.name):
                old.unlink(missing_ok=True)
    return cached


def cv_ats(name: str, *, cv_repo: Path, data_dir: Path, compiler: Compiler, targets: Sequence[Target] = ()) -> dict:
    """The ATS readability report of a listed document: its PDF (`cv_pdf`) read back and compared
    with its tex. Raises UnknownDocument, CompileError."""
    from .cv.ats import ats_check
    pdf = cv_pdf(name, cv_repo=cv_repo, data_dir=data_dir, compiler=compiler, targets=targets)
    doc = next(d for d in list_cvs(Path(cv_repo), targets) if d.name == name)
    return ats_check(pdf.read_bytes(), doc.tex.read_text(encoding="utf-8")).model_dump()
