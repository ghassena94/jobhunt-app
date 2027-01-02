"""Editing a CV version by hand — pure: a draft and one edit in, the edited draft and a sentence out.

Every edit is the user's own decision about their CV, so nothing is checked against the Bank: any bullet, entry or
section may go, any text may be rewritten, an entry or a bullet may be added (it gets an id of this CV, `cv.local`).
`RunService.edit` renders and stores the result as a new version; no AI request, the Bank is not written."""
from __future__ import annotations

import re

from ..profile import Profile, split_items
from .draft import BulletDraft, CvDraft, CvEntry, CvSkillGroup, EntryDraft, SkillGroupDraft
from .plaintext import plain
from .local import bullet_id_for, entry_id_for
from .render import printed_group, untranslated

MAX_TEXT = 600                  # of a bullet or a heading field typed by hand
MAX_SUMMARY_TEXT = 1500
MAX_SKILL_LABEL = 60
OPS = ("delete_bullet", "delete_entry", "delete_section", "edit_bullet", "edit_summary", "rename_entry", "add_bullet",
       "add_entry", "move_bullet", "move_entry", "edit_skills", "add_skills", "delete_skills", "move_skills")
HEADER = ("title", "right", "line2_left", "line2_right")
PROJECTS = "projects:"          # a section key: "summary" | "skills" | "education" | "work" | "projects:<section title>"


class EditRefused(ValueError):
    """This edit can not be made on this CV version."""


def _line(text, limit: int = MAX_TEXT) -> str:
    """One line of rich text as the user typed it: no line breaks, no stray spaces."""
    out = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(out) > limit:
        raise EditRefused(f"That is too long for the CV — at most {limit} characters.")
    return out


def _short(text: str, limit: int = 90) -> str:
    text = " ".join(plain(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + " …"


def section_key(entry) -> str:
    return PROJECTS + entry.section_title if entry.section == "projects" else entry.section


def apply_edit(draft: CvDraft, profile: Profile, op: dict) -> tuple[CvDraft, str]:
    """(the draft after the edit, what was done — a sentence for `outcome.applied`). `profile` is the one of this
    CV (`Profile.with_cv`). The input is not modified. Raises EditRefused."""
    out = draft.model_copy(deep=True)
    kind = op.get("op")
    title_of = lambda entry_id: getattr(profile.entry(entry_id), "title", entry_id)

    def find_entry(entry_id) -> EntryDraft:
        found = next((e for e in out.entries if e.entry_id == entry_id), None)
        if found is None or profile.entry(found.entry_id) is None:
            raise EditRefused("This CV version does not have this entry.")
        return found

    def find_bullet(bullet_id) -> tuple[EntryDraft, int]:
        for entry_draft in out.entries:
            for i, bullet in enumerate(entry_draft.bullets):
                if bullet.source_id == bullet_id:
                    return entry_draft, i
        raise EditRefused("This CV version does not have this bullet.")

    def find_group(group_id) -> int:
        found = next((i for i, g in enumerate(out.skills) if g.group_id == group_id), None)
        if found is None or profile.group(group_id) is None:
            raise EditRefused("This CV version does not have this skill group.")
        return found

    def skill_texts() -> tuple[str, list[str]]:
        """(label, items) as typed: plain text — the skills section has no bold words of its own."""
        label = _line(op.get("title"), MAX_SKILL_LABEL).replace("**", "").rstrip(": ")
        items = list(dict.fromkeys(split_items(_line(op.get("text")).replace("**", ""))))
        if not label:
            raise EditRefused("A skill group needs a name.")
        if not items:
            raise EditRefused("A skill group needs at least one skill — delete the group instead.")
        return label, items

    def drop_entries(gone: set[str]) -> None:
        out.entries = [e for e in out.entries if e.entry_id not in gone]
        out.cv_entries = [c for c in out.cv_entries if c.entry_id not in gone]

    if kind == "delete_bullet":
        entry_draft, i = find_bullet(op.get("bullet_id"))
        removed = entry_draft.bullets.pop(i)
        note = f"Removed the bullet “{_short(removed.text)}” ({title_of(entry_draft.entry_id)}) — no AI request."
        if not entry_draft.bullets and profile.entry(entry_draft.entry_id).section == "projects":
            drop_entries({entry_draft.entry_id})                # a project is its bullets: without one it is not printed
            note = f"Removed “{title_of(entry_draft.entry_id)}” from this CV with its last bullet — no AI request."
        return out, note
    if kind == "delete_entry":
        entry_draft = find_entry(op.get("entry_id"))
        entry = profile.entry(entry_draft.entry_id)
        drop_entries({entry.id})
        return out, (f"Removed “{entry.title}” from this CV — " + ("" if entry.origin == "cv" else "it stays in your bullet bank; ")
                     + "no AI request.")
    if kind == "delete_section":
        key = op.get("section") or ""
        if key == "summary" and out.summary:
            out.summary = ""
            return out, "Removed the summary from this CV — no AI request."
        if key == "skills" and out.skills:
            out.skills, out.cv_skill_groups = [], []
            return out, "Removed the skills section from this CV — no AI request."
        gone = {e.entry_id for e in out.entries if (entry := profile.entry(e.entry_id)) is not None and section_key(entry) == key}
        if not gone:
            raise EditRefused("This CV version does not have this section.")
        drop_entries(gone)
        return out, (f"Removed the section “{key.removeprefix(PROJECTS).title() if not key.startswith(PROJECTS) else key.removeprefix(PROJECTS)}” "
                     f"({len(gone)} entr{'y' if len(gone) == 1 else 'ies'}) from this CV — no AI request.")
    if kind == "edit_bullet":
        entry_draft, i = find_bullet(op.get("bullet_id"))
        text = _line(op.get("text"))
        if not text:
            raise EditRefused("A bullet needs a text — delete it instead.")
        if text == entry_draft.bullets[i].text:
            raise EditRefused("Nothing would change.")
        entry_draft.bullets[i] = entry_draft.bullets[i].model_copy(update={"text": text})
        return out, f"You rewrote a bullet of {title_of(entry_draft.entry_id)}: “{_short(text)}” — no AI request."
    if kind == "edit_summary":
        text = _line(op.get("text"), MAX_SUMMARY_TEXT)
        if text == out.summary:
            raise EditRefused("Nothing would change.")
        out.summary = text
        return out, "You rewrote the summary — no AI request." if text else "Removed the summary from this CV — no AI request."
    if kind == "rename_entry":
        entry_draft = find_entry(op.get("entry_id"))
        entry = profile.entry(entry_draft.entry_id)
        now = {f: getattr(entry, f) for f in HEADER}
        new = {f: _line(op[f]) if op.get(f) is not None else now[f] for f in HEADER}
        if not new["title"]:
            raise EditRefused("An entry needs a title.")
        if new == now:
            raise EditRefused("Nothing would change.")
        out.cv_entries = [c for c in out.cv_entries if c.entry_id != entry.id] + [
            CvEntry(entry_id=entry.id, section=entry.section, section_title=entry.section_title, **new)]
        return out, f"The heading of “{entry.title}” reads “{new['title']}” in this CV — no AI request."
    if kind == "add_bullet":
        entry_draft = find_entry(op.get("entry_id"))
        text = _line(op.get("text"))
        if not text:
            raise EditRefused("Write the bullet first.")
        taken = set(profile.bullets) | {b.source_id for e in out.entries for b in e.bullets}
        entry_draft.bullets.append(BulletDraft(source_id=bullet_id_for(entry_draft.entry_id, text, taken), text=text, priority=1))
        return out, f"You added a bullet to {title_of(entry_draft.entry_id)}: “{_short(text)}” — in this CV only; no AI request."
    if kind == "add_entry":
        section = op.get("section")
        header = {f: _line(op.get(f)) for f in HEADER}
        if section not in ("education", "work", "projects") or not header["title"]:
            raise EditRefused("A new entry needs a section and a title.")
        section_title = _line(op.get("section_title"), 80) if section == "projects" else ""
        bullets = [t for t in (_line(b) for b in (op.get("bullets") or [])) if t]
        if section == "projects" and not bullets:
            raise EditRefused("A project needs at least one bullet.")
        new_id = entry_id_for(header["title"], {e.id for e in profile.entries} | {e.entry_id for e in out.entries})
        made = EntryDraft(entry_id=new_id, bullets=[])
        for text in bullets:
            made.bullets.append(BulletDraft(source_id=bullet_id_for(new_id, text, {b.source_id for b in made.bullets}), text=text, priority=1))
        peers = [i for i, e in enumerate(out.entries) if (other := profile.entry(e.entry_id)) is not None and other.section == section
                 and (section != "projects" or not section_title or other.section_title == section_title)]
        out.entries.insert(peers[-1] + 1 if peers else len(out.entries), made)
        out.cv_entries.append(CvEntry(entry_id=new_id, section=section, section_title=section_title, **header))
        return out, f"You added the entry “{header['title']}” — in this CV only; no AI request."
    if kind == "move_bullet":
        entry_draft, i = find_bullet(op.get("bullet_id"))
        j = i - 1 if op.get("direction") == "up" else i + 1
        if op.get("direction") not in ("up", "down") or not 0 <= j < len(entry_draft.bullets):
            raise EditRefused("This bullet can not move further.")
        entry_draft.bullets[i], entry_draft.bullets[j] = entry_draft.bullets[j], entry_draft.bullets[i]
        return out, f"You moved a bullet of {title_of(entry_draft.entry_id)} {op['direction']} — no AI request."
    if kind == "move_entry":
        entry_draft = find_entry(op.get("entry_id"))
        key = section_key(profile.entry(entry_draft.entry_id))
        peers = [i for i, e in enumerate(out.entries) if (other := profile.entry(e.entry_id)) is not None and section_key(other) == key]
        at = peers.index(out.entries.index(entry_draft))
        to = at - 1 if op.get("direction") == "up" else at + 1
        if op.get("direction") not in ("up", "down") or not 0 <= to < len(peers):
            raise EditRefused("This entry can not move further in its section.")
        i, j = peers[at], peers[to]
        out.entries[i], out.entries[j] = out.entries[j], out.entries[i]
        return out, f"You moved “{title_of(entry_draft.entry_id)}” {op['direction']} — no AI request."
    if kind == "edit_skills":
        i = find_group(op.get("group_id"))
        group, before = profile.group(out.skills[i].group_id), out.skills[i].items
        label, items = skill_texts()
        # the form shows what is printed ("Sprachen: Arabisch (Muttersprache)"): what was not touched stays as stored
        shown_label, shown_items = printed_group(group, before, out.language)
        stored = dict(zip(shown_items, before))
        items = [stored.get(item, item) for item in items]
        label = group.label if label == shown_label else untranslated(label, out.language)
        if label == group.label and items == before:
            raise EditRefused("Nothing would change.")
        out.skills[i].items = items
        if label != group.label:
            out.cv_skill_groups = [c for c in out.cv_skill_groups if c.group_id != group.id] + [CvSkillGroup(group_id=group.id, label=label)]
            return out, f"You changed the skill group “{group.label}” — it is called “{label}” in this CV; no AI request."
        return out, f"You changed the skills under “{label}” — in this CV only; no AI request."
    if kind == "add_skills":
        label, items = skill_texts()
        label = untranslated(label, out.language)
        new_id = entry_id_for(label, {g.id for g in profile.skill_groups} | {g.group_id for g in out.skills})
        out.skills.append(SkillGroupDraft(group_id=new_id, items=items))
        out.cv_skill_groups.append(CvSkillGroup(group_id=new_id, label=label))
        return out, f"You added the skill group “{label}” — in this CV only; no AI request."
    if kind == "delete_skills":
        gone = out.skills.pop(find_group(op.get("group_id"))).group_id
        out.cv_skill_groups = [c for c in out.cv_skill_groups if c.group_id != gone]
        return out, f"Removed the skill group “{profile.group(gone).label}” from this CV — no AI request."
    if kind == "move_skills":
        i = find_group(op.get("group_id"))
        j = i - 1 if op.get("direction") == "up" else i + 1
        if op.get("direction") not in ("up", "down") or not 0 <= j < len(out.skills):
            raise EditRefused("This skill group can not move further.")
        out.skills[i], out.skills[j] = out.skills[j], out.skills[i]
        return out, f"You moved the skill group “{profile.group(out.skills[j].group_id).label}” {op['direction']} — no AI request."
    raise EditRefused("This edit is not known.")
