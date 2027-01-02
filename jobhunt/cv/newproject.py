"""The projects of a CV as the AI chose them (the owner, 30 Dec 2026) — pure: a draft in, a draft out.

The AI chooses 3–4 projects of the Bank for every CV and, when they fit the job poorly, adds one project of its own
(`CvDraft.new_project`), written as a project that is built. Here the app checks what it returned:

- `project_sections`: the sections the AI chooses projects for — those headed like "Projects" or "Portfolio";
- `settle`: the AI's handles ("new-entry-1") become the ids the CV gives them; a new project that is nearly a project
  of the Bank is replaced by that project; one the draft does not print is forgotten.
`RunService` then saves the new project to the Bank (`bank.add_entry`)."""
from __future__ import annotations

import re
from typing import Sequence

from ..profile import Entry, Profile
from ..words import content_words, slug
from .draft import BulletDraft, CvDraft

PROJECT_SECTION = re.compile(r"proje[ck]t|portfolio", re.IGNORECASE)
DEFAULT_SECTION = "Projects"
SAME_SHARE = 0.5                # two projects are one when they share this share of the LARGER one's words …
MIN_WORDS = 5                   # … and each has at least this many


def project_sections(profile: Profile) -> list[str]:
    """The titles of the sections whose projects the AI chooses, in the CV's order; "Projects" when there is none."""
    titles = dict.fromkeys(e.section_title for e in profile.entries if e.section == "projects")
    return [t for t in titles if PROJECT_SECTION.search(t)] or [DEFAULT_SECTION]


def _words(title: str, texts: Sequence[str]) -> set[str]:
    return set(content_words(" ".join([title, *texts])))


def near_copy(title: str, bullets: Sequence[str], profile: Profile) -> Entry | None:
    """The project of the Bank that this one nearly is: the same title, or mostly the same words — measured against the
    larger of the two, so that a short project whose few words any project has is no match."""
    mine = _words(title, bullets)
    for entry in profile.entries:
        if entry.section != "projects" or entry.origin not in ("bank", "base"):
            continue
        if slug(entry.title) == slug(title):
            return entry
        theirs = _words(entry.title, [b.text for b in entry.bullets if not b.alternative])
        if min(len(mine), len(theirs)) >= MIN_WORDS and len(mine & theirs) / max(len(mine), len(theirs)) >= SAME_SHARE:
            return entry
    return None


def settle(raw: CvDraft, draft: CvDraft, profile: Profile) -> tuple[CvDraft, list[str]]:
    """(the draft with its projects settled, what the app did — in sentences). `raw` is the AI's answer with its
    handles, `draft` the same answer after `localise`; `profile` the Bank (and the facts of the comments)."""
    out = draft.model_copy(deep=True)
    by_title = {c.title: c.entry_id for c in out.cv_entries}
    renamed = {c.entry_id: by_title[c.title] for c in raw.cv_entries if c.title in by_title}
    for reason in out.project_reasons:
        reason.entry_id = renamed.get(reason.entry_id, reason.entry_id)
    printed = {e.entry_id for e in out.entries}
    out.project_reasons = [r for r in out.project_reasons if r.entry_id in printed and r.reason.strip()]
    new = out.new_project
    if new is None:
        return out, []
    new.entry_id = renamed.get(new.entry_id, new.entry_id)
    head = next((c for c in out.cv_entries if c.entry_id == new.entry_id and c.section == "projects"), None)
    entry = next((e for e in out.entries if e.entry_id == new.entry_id), None)
    if head is None or entry is None or profile.entry(new.entry_id) is not None and profile.entry(new.entry_id).origin != "cv":
        out.new_project = None                  # not printed, or a project the Bank has: nothing new
        return out, []
    # compared in the Bank's language: its bullets as the Bank gets them, else as the CV prints them
    same = near_copy(head.title, [b for b in new.bank_bullets if b.strip()] or [b.text for b in entry.bullets], profile)
    if same is None:
        return out, []
    # the Bank has it: the CV prints that project, as the Bank words it
    bullets = [BulletDraft(source_id=b.id, text=b.text, priority=1) for b in same.bullets if not b.alternative]
    out.entries = [e.model_copy(update={"entry_id": same.id, "bullets": bullets}) if e.entry_id == new.entry_id else e
                   for e in out.entries if e.entry_id != same.id or e.entry_id == new.entry_id]
    out.cv_entries = [c for c in out.cv_entries if c.entry_id != new.entry_id]
    out.project_reasons = [r.model_copy(update={"entry_id": same.id}) if r.entry_id == new.entry_id else r
                           for r in out.project_reasons if r.entry_id != same.id]
    out.new_project = None
    return out, [f"The new project “{head.title}” was nearly “{same.title}” of your bullet bank: that project is used instead."]
