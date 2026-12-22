"""Profile — the Bank (`master_cv.tex`) and one Base CV as structured data.

`parse_cv_tex` understands exactly the dialect the CV repo uses (rSection / rSubsection / \\item /
skill lines) and fails loudly — `ProfileError(file, line, reason)` — on anything else, because a
silently skipped line would be a fact missing from every CV.
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .cv.draft import BulletDraft, CvDraft, EntryDraft, SkillGroupDraft
from .richtext import _braced, tex_to_rich
from .words import same_point, slug, vocabulary

CATEGORIES = ("technical", "hybrid", "business")
SECTION_KINDS = {"Education": "education", "Work Experience": "work"}
SUMMARY_TITLES = {"Professional Summary", "Summary", "Profile"}
SKILLS_TITLES = {"Technical Skills", "Skills"}

_BEGIN_SECTION = re.compile(r"^\\begin\{rSection\}\{(.*)\}$")
_ALTERNATIVES = re.compile(r"^%\s*-+\s*alternatives\s*-+\s*$", re.IGNORECASE)
_ALT_SUMMARY = re.compile(r"^%\s*([^:%]+):\s*(.+)$")
# "% variant-of: <first words of another bullet of the entry>" / "% not-a-variant[: <first words>]",
# on the line after the bullet they are about. They overrule `words.same_point` (T27).
_MARKER = re.compile(r"^%\s*(variant-of|not-a-variant)\s*(?::\s*(.*))?$", re.IGNORECASE)
_SKILL_LINE = re.compile(r"^\\textbf\{(.+?):\}\s*(.*)$", re.DOTALL)


# The body of an entry without bullets (iteration 11 — a degree with nothing under it): LaTeX refuses a list
# without an \item, with any resume.cls; this line switches that one error off inside the entry.
HEADER_ONLY = r"\expandafter\let\csname @noitemerr\endcsname\relax"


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
    origin: str = "bank"      # "bank" | "base" (a Base CV bullet that is not in the Bank) | "comment" (T101)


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
    declared: dict[frozenset, bool] = field(default_factory=dict)   # {id, id} → same point? (markers in the Bank)
    distinct: set[str] = field(default_factory=set)                  # bullets marked "% not-a-variant" (of anything)


_PLANNED_HEADER = re.compile(r"\b(?:planned|in\s+planning|geplant\w*|not\s+yet\s+built|not\s+built\s+yet)\b", re.IGNORECASE)
_NOT_BUILT = re.compile(r"\b(?:not\s+yet\s+built|not\s+built\s+yet|yet\s+to\s+be\s+built|noch\s+nicht\s+(?:gebaut|umgesetzt|fertig\w*))\b",
                        re.IGNORECASE)


def planned(entry: "Entry | None") -> bool:
    """A project the candidate has not built yet — its header says "(Planned)" or a bullet says "not yet built".
    Such an entry is the first to go when the page is full, and it never costs a line of real work (T197)."""
    return entry is not None and entry.section == "projects" and bool(
        any(_PLANNED_HEADER.search(t or "") for t in (entry.title, entry.right, entry.line2_left))
        or any(_NOT_BUILT.search(b.text) for b in entry.bullets))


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

    def declared(self, a: str, b: str) -> bool | None:
        """What the Bank's markers say about two bullets: True (variants), False (distinct), None (nothing)."""
        first, second = self.bullets.get(a), self.bullets.get(b)
        if first is None or second is None or first.entry_id != second.entry_id or a == b:
            return None
        entry = self._entries[first.entry_id]
        pair = frozenset((a, b))
        if pair in entry.declared:
            return entry.declared[pair]
        return False if a in entry.distinct or b in entry.distinct else None

    def with_bullets(self, extra) -> "Profile":
        """A copy of this Profile with bullets the candidate stated in a comment (T101): `extra` is
        (entry id, text) pairs. They get the id they would have in the Bank and the origin "comment"; one the
        Profile already has, or of an entry it does not have, is left out. The Profile itself is not changed."""
        entries = copy.deepcopy(self.entries)
        by_id = {e.id: e for e in entries}
        texts = []
        for entry_id, text in extra:
            entry = by_id.get(entry_id)
            new_id = bullet_id(entry_id, text)
            if entry is None or any(b.id == new_id for b in entry.bullets):
                continue
            entry.bullets.append(Bullet(new_id, entry_id, text, False, origin="comment"))
            texts.append(text)
        if not texts:
            return self
        return dataclasses.replace(self, entries=entries, vocabulary=self.vocabulary | vocabulary(texts))

    def with_cv(self, draft) -> "Profile":
        """A copy of this Profile as one CV version sees it (T200): with the entries that CV has of its own
        (`cv_entries`, ids "cv-…"), the headings it prints for Bank entries, and its own bullets (ids "…#cv-…",
        their text is the draft's) — origin "cv". `draft` is a CvDraft or its stored dict. The Bank is not changed,
        and the Profile itself neither; a draft with nothing of its own gives this Profile back."""
        data = draft if isinstance(draft, dict) else draft.model_dump()
        own = data.get("cv_entries") or []
        mine = [(e["entry_id"], b) for e in data.get("entries", []) for b in e["bullets"]
                if b["source_id"] not in self.bullets and "#cv-" in b["source_id"]]
        if not own and not mine:
            return self
        entries = copy.deepcopy(self.entries)
        by_id = {e.id: e for e in entries}
        for item in own:
            entry = by_id.get(item["entry_id"])
            if entry is not None:                                    # the heading this CV prints for an entry of the Bank
                entry.title, entry.right = item["title"], item["right"]
                entry.line2_left, entry.line2_right = item["line2_left"], item["line2_right"]
                continue
            section = item["section"]
            peers = [i for i, e in enumerate(entries) if e.section == section
                     and (section != "projects" or not item["section_title"] or e.section_title == item["section_title"])]
            title = item["section_title"] or (entries[peers[-1]].section_title if peers else
                                              {"education": "Education", "work": "Work Experience"}.get(section, "Projects"))
            entry = Entry(item["entry_id"], section, title, item["title"], item["right"], item["line2_left"],
                          item["line2_right"], [], origin="cv")
            entries.insert(peers[-1] + 1 if peers else len(entries), entry)
            by_id[entry.id] = entry
        texts = []
        for entry_id, bullet in mine:
            entry = by_id.get(entry_id)
            if entry is not None and all(b.id != bullet["source_id"] for b in entry.bullets):
                entry.bullets.append(Bullet(bullet["source_id"], entry_id, bullet["text"], False, origin="cv"))
                texts.append(bullet["text"])
        return dataclasses.replace(self, entries=entries, vocabulary=self.vocabulary | vocabulary(
            texts + [t for item in own for t in (item["title"], item["right"], item["line2_left"], item["line2_right"])]))

    def same_point(self, a: str, b: str) -> bool:
        """Do two Bank bullets of one entry make the same point? A marker in master_cv.tex decides;
        without one, their words do (`words.same_point`)."""
        first, second = self.bullets.get(a), self.bullets.get(b)
        if first is None or second is None or first.entry_id != second.entry_id or a == b:
            return False
        declared = self.declared(a, b)
        if declared is None and (first.origin == "comment") != (second.origin == "comment"):
            return False                      # a fact stated in a comment is never a variant of a Bank bullet (T101)
        return same_point(first.text, second.text) if declared is None else declared


def variant_groups(profile: Profile) -> list[dict]:
    """The groups of Bank bullets that count as one point, per entry, in Bank order:
    {"entry_id", "entry", "ids", "texts", "source": "marked" | "detected"}."""
    out = []
    for entry in profile.entries:
        group_of: dict[str, list[str]] = {}
        marked: set[int] = set()
        for i, bullet in enumerate(entry.bullets):
            for other in entry.bullets[:i]:
                if profile.same_point(other.id, bullet.id):
                    mine, theirs = group_of.get(bullet.id), group_of.setdefault(other.id, [other.id])
                    if mine is None:
                        theirs.append(bullet.id)
                        group_of[bullet.id] = theirs
                    elif mine is not theirs:
                        theirs.extend(mine)
                        for member in mine:
                            group_of[member] = theirs
                    if profile.declared(other.id, bullet.id):
                        marked.add(id(group_of[bullet.id]))
        seen: set[int] = set()
        for bullet in entry.bullets:
            members = group_of.get(bullet.id)
            if members is None or id(members) in seen:
                continue
            seen.add(id(members))
            ids = [b.id for b in entry.bullets if b.id in members]
            out.append({"entry_id": entry.id, "entry": " · ".join(p for p in (entry.title, entry.line2_left) if p),
                        "ids": ids, "texts": [profile.bullets[i].text for i in ids],
                        "source": "marked" if any(profile.declared(a, b) for a in ids for b in ids) else "detected"})
    return out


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
    marks: list[tuple[int, str, str, str]] = []          # (line, bullet id, kind, first words) of the open entry

    def resolve_marks() -> None:
        assert entry is not None
        for line_no, bid, kind, start in marks:
            if not start:
                if kind == "variant-of":
                    raise ProfileError(file, line_no, "'% variant-of:' needs the first words of the other bullet")
                entry.distinct.add(bid)
                continue
            try:
                wanted = normalise_text(tex_to_rich(start))
            except ValueError:
                wanted = normalise_text(start)
            target = next((b for b in entry.bullets if b.id != bid and normalise_text(b.text).startswith(wanted)), None)
            if target is None:
                raise ProfileError(file, line_no, f"'% {kind}': no other bullet of this entry starts with “{start[:60]}”")
            entry.declared[frozenset((bid, target.id))] = kind == "variant-of"
        marks.clear()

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
            marker = _MARKER.match(line) if entry is not None else None
            if marker:
                if not entry.bullets:
                    raise ProfileError(file, line_no, f"'% {marker.group(1).lower()}' must follow the bullet it is about")
                marks.append((line_no, entry.bullets[-1].id, marker.group(1).lower(), (marker.group(2) or "").strip()))
            elif _ALTERNATIVES.match(line) and entry is not None:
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
        if line == HEADER_ONLY:
            continue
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
            resolve_marks()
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
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:              # there, but not readable: the user's to fix (REVIEW STD-6)
        raise ProfileError(str(path), 0, f"can not be read ({type(exc).__name__}: {exc})") from None
    return parse_cv_tex(text, str(path))


def _priority(position: int, section: str) -> int:
    """Default drop order for a Base CV: later bullets and project entries go first."""
    return 3 if section == "projects" else min(position + 1, 4)


def read_bank(cv_repo: Path) -> ParsedCv:
    """The bullet bank as it is written (`master_cv.tex`) — every entry with every bullet. Raises ProfileError."""
    return _read(Path(cv_repo) / "master_cv.tex")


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
