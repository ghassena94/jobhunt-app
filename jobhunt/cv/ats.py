"""ATS readability check (T40) — is the CV still a CV after a machine has read the PDF?

Applicant-tracking systems do not look at a PDF, they extract its text. A page that looks right can
read as garbage: umlauts as `a¨`, ß as `SS`, quotes gone, columns interleaved, a keyword cut in
pieces. `ats_check` extracts the text layer (pypdf) and compares it with what the `cv.tex` says should be
there — the tex is the expectation, so nothing here depends on the AI or on the Profile.

Pure and deterministic. It never edits and never raises for a bad PDF: the report says what is wrong.
"""
from __future__ import annotations

import io
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Literal

from pydantic import BaseModel

from ..bilingual import match as match_keyword
from ..richtext import _braced, tex_to_rich
from ..words import WordSet, keyword_words, text_words

MIN_TEXT_CHARS = 30                 # fewer letters than this on a CV page: there is no text layer
MAX_TEXT_CHARS = 20_000             # what the report keeps of the extracted text
MAX_PER_RULE = 8                    # findings of one rule that are listed (the count is in the message)
MAX_KEYWORDS = 40
ORDERED_MIN_CHARS = 12              # shorter lines ("Berlin") can stand anywhere and say nothing about order

_DOUBLE_QUOTES = "„“”«»\u201f"
_SINGLE_QUOTES = "‚‘’`´\u201b"
_DASHES = "-–—‐‑‒−\u00ad"
_LIGATURES = "ﬀﬁﬂﬃﬄﬅﬆ"
_LOOSE_ACCENTS = "¨´˜ˆ˚¸˝ˇ˘˙"      # a spacing accent beside its letter: the font composed the sign from two
_EMAIL = re.compile(r"mailto:([^}\s]+)\}")
_NAME = re.compile(r"\\name\s*\{")
_WORD = re.compile(r"\S+")


class AtsFinding(BaseModel):
    rule: Literal["text", "characters", "content", "order", "contact", "ligature", "keywords"]
    severity: Literal["error", "warning"]
    message: str
    excerpt: str = ""


class AtsKeyword(BaseModel):
    keyword: str
    # word_form (T53): in the CV only as another German word form or as the parts of a compound, and
    # readable — a system that stems finds it, a strict keyword search does not
    # translation (T58): in the CV only in the other language ("Automatisierung" / "automation"), and readable —
    # a recruiter finds it, a keyword search for the posting's word does not
    status: Literal["found", "ligature", "word_form", "translation", "unreadable", "not_in_cv"]
    via: str = ""                   # status translation: the phrase of the CV that says it


class AtsReport(BaseModel):
    ok: bool                        # no error: a machine reads what the page shows
    chars: int
    lines_total: int                # lines the tex says are on the page (titles, headers, summary, bullets, skills)
    lines_found: int
    findings: list[AtsFinding]
    keywords: list[AtsKeyword]
    text: str                       # what an ATS reads (cut at MAX_TEXT_CHARS)


@dataclass
class Expected:
    """What the tex says the page shows, in the order of the page."""

    name: str = ""
    emails: list[str] = field(default_factory=list)
    lines: list[tuple[str, str]] = field(default_factory=list)      # (kind, plain text): title | header | text | bullet


# ---- what the tex says ------------------------------------------------------------------------------

def _plain(tex: str) -> str | None:
    try:
        return tex_to_rich(tex).replace("**", "").strip()
    except ValueError:
        return None


def expected_text(tex: str) -> Expected:
    """The lines of a `cv.tex` of the app's dialect. Anything it does not understand is left out — the
    check then covers less, it never guesses."""
    out = Expected()
    start = tex.find(r"\begin{document}")
    if start < 0:
        return out
    preamble, body = tex[:start], tex[start + len(r"\begin{document}"):]
    out.emails = list(dict.fromkeys(_EMAIL.findall(preamble)))
    m = _NAME.search(preamble)
    if m:
        try:
            raw, _ = _braced(preamble, m.end() - 1)
            out.name = re.sub(r"\s+", " ", re.sub(r"\\[A-Za-z]+|[{}]", " ", raw)).strip()
        except ValueError:
            pass

    def add(kind: str, piece: str) -> None:
        text = _plain(piece)
        if text:
            out.lines.append((kind, text))

    free: list[str] = []            # text of a section outside an rSubsection: the summary, or skill lines
    item: list[str] = []

    def flush() -> None:
        nonlocal free, item
        if item:
            add("bullet", " ".join(item))
        for chunk in " ".join(free).split(r"\\"):
            add("text", chunk)
        free, item = [], []

    for raw in body.splitlines():
        line = raw.strip()
        if not line or line.startswith("%"):
            if item:
                flush()
            continue
        if line.startswith(r"\end{document}"):
            break
        if line.startswith(r"\begin{rSection}"):
            flush()
            try:
                add("title", _braced(line, len(r"\begin{rSection}"))[0])
            except ValueError:
                pass
        elif line.startswith(r"\begin{rSubsection}"):
            flush()
            pos = len(r"\begin{rSubsection}")
            try:
                for _ in range(4):
                    arg, pos = _braced(line, pos)
                    add("header", arg)
            except ValueError:
                pass
        elif line.startswith((r"\end{rSection}", r"\end{rSubsection}")):
            flush()
        elif line.startswith(r"\item"):
            flush()
            item = [line[len(r"\item"):].strip()]
        elif item:
            item.append(line)
        elif line.startswith("\\") and not line.startswith((r"\textbf", r"\href")):
            continue                # a command of its own (\vspace …): nothing a reader sees as text
        else:
            free.append(line)
    flush()
    return out


# ---- comparing ---------------------------------------------------------------------------------------

def _canonical(text: str) -> str:
    """Spellings that are the same sign for a reader: ligature signs, the quotes TeX builds from two
    characters, every kind of dash."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace(",,", '"').replace("``", '"').replace("''", '"')
    text = text.translate({ord(c): '"' for c in _DOUBLE_QUOTES} | {ord(c): "'" for c in _SINGLE_QUOTES})
    return text.replace("...", "…")


def _squash(text: str) -> str:
    """Comparable form: canonical signs, lower case (ß stays ß — `SS` must not match it), no spaces and no
    hyphens, so a word broken at a line end is still the word."""
    text = _canonical(text).lower()
    return re.sub(r"\s+", "", text.translate({ord(c): None for c in _DASHES}))


def _dehyphenated(text: str) -> str:
    return re.sub(r"(\w)[-\u00ad]\s*\n\s*(\w)", r"\1\2", text)


def extract_text(pdf: bytes) -> str:
    """The text layer of a PDF, page after page, as pypdf reads it. Raises ValueError for bytes that are no PDF."""
    import pypdf
    quiet = logging.getLogger("pypdf")
    level = quiet.level
    quiet.setLevel(logging.ERROR)                # pypdf warns about every CFF font without fontTools
    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:
        raise ValueError(f"not a readable PDF: {exc}") from None
    finally:
        quiet.setLevel(level)


def _garbage(text: str, expected: str) -> list[str]:
    """Words of the extracted text that hold a sign no font should produce — unless the tex has it too."""
    bad = []
    for word in _WORD.findall(unicodedata.normalize("NFC", text)):
        for ch in word:
            category = unicodedata.category(ch)
            if (ch == "\ufffd" or category in ("Co", "Cn", "Cc", "Mn") or ch in _LOOSE_ACCENTS) and ch not in expected:
                bad.append(word)
                break
    return list(dict.fromkeys(bad))


def _special(word: str) -> bool:
    return any(ord(ch) > 127 or ch in "\"'`" for ch in word)


def read_back(text: str, tex: str, keywords: Iterable[str] = (), *, expected: Expected | None = None) -> AtsReport:
    """The check on text that was already extracted. `text` is what the machine read, `tex` what the page says.
    `expected`: the lines of the page when the tex is not a CV (the cover letter, `letterpdf.letter_expected`)."""
    expected = expected if expected is not None else expected_text(tex)
    raw = text.strip()
    squashed = _squash(raw)
    findings: list[AtsFinding] = []

    def report(found: int = 0, kw: list[AtsKeyword] | None = None) -> AtsReport:
        return AtsReport(ok=not any(f.severity == "error" for f in findings), chars=len(raw),
                         lines_total=len(expected.lines), lines_found=found, findings=findings, keywords=kw or [],
                         text=raw[:MAX_TEXT_CHARS])

    if len(squashed) < MIN_TEXT_CHARS:
        findings.append(AtsFinding(rule="text", severity="error",
                                   message="The PDF has no text a machine can read — an ATS sees an empty page."))
        return report()

    def several(rule: str, severity: str, items: list[tuple[str, str]], more: str) -> None:
        for message, excerpt in items[:MAX_PER_RULE]:
            findings.append(AtsFinding(rule=rule, severity=severity, message=message, excerpt=excerpt))
        if len(items) > MAX_PER_RULE:
            findings.append(AtsFinding(rule=rule, severity=severity, message=more.format(n=len(items) - MAX_PER_RULE)))

    expected_all = "\n".join(line for _, line in expected.lines)
    garbage = _garbage(raw, expected_all + expected.name)
    several("characters", "error",
            [("A sign in this word is not a readable character — the font did not survive the PDF.", w) for w in garbage],
            "… and {n} more words with unreadable signs.")

    # every expected line, in the order of the page
    lost_words: list[str] = []
    lost_lines: list[str] = []
    out_of_order: list[str] = []
    found, cursor = 0, 0
    for kind, line in expected.lines:
        needle = _squash(line)
        if not needle:
            continue
        ordered = kind != "header" and (kind == "title" or len(needle) >= ORDERED_MIN_CHARS)
        at = squashed.find(needle, cursor) if ordered else -1
        if at < 0:
            at = squashed.find(needle)
            if at >= 0 and ordered:
                out_of_order.append(line)
        if at >= 0:
            found += 1
            if ordered:
                cursor = max(cursor, at + len(needle))
            continue
        missing = [w for w in _WORD.findall(line) if _squash(w) and _squash(w) not in squashed]
        if missing and all(_special(w) for w in missing):
            lost_words += [w.strip(".,;:()") for w in missing]
        else:
            lost_lines.append(line)
    lost_words = list(dict.fromkeys(lost_words))
    several("characters", "error",
            [("This word is on the page but not in the PDF's text — an umlaut, ß or a quote did not survive.", w)
             for w in lost_words], "… and {n} more words whose special characters did not survive.")
    several("content", "error",
            [("This line is on the page but a machine can not read it as one piece of text.", line[:90]) for line in lost_lines],
            "… and {n} more lines that are not readable.")
    if out_of_order:
        findings.append(AtsFinding(
            rule="order", severity="error", excerpt=out_of_order[0][:90],
            message=f"The text comes out in another order than on the page ({len(out_of_order)} "
                    f"line{'s' if len(out_of_order) != 1 else ''} out of place) — a machine reads the sections mixed up."))

    top = _squash("\n".join([line for line in raw.splitlines() if line.strip()][:5]))
    if expected.name and _squash(expected.name) not in top:
        findings.append(AtsFinding(rule="order", severity="warning", excerpt=expected.name,
                                   message="Your name is not at the top of the text — some systems take the first line as the name."))
    flat = re.sub(r"\s+", "", raw).lower()
    for email in expected.emails:
        if email.lower() not in flat:
            findings.append(AtsFinding(rule="contact", severity="error", excerpt=email,
                                       message="Your e-mail address is not readable as plain text in the PDF."))

    ligatures = list(dict.fromkeys(w.strip(".,;:()") for w in _WORD.findall(raw) if any(c in _LIGATURES for c in w)))
    if ligatures:
        findings.append(AtsFinding(
            rule="ligature", severity="warning", excerpt=", ".join(ligatures[:MAX_PER_RULE]),
            message=f"{len(ligatures)} word{'s are' if len(ligatures) != 1 else ' is'} stored with a ligature sign (ﬁ, ﬂ, ﬀ). "
                    "Most systems read them as the plain letters; a strict keyword search may not."))

    # the posting's keywords, as a machine would search for them
    plain = _dehyphenated(raw)
    no_ligatures = {ord(c): " " for c in _LIGATURES}             # a strict search does not know that ﬂ is f + l
    strict = text_words(raw.translate(no_ligatures)) | text_words(plain.translate(no_ligatures))
    lenient = text_words(_canonical(raw)) | text_words(_canonical(plain))
    in_cv, readable = WordSet(text_words(expected_all), [expected_all]), WordSet(lenient)
    checked: list[AtsKeyword] = []
    seen: set[str] = set()
    for keyword in keywords:
        keyword = str(keyword).strip()
        needed = keyword_words(keyword)
        if not needed or keyword.casefold() in seen or len(checked) >= MAX_KEYWORDS:
            continue
        seen.add(keyword.casefold())
        how, via = match_keyword(keyword, in_cv)
        status = ("not_in_cv" if how is None
                  else ("word_form" if readable.match(needed) else "unreadable") if how == "form"
                  else ("translation" if readable.match(keyword_words(via)) else "unreadable") if how == "translation"
                  else "found" if needed <= strict else "ligature" if needed <= lenient else "unreadable")
        checked.append(AtsKeyword(keyword=keyword, status=status, via=via if status == "translation" else ""))
        if status == "unreadable":
            findings.append(AtsFinding(rule="keywords", severity="error", excerpt=keyword,
                                       message="This keyword of the posting is in your CV, but a machine can not find it in the PDF's text."))
    return report(found, checked)


def _keyword_list(keywords: Iterable[str]) -> list[str]:
    """The keywords `read_back` would check, in its order: no repeats, none without a word, at most MAX_KEYWORDS."""
    out: list[str] = []
    seen: set[str] = set()
    for keyword in keywords:
        keyword = str(keyword).strip()
        if keyword_words(keyword) and keyword.casefold() not in seen and len(out) < MAX_KEYWORDS:
            seen.add(keyword.casefold())
            out.append(keyword)
    return out


def ats_check(pdf: bytes, tex: str, keywords: Iterable[str] = (), *, expected: Expected | None = None) -> AtsReport:
    """Read the PDF back and compare it with its `cv.tex`. Never raises for a bad PDF."""
    try:
        text = extract_text(pdf)
    except ValueError:
        lines = (expected if expected is not None else expected_text(tex)).lines
        return AtsReport(ok=False, chars=0, lines_total=len(lines), lines_found=0, keywords=[], text="",
                         findings=[AtsFinding(rule="text", severity="error",
                                              message="The PDF could not be read at all — an ATS would reject the file.")])
    return read_back(text, tex, keywords, expected=expected)


def version_report(version: dict[str, Any], data_dir: Path, keywords: Iterable[str] = ()) -> dict[str, Any] | None:
    """The report stored with a CV version — or, for a version stored before the check existed, the
    check of its PDF now. None when the PDF is gone."""
    stored = version.get("ats")
    if stored:
        # The report was made with the keywords of that day. An analysis made since (the usual order for a
        # first CV) has others: the keyword part is read again from the stored text — no PDF, nothing else
        # changes (review 3).
        wanted = _keyword_list(keywords)
        if wanted and [k.casefold() for k in wanted] != [str(k.get("keyword", "")).casefold() for k in stored.get("keywords", [])] \
                and len(stored.get("text", "")) < MAX_TEXT_CHARS:
            fresh = read_back(stored["text"], version["tex"], wanted)
            kept = [f for f in stored.get("findings", []) if f.get("rule") != "keywords"]
            added = [f.model_dump() for f in fresh.findings if f.rule == "keywords"]
            return {**stored, "keywords": [k.model_dump() for k in fresh.keywords], "findings": kept + added,
                    "ok": not any(f.get("severity") == "error" for f in kept + added)}
        return stored
    data_dir = Path(data_dir).resolve()
    path = (data_dir / version["pdf_path"]).resolve()
    if not path.is_relative_to(data_dir) or not path.is_file():
        return None
    return ats_check(path.read_bytes(), version["tex"], keywords).model_dump()
