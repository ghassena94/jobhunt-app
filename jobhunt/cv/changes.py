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
    from_comment: bool = False      # states something the candidate said in a comment, not (yet) the Bank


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
    """`reverted` maps "summary" / a bullet source_id to a text that was put back (none since the app stopped
    checking facts; old versions may hold some). `from_comment`:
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


# ---- what a version changed against the version it was made from (the user, 15 Dec 2026) ---------------------
# "every change or bullet drop or something needs to be visible to the user": the change report above compares with
# the Base CV; this compares with the parent version, so a revision says exactly what it added, reworded and took out.

def _norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def diff_versions(before_profile: Profile, before: CvDraft, after_profile: Profile, after: CvDraft) -> dict:
    """{"language", "summary", "entries", "skills", "count"} — every difference between two drafts. A bullet is the
    same bullet when it has the same id or, within its entry, the same text; one that moved to another entry is
    listed as moved. Profiles are each draft's own (`Profile.with_cv`), so entries of one CV only have their titles."""
    def title(profile: Profile, entry_id: str) -> str:
        entry = profile.entry(entry_id)
        return entry.title if entry is not None else entry_id

    def heading(profile: Profile, entry_id: str) -> tuple[str, str, str, str]:
        e = profile.entry(entry_id)
        return (e.title, e.right, e.line2_left, e.line2_right) if e is not None else (entry_id, "", "", "")

    old_where = {b.source_id: e.entry_id for e in before.entries for b in e.bullets}
    new_where = {b.source_id: e.entry_id for e in after.entries for b in e.bullets}
    old_entries = {e.entry_id: e for e in before.entries}
    new_ids = [e.entry_id for e in after.entries]
    entries: list[dict] = []
    for entry in after.entries:
        was = old_entries.get(entry.entry_id)
        bullets: list[dict] = []
        if was is None:
            status = "added"
            bullets = [{"status": "added", "after": b.text} for b in entry.bullets]
        else:
            status = "changed"
            olds = {b.source_id: b for b in was.bullets}
            by_text = {_norm(b.text): b for b in was.bullets}
            matched: list[str] = []           # the old bullets that are still here, in their new order
            for b in entry.bullets:
                old = olds.get(b.source_id) or by_text.get(_norm(b.text))
                if old is not None and old.source_id not in matched:
                    matched.append(old.source_id)
                    if old.text != b.text:
                        bullets.append({"status": "reworded", "before": old.text, "after": b.text})
                elif b.source_id in old_where:
                    bullets.append({"status": "moved", "after": b.text,
                                    "from": title(before_profile, old_where[b.source_id])})
                else:
                    bullets.append({"status": "added", "after": b.text})
            for b in was.bullets:
                if b.source_id in matched:
                    continue
                if b.source_id in new_where and new_where[b.source_id] != entry.entry_id:
                    bullets.append({"status": "moved_out", "before": b.text, "to": title(after_profile, new_where[b.source_id])})
                else:
                    bullets.append({"status": "removed", "before": b.text})
            if [b.source_id for b in was.bullets if b.source_id in matched] != matched:
                bullets.append({"status": "reordered"})
        renamed = was is not None and heading(before_profile, entry.entry_id) != heading(after_profile, entry.entry_id)
        if status == "added" or bullets or renamed:
            entries.append({"entry_id": entry.entry_id, "title": title(after_profile, entry.entry_id), "status": status,
                            "renamed_from": title(before_profile, entry.entry_id) if renamed else None,
                            "bullets": bullets})
    for entry in before.entries:
        if entry.entry_id not in new_ids:
            entries.append({"entry_id": entry.entry_id, "title": title(before_profile, entry.entry_id), "status": "removed",
                            "renamed_from": None,
                            "bullets": [{"status": "removed", "before": b.text} for b in entry.bullets
                                        if b.source_id not in new_where]
                                       + [{"status": "moved_out", "before": b.text, "to": title(after_profile, new_where[b.source_id])}
                                          for b in entry.bullets if b.source_id in new_where]})
    old_order = [e.entry_id for e in before.entries if e.entry_id in new_ids]
    if old_order != [i for i in new_ids if i in old_entries]:
        entries.insert(0, {"entry_id": "", "title": "Order of the entries", "status": "reordered", "renamed_from": None,
                           "bullets": []})

    old_skills = {g.group_id: g.items for g in before.skills}
    new_skills = {g.group_id: g.items for g in after.skills}
    skills = []
    for group_id in list(new_skills) + [g for g in old_skills if g not in new_skills]:
        was, now = old_skills.get(group_id, []), new_skills.get(group_id, [])
        added = [i for i in now if i not in was]
        removed = [i for i in was if i not in now]
        old, new = before_profile.group(group_id), after_profile.group(group_id)
        renamed = old is not None and new is not None and group_id in old_skills and group_id in new_skills and old.label != new.label
        if added or removed or was != now or renamed:
            group = new or old
            skills.append({"group_id": group_id, "label": group.label if group else group_id, "added": added,
                           "removed": removed, "reordered": was != now and not added and not removed,
                           "renamed_from": old.label if renamed else None})
    if [g for g in old_skills if g in new_skills] != [g for g in new_skills if g in old_skills]:
        skills.insert(0, {"group_id": "", "label": "Order of the groups", "added": [], "removed": [], "reordered": True,
                          "renamed_from": None})
    summary = None if before.summary == after.summary else {"before": before.summary, "after": after.summary}
    language = None if before.language == after.language else {"before": before.language, "after": after.language}
    count = (len(entries) + len(skills) + (summary is not None) + (language is not None))
    return {"language": language, "summary": summary, "entries": entries, "skills": skills, "count": count}
