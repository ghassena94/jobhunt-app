"""Add to my bullet bank — the one place the app writes a fact into `master_cv.tex`.

Only on the user's click, only one `\\item` at a time, only into an entry the Bank already has: before the
entry's "% --- alternatives ---" line when it has one, else as its last bullet. The text is the user's (they
read and edited it): it goes through `rich_to_tex`, so nothing typed can become a TeX command. The new file
must parse and hold exactly that one bullet more, or nothing is written; the write is atomic. `preview`
returns the same change as a diff without writing. Nothing is committed or pushed: the file changes in data/cv_repo
only.

`add_entry` writes a whole new project entry — one `rSubsection` with its bullets,
after the last entry of a project section the Bank has (or in a new "Projects" section before the skills when
it has none) — and `add_bullets` several bullets into one entry. Same rules: only on the click, everything
escaped, and the new file must parse to the old Bank plus exactly that, or nothing is written.
"""
from __future__ import annotations

import difflib
import os
import threading
import re
import tempfile
import copy
from dataclasses import dataclass, field
from pathlib import Path

from .cv.draft import MAX_BULLET
from .cv.render import item_tex
from .profile import (_ALTERNATIVES, _BEGIN_SECTION, SECTION_KINDS, SKILLS_TITLES, SUMMARY_TITLES, ParsedCv, ProfileError,
                      bullet_id, normalise_text, parse_cv_tex)
from .richtext import _braced, rich_to_tex, tex_to_rich
from .words import slug

BANK_FILE = "master_cv.tex"


class UnknownEntry(LookupError):
    """The Bank has no such entry."""


class AlreadyInBank(Exception):
    """The entry already has a bullet with these words."""


class InvalidBullet(ValueError):
    pass


@dataclass(frozen=True)
class Addition:
    bullet_id: str
    entry_id: str
    entry: str              # "Title · Organisation"
    text: str               # the bullet as rich text
    line: str               # the line of TeX that is added
    diff: str               # unified diff of master_cv.tex
    new_text: str           # the whole file as it would be


def _read(cv_repo: Path) -> tuple[Path, str, ParsedCv]:
    path = Path(cv_repo) / BANK_FILE
    if not path.is_file():
        raise ProfileError(str(path), 0, "file not found")
    try:
        with open(path, encoding="utf-8", newline="") as f:      # the file's own line ends: one line is added, none changed
            text = f.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise ProfileError(str(path), 0, f"can not be read ({type(exc).__name__}: {exc})") from None
    return path, text, parse_cv_tex(text, str(path))


def _label(entry) -> str:
    return " · ".join(part for part in (entry.title, entry.line2_left) if part)


def entries(cv_repo: Path) -> list[dict]:
    """The entries of the Bank a bullet can be added to, in its order."""
    _, _, bank = _read(cv_repo)
    return [{"id": e.id, "title": e.title, "subtitle": e.line2_left, "section": e.section} for e in bank.entries]


def project_sections(cv_repo: Path) -> list[str]:
    """The titles of the Bank's project sections, in its order — where a new project entry can go."""
    _, _, bank = _read(cv_repo)
    return list(dict.fromkeys(e.section_title for e in bank.entries if e.section == "projects"))


def clean(text: str) -> str:
    """The bullet as it is stored: one line, single spaces. Raises InvalidBullet."""
    if not isinstance(text, str) or re.search(r"[\r\n]", text.strip()):
        raise InvalidBullet("A bullet is one line.")
    out = re.sub(r"\s+", " ", "".join(ch for ch in text if ch == " " or ch == "\t" or ord(ch) >= 32)).strip()
    if not normalise_text(out):
        raise InvalidBullet("Write the bullet first.")
    if len(out) > MAX_BULLET:
        raise InvalidBullet(f"A bullet has at most {MAX_BULLET} characters (this one has {len(out)}).")
    return out


def _insert_at(lines: list[str], entry_id: str) -> int | None:
    """The index in `lines` where a new bullet of the entry goes; None when the entry is not found."""
    kind, current, alternatives = None, None, None
    started = False
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not started:
            started = line.startswith(r"\begin{document}")
            continue
        if line.startswith(r"\end{document}"):
            break
        section = _BEGIN_SECTION.match(line)
        if section:
            try:
                kind = SECTION_KINDS.get(tex_to_rich(section.group(1)), "projects")
            except ValueError:
                kind = None
        elif line.startswith(r"\begin{rSubsection}") and kind is not None:
            args, pos = [], len(r"\begin{rSubsection}")
            try:
                for _ in range(4):
                    arg, pos = _braced(line, pos)
                    args.append(tex_to_rich(arg))
            except ValueError:
                current = None
                continue
            current, alternatives = f"{kind}-{slug(args[0] + ' ' + args[2])}", None
        elif current == entry_id and alternatives is None and line.startswith("%") and _ALTERNATIVES.match(line):
            alternatives = i
        elif line.startswith(r"\end{rSubsection}"):
            if current == entry_id:
                at = alternatives if alternatives is not None else i
                while at > 0 and not lines[at - 1].strip():      # not below an empty line: it stays with the bullets
                    at -= 1
                return at
            current = None
    return None


def preview(cv_repo: Path, entry_id: str, text: str) -> Addition:
    """What `add_bullet` would do. Raises UnknownEntry, AlreadyInBank, InvalidBullet, ProfileError."""
    path, old, bank = _read(cv_repo)
    entry = next((e for e in bank.entries if e.id == entry_id), None)
    if entry is None:
        raise UnknownEntry(entry_id)
    rich = clean(text)
    new_id = bullet_id(entry_id, rich)
    if any(b.id == new_id for b in entry.bullets):
        raise AlreadyInBank(new_id)
    lines = old.splitlines(keepends=True)
    at = _insert_at(lines, entry_id)
    if at is None:
        raise ProfileError(str(path), 0, f"the entry {entry_id} could not be located")
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    line = item_tex(rich)
    if at > 0 and not lines[at - 1].endswith(("\n", "\r")):
        lines[at - 1] += newline
    lines.insert(at, line + newline)
    new = "".join(lines)
    # the proof: the new file is a bullet bank, and it has exactly this one bullet more, where it belongs
    again = parse_cv_tex(new, str(path))
    there = next((e for e in again.entries if e.id == entry_id), None)
    added = next((b for b in there.bullets if b.id == new_id), None) if there is not None else None
    count = lambda cv: sum(len(e.bullets) for e in cv.entries)
    if added is None or added.alternative or count(again) != count(bank) + 1 or [e.id for e in again.entries] != [e.id for e in bank.entries]:
        raise InvalidBullet("This bullet could not be added safely — add it in master_cv.tex by hand.")
    diff = "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                        BANK_FILE, BANK_FILE + " (with the new bullet)", n=2))
    return Addition(bullet_id=new_id, entry_id=entry_id, entry=_label(entry), text=added.text, line=line, diff=diff, new_text=new)


_WRITING = threading.Lock()


def _write(cv_repo: Path, new_text: str) -> None:
    """master_cv.tex, atomically: the file's mode is kept, a link to the file stays a link."""
    path = (Path(cv_repo) / BANK_FILE).resolve()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".master_cv-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(new_text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def add_bullet(cv_repo: Path, entry_id: str, text: str) -> Addition:
    """Write the bullet into master_cv.tex (atomically; the file's mode is kept; a link to the file stays a
    link; one write at a time). Raises like `preview`."""
    with _WRITING:
        addition = preview(cv_repo, entry_id, text)
        _write(cv_repo, addition.new_text)
        return addition


# ---- a new entry, or several bullets at once ---------------------------------------------------

MAX_ENTRY_BULLETS = 3
MAX_HEADER = 80                         # a title or a type line
NEW_SECTION = "Projects"                # the section a Bank without any project section gets
_LINK = re.compile(r"^(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:/[^\s{}\\]*)?$")


@dataclass(frozen=True)
class EntryAddition:
    entry_id: str
    entry: str                          # "Title · second line"
    section: str                        # the title of its section in the Bank
    created: bool                       # a new entry (False: bullets into an entry the Bank had)
    bullet_ids: list[str]
    bullets: list[str]                  # as rich text
    diff: str
    new_text: str = field(repr=False, default="")
    new_section: bool = False           # the section was created with it


def _header(text: str, what: str, *, required: bool = False) -> str:
    """A title or type line as it is stored: one line of plain text (bold markers have no place in a header)."""
    if not isinstance(text, str) or re.search(r"[\r\n]", text.strip()):
        raise InvalidBullet(f"The {what} is one line.")
    out = re.sub(r"\s+", " ", "".join(ch for ch in text.replace("**", "") if ch in " \t" or ord(ch) >= 32)).strip()
    if required and not normalise_text(out):
        raise InvalidBullet(f"Write the {what} first.")
    if len(out) > MAX_HEADER:
        raise InvalidBullet(f"The {what} has at most {MAX_HEADER} characters (this one has {len(out)}).")
    return out


def clean_link(text: str) -> str:
    """The optional link of a project, printed as plain text: an address without spaces, or nothing."""
    out = _header(text or "", "link")
    if out and not _LINK.match(out):
        raise InvalidBullet("The link is one web address without spaces — like github.com/you/project.")
    return out


def _clean_bullets(texts) -> list[str]:
    bullets = [clean(text) for text in texts]
    if len({normalise_text(b) for b in bullets}) != len(bullets):
        raise InvalidBullet("Two of the bullets say the same.")
    return bullets


def _diff(old: str, new: str, what: str) -> str:
    return "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                        BANK_FILE, f"{BANK_FILE} ({what})", n=2))


def _newline(lines: list[str]) -> str:
    return "\r\n" if lines and lines[0].endswith("\r\n") else "\n"


def _same_but(old: ParsedCv, new: ParsedCv, *, entry_id: str, section: str | None = None) -> bool:
    """Is `new` the Bank `old` with nothing changed but the entry `entry_id` (and, when `section` is given, that
    section being new)? The proof every write of this module needs: summary, skills, every other entry, every
    marker and the preamble are what they were."""
    was, rest = copy.deepcopy(old), copy.deepcopy(new)
    for parsed in (was, rest):
        for sec in parsed.sections:
            sec.entries = [e for e in sec.entries if e.id != entry_id]
    if section is not None:
        rest.sections = [s for s in rest.sections if not (s.title == section and not s.entries and s.kind == "projects")]
    return rest == was


def _section_end(lines: list[str], title: str) -> int | None:
    """The index of the `\\end{rSection}` line of the section with that title (as rich text), if it is there."""
    inside, started = False, False
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not started:
            started = line.startswith(r"\begin{document}")
            continue
        section = _BEGIN_SECTION.match(line)
        if section:
            try:
                inside = tex_to_rich(section.group(1)) == title
            except ValueError:
                inside = False
        elif line.startswith(r"\end{rSection}"):
            if inside:
                return i
    return None


def preview_entry(cv_repo: Path, *, section: str, title: str, subtitle: str = "", bullets, link: str = "") -> EntryAddition:
    """What `add_entry` would do. Raises UnknownEntry (no such project section), AlreadyInBank (an entry with this
    title and second line), InvalidBullet, ProfileError."""
    path, old, bank = _read(cv_repo)
    title, subtitle, link = _header(title, "title", required=True), _header(subtitle, "type line"), clean_link(link)
    texts = _clean_bullets(bullets)
    if not 1 <= len(texts) <= MAX_ENTRY_BULLETS:
        raise InvalidBullet(f"A project has 1 to {MAX_ENTRY_BULLETS} bullets.")
    project_sections = [s for s in bank.sections if s.kind == "projects" and s.title not in SUMMARY_TITLES | SKILLS_TITLES]
    target = next((s for s in project_sections if s.title == section), None)
    new_section = target is None and not project_sections and section == NEW_SECTION
    if target is None and not new_section:
        raise UnknownEntry(section)
    if not slug(title):
        raise InvalidBullet("The title needs letters or digits (a–z, 0–9) — the entry is found by them.")
    entry_id = f"projects-{slug(title + ' ' + link)}"
    if any(e.id == entry_id for e in bank.entries):
        raise AlreadyInBank(entry_id)
    lines = old.splitlines(keepends=True)
    newline = _newline(lines)
    block = ["\\begin{rSubsection}" + "".join(f"{{{rich_to_tex(v)}}}" for v in (title, subtitle, link, "")),
             *(item_tex(text) for text in texts), "\\end{rSubsection}"]
    if new_section:                                        # after the last section that has entries (before the skills)
        ends = [i for s in bank.sections if s.entries for i in [_section_end(lines, s.title)] if i is not None]
        if not ends:
            raise InvalidBullet("Your bullet bank has no section an entry could follow — add the project in master_cv.tex by hand.")
        at = max(ends) + 1
        block = ["", "\\begin{rSection}{" + rich_to_tex(section) + "}", "", *block, "", "\\end{rSection}"]
    else:
        end = _section_end(lines, section)
        if end is None:
            raise ProfileError(str(path), 0, f"the section {section} could not be located")
        at = end
        while at > 0 and not lines[at - 1].strip():           # above the empty line before \end{rSection}
            at -= 1
        block = ["", *block]
    if at > 0 and not lines[at - 1].endswith(("\n", "\r")):
        lines[at - 1] += newline
    lines[at:at] = [line + newline for line in block]
    new = "".join(lines)
    again = parse_cv_tex(new, str(path))
    made = next((e for e in again.entries if e.id == entry_id), None)
    ids = [bullet_id(entry_id, text) for text in texts]
    if (made is None or made.section != "projects" or made.section_title != section
            or (made.title, made.right, made.line2_left, made.line2_right) != (title, subtitle, link, "")
            or [(b.id, b.text, b.alternative) for b in made.bullets] != [(i, t, False) for i, t in zip(ids, texts)]
            or not _same_but(bank, again, entry_id=entry_id, section=section if new_section else None)):
        raise InvalidBullet("This project could not be added safely — add it in master_cv.tex by hand.")
    return EntryAddition(entry_id=entry_id, entry=_label(made), section=section, created=True, bullet_ids=ids, bullets=texts,
                         diff=_diff(old, new, "with the new project"), new_text=new, new_section=new_section)


def add_entry(cv_repo: Path, *, section: str, title: str, subtitle: str = "", bullets, link: str = "") -> EntryAddition:
    """Write the project entry into master_cv.tex — only ever called for the user's click. Raises like `preview_entry`."""
    with _WRITING:
        addition = preview_entry(cv_repo, section=section, title=title, subtitle=subtitle, bullets=bullets, link=link)
        _write(cv_repo, addition.new_text)
        return addition


def preview_bullets(cv_repo: Path, entry_id: str, texts) -> EntryAddition:
    """Several bullets into one entry the Bank has, as one change. Raises like `preview`."""
    path, old, bank = _read(cv_repo)
    entry = next((e for e in bank.entries if e.id == entry_id), None)
    if entry is None:
        raise UnknownEntry(entry_id)
    bullets = _clean_bullets(texts)
    if not 1 <= len(bullets) <= MAX_ENTRY_BULLETS:
        raise InvalidBullet(f"1 to {MAX_ENTRY_BULLETS} bullets can be added at once.")
    ids = [bullet_id(entry_id, text) for text in bullets]
    if any(b.id in ids for b in entry.bullets):
        raise AlreadyInBank(next(b.id for b in entry.bullets if b.id in ids))
    lines = old.splitlines(keepends=True)
    at = _insert_at(lines, entry_id)
    if at is None:
        raise ProfileError(str(path), 0, f"the entry {entry_id} could not be located")
    newline = _newline(lines)
    if at > 0 and not lines[at - 1].endswith(("\n", "\r")):
        lines[at - 1] += newline
    lines[at:at] = [item_tex(text) + newline for text in bullets]
    new = "".join(lines)
    again = parse_cv_tex(new, str(path))
    there = next((e for e in again.entries if e.id == entry_id), None)
    was = [(b.id, b.text, b.alternative) for b in entry.bullets]
    now = [(b.id, b.text, b.alternative) for b in there.bullets] if there is not None else []
    if (sorted(now) != sorted(was + [(i, t, False) for i, t in zip(ids, bullets)])
            or [n for n in now if n[0] not in ids] != was or not _same_but(bank, again, entry_id=entry_id)
            or [e.id for e in again.entries] != [e.id for e in bank.entries]):
        raise InvalidBullet("These bullets could not be added safely — add them in master_cv.tex by hand.")
    return EntryAddition(entry_id=entry_id, entry=_label(entry), section=entry.section_title, created=False, bullet_ids=ids,
                         bullets=bullets, diff=_diff(old, new, "with the new bullets"), new_text=new)


def add_bullets(cv_repo: Path, entry_id: str, texts) -> EntryAddition:
    with _WRITING:
        addition = preview_bullets(cv_repo, entry_id, texts)
        _write(cv_repo, addition.new_text)
        return addition


# ---- a planned project that is built now ----------------------------------------------------------

def rewrite_entry(cv_repo: Path, entry_id: str, *, subtitle: str, bullets) -> EntryAddition:
    """The user built a project the Bank calls planned: its type line and its bullets are replaced by what they wrote.
    The title, the link and every other line of the file stay. Raises UnknownEntry (no such project), InvalidBullet,
    ProfileError — also when the entry has more than plain bullets (alternatives, markers), which is theirs to edit."""
    with _WRITING:
        path, old, bank = _read(cv_repo)
        entry = next((e for e in bank.entries if e.id == entry_id and e.section == "projects"), None)
        if entry is None:
            raise UnknownEntry(entry_id)
        subtitle, texts = _header(subtitle, "type line"), _clean_bullets(bullets)
        if not 1 <= len(texts) <= max(MAX_ENTRY_BULLETS, len(entry.bullets)):
            raise InvalidBullet(f"A project has 1 to {MAX_ENTRY_BULLETS} bullets.")
        lines, by_hand = old.splitlines(keepends=True), InvalidBullet("This entry could not be changed safely — edit it in master_cv.tex by hand.")
        end = _insert_at(lines, entry_id)
        if end is None:
            raise by_hand
        begin = next((i for i in range(end - 1, -1, -1) if lines[i].strip().startswith("\\begin{rSubsection}")), None)
        close = next((i for i in range(end, len(lines)) if lines[i].strip().startswith("\\end{rSubsection}")), None)
        if begin is None or close is None or any(line.strip().startswith("%") for line in lines[begin:close]):
            raise by_hand
        newline = _newline(lines)
        lines[begin:close] = [line + newline for line in (
            "\\begin{rSubsection}" + "".join(f"{{{rich_to_tex(v)}}}" for v in (entry.title, subtitle, entry.line2_left, entry.line2_right)),
            *(item_tex(text) for text in texts))]
        new = "".join(lines)
        again = parse_cv_tex(new, str(path))
        made = next((e for e in again.entries if e.id == entry_id), None)
        if (made is None or made.right != subtitle or [b.text for b in made.bullets] != texts
                or not _same_but(bank, again, entry_id=entry_id) or [e.id for e in again.entries] != [e.id for e in bank.entries]):
            raise by_hand
        _write(cv_repo, new)
        return EntryAddition(entry_id=entry_id, entry=_label(made), section=made.section_title, created=False,
                             bullet_ids=[b.id for b in made.bullets], bullets=texts, diff=_diff(old, new, "with the built project"), new_text=new)
