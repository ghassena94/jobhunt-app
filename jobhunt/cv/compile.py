"""The compiler seam: cv.tex → PDF with a page count. Real adapter: tectonic. Test adapter: FakeCompiler."""
from __future__ import annotations

import io
import math
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

import pypdf

LOG_TAIL = 2000


class CompileError(Exception):
    """The compiler could not run, or the document did not compile."""

    def __init__(self, message: str, log_tail: str = ""):
        super().__init__(message)
        self.log_tail = log_tail


@dataclass(frozen=True)
class Overfull:
    """One line the typesetter could not fit: it sticks `points` pt out of the right margin. The lines
    are those of the tex source the paragraph was read from (1-based; the paragraph ends when the next
    one starts, so `last_line` is often the line after it)."""

    points: float
    first_line: int
    last_line: int


_OVERFULL = re.compile(r"(?:\.tex:(\d+): )?Overfull \\hbox \(([\d.]+)pt too wide\)"
                       r"(?: in paragraph at lines (\d+)--(\d+)| detected at line (\d+))?")


def overfull_lines(log: str) -> list[Overfull]:
    """The "Overfull \\hbox" warnings of a TeX log, each once (tectonic runs TeX more than once), in order."""
    found: dict[Overfull, None] = {}
    for m in _OVERFULL.finditer(log):
        file_line, points, first, last, at = m.groups()
        first = first or at or file_line or "0"
        try:
            found.setdefault(Overfull(float(points), int(first), int(last or first)))
        except ValueError:
            continue
    return list(found)


@dataclass
class CompileResult:
    pdf: bytes | None
    pages: int
    ok: bool
    log: str
    overfull: list[Overfull] = field(default_factory=list)      # lines past the right margin, from the whole log


class Compiler(Protocol):
    def compile(self, tex: str, search_path: Path) -> CompileResult: ...


BUNDLED = Path(__file__).resolve().parent.parent / "assets"       # the app's own resume.cls
PAGE_BREAKS = "jobhunt-pages"          # assets/jobhunt-pages.sty: keeps short sections and each entry on one page


def with_page_breaks(tex: str) -> str:
    """The tex with JobHunt's page-break rules loaded just before `\\begin{document}`, on the same line, so the
    line numbers of the log (Overfull) still match the tex. A tex without `\\begin{document}` is left as it is."""
    return re.sub(r"^([ \t]*)\\begin\{document\}", lambda m: m[1] + "\\usepackage{%s}\\begin{document}" % PAGE_BREAKS,
                  tex, count=1, flags=re.M)


class TectonicCompiler:
    """Runs tectonic in a throwaway directory: argument list, no shell, no shell-escape, timeout.

    Files are looked for in the CV workspace first and in `fallback` — the app's bundled class — second: a
    workspace with its own `resume.cls` is typeset with it, one without (a CV that was imported) with the app's."""

    def __init__(self, bin: str, build_root: Path, timeout: float = 120, fallback: Path | None = BUNDLED):
        self.bin, self.build_root, self.timeout, self.fallback = bin, Path(build_root), timeout, fallback

    def compile(self, tex: str, search_path: Path) -> CompileResult:
        self.build_root.mkdir(parents=True, exist_ok=True)
        work = self.build_root / uuid.uuid4().hex
        work.mkdir()
        try:
            if self.fallback and (Path(self.fallback) / f"{PAGE_BREAKS}.sty").is_file():
                tex = with_page_breaks(tex)
            (work / "cv.tex").write_text(tex, encoding="utf-8")
            try:
                paths = [Path(search_path).resolve()] + ([Path(self.fallback).resolve()] if self.fallback else [])
                proc = subprocess.run(
                    [self.bin, *(arg for path in paths for arg in ("-Z", f"search-path={path}")), "--outdir", str(work), "cv.tex"],
                    cwd=work, capture_output=True, text=True, timeout=self.timeout, stdin=subprocess.DEVNULL)
            except FileNotFoundError:
                raise CompileError("tectonic not found — start JobHunt with Docker (it has it), or install it or set "
                                   "JOBHUNT_TECTONIC_BIN") from None
            except subprocess.TimeoutExpired:
                return CompileResult(None, 0, False, f"tectonic timed out after {self.timeout:.0f} s")
            whole = proc.stdout + proc.stderr
            log = whole[-LOG_TAIL:]
            pdf_path = work / "cv.pdf"
            if proc.returncode != 0 or not pdf_path.exists():
                return CompileResult(None, 0, False, log)
            pdf = pdf_path.read_bytes()
            return CompileResult(pdf, len(pypdf.PdfReader(io.BytesIO(pdf)).pages), True, log, overfull_lines(whole))
        finally:
            shutil.rmtree(work, ignore_errors=True)


def blank_pdf(pages: int) -> bytes:
    writer = pypdf.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def text_pdf(pages: list[list[str]]) -> bytes:
    """A minimal PDF with a real text layer: one list of lines per page, Helvetica, Windows-1252 (so
    umlauts, ß, typographic quotes and dashes survive; any other sign becomes `?`). For the fake
    compiler and for tests of what reads PDFs — not a typesetter."""
    objects: list[bytes] = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for lines in pages or [[]]:
        parts = [b"BT /F1 9 Tf 11 TL 40 800 Td"]
        for line in lines:
            raw = line.encode("cp1252", errors="replace")
            raw = raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
            parts.append(b"(" + raw + b") Tj T*")
        parts.append(b"ET")
        stream = b"\n".join(parts)
        page_no = len(objects) + 1
        kids.append(page_no)
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> "
                       b"/Contents %d 0 R >>" % (page_no + 1))
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


@dataclass
class FakeCompiler:
    """No subprocess. One bullet is one line; `lines_per_page` bullets fit on a page. The PDF carries
    the text the tex says is on the page (so that what reads PDFs — the ATS check — has
    something to read); `garble` changes every printed line the way a broken font would.
    `max_word`: a body line with a word of more letters sticks out of the margin, 5 pt per
    letter; a loosened tex (`\\emergencystretch`) fits ten letters more."""

    lines_per_page: int = 18
    letter_chars_per_page: int = 3200       # a cover letter at 11 pt; a smaller font fits more
    fail_with: str | None = None
    calls: list[str] = field(default_factory=list)
    garble: Callable[[str], str] | None = None
    max_word: int | None = None

    def compile(self, tex: str, search_path: Path) -> CompileResult:
        self.calls.append(tex)
        if self.fail_with is not None:
            return CompileResult(None, 0, False, self.fail_with)
        lines = sum(1 for line in tex.splitlines() if line.startswith("\\item"))
        pages = max(1, math.ceil(lines / self.lines_per_page))
        printed = _printed_lines(tex)
        size = re.search(r"\\fontsize\{([\d.]+)pt\}", tex)
        if _is_letter(tex) and size:
            fits = self.letter_chars_per_page * (11 / float(size.group(1))) ** 2
            pages = max(1, math.ceil(sum(len(line) for line in printed) / fits))
        wide = self._overfull(tex)
        if not printed:
            return CompileResult(blank_pdf(pages), pages, True, "", wide)
        if self.garble is not None:
            printed = [self.garble(line) for line in printed]
        return CompileResult(text_pdf([printed] + [[] for _ in range(pages - 1)]), pages, True, "", wide)

    def _overfull(self, tex: str) -> list[Overfull]:
        if self.max_word is None:
            return []
        limit = self.max_word + (10 if "\\emergencystretch" in tex else 0)
        out, in_body = [], False
        for number, line in enumerate(tex.splitlines(), start=1):
            in_body = in_body or line.startswith("\\begin{rSection}") or line.strip() == "\\hrule"     # a letter's own part
            longest = max((len(word) for word in line.split()), default=0)
            if in_body and not line.startswith(("\\begin", "\\end", "%")) and longest > limit:
                out.append(Overfull(5.0 * (longest - limit), number, number + 1))
        return out


def _is_letter(tex: str) -> bool:
    from ..letterpdf import is_letter
    return is_letter(tex)


def _printed_lines(tex: str) -> list[str]:
    """What a typesetter would print for this cv.tex (or cover_letter.tex), line by line: name, e-mail, then the body."""
    from .ats import expected_text
    if _is_letter(tex):
        from ..letterpdf import letter_expected
        expected = letter_expected(tex)
    else:
        expected = expected_text(tex)
    head = [line for line in (expected.name, " ".join(expected.emails)) if line]
    return head + [text for _, text in expected.lines] if expected.lines else []
