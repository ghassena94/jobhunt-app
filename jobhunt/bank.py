"""Add to my bullet bank (T104) — the one place the app writes a fact into `master_cv.tex`.

Only on the user's click, only one `\\item` at a time, only into an entry the Bank already has: before the
entry's "% --- alternatives ---" line when it has one, else as its last bullet. The text is the user's (they
read and edited it): it goes through `rich_to_tex`, so nothing typed can become a TeX command. The new file
must parse and hold exactly that one bullet more, or nothing is written; the write is atomic. `preview`
returns the same change as a diff without writing. Nothing is committed — the next "Commit & push" offers
the file.
"""
from __future__ import annotations

import difflib
import hashlib
import os
import threading
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .cv.draft import MAX_BULLET
from .cv.render import item_tex
from .profile import (_ALTERNATIVES, _BEGIN_SECTION, SECTION_KINDS, ParsedCv, ProfileError, bullet_id, normalise_text,
                      parse_cv_tex)
from .richtext import _braced, tex_to_rich
from .words import slug

BANK_FILE = "master_cv.tex"
EDITED = "bank_edited"                  # store state: the app changed the Bank since the last push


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


def add_bullet(cv_repo: Path, entry_id: str, text: str) -> Addition:
    """Write the bullet into master_cv.tex (atomically; the file's mode is kept; a link to the file stays a
    link; one write at a time). Raises like `preview`."""
    with _WRITING:
        addition = preview(cv_repo, entry_id, text)
        path = (Path(cv_repo) / BANK_FILE).resolve()
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".master_cv-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                f.write(addition.new_text)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, path.stat().st_mode & 0o777)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return addition


def fingerprint(cv_repo: Path) -> str:
    """The Bank file as it is now — which folder, which bytes. Stored after "Add to bank": Commit & push offers
    master_cv.tex only while it is still exactly the file the app wrote (an edit by hand is the user's to commit)."""
    path = Path(cv_repo) / BANK_FILE
    try:
        return f"{path.resolve()}:{hashlib.sha256(path.read_bytes()).hexdigest()}"
    except OSError:
        return ""
