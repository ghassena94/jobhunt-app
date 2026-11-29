"""`write_bank` — an accepted proposal becomes the files the app works with, beside the user's own CV:

    master_cv.tex                              the bullet bank (every entry, bullet and skill)
    application_cvs/<category>/base_cv.tex     the starting CV of each category (the same content three times —
                                               the user trims them later; a tailored CV picks from the bank anyway)
    application_cvs/tracker.md                 only when missing
    resume.cls                                 only when the folder has none (so Overleaf can compile the files too)

The user's own `.tex` is never touched, an existing `master_cv.tex` is never overwritten, and nothing is kept
unless the written files load as a Profile for every category."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from ..profile import CATEGORIES, HEADER_ONLY, ProfileError, load_profile
from ..words import slug
from ..richtext import rich_to_tex, tex_escape
from .model import ImportProposal

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SECTION_TITLE = {"education": "Education", "work": "Work Experience"}
SUMMARY_TITLE = "Professional Summary"
RULE = "%" + "-" * 70 + "\n"
TRACKER = """# Applications Tracker

Status: `to-apply` · `applied` · `interview` · `offer` · `rejected` · `ghosted`

Category: `technical` · `hybrid` · `business`

| Date | Company | Role | Category | Folder | Status | Next step |
|------|---------|------|----------|--------|--------|-----------|
"""
PREAMBLE = """\\documentclass{resume}

\\usepackage[left=0.5in,top=0.35in,right=0.5in,bottom=0.35in]{geometry}
\\usepackage[T1]{fontenc}
\\usepackage[utf8]{inputenc}
\\usepackage[english]{babel}
\\usepackage[hidelinks]{hyperref}
\\usepackage{setspace}
\\setstretch{1.0}

"""
_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")
_LINK = re.compile(r"^(?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)+(?:/[^\s]*)?$")
_HANDLE = re.compile(r"^(?:linkedin|github|gitlab|twitter|x|orcid|xing|stackoverflow|web|website)\s*:\s*\S+$", re.IGNORECASE)
_PHONE = re.compile(r"^[+(]?[\d][\d\s()/.-]{5,}$")


class WriteError(Exception):
    """The proposal can not be written as it is. The message says what to change."""


def _contact_tex(item: str) -> str:
    if _EMAIL.match(item):
        return f"\\href{{mailto:{item}}}{{{tex_escape(item)}}}"
    if _LINK.match(item) and not _PHONE.match(item):
        url = item if item.startswith("http") else f"https://{item}"
        return f"\\href{{{url.replace('%', '\\%').replace('#', '\\#')}}}{{{tex_escape(re.sub(r'^https?://(www\\.)?', '', item).rstrip('/'))}}}"
    return tex_escape(item)


def header_tex(proposal: ImportProposal) -> str:
    """`\\name` and up to three `\\address` lines: where the person lives · phone and e-mail · links."""
    def is_reach(c: str) -> bool:
        return bool(_EMAIL.match(c) or _PHONE.match(c))

    def is_link(c: str) -> bool:
        return not is_reach(c) and bool(_LINK.match(c) or _HANDLE.match(c))
    where = [c for c in proposal.contact if not is_reach(c) and not is_link(c)]
    reach = [c for c in proposal.contact if is_reach(c)]
    links = [c for c in proposal.contact if is_link(c)]
    lines = [f"\\name{{\\Large {tex_escape(proposal.name)}}}"]
    lines += [f"\\address{{{' \\\\ '.join(_contact_tex(c) for c in group)}}}" for group in (where, reach, links) if group]
    return "".join(line + "\n" for line in lines)


def _item(text: str) -> str:
    from ..cv.render import item_tex
    return item_tex(text)


def document(proposal: ImportProposal, title: str) -> str:
    """One complete `.tex` in the app's format holding the whole proposal."""
    parts = [f"% {'=' * 69}\n% {title}\n% Written by JobHunt from your own CV. Edit it like any .tex: every \\item is a bullet\n"
             f"% a tailored CV may use; a line '% --- alternatives ---' inside an entry starts wordings kept in reserve.\n% {'=' * 69}\n",
             PREAMBLE, header_tex(proposal), "\n\\begin{document}\n\n"]

    def section(heading: str, body: str) -> str:
        return f"{RULE}\\begin{{rSection}}{{{rich_to_tex(heading)}}}\n{body}\\end{{rSection}}\n\n"

    parts.append(section(SUMMARY_TITLE, rich_to_tex(proposal.summary) + "\n"))
    merged: dict[str, list] = {}
    for part in proposal.sections:                              # the parser knows one section per title
        merged.setdefault(SECTION_TITLE.get(part.kind, part.title or "Projects"), []).extend(part.entries)
    order = [t for t in SECTION_TITLE.values() if t in merged] + [t for t in merged if t not in SECTION_TITLE.values()]
    for heading in order:
        blocks = []
        for entry in merged[heading]:
            head = "".join(f"{{{rich_to_tex(v)}}}" for v in (entry.title, entry.dates, entry.subtitle, entry.place))
            body = "".join(_item(b) + "\n" for b in entry.bullets) or HEADER_ONLY + "\n"
            blocks.append(f"\\begin{{rSubsection}}{head}\n{body}\\end{{rSubsection}}\n")
        parts.append(section(heading, "\n" + "\n".join(blocks) + "\n"))
    lines = [f"\\textbf{{{tex_escape(g.label)}:}} {', '.join(tex_escape(i) for i in g.items)}" for g in proposal.skills if g.items]
    if lines:
        parts.append(section(proposal.skills_title or "Skills", " \\\\\n".join(lines) + "\n"))
    parts.append("\\end{document}\n")
    return "".join(parts)


def problems(proposal: ImportProposal) -> list[str]:
    """What must be changed before the proposal can be the bank — in the user's words."""
    out = []
    if not proposal.name.strip():
        out.append("Your name is missing.")
    if not proposal.summary.strip():
        out.append("The summary is empty. A tailored CV starts from it: write two or three sentences about yourself — they are yours to state.")
    entries = [e for s in proposal.sections for e in s.entries]
    if not entries:
        out.append("There is no entry (a job, a degree, a project) — a CV needs at least one.")
    seen: dict[str, str] = {}
    for section in proposal.sections:
        kind = section.kind if section.kind in SECTION_TITLE else "projects"
        for entry in section.entries:
            if not entry.title.strip():
                out.append(f"An entry of “{section.title}” has no title.")
                continue
            key = f"{kind}-{slug(entry.title + ' ' + entry.subtitle)}"
            if key in seen:
                out.append(f"Two entries are called “{entry.title}{' · ' + entry.subtitle if entry.subtitle else ''}” — give one of them a different second line.")
            seen[key] = entry.title
    for group in proposal.skills:
        if not group.label.strip() or ":" in group.label:
            out.append(f"A skill group needs a label without a colon (“{group.label}”).")
    if proposal.skills_title.strip() in ("Professional Summary", "Summary", "Profile", "Education", "Work Experience"):
        out.append("The skills section can not be called like the summary, education or work section.")
    return out


def bank_files(proposal: ImportProposal) -> dict[str, str]:
    """relative path → content of everything `write_bank` writes anew."""
    files = {"master_cv.tex": document(proposal, "MASTER CV — BULLET BANK. Holds every bullet; tailored CVs pick from here.")}
    for category in CATEGORIES:
        files[f"application_cvs/{category}/base_cv.tex"] = document(
            proposal, f"{category.upper()} base CV — the starting point of every {category} application. Bullet bank: master_cv.tex")
    return files


def write_bank(folder: Path, proposal: ImportProposal, *, overwrite: bool = False) -> list[str]:
    """Write the bank into `folder`; → the relative paths that were written (for the commit). WriteError when
    the proposal has `problems`, when a bank is already there, or when what was written would not load."""
    folder = Path(folder)
    if not folder.is_dir():
        raise WriteError(f"The workspace folder {folder} is not there")
    found = problems(proposal)
    if found:
        raise WriteError(" ".join(found))
    files = bank_files(proposal)
    existing = [rel for rel in files if (folder / rel).exists()]
    if existing and not overwrite:
        raise WriteError(f"{existing[0]} is already there — the import never overwrites a bullet bank. Move it away first if you want a new one.")
    extra = {}
    if not (folder / "application_cvs" / "tracker.md").exists():
        extra["application_cvs/tracker.md"] = TRACKER
    with tempfile.TemporaryDirectory(prefix="jobhunt-import-") as tmp:      # prove it loads before anything is kept
        trial = Path(tmp)
        for rel, text in files.items():
            (trial / rel).parent.mkdir(parents=True, exist_ok=True)
            (trial / rel).write_text(text, encoding="utf-8")
        try:
            for category in CATEGORIES:
                load_profile(trial, category)
        except ProfileError as exc:
            raise WriteError(f"The bullet bank would not be readable (line {exc.line} of {Path(exc.file).name}: {exc.reason}) — "
                             "change the item it names and try again.") from None
    written = []
    for rel, text in {**files, **extra}.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text(text, encoding="utf-8")
        written.append(rel)
    if not (folder / "resume.cls").exists():
        shutil.copyfile(ASSETS / "resume.cls", folder / "resume.cls")
        written.append("resume.cls")
    return written
