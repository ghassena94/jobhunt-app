"""`read_source` — the user's own CV as text: a `.tex` (any class), a PDF, a `.docx`, plain text.

The text that comes out is **the truth** for the import (SPEC D-31): everything a proposed bullet bank says
must stand in it. For LaTeX of a class whose macros name the parts, `outline` is a first structure that needs
no AI."""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable
from xml.etree import ElementTree

from .model import ImportedEntry, ImportedSection, ImportedSkills, ImportProposal
from . import tex as T

MAX_BYTES = 10 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024
MAX_TEXT = 60_000              # a CV, not a thesis
MIN_TEXT = 80
KINDS = {".tex": "tex", ".pdf": "pdf", ".docx": "docx", ".txt": "text", ".md": "text"}
CLASS_NAMES = {"resume": "resume.cls (the app's format)", "moderncv": "moderncv", "awesome-cv": "Awesome-CV",
               "article": "article", "": "LaTeX"}


class SourceError(Exception):
    """The file can not be read as a CV. The message is for the user."""


@dataclass
class CvSource:
    name: str
    kind: str                           # "tex" | "pdf" | "docx" | "text"
    text: str                           # what the CV says — the truth of the import
    tex_class: str = ""                 # for a .tex: its \documentclass
    outline: ImportProposal | None = None

    @property
    def described(self) -> str:
        if self.kind == "tex":
            return f"LaTeX · {CLASS_NAMES.get(self.tex_class, self.tex_class)}"
        return {"pdf": "PDF", "docx": "Word document", "text": "text"}[self.kind]


def _inline_inputs(tex: str, resolve: Callable[[str], str | None] | None, depth: int = 0) -> str:
    """`\\input{file}` / `\\include{file}` replaced by the file's text (a CV split over several files)."""
    if resolve is None or depth > 3:
        return tex

    def put(m: re.Match) -> str:
        name = m.group(1).strip()
        found = resolve(name) or (resolve(name + ".tex") if not name.endswith(".tex") else None)
        return _inline_inputs(found, resolve, depth + 1) if found is not None else m.group(0)
    return re.sub(r"\\(?:input|include)\s*\{([^{}]+)\}", put, T.strip_comments(tex))


def _from_app_format(text: str) -> ImportProposal | None:
    """A file that already is in the app's format (resume.cls, rSection / rSubsection) is read exactly — by the
    parser of the bullet bank itself, bold and alternatives kept."""
    from ..profile import ProfileError, parse_cv_tex
    try:
        parsed = parse_cv_tex(text)
    except ProfileError:
        return None
    preamble, _ = T.split_document(T.parse(text))
    head = T.header_lines(preamble)
    name = " ".join(t for macro, t in head if macro == "name")
    contact = [part.strip() for macro, t in head if macro == "address" for part in re.split(r"\n| ◇ |‖|,? – | \| ", t) if part.strip()]
    summary = parsed.section("summary")
    skills = parsed.section("skills")
    return ImportProposal(
        name=name, contact=contact, summary=summary.text if summary else "",
        sections=[ImportedSection(kind=s.kind, title=s.title, entries=[
            ImportedEntry(title=e.title, dates=e.right, subtitle=e.line2_left, place=e.line2_right, bullets=[b.text for b in e.bullets])
            for e in s.entries]) for s in parsed.sections if s.entries],
        skills_title=skills.title if skills else "Skills",
        skills=[ImportedSkills(label=g.label, items=list(g.items)) for g in (skills.skill_groups if skills else [])])


def _read_tex(name: str, raw: str, resolve) -> CvSource:
    whole = _inline_inputs(raw, resolve)
    tex_class = T.document_class(whole)
    nodes = T.parse(whole)
    preamble, body = T.split_document(nodes)
    head = "\n".join(text for _, text in T.header_lines(preamble))
    text = (head + "\n\n" + T.plain(body)).strip()
    outline = None
    if tex_class == "resume" or "\\begin{rSection}" in whole:
        outline = _from_app_format(whole)
        tex_class = "resume" if outline is not None else tex_class
    if outline is None:
        outline = T.outline(tex_class, preamble, body)
    if outline is not None and not (outline.sections or outline.skills):
        outline = None
    return CvSource(name, "tex", text, tex_class, outline)


def _read_pdf(name: str, data: bytes) -> CvSource:
    import pypdf
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise SourceError("This PDF is protected with a password — export it without one")
        if len(reader.pages) > 12:
            raise SourceError(f"This PDF has {len(reader.pages)} pages — that is not a CV")
        pages = [page.extract_text() or "" for page in reader.pages]
    except SourceError:
        raise
    except Exception:
        raise SourceError("This PDF could not be read") from None
    text = "\n\n".join(pages)
    for ligature, letters in (("ﬁ", "fi"), ("ﬂ", "fl"), ("ﬀ", "ff"), ("ﬃ", "ffi"), ("ﬄ", "ffl"), ("\u00ad", ""), ("\u00a0", " ")):
        text = text.replace(ligature, letters)
    if len(text.strip()) < MIN_TEXT:
        raise SourceError("This PDF has no text in it (a scan or a picture) — upload the .docx or the .tex instead, or a PDF exported "
                          "from the program the CV was written in")
    return CvSource(name, "pdf", text.strip())


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _read_docx(name: str, data: bytes) -> CvSource:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_XML:
                raise SourceError("This document is too large to be a CV")
            xml = archive.read(info)
    except SourceError:
        raise
    except (zipfile.BadZipFile, KeyError, OSError, RuntimeError):
        raise SourceError("This is not a Word document (.docx). An old .doc: save it as .docx or PDF first") from None
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise SourceError("This document could not be read")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise SourceError("This document could not be read") from None
    lines = []
    for paragraph in root.iter(f"{_W}p"):
        parts = []
        for node in paragraph.iter():
            if node.tag == f"{_W}t":
                parts.append(node.text or "")
            elif node.tag == f"{_W}tab":
                parts.append("\t")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        line = "".join(parts).strip()
        if line:
            lines.append(("- " if paragraph.find(f"{_W}pPr/{_W}numPr") is not None else "") + line)
    return CvSource(name, "docx", "\n".join(lines))


def read_source(name: str, data: bytes, resolve: Callable[[str], str | None] | None = None) -> CvSource:
    """The CV in the file `name` with the content `data`. `resolve(relative name)` gives the text of a file
    the `.tex` inputs (None: there is none). SourceError says what to upload instead."""
    suffix = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    kind = KINDS.get(suffix)
    if kind is None:
        raise SourceError("Upload your CV as .tex, .pdf, .docx or .txt" + (" — an old .doc: save it as .docx or PDF first" if suffix == ".doc" else ""))
    if len(data) > MAX_BYTES:
        raise SourceError("This file is larger than 10 MB — that is not a CV")
    if not data.strip():
        raise SourceError("This file is empty")
    if kind == "pdf":
        source = _read_pdf(name, data)
    elif kind == "docx":
        source = _read_docx(name, data)
    else:
        try:
            raw = data.decode("utf-8")
        except UnicodeDecodeError:
            raw = data.decode("latin-1")
        source = _read_tex(name, raw, resolve) if kind == "tex" else CvSource(name, "text", raw.strip())
    source.text = source.text.replace("\r\n", "\n").replace("\x00", "")
    if len(source.text) < MIN_TEXT:
        raise SourceError("There is hardly any text in this file — is it your CV?")
    if len(source.text) > MAX_TEXT:
        raise SourceError("This file holds far more text than a CV — choose the file of the CV itself")
    return source
