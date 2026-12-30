"""Past projects the candidate ticked, put into a CV as they are — pure: a draft and the picks in, a draft out.

A `Pick` is one project in one stored wording, with the bullets that were ticked. `put_in` prints it word for word: a
project of the Bank under its Bank id (a wording the Bank does not have becomes a bullet or a heading of this CV), any
other as an entry of this CV only (`cv.local`). The Bank is never written here. A project that is **Planned** is printed
without that mark in its heading: the CV does not say it (the owner's choice, 28 Dec)."""
from __future__ import annotations

import re
from typing import Sequence

from pydantic import BaseModel

from ..profile import Bullet, Entry, Profile, normalise_text, planned
from ..words import slug
from .draft import BulletDraft, CvDraft, CvEntry, EntryDraft, Finding
from .local import bullet_id_for, entry_id_for

HEADER = ("title", "right", "line2_left", "line2_right")
_PLANNED_MARK = re.compile(r"\s*\((?:planned|in\s+planning|geplant\w*)\)", re.IGNORECASE)


class Pick(BaseModel):
    """One project as it goes into a CV. `entry_id`: its entry of the Bank, "" when the Bank does not have it."""

    entry_id: str = ""
    aliases: list[str] = []         # every entry id this project has had: a CV that prints one of them has it already
    title: str
    right: str = ""
    line2_left: str = ""
    line2_right: str = ""
    bullets: list[str]
    language: str = "en"
    planned: bool = False


class NothingToAdd(ValueError):
    """The CV already prints exactly these projects, or a pick can not be placed."""


def without_mark(text: str) -> str:
    """A heading without its "(Planned)"."""
    return _PLANNED_MARK.sub("", text or "").strip()


def reads_planned(title: str, right: str, line2_left: str, bullets: Sequence[str]) -> bool:
    return planned(Entry("", "projects", "", title, right, line2_left, "", [Bullet("", "", t, False) for t in bullets]))


def heading(pick: Pick, language: str = "en") -> dict[str, str]:
    """What stands above the bullets: never a "(Planned)" — a CV does not print it (owner, 28 Dec)."""
    head = {f: getattr(pick, f) for f in HEADER}
    return {**head, "title": without_mark(head["title"]), "right": without_mark(head["right"])}


def _same(pick: Pick, entry: Entry | None) -> bool:
    """Is this entry of a CV the project of the pick?"""
    if entry is None or entry.section != "projects":
        return False
    return entry.id == pick.entry_id or entry.id in pick.aliases or slug(without_mark(entry.title)) == slug(without_mark(pick.title))


def project_ids(draft: CvDraft, profile: Profile) -> list[str]:
    """The project entries a CV prints, in their order."""
    return [e.entry_id for e in draft.entries if (entry := profile.entry(e.entry_id)) is not None and entry.section == "projects"]


def printed_as(pick: Pick, draft: CvDraft, profile: Profile) -> str | None:
    """The entry of the CV that is the project of the pick already."""
    return next((e.entry_id for e in draft.entries if _same(pick, profile.entry(e.entry_id))), None)


def put_in(draft: CvDraft, profile: Profile, picks: Sequence[Pick], replaces: Sequence[str] = (),
           first: bool = False) -> tuple[CvDraft, list[str], list[str]]:
    """(the draft with the picks, the titles put in, the titles that made way). `profile` is the one of this CV
    (`Profile.with_cv(draft)`).

    - `replaces`: project entries of the CV that leave it; the picks stand where the first of them stood;
    - a project the CV prints already is not printed twice: the pick takes its place, in the ticked wording;
    - otherwise the picks follow the CV's projects, or come before them (`first`, for a CV the AI has just written).
    Nothing else changes. The input is not modified. Raises NothingToAdd."""
    out = draft.model_copy(deep=True)
    entry_of = {e.entry_id: profile.entry(e.entry_id) for e in out.entries}
    swapped = []
    for entry_id in dict.fromkeys(replaces):
        entry = entry_of.get(entry_id)
        if entry is None or entry.section != "projects":
            raise NothingToAdd("This CV version does not have the project to replace.")
        if not any(_same(p, entry) for p in picks):
            swapped.append(entry.title)
    before = [(e.entry_id, [b.text for b in e.bullets]) for e in out.entries]
    head_before = {c.entry_id: c for c in out.cv_entries}

    is_project = lambda e: (entry := entry_of.get(e.entry_id)) is not None and entry.section == "projects"
    section = next((entry_of[e.entry_id].section_title for e in out.entries if is_project(e)),
                   next((e.section_title for e in profile.entries if e.section == "projects"), "Projects"))
    leaving = {e.entry_id for e in out.entries if e.entry_id in replaces}
    slot = next((i for i, e in enumerate(out.entries) if e.entry_id in leaving), None)      # where the new ones go
    taken = {e.id for e in profile.entries} | set(entry_of)
    bullets_taken = {b.source_id for e in out.entries for b in e.bullets}
    made: list[tuple[EntryDraft, str | None]] = []                       # … and the entry of the CV it stands in for
    own: dict[str, CvEntry] = {}
    for pick in picks:
        texts = [t for t in dict.fromkeys(t.strip() for t in pick.bullets) if t]
        if not texts:
            raise NothingToAdd(f"“{pick.title}” needs at least one bullet.")
        there = printed_as(pick, out, profile)
        known = profile.entry(pick.entry_id) if pick.entry_id else None
        entry_id = known.id if known is not None else there or entry_id_for(pick.title, taken)
        if any(e.entry_id == entry_id for e, _ in made):
            raise NothingToAdd(f"“{pick.title}” is ticked twice.")
        taken.add(entry_id)
        ids = {normalise_text(b.text): b.id for b in known.bullets} if known is not None else {}
        bullets = []
        for text in texts:
            bid = ids.get(normalise_text(text))
            if bid is None or any(b.source_id == bid for b in bullets):
                bid = bullet_id_for(entry_id, text, {b.source_id for b in bullets} | (bullets_taken if there is None else set()))
            bullets.append(BulletDraft(source_id=bid, text=text, priority=1))
        made.append((EntryDraft(entry_id=entry_id, bullets=bullets), there))
        head = heading(pick, out.language)
        if known is None or known.origin == "cv" or head != {f: getattr(known, f) for f in HEADER} or entry_id in head_before:
            own[entry_id] = CvEntry(entry_id=entry_id, section="projects",
                                    section_title=known.section_title if known is not None else section, **head)

    stands_for = {there: entry for entry, there in made if there is not None and there not in leaving}
    result: list[EntryDraft] = []
    fresh = [entry for entry, there in made if there is None or there in leaving]
    if first:
        fresh, stands_for = [entry for entry, _ in made], {there: None for _, there in made if there is not None}
        slot = next((i for i, e in enumerate(out.entries) if is_project(e)), None)
    elif slot is None and fresh:
        slot = next((i + 1 for i in range(len(out.entries) - 1, -1, -1) if is_project(out.entries[i])), None)
    for i, entry in enumerate(out.entries):
        if i == slot:
            result += fresh
        if entry.entry_id in stands_for:
            if stands_for[entry.entry_id] is not None:
                result.append(stands_for[entry.entry_id])
        elif entry.entry_id not in leaving:
            result.append(entry)
    if slot is None or slot >= len(out.entries):
        result += fresh
    out.entries = result
    present = {e.entry_id for e in out.entries}
    out.cv_entries = [c for c in out.cv_entries if c.entry_id in present and c.entry_id not in own] + list(own.values())
    if not first and [(e.entry_id, [b.text for b in e.bullets]) for e in out.entries] == before and all(
            head_before.get(i) == c for i, c in own.items()):
        raise NothingToAdd("This CV version already prints exactly that.")
    return out, [without_mark(p.title) for p in picks], swapped


_NAMES = {"de": "German", "en": "English"}


def other_language(draft: CvDraft, picks: Sequence[Pick]) -> list[Finding]:
    """One warning per pick whose wording is not in the language of the CV: it is printed as it is."""
    at = {b.text: b.source_id for e in draft.entries for b in e.bullets}
    return [Finding(rule="language", severity="warning", where=at.get(p.bullets[0].strip(), "entries"), excerpt=p.bullets[0][:120],
                    message=f"“{without_mark(p.title)}” is worded in {_NAMES.get(p.language, p.language)}, this CV is in "
                            f"{_NAMES.get(draft.language, draft.language)}. Translate it by hand or regenerate.")
            for p in picks if p.language != draft.language]
