"""The compiler seam: cv.tex → PDF with a page count. Real adapter: tectonic. Test adapter: FakeCompiler."""
from __future__ import annotations

import io
import math
import shutil
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import pypdf

LOG_TAIL = 2000


class CompileError(Exception):
    """The compiler could not run, or the document did not compile."""

    def __init__(self, message: str, log_tail: str = ""):
        super().__init__(message)
        self.log_tail = log_tail


@dataclass
class CompileResult:
    pdf: bytes | None
    pages: int
    ok: bool
    log: str


class Compiler(Protocol):
    def compile(self, tex: str, search_path: Path) -> CompileResult: ...


class TectonicCompiler:
    """Runs tectonic in a throwaway directory: argument list, no shell, no shell-escape, timeout."""

    def __init__(self, bin: str, build_root: Path, timeout: float = 120):
        self.bin, self.build_root, self.timeout = bin, Path(build_root), timeout

    def compile(self, tex: str, search_path: Path) -> CompileResult:
        self.build_root.mkdir(parents=True, exist_ok=True)
        work = self.build_root / uuid.uuid4().hex
        work.mkdir()
        try:
            (work / "cv.tex").write_text(tex, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [self.bin, "-Z", f"search-path={Path(search_path).resolve()}", "--outdir", str(work), "cv.tex"],
                    cwd=work, capture_output=True, text=True, timeout=self.timeout, stdin=subprocess.DEVNULL)
            except FileNotFoundError:
                raise CompileError("tectonic not found — install it (brew install tectonic) or set "
                                   "JOBHUNT_TECTONIC_BIN") from None
            except subprocess.TimeoutExpired:
                return CompileResult(None, 0, False, f"tectonic timed out after {self.timeout:.0f} s")
            log = (proc.stdout + proc.stderr)[-LOG_TAIL:]
            pdf_path = work / "cv.pdf"
            if proc.returncode != 0 or not pdf_path.exists():
                return CompileResult(None, 0, False, log)
            pdf = pdf_path.read_bytes()
            return CompileResult(pdf, len(pypdf.PdfReader(io.BytesIO(pdf)).pages), True, log)
        finally:
            shutil.rmtree(work, ignore_errors=True)


def blank_pdf(pages: int) -> bytes:
    writer = pypdf.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@dataclass
class FakeCompiler:
    """No subprocess. One bullet is one line; `lines_per_page` bullets fit on a page."""

    lines_per_page: int = 18
    fail_with: str | None = None
    calls: list[str] = field(default_factory=list)

    def compile(self, tex: str, search_path: Path) -> CompileResult:
        self.calls.append(tex)
        if self.fail_with is not None:
            return CompileResult(None, 0, False, self.fail_with)
        lines = sum(1 for line in tex.splitlines() if line.startswith("\\item"))
        pages = max(1, math.ceil(lines / self.lines_per_page))
        return CompileResult(blank_pdf(pages), pages, True, "")
