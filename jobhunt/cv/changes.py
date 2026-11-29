"""Change report — what a CV draft changed against the Base CV, for a one-minute review."""
from __future__ import annotations

from typing import Iterable, Literal, Mapping

from pydantic import BaseModel

from ..profile import Profile
from .draft import CvDraft, source_text

BulletStatus = Literal["kept", "reworded", "added", "removed", "dropped_for_fit", "reverted"]


class BulletChange(BaseModel):
    source_id: str
    status: BulletStatus
    before: str | None = None       # base wording (reworded / removed / dropped) or the rejected text (reverted)
    after: str | None = None        # the text in the CV, if the bullet is in it
    from_comment: bool = False      # states something the candidate said in a comment, not (yet) the Bank (T101)


class EntryChanges(BaseModel):
    entry_id: str
    title: str
    subtitle: str
    in_cv: bool
    bullets: list[BulletChange]


class SummaryChange(BaseModel):
    status: Literal["kept", "reworded", "reverted"]
    before: str | None = None
    after: str


class SkillChange(BaseModel):
    group_id: str
    label: str
    status: Literal["kept", "reordered", "changed", "added", "removed"]
    before: list[str]
    after: list[str]


class ChangeReport(BaseModel):
    summary: SummaryChange
    entries: list[EntryChanges]
    skills: list[SkillChange]


def diff_against_base(profile: Profile, draft: CvDraft, dropped_for_fit: Iterable[str] = (),
                      reverted: Mapping[str, str] | None = None, from_comment: Iterable[str] = ()) -> ChangeReport:
    """`reverted` maps "summary" / a bullet source_id to the text the fact-guard rejected. `from_comment`:
    bullets of the Bank whose wording took something from the comment; a bullet the candidate stated in a
    comment (origin "comment") is marked without being listed."""
    reverted = dict(reverted or {})
    told = set(from_comment) | {b.id for b in profile.bullets.values() if b.origin == "comment"}
    dropped = list(dropped_for_fit)
    base = profile.base_draft
    base_bullets = {e.entry_id: {b.source_id: b.text for b in e.bullets} for e in base.entries}
    draft_entries = {e.entry_id: e for e in draft.entries}

    entries: list[EntryChanges] = []
    for entry in profile.entries:
        in_base, drafted = base_bullets.get(entry.id, {}), draft_entries.get(entry.id)
        dropped_here = [i for i in dropped if i in profile.bullets and profile.bullets[i].entry_id == entry.id]
        if not in_base and drafted is None and not dropped_here:
            continue
        bullets: list[BulletChange] = []
        present = set()
        for bullet in (drafted.bullets if drafted else []):
            present.add(bullet.source_id)
            if bullet.source_id in reverted:
                change = BulletChange(source_id=bullet.source_id, status="reverted",
                                      before=reverted[bullet.source_id], after=bullet.text)
            elif bullet.source_id not in in_base:
                bank = profile.bullets[bullet.source_id].text
                change = BulletChange(source_id=bullet.source_id, status="added",
                                      before=bank if bank != bullet.text else None, after=bullet.text)
            elif bullet.text == in_base[bullet.source_id]:
                change = BulletChange(source_id=bullet.source_id, status="kept", after=bullet.text)
            else:
                change = BulletChange(source_id=bullet.source_id, status="reworded",
                                      before=in_base[bullet.source_id], after=bullet.text)
            bullets.append(change.model_copy(update={"from_comment": True}) if bullet.source_id in told else change)
        for source_id in dropped_here:
            if source_id not in present:
                present.add(source_id)
                bullets.append(BulletChange(source_id=source_id, status="dropped_for_fit",
                                            before=source_text(profile, source_id)))
        for source_id, text in in_base.items():
            if source_id not in present:
                bullets.append(BulletChange(source_id=source_id, status="removed", before=text))
        entries.append(EntryChanges(entry_id=entry.id, title=entry.title,
                                    subtitle=entry.line2_left or entry.right, in_cv=drafted is not None,
                                    bullets=bullets))

    if "summary" in reverted:
        summary = SummaryChange(status="reverted", before=reverted["summary"], after=draft.summary)
    elif draft.summary == base.summary:
        summary = SummaryChange(status="kept", after=draft.summary)
    else:
        summary = SummaryChange(status="reworded", before=base.summary, after=draft.summary)

    base_skills = {g.group_id: g.items for g in base.skills}
    draft_skills = {g.group_id: g.items for g in draft.skills}
    skills: list[SkillChange] = []
    for group_id in list(draft_skills) + [g for g in base_skills if g not in draft_skills]:
        before, after = base_skills.get(group_id, []), draft_skills.get(group_id, [])
        if group_id not in base_skills:
            status = "added"
        elif group_id not in draft_skills:
            status = "removed"
        elif before == after:
            status = "kept"
        else:
            status = "reordered" if sorted(before) == sorted(after) else "changed"
        group = profile.group(group_id)
        skills.append(SkillChange(group_id=group_id, label=group.label if group else group_id, status=status,
                                  before=before, after=after))
    return ChangeReport(summary=summary, entries=entries, skills=skills)
