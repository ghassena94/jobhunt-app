"""Profile — the Bank (`master_cv.tex`) and one Base CV as structured data.

`parse_cv_tex` understands exactly the dialect the CV repo uses (rSection / rSubsection / \\item /
skill lines) and fails loudly — `ProfileError(file, line, reason)` — on anything else, because a
silently skipped line would be a fact missing from every CV.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .cv.draft import BulletDraft, CvDraft, EntryDraft, SkillGroupDraft
from .richtext import _braced, tex_to_rich
from .words import slug, vocabulary

CATEGORIES = ("technical", "hybrid", "business")
SECTION_KINDS = {"Education": "education", "Work Experience": "work"}
SUMMARY_TITLES = {"Professional Summary", "Summary", "Profile"}
SKILLS_TITLES = {"Technical Skills", "Skills"}

_BEGIN_SECTION = re.compile(r"^\\begin\{rSection\}\{(.*)\}$")
_ALTERNATIVES = re.compile(r"^%\s*-+\s*alternatives\s*-+\s*$", re.IGNORECASE)
_ALT_SUMMARY = re.compile(r"^%\s*([^:%]+):\s*(.+)$")
_SKILL_LINE = re.compile(r"^\\textbf\{(.+?):\}\s*(.*)$", re.DOTALL)


class ProfileError(Exception):
    def __init__(self, file: str, line: int, reason: str):
        super().__init__(f"{file}:{line}: {reason}")
        self.file, self.line, self.reason = file, line, reason


@dataclass
class Bullet:
    id: str
    entry_id: str
    text: str                 # rich text
    alternative: bool         # listed after the "% --- alternatives ---" marker
    origin: str = "bank"      # "bank" | "base" (a Base CV bullet that is not in the Bank)


@dataclass
class Entry:
    id: str
    section: str              # "education" | "work" | "projects"
    section_title: str
    title: str
    right: str
    line2_left: str
    line2_right: str
    bullets: list[Bullet] = field(default_factory=list)
    origin: str = "bank"


@dataclass
class SkillGroup:
    id: str
    label: str
    items: list[str]


@dataclass
class Summary:
    label: str                # "bank" | "base" | the label of an alternative summary
    text: str


@dataclass
class Section:
    kind: str                 # "summary" | "education" | "work" | "projects" | "skills"
    title: str
    entries: list[Entry] = field(default_factory=list)
    text: str = ""
    skill_groups: list[SkillGroup] = field(default_factory=list)


@dataclass
class ParsedCv:
    preamble: str
    sections: list[Section]
    alternative_summaries: list[Summary]

    def section(self, kind: str) -> Section | None:
        return next((s for s in self.sections if s.kind == kind), None)

    @property
    def entries(self) -> list[Entry]:
        return [e for s in self.sections for e in s.entries]


@dataclass
class Profile:
    category: str
    cv_repo: Path                         # where resume.cls lives (compile search path)
    preamble: str                         # from the Base CV
    entries: list[Entry]                  # Bank order, plus Base-only entries
    summaries: list[Summary]              # Bank, alternatives, Base
    skill_groups: list[SkillGroup]        # union, Bank order
    skills_title: str
    base_draft: CvDraft
    vocabulary: set[str]

    def __post_init__(self) -> None:
        self._entries = {e.id: e for e in self.entries}
        self.bullets: dict[str, Bullet] = {b.id: b for e in self.entries for b in e.bullets}
        self._groups = {g.id: g for g in self.skill_groups}

    def entry(self, entry_id: str) -> Entry | None:
        return self._entries.get(entry_id)

    def group(self, group_id: str) -> SkillGroup | None:
        return self._groups.get(group_id)

    @property
    def base_summary(self) -> str:
        return self.base_draft.summary


def normalise_text(text: str) -> str:
    """The identity of a bullet: its words, without bold markers, case or spacing."""
    return re.sub(r"\s+", " ", text.replace("**", "")).strip().casefold()


def bullet_id(entry_id: str, text: str) -> str:
    return f"{entry_id}#{hashlib.sha1(normalise_text(text).encode()).hexdigest()[:6]}"


def _split_items(text: str) -> list[str]:
    """`a, b (x, y), c` → items; commas inside parentheses do not split."""
    items, depth, current = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            items.append(current.strip())
            current = ""
        else:
            current += ch
    items.append(current.strip())
    return [i for i in items if i]


def parse_cv_tex(text: str, file: str = "<text>") -> ParsedCv:
    lines = text.splitlines(keepends=True)
    start = next((i for i, l in enumerate(lines) if l.strip().startswith(r"\begin{document}")), None)
    if start is None:
        raise ProfileError(file, 1, r"no \begin{document}")
    preamble = "".join(lines[:start + 1])
    if not preamble.endswith("\n"):
        preamble += "\n"

    sections: list[Section] = []
    alt_summaries: list[Summary] = []
    section: Section | None = None
    section_lines: list[tuple[int, str]] = []
    entry: Entry | None = None
    in_alternatives = False
    in_alt_summaries = False
    item: list[str] = []
    item_line = 0

    def rich(tex: str, line_no: int) -> str:
        try:
            return tex_to_rich(tex)
        except ValueError as exc:
            raise ProfileError(file, line_no, str(exc)) from None

    def flush_item() -> None:
        nonlocal item
        if item and entry is not None:
            bullet_text = rich(" ".join(item), item_line)
            bid = bullet_id(entry.id, bullet_text)
            if bullet_text and all(b.id != bid for b in entry.bullets):
                entry.bullets.append(Bullet(bid, entry.id, bullet_text, in_alternatives))
        item = []

    def close_section(line_no: int) -> None:
        assert section is not None
        if section.entries:
            if any(t for _, t in section_lines):
                raise ProfileError(file, section_lines[0][0], "text outside an rSubsection")
        elif section.title in SUMMARY_TITLES:
            section.kind = "summary"
            section.text = rich(" ".join(t for _, t in section_lines), section_lines[0][0] if section_lines else line_no)
        else:
            section.kind = "skills"
            joined = " ".join(t for _, t in section_lines)
            first_line = section_lines[0][0] if section_lines else line_no
            for chunk in (c.strip() for c in joined.split(r"\\")):
                if not chunk:
                    continue
                m = _SKILL_LINE.match(chunk)
                if not m:
                    raise ProfileError(file, first_line, f"section '{section.title}': expected "
                                                         r"\textbf{Label:} item, item \\ lines")
                label = rich(m.group(1), first_line)
                section.skill_groups.append(SkillGroup(slug(label), label, _split_items(rich(m.group(2), first_line))))
        sections.append(section)

    for line_no, raw in enumerate(lines[start + 1:], start=start + 2):
        line = raw.strip()
        if not line:
            flush_item()
            continue
        if line.startswith("%"):
            flush_item()
            if _ALTERNATIVES.match(line) and entry is not None:
                in_alternatives = True
            elif "ALTERNATIVE SUMMARIES" in line:
                in_alt_summaries = True
            elif in_alt_summaries:
                m = _ALT_SUMMARY.match(line)
                if not m:
                    in_alt_summaries = False
                elif "..." not in m.group(2) and not m.group(1).strip().lower().startswith("interests line"):
                    alt_summaries.append(Summary(m.group(1).strip(), rich(m.group(2).strip(), line_no)))
            continue
        in_alt_summaries = False
        if line.startswith(r"\end{document}"):
            break
        if line.startswith(r"\begin{rSection}"):
            m = _BEGIN_SECTION.match(line)
            if section is not None or not m:
                raise ProfileError(file, line_no, "unexpected \\begin{rSection}")
            title = rich(m.group(1), line_no)
            section = Section(SECTION_KINDS.get(title, "projects"), title)
            section_lines = []
        elif line.startswith(r"\end{rSection}"):
            if section is None or entry is not None:
                raise ProfileError(file, line_no, "unexpected \\end{rSection}")
            close_section(line_no)
            section = None
        elif line.startswith(r"\begin{rSubsection}"):
            if section is None or entry is not None:
                raise ProfileError(file, line_no, "unexpected \\begin{rSubsection}")
            args, pos = [], len(r"\begin{rSubsection}")
            try:
                for _ in range(4):
                    arg, pos = _braced(line, pos)
                    args.append(rich(arg, line_no))
            except ValueError:
                raise ProfileError(file, line_no, "rSubsection needs four {arguments}") from None
            if line[pos:].strip():
                raise ProfileError(file, line_no, "text after the rSubsection arguments")
            entry_id = f"{section.kind}-{slug(args[0] + ' ' + args[2])}"
            if any(e.id == entry_id for s in sections + [section] for e in s.entries):
                raise ProfileError(file, line_no, f"two entries with the same title and second line ({entry_id})")
            entry = Entry(entry_id, section.kind, section.title, *args)
            in_alternatives = False
        elif line.startswith(r"\end{rSubsection}"):
            if entry is None:
                raise ProfileError(file, line_no, "unexpected \\end{rSubsection}")
            flush_item()
            section.entries.append(entry)       # type: ignore[union-attr]
            entry = None
        elif line.startswith(r"\item"):
            if entry is None:
                raise ProfileError(file, line_no, "\\item outside an rSubsection")
            flush_item()
            item, item_line = [line[len(r"\item"):].strip()], line_no
        elif entry is not None and item:
            item.append(line)                    # a bullet continued on the next line
        elif section is not None and entry is None:
            section_lines.append((line_no, line))
        else:
            raise ProfileError(file, line_no, f"unexpected content: {line[:60]}")
    if section is not None or entry is not None:
        raise ProfileError(file, len(lines), "unclosed rSection / rSubsection")
    return ParsedCv(preamble, sections, alt_summaries)


def _read(path: Path) -> ParsedCv:
    if not path.is_file():
        raise ProfileError(str(path), 0, "file not found")
    return parse_cv_tex(path.read_text(encoding="utf-8"), str(path))


def _priority(position: int, section: str) -> int:
    """Default drop order for a Base CV: later bullets and project entries go first."""
    return 3 if section == "projects" else min(position + 1, 4)


def load_profile(cv_repo: Path, category: str) -> Profile:
    if category not in CATEGORIES:
        raise ProfileError(str(cv_repo), 0, f"unknown category '{category}'")
    cv_repo = Path(cv_repo)
    bank = _read(cv_repo / "master_cv.tex")
    base = _read(cv_repo / "application_cvs" / category / "base_cv.tex")

    entries = bank.entries
    by_id = {e.id: e for e in entries}
    draft_entries: list[EntryDraft] = []
    for base_entry in base.entries:
        entry = by_id.get(base_entry.id)
        if entry is None:                                   # an entry only the Base CV has
            entry = Entry(base_entry.id, base_entry.section, base_entry.section_title, base_entry.title,
                          base_entry.right, base_entry.line2_left, base_entry.line2_right, origin="base")
            by_id[entry.id] = entry
            last_of_section = max((i for i, e in enumerate(entries) if e.section == entry.section), default=len(entries) - 1)
            entries.insert(last_of_section + 1, entry)
        known = {b.id: b for b in entry.bullets}
        bullets = []
        for position, bullet in enumerate(base_entry.bullets):
            if bullet.id not in known:
                known[bullet.id] = Bullet(bullet.id, entry.id, bullet.text, False, origin="base")
                entry.bullets.append(known[bullet.id])
            # same words as the Bank bullet (that is what the id means); the Base CV's own bold is kept
            bullets.append(BulletDraft(source_id=bullet.id, text=bullet.text,
                                       priority=_priority(position, entry.section)))
        draft_entries.append(EntryDraft(entry_id=entry.id, bullets=bullets))

    bank_summary = bank.section("summary")
    base_summary = base.section("summary")
    if base_summary is None or not base_summary.text:
        raise ProfileError(str(cv_repo / "application_cvs" / category / "base_cv.tex"), 0, "no Professional Summary")
    summaries = ([Summary("bank", bank_summary.text)] if bank_summary and bank_summary.text else []) \
        + bank.alternative_summaries + [Summary("base", base_summary.text)]

    bank_skills, base_skills = bank.section("skills"), base.section("skills")
    groups = [SkillGroup(g.id, g.label, list(g.items)) for g in (bank_skills.skill_groups if bank_skills else [])]
    groups_by_id = {g.id: g for g in groups}
    draft_skills = []
    for g in (base_skills.skill_groups if base_skills else []):
        if g.id in groups_by_id:
            target = groups_by_id[g.id]
            target.items += [i for i in g.items if i not in target.items]
        else:
            groups_by_id[g.id] = SkillGroup(g.id, g.label, list(g.items))
            groups.append(groups_by_id[g.id])
        draft_skills.append(SkillGroupDraft(group_id=g.id, items=list(g.items)))

    facts = [s.text for s in summaries]
    for e in entries:
        facts += [e.title, e.right, e.line2_left, e.line2_right] + [b.text for b in e.bullets]
    for g in groups:
        facts += [g.label] + g.items

    return Profile(
        category=category, cv_repo=cv_repo, preamble=base.preamble, entries=entries, summaries=summaries,
        skill_groups=groups, skills_title=base_skills.title if base_skills else "Technical Skills",
        base_draft=CvDraft(language="en", summary=base_summary.text, entries=draft_entries, skills=draft_skills,
                           rationale="Base CV, unchanged."),
        vocabulary=vocabulary(facts))
