"""What a CV version has of its own: entries and bullets that are not in the Bank.

The AI may build any CV the comment asks for — a project split in two, a new heading, a bullet moved to another
entry — and the user may edit a CV by hand. Such an entry gets an id "cv-<slug>", such a bullet
"<entry id>#cv-<hash>"; both are stored in the version's draft (`CvDraft.cv_entries`, the bullets themselves) and
nowhere else. `Profile.with_cv(draft)` is the Profile that CV is rendered and checked with. The Bank is written only
when the user says "Save to bank"."""
from __future__ import annotations

import hashlib

from ..profile import Profile, normalise_text
from ..words import slug
from .draft import LOCAL_BULLET, LOCAL_ENTRY, BulletDraft, CvDraft, CvEntry, CvSkillGroup, EntryDraft


def entry_id_for(title: str, taken) -> str:
    """A new id for an entry of a CV: "cv-<slug of the title>", made unique among `taken`."""
    base = LOCAL_ENTRY + (slug(title)[:60] or "entry")
    new_id, n = base, 2
    while new_id in taken:
        new_id, n = f"{base}-{n}", n + 1
    return new_id


def bullet_id_for(entry_id: str, text: str, taken) -> str:
    """A new id for a bullet of a CV: "<entry id>#cv-<hash of its text>", made unique among `taken`."""
    n = 0
    while True:
        digest = hashlib.sha1(f"{normalise_text(text)}|{n}".encode()).hexdigest()[:6]
        new_id = f"{entry_id}{LOCAL_BULLET}{digest}"
        if new_id not in taken:
            return new_id
        n += 1


def localise(draft: CvDraft, profile: Profile, before: CvDraft | None = None) -> CvDraft:
    """The AI's draft with real ids for everything it made itself. `profile` is the Bank plus what the version
    revised (`before`) has of its own.

    - an entry of `cv_entries` whose id `profile` does not have is new: it gets a "cv-…" id (the AI's handle is
      replaced wherever the draft uses it); one whose id `profile` has is a heading for that entry;
    - an entry of `before` that the draft still uses keeps its heading without the AI repeating it;
    - a bullet that is no bullet of the entry it stands in — a new text, or a Bank bullet moved to another entry —
      becomes a bullet of this CV: "<entry id>#cv-…". So does the second use of one id.
    - a skill group of `cv_skill_groups` is treated like an entry: a new one gets a "cv-…" id, a known id is a label.
    The input is not modified."""
    out = draft.model_copy(deep=True)
    taken = {e.id for e in profile.entries}
    renamed: dict[str, str] = {}
    own: dict[str, CvEntry] = {c.entry_id: c for c in (before.cv_entries if before else [])}
    for item in out.cv_entries:
        if item.entry_id not in taken and item.entry_id not in renamed:
            renamed[item.entry_id] = entry_id_for(item.title, taken | set(renamed.values()))
        real = renamed.get(item.entry_id, item.entry_id)
        bank = profile.entry(real)
        fixed = {"section": bank.section, "section_title": bank.section_title} if bank is not None and bank.origin != "cv" else {}
        own[real] = item.model_copy(update={"entry_id": real, **fixed})
    known = taken | set(own)
    bullets_taken = set(profile.bullets)
    seen: set[str] = set()
    for entry in out.entries:
        entry.entry_id = renamed.get(entry.entry_id, entry.entry_id)
        if entry.entry_id not in known:
            continue                                            # no heading: `normalise_free` leaves it out and says so
        for bullet in entry.bullets:
            source = profile.bullets.get(bullet.source_id)
            if source is None or source.entry_id != entry.entry_id or bullet.source_id in seen:
                bullet.source_id = bullet_id_for(entry.entry_id, bullet.text, bullets_taken | seen)
            seen.add(bullet.source_id)
    # the skill groups: a new one gets an id of this CV, one of `before` keeps its label without the AI repeating it
    groups = {g.id for g in profile.skill_groups}
    labels = {c.group_id: c for c in (before.cv_skill_groups if before else [])}
    new_groups: dict[str, str] = {}
    for item in out.cv_skill_groups:
        if not item.label.strip():
            continue
        if item.group_id not in groups and item.group_id not in new_groups:
            new_groups[item.group_id] = entry_id_for(item.label, groups | set(new_groups.values()))
        real = new_groups.get(item.group_id, item.group_id)
        labels[real] = CvSkillGroup(group_id=real, label=item.label.strip().rstrip(":"))
    for group in out.skills:
        group.group_id = new_groups.get(group.group_id, group.group_id)
    out.cv_skill_groups = [c for c in labels.values() if any(c.group_id == g.group_id for g in out.skills)]
    used = {e.entry_id for e in out.entries}
    out.cv_entries = [c for c in own.values() if c.entry_id in used]
    return out


def add_local_bullet(entry: EntryDraft, text: str, taken, position: int | None = None) -> BulletDraft:
    bullet = BulletDraft(source_id=bullet_id_for(entry.entry_id, text, taken), text=text, priority=1)
    entry.bullets.insert(len(entry.bullets) if position is None else position, bullet)
    return bullet
