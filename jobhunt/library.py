"""Library — the CV documents of the CV repo as PDFs, and the research reports.

`list_cvs` names every document the user may want to look at: the general CV, the bullet bank, the
three Base CVs and every tailored CV saved in an Application folder. `cv_pdf` gives the PDF of one:
a tailored CV's own `cv.pdf` when it is up to date, else a compile on demand that is cached in
`data/cv/base/` until the `.tex` (or `resume.cls`) changes. Nothing is written into the CV repo.

A document is only ever addressed by a name from the listing — no path comes from a request.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .cv.compile import CompileError, Compiler
from .leads.importer import CATEGORIES
from .locks import named, write_whole
from .store import Store
from .clock import stamp

MAX_REPORT_BYTES = 2_000_000
BASE_DOCUMENTS = (
    ("general", "general", "General CV", "main.tex", "Default one-page CV", None),
    ("bank", "bank", "Bullet bank", "master_cv.tex", "Every bullet and variant — tailored CVs pick from here", None),
    ("base-technical", "base", "Technical base", "application_cvs/technical/base_cv.tex",
     "SWE, ML/AI, data, backend roles", "technical"),
    ("base-hybrid", "base", "Hybrid base", "application_cvs/hybrid/base_cv.tex",
     "AI automation, solutions, AI product, tech PM", "hybrid"),
    ("base-business", "base", "Business base", "application_cvs/business/base_cv.tex",
     "Consulting, ERP/SAP, process & transformation", "business"),
)


class UnknownDocument(LookupError):
    pass


@dataclass(frozen=True)
class CvDoc:
    name: str
    kind: str                   # "general" | "bank" | "base" | "tailored"
    title: str
    description: str
    category: str | None
    tex: Path
    lead_id: int | None = None

    def public(self, cv_repo: Path) -> dict:
        return {"name": self.name, "kind": self.kind, "title": self.title, "description": self.description,
                "category": self.category, "lead_id": self.lead_id, "path": self.tex.relative_to(cv_repo).as_posix(),
                "updated_at": _iso(self.tex.stat().st_mtime), "pdf_url": f"/api/cvs/{self.name}/pdf"}


def _iso(mtime: float) -> str:
    return stamp(datetime.fromtimestamp(mtime, timezone.utc))


def _heading(path: Path) -> str:
    """The first markdown heading of a file, or ''."""
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for _, line in zip(range(40), fh):
                if line.startswith("#"):
                    return line.lstrip("#").strip()
    except OSError:
        pass
    return ""


def list_cvs(cv_repo: Path, store: Store) -> list[CvDoc]:
    cv_repo = Path(cv_repo)
    docs = [CvDoc(name, kind, title, description, category, cv_repo / relative)
            for name, kind, title, relative, description, category in BASE_DOCUMENTS if (cv_repo / relative).is_file()]
    for category in CATEGORIES:
        folder = cv_repo / "application_cvs" / category
        for tex in sorted(folder.glob("*/cv.tex")) if folder.is_dir() else []:
            name = tex.parent.name
            if name.startswith(("_", ".")) or not re.fullmatch(r"[A-Za-z0-9._-]+", name) or tex.parent.is_symlink():
                continue
            title = _heading(tex.parent / "job.md") or name.replace("_", " ")
            docs.append(CvDoc(f"tailored-{category}-{name}", "tailored", title, f"Tailored · {category}", category, tex,
                              store.folder_owner(f"{category}/{name}")))
    return docs


def cv_pdf(name: str, *, cv_repo: Path, store: Store, data_dir: Path, compiler: Compiler) -> Path:
    """The PDF of a listed document. Raises UnknownDocument, CompileError."""
    cv_repo = Path(cv_repo)
    doc = next((d for d in list_cvs(cv_repo, store) if d.name == name), None)
    if doc is None:
        raise UnknownDocument(name)
    changed = doc.tex.stat().st_mtime_ns
    own = doc.tex.with_suffix(".pdf")
    if doc.kind == "tailored" and own.is_file() and own.stat().st_mtime_ns >= changed:
        return own                                        # what Save to applications (or Overleaf) wrote
    cls = cv_repo / "resume.cls"
    version = f"{changed}-{cls.stat().st_mtime_ns if cls.is_file() else 0}"     # either one changing is a new PDF
    cache = Path(data_dir) / "cv" / "base"
    cached = cache / f"{doc.name}-{version}.pdf"
    if cached.is_file():
        return cached
    # T150: one request compiles a document, the others wait and take its file. Before, each compiled, all wrote one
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


# ---- research reports ---------------------------------------------------------------------------

def list_reports(reports_dir: Path) -> list[dict]:
    """The markdown files of the reports folder, by name."""
    reports_dir = Path(reports_dir)
    if not reports_dir.is_dir():
        return []
    out = []
    for path in sorted(reports_dir.glob("*.md"), key=lambda p: p.name.casefold()):
        if path.is_file() and not path.is_symlink() and not path.name.startswith("."):
            out.append({"name": path.name, "title": _heading(path) or path.stem,
                        "updated_at": _iso(path.stat().st_mtime), "size": path.stat().st_size})
    return out


def read_report(reports_dir: Path, name: str) -> dict:
    """One listed report as markdown text (untrusted: the UI renders it without raw HTML).
    Raises UnknownDocument."""
    listed = next((r for r in list_reports(reports_dir) if r["name"] == name), None)
    if listed is None:
        raise UnknownDocument(name)
    with (Path(reports_dir) / listed["name"]).open("rb") as fh:
        text = fh.read(MAX_REPORT_BYTES).decode("utf-8", errors="replace")
    return {"name": listed["name"], "title": listed["title"], "markdown": text}


def cv_ats(name: str, *, cv_repo: Path, store: Store, data_dir: Path, compiler: Compiler) -> dict:
    """The ATS readability report (T40) of a listed document: its PDF (`cv_pdf`) read back and compared
    with its tex. Raises UnknownDocument, CompileError."""
    from .cv.ats import ats_check
    pdf = cv_pdf(name, cv_repo=cv_repo, store=store, data_dir=data_dir, compiler=compiler)
    doc = next(d for d in list_cvs(Path(cv_repo), store) if d.name == name)
    return ats_check(pdf.read_bytes(), doc.tex.read_text(encoding="utf-8")).model_dump()
