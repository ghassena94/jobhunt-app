"""Letter PDF — the cover letter as a one-page PDF in the design of the CV.

The letter stays what it is — plain text the user edits (`letters`). `render_letter` puts that text
into a `cover_letter.tex` that begins with the **CV's own preamble**: the class, the fonts and the
`\\name` / `\\address` header, which `resume.cls` prints at the top — the letterhead is the CV's
header, so the two PDFs of an application look like one set. Below it: who the letter goes to, the
date in the letter's language, the subject line, the text.

Everything that is not the app's own markup goes through `richtext.tex_escape` — the letter, the
company, the job title, the recipient lines — so no text can produce a TeX command. A line break is
`\\newline`, which takes no `*` and no `[…]`: a line that starts with one is printed, not read.

`compile_letter` tries smaller layouts until the letter is one page and reads the PDF back with the
CV's ATS check (`cv.ats.read_back`: text layer, umlauts and ß, order, name at the top, e-mail).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .locks import named, write_whole
from .cv.ats import AtsReport, Expected, ats_check, expected_text
from .cv.compile import CompileError, Compiler
from .cv.draft import Finding
from .cv.overflow import MIN_POINTS, margin_findings
from .cv.render import document_preamble
from .leads.keys import strip_gender
from .richtext import tex_escape, tex_to_rich
from .uploadnames import header_name

MARK = "% jobhunt: cover letter"
MAX_RECIPIENT_LINES = 6
MAX_RECIPIENT_CHARS = 400
SHORT_LINE = 60                     # a block of lines no longer than this keeps its line breaks (an address, the closing)

MONTHS = {"en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"),
          "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                 "November", "Dezember")}
SUBJECT = {"en": "Application for {title}", "de": "Bewerbung als {title}"}


@dataclass(frozen=True)
class Layout:
    """How the letter is set: font size and line height (pt), side and top/bottom margins (inch)."""

    size: float
    leading: float
    side: float
    top: float

    @property
    def label(self) -> str:
        return f"{self.size:g} pt"


# tried in this order until the letter is one page: the usual letter, then a little tighter twice
LAYOUTS = (Layout(11, 14.5, 1.0, 0.7), Layout(10.5, 13.6, 0.9, 0.6), Layout(10, 12.6, 0.8, 0.5))


# ---- the pieces ----------------------------------------------------------------------------------

_ADDRESS = re.compile(r"\\address\{((?:[^{}]|\{[^{}]*\})*)\}")
_TOWN = re.compile(r"\b\d{5}\s+([^\W\d_][^,;|\\{}]*)")


def header_town(preamble: str) -> str:
    """The town of the candidate's address in the CV header ("Musterstr. 1, 10115 Berlin" → "Berlin") —
    for the date line. "" when the header has no postcode and town."""
    for raw in _ADDRESS.findall(preamble or ""):
        m = _TOWN.search(raw)
        if m:
            try:
                return tex_to_rich(m.group(1)).replace("**", "").strip()
            except ValueError:
                return ""
    return ""


def letter_date(day: date, language: str, town: str = "") -> str:
    """"29. November 2026" (German) / "29 November 2026" (English), after the town when there is one."""
    months = MONTHS.get(language, MONTHS["en"])
    written = f"{day.day}. {months[day.month - 1]} {day.year}" if language == "de" else f"{day.day} {months[day.month - 1]} {day.year}"
    return f"{town}, {written}" if town else written


# "Werkstudent:in", "Entwickler*innen", "Werkstudent/in", "(gn)" — after a word of letters; "Admin: Linux" is none
# … only after the stem of a German word for a person ("Entwickler", "Student", "Praktikant", "Berater") — "Plug/in",
# "Check:in" and "Sign_in" are words of their own
_GENDER_ENDING = re.compile(r"(?<=er|or|ar|är|nt|ur|st|at|ge|te)(?:[:*_]|/-?)in(?:nen)?\b|\(\s*(?:gn|div|divers)\s*\)", re.IGNORECASE)


def subject_title(title: str | None) -> str:
    """A job title as a subject line says it: without "(m/w/d)", "(all genders)", ":in", "*in", "/in" —
    "Werkstudent:in Data (m/w/d)" is "Werkstudent Data". Nothing else of the title changes."""
    plain = _GENDER_ENDING.sub("", strip_gender(title or ""))
    return re.sub(r"\s+", " ", plain).strip(" -–—|,")


def subject_line(title: str, language: str) -> str:
    """"Bewerbung als Werkstudent Data Quality" / "Application for Working Student Data Quality" — the job
    title as the posting has it, without the gender suffix. "" for a job without a title."""
    title = subject_title(title)
    return SUBJECT.get(language, SUBJECT["en"]).format(title=title) if title else ""


_STREET_END = r"(?:[Ss]tr\.|[Ss]traße|[Ss]trasse|[Pp]latz|[Aa]llee|[Ww]eg|[Dd]amm|[Rr]ing|[Uu]fer|[Gg]asse|[Cc]haussee|[Mm]arkt|[Hh]of)"
# a street is one word that ends in a street word ("Hauptstr.", "Werner-von-Siemens-Straße") or one capitalised
# word before it ("Berliner Straße", "Potsdamer Platz") — nothing longer, so no word of the sentence before it
# becomes part of the address
_POSTING_ADDRESS = re.compile(
    rf"(?<![\w-])((?:[A-ZÄÖÜ][\wäöüß.-]*?|[A-ZÄÖÜ][\wäöüß-]* ){_STREET_END}\s?\d{{1,4}}\s?[a-zA-Z]?(?:\s?[-–]\s?\d{{1,4}})?)"
    rf"\s*(?:[,|·•\n]|\s-\s)\s*(?:D-)?(\d{{5}})[ \t]+([A-ZÄÖÜ][\wäöüß-]+(?:[ \t](?:am|an der|im|ob der|bei|vor der)[ \t][A-ZÄÖÜ][\wäöüß]+)?)")


def posting_address(posting_text: str | None) -> list[str]:
    """The company's address when the posting states exactly one: ["Werner-von-Siemens-Straße 1",
    "80333 München"] — a street with a house number followed by a postcode and a town. Two different
    addresses (several sites) or none: [] — the letter then names the company only."""
    found = {}
    for street, code, town in _POSTING_ADDRESS.findall(posting_text or ""):
        street = re.sub(r"\s+", " ", street).strip()
        found.setdefault((street.casefold(), code), [street, f"{code} {town.strip()}"])
    return next(iter(found.values())) if len(found) == 1 else []


def clean_recipient(text: str | None) -> list[str]:
    """Recipient lines as typed: at most six lines, control characters gone."""
    lines = []
    for line in (text or "")[:MAX_RECIPIENT_CHARS * 2].replace("\r", "\n").split("\n"):
        line = re.sub(r"\s+", " ", "".join(ch for ch in line if ch >= " ")).strip()
        if line:
            lines.append(line[:120])
    return lines[:MAX_RECIPIENT_LINES]


def default_recipient(company: str, posting_text: str | None = None) -> list[str]:
    """Who the letter goes to when the user typed nothing: the company, and its address if the posting has one."""
    company = re.sub(r"\s+", " ", company or "").strip()
    return clean_recipient("\n".join([company, *posting_address(posting_text)])) if company else []


# ---- text → tex ----------------------------------------------------------------------------------

def _tex(text: str) -> str:
    return tex_escape(text).replace("–", "--").strip()


def _blocks(text: str) -> list[list[str]]:
    """The letter as blocks of lines. A block whose lines are all short keeps them (greeting, closing and
    name, an address); in any other block a single line break is a space — text pasted with hard wraps
    stays a paragraph."""
    out = []
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n\n")
    text = re.sub(r"[\u2028\x0b\x0c\x1c-\x1e\x85]", "\n", text)          # every sign Python reads as the end of a line
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in block.split("\n")]
        lines = [line for line in lines if line]
        if not lines:
            continue
        out.append(lines if all(len(line) <= SHORT_LINE for line in lines) else [" ".join(lines)])
    return out


def _lines_tex(lines: list[str]) -> str:
    return "\\newline\n".join(_tex(line) for line in lines if _tex(line)) + "\n"


def render_letter(text: str, *, preamble: str, language: str, title: str = "", recipient: list[str] | None = None,
                  today: date, layout: Layout = LAYOUTS[0]) -> str:
    """The letter as a complete `cover_letter.tex`. `preamble`: the Base CV's (`Profile.preamble`);
    `recipient`: the lines above the date (company, address) — none: no block; `today`: the date printed."""
    language = language if language in MONTHS else "en"
    setup = (f"{MARK} (made by JobHunt from cover_letter.md — edit the text there)\n"
             "\\usepackage{geometry}\n"
             f"\\geometry{{left={layout.side:g}in,right={layout.side:g}in,top={layout.top:g}in,bottom={layout.top:g}in}}\n")
    head = document_preamble(preamble, language, setup)
    name = header_name(preamble)
    blocks = _blocks(text)
    parts = [head,
             f"\\fontsize{{{layout.size:g}pt}}{{{layout.leading:g}pt}}\\selectfont\n"
             "\\setlength{\\parskip}{0.85em}\n\\raggedright\n\\vspace{0.6em}\n\\hrule\n\\vspace{1.4em}\n\n"]
    recipient = [line for line in (recipient or []) if _tex(line)]
    if recipient:
        parts.append(_lines_tex(recipient) + "\n")
    parts.append("\\begin{flushright}\n" + _tex(letter_date(today, language, header_town(preamble))) + "\n\\end{flushright}\n\n")
    subject = subject_line(title, language)
    if subject:
        parts.append(f"\\vspace{{0.4em}}\n\\textbf{{{_tex(subject)}}}\n\\vspace{{0.3em}}\n\n")
    for n, lines in enumerate(blocks):
        signed = n == len(blocks) - 1 and len(lines) > 1 and name and lines[-1].casefold() == name.casefold()
        if signed:                       # room for a signature between the closing and the name
            parts.append(_lines_tex(lines[:-1]) + "\n\\vspace{1.2em}\n\n" + _lines_tex(lines[-1:]) + "\n")
        else:
            parts.append(_lines_tex(lines) + "\n")
    parts.append("\\end{document}\n")
    return "".join(parts)


def is_letter(tex: str) -> bool:
    return MARK in tex


def letter_expected(tex: str) -> Expected:
    """What a `cover_letter.tex` of this module says is on the page: name and e-mail of the header, then
    every line of the body in order. A line it can not read is left out — the check then covers less."""
    header = expected_text(tex)
    out = Expected(name=header.name, emails=header.emails)
    start = tex.find("\\begin{document}")
    if start < 0:
        return out
    for raw in tex[start:].splitlines()[1:]:
        line = raw.strip()
        if line.startswith("\\end{document}"):
            break
        if line.endswith("\\newline"):
            line = line[: -len("\\newline")].rstrip()
        if not line or line.startswith("%") or (line.startswith("\\") and not line.startswith("\\textbf{")):
            continue
        try:
            plain = tex_to_rich(line).replace("**", "").strip()
        except ValueError:
            continue
        if plain:
            out.lines.append(("text", plain))
    return out


# ---- compile -------------------------------------------------------------------------------------

@dataclass
class LetterPdf:
    tex: str
    pdf: bytes
    pages: int
    layout: Layout
    ats: AtsReport
    margin: list[Finding] = field(default_factory=list)     # lines that run out of the right margin

    @property
    def one_page(self) -> bool:
        return self.pages == 1

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.tex.encode("utf-8")).hexdigest()[:16]

    def summary(self) -> dict[str, Any]:
        """What is stored with the letter and shown beside it (not the bytes)."""
        return {"digest": self.digest, "pages": self.pages, "one_page": self.one_page, "layout": self.layout.label,
                "margin": [f.model_dump() for f in self.margin],
                "ats": {"ok": self.ats.ok, "lines_total": self.ats.lines_total, "lines_found": self.ats.lines_found,
                        "findings": [f.model_dump() for f in self.ats.findings]}}


def letter_margin(tex: str, overfull) -> list[Finding]:
    """A warning for every line of the letter's own part (after the rule under the header) that TeX could not
    keep inside the right margin: a letter is set ragged right, so this is a word too long
    to break — a URL, a compound of 60 letters. The header is the CV's own and is not reported (as in the CV's margin check)."""
    lines = tex.splitlines()
    start = next((n for n, line in enumerate(lines, start=1) if line.strip() == "\\hrule"), None)
    if start is None:
        return []
    wide = [o for o in overfull if o.points >= MIN_POINTS and o.first_line > start]
    without_break = "\n".join(line[: -len("\\newline")] if line.endswith("\\newline") else line for line in lines)
    return margin_findings(without_break, wide, lambda _source: "letter")


def compile_letter(text: str, *, preamble: str, search_path: Path, language: str, title: str = "",
                   recipient: list[str] | None = None, today: date, compiler: Compiler) -> LetterPdf:
    """Compile the letter, smaller layout by smaller layout, until it is one page; the last layout is
    returned as it is when even that is longer (`pages` says so). Raises CompileError."""
    last: LetterPdf | None = None
    for layout in LAYOUTS:
        tex = render_letter(text, preamble=preamble, language=language, title=title, recipient=recipient, today=today,
                            layout=layout)
        result = compiler.compile(tex, search_path)
        if not result.ok or result.pdf is None:
            raise CompileError("The cover letter did not compile", result.log)
        last = LetterPdf(tex=tex, pdf=result.pdf, pages=result.pages, layout=layout,
                         ats=ats_check(result.pdf, tex, expected=letter_expected(tex)),
                         margin=letter_margin(tex, result.overfull))
        if last.one_page:
            break
    assert last is not None
    return last


# ---- the stored letter → its PDF -----------------------------------------------------------------

def recipient_lines(doc: dict, lead: dict, posting: dict | None) -> list[str]:
    """Who the stored letter goes to: what the user typed, else the company and the posting's address."""
    return clean_recipient(doc.get("recipient")) or default_recipient(lead.get("company") or "", (posting or {}).get("text"))


_MADE: dict[Path, dict[str, Any]] = {}       # folder → what `ensure_pdf` last made there (this process; the files are the truth)


@dataclass
class StoredLetterPdf:
    info: dict[str, Any]            # what the letter's doc carries under `pdf`
    pdf: Path
    tex: Path


def ensure_pdf(doc: dict, lead: dict, posting: dict | None, *, preamble: str, search_path: Path, data_dir: Path,
               filename: str, compiler: Compiler, today: date, force: bool = False) -> StoredLetterPdf:
    """The PDF of the stored letter `doc`, compiled when there is none for exactly this text, recipient,
    header and day (or when `force`). The files live in `data_dir/letters/<lead id>/<letter id>/`; older ones of
    that version are removed. Raises CompileError. The caller stores `info` with the letter."""
    recipient = recipient_lines(doc, lead, posting)
    language = doc.get("language") if doc.get("language") in MONTHS else "en"
    source = hashlib.sha256("\x1f".join([doc.get("text") or "", language, lead.get("title") or "", "\n".join(recipient), preamble,
                                         today.isoformat(), filename]).encode("utf-8")).hexdigest()[:16]
    folder = Path(data_dir) / "letters" / str(int(lead["id"])) / str(int(doc["id"]))
    known = doc.get("pdf") or {}
    if not force and known.get("source") == source and (folder / f"{known.get('digest')}.pdf").is_file() \
            and (folder / f"{known.get('digest')}.tex").is_file():
        return StoredLetterPdf(known, folder / f"{known['digest']}.pdf", folder / f"{known['digest']}.tex")
    # One request at a time makes a lead's letter PDF. A second one that waited takes what the first made (it
    # read the letter's doc before that existed); files that are already these bytes are left alone — somebody may be
    # downloading them — and only the files of older letters are removed.
    with named(f"letter_pdf:{folder.resolve()}"):
        last = _MADE.get(folder)
        if not force and last and last["source"] == source and (folder / f"{last['digest']}.pdf").is_file() \
                and (folder / f"{last['digest']}.tex").is_file():
            return StoredLetterPdf(last, folder / f"{last['digest']}.pdf", folder / f"{last['digest']}.tex")
        made = compile_letter(doc.get("text") or "", preamble=preamble, search_path=search_path, language=language,
                              title=lead.get("title") or "", recipient=recipient, today=today, compiler=compiler)
        folder.mkdir(parents=True, exist_ok=True)
        pdf, tex = folder / f"{made.digest}.pdf", folder / f"{made.digest}.tex"
        for path, data in ((pdf, made.pdf), (tex, made.tex.encode("utf-8"))):
            if not (path.is_file() and path.read_bytes() == data):
                write_whole(path, data)
        for old in (*folder.iterdir(), *folder.parent.iterdir()):        # the parent: files made before a letter had versions
            if old.is_file() and old.suffix in (".pdf", ".tex") and old not in (pdf, tex):
                old.unlink(missing_ok=True)
        info = {**made.summary(), "source": source, "filename": filename, "made_on": today.isoformat(), "recipient": recipient}
        _MADE[folder] = info
    return StoredLetterPdf(info, pdf, tex)
