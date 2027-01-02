"""CV draft — the structured content the AI returns (never LaTeX). What can not be printed is fixed in code
(`normalise_free`), not in the JSON schema."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from .layout import LayoutRequest


class BulletDraft(BaseModel):
    source_id: str          # the Bank bullet this text is a (re)wording of
    text: str               # rich text
    priority: int           # 1 = must keep … 5 = drop first


class EntryDraft(BaseModel):
    entry_id: str
    bullets: list[BulletDraft]


class CvEntry(BaseModel):
    """An entry as THIS CV prints it. Either an entry the CV has of its own — its id starts with "cv-"; the AI
    made it because the comment asked (a project split in two, a new heading) or the user added it by hand — or the
    heading this CV prints for a Bank entry (the Bank entry's id). It lives in the CV version only: the Bank is not
    written. `section_title` matters for a project: the section it stands in."""

    entry_id: str
    section: Literal["education", "work", "projects"]
    section_title: str
    title: str
    right: str              # beside the title: dates (education, work) or the type line (a project)
    line2_left: str
    line2_right: str


LOCAL_ENTRY = "cv-"         # the id of an entry that only a CV version has
LOCAL_BULLET = "#cv-"       # … and of a bullet that only a CV version has: "<entry id>#cv-<hash>"


def is_local(some_id: str) -> bool:
    return some_id.startswith(LOCAL_ENTRY) or LOCAL_BULLET in some_id


class SkillGroupDraft(BaseModel):
    group_id: str
    items: list[str]


class CvSkillGroup(BaseModel):
    """A skill group as THIS CV prints it: a group the CV has of its own (its id starts with "cv-"), or the label this
    CV prints for a group of the Bank (that group's id). The items are in `CvDraft.skills`; the Bank is not written."""

    group_id: str
    label: str


class ProposedBullet(BaseModel):
    """A fact the candidate stated in the comment, as a bullet for the Bank. `id` is the AI's own handle
    ("new-1"): a bullet of the draft that uses the fact carries it as `source_id`."""

    id: str
    entry_id: str
    text: str


class NotDone(BaseModel):
    """One request of the comment or feedback that the AI did not carry out."""

    request: str
    reason: str
    how_to_fix: str
    kind: Literal["bank", "layout", "language", "other"] = "other"


class ProjectReason(BaseModel):
    """Why a project is in this CV, in one line — for the Past projects list."""

    entry_id: str
    reason: str


class NewProject(BaseModel):
    """The one project the AI added because the Bank's projects fit the job poorly. `entry_id` is the entry of
    `cv_entries` that prints it; `bank_bullets` are its bullets in the language of the bank, for the Bank."""

    entry_id: str
    reason: str
    bank_bullets: list[str] = []
    title: str = ""                 # set by the app when it saved the project to the Bank


# What the AI answers besides the CV's content. `generate_cv` takes these out and acts on them; a stored
# draft, and a draft shown in a prompt, is the content only.
REQUEST_FIELDS = ("layout_requests", "proposed_bank_bullets", "not_done")


class CvDraft(BaseModel):
    language: Literal["en", "de"]
    summary: str
    entries: list[EntryDraft]
    skills: list[SkillGroupDraft]
    rationale: str
    cv_entries: list[CvEntry] = []                      # Entries and headings of this CV only — content, stored
    cv_skill_groups: list[CvSkillGroup] = []            # Skill groups and labels of this CV only — content, stored
    project_reasons: list[ProjectReason] = []           # why each project is in this CV — content, stored
    new_project: NewProject | None = None               # the project the AI added for this job — content, stored
    layout_requests: list[LayoutRequest] = []           # Link texts and section titles — the app applies them
    proposed_bank_bullets: list[ProposedBullet] = []    # Facts of the comment, offered for the Bank
    not_done: list[NotDone] = []                        # What was asked and not done

    def content(self) -> dict:
        """The draft as it is stored and shown in a prompt: the CV's content, without the requests."""
        out = self.model_dump(exclude=set(REQUEST_FIELDS))
        for name in ("cv_entries", "cv_skill_groups", "project_reasons", "new_project"):
            if not out[name]:                 # a CV with nothing of its own is stored as it always was
                del out[name]
        return out


class Finding(BaseModel):
    """A note on a text: what the app did to it ("structure", "language", a removed sentence of a letter), or what to
    read before sending it (a line too wide for the margin, a form of address)."""

    rule: str
    severity: Literal["error", "warning"]
    where: str                      # "summary" | a bullet source_id | an entry id | "skills:<group>" | "entries"
    excerpt: str
    message: str
    action: Literal["flagged", "repaired", "reverted", "removed"] = "flagged"


MAX_BULLET = 300


def source_text(profile, source_id: str) -> str:
    """The user's own wording of a bullet: the Base CV's if the bullet is in it, else the Bank's."""
    for entry in profile.base_draft.entries:
        for bullet in entry.bullets:
            if bullet.source_id == source_id:
                return bullet.text
    return profile.bullets[source_id].text


def normalise_free(draft: CvDraft, profile) -> tuple[CvDraft, list[Finding]]:
    """The draft is taken as the AI wrote it, in its order. Only what
    can not be printed is fixed, each fix one `structure` Finding: an entry the Profile of this CV does not have, a
    bullet without a text or without a home, an id used twice. An education or work entry may stand without a
    bullet (a heading); a project without a bullet is left out. Nothing is restored, reordered or swapped: the
    candidate may have asked for exactly this CV. The input is not modified."""
    findings: list[Finding] = []

    def note(where: str, excerpt: str, message: str) -> None:
        findings.append(Finding(rule="structure", severity="warning", where=where, excerpt=excerpt[:120], message=message,
                                action="removed"))

    entries: list[EntryDraft] = []
    seen: set[str] = set()
    for entry_draft in draft.entries:
        entry = profile.entry(entry_draft.entry_id)
        if entry is None:
            note(entry_draft.entry_id, entry_draft.entry_id, "This entry has no heading — it was left out.")
            continue
        home = next((e for e in entries if e.entry_id == entry.id), None)
        if home is None:
            home = EntryDraft(entry_id=entry.id, bullets=[])
            entries.append(home)
        for bullet in entry_draft.bullets:
            source, text = profile.bullets.get(bullet.source_id), bullet.text.strip()
            if not text:
                note(bullet.source_id, "", "A bullet without a text was left out.")
            elif source is None or source.entry_id != entry.id or bullet.source_id in seen:
                note(bullet.source_id, text, "This bullet could not be placed — it was left out.")
            else:
                seen.add(bullet.source_id)
                home.bullets.append(BulletDraft(source_id=bullet.source_id, text=text, priority=min(5, max(1, bullet.priority))))
    for entry_draft in [e for e in entries if not e.bullets and profile.entry(e.entry_id).section == "projects"]:
        note(entry_draft.entry_id, profile.entry(entry_draft.entry_id).title, "Project entry had no bullets — left out.")
    entries = [e for e in entries if e.bullets or profile.entry(e.entry_id).section != "projects"]
    skills: list[SkillGroupDraft] = []
    homeless: list[str] = []                  # the owner, 15 Dec 2026: a skill is never dropped for its group
    for group_draft in draft.skills:
        items = list(dict.fromkeys(i.strip() for i in group_draft.items if i.strip()))
        same = next((g for g in skills if g.group_id == group_draft.group_id), None)
        if profile.group(group_draft.group_id) is None:
            homeless += items
        elif same is not None:
            same.items += [i for i in items if i not in same.items]
        elif items:
            skills.append(SkillGroupDraft(group_id=group_draft.group_id, items=items))
    homeless = [i for i in dict.fromkeys(homeless) if all(i not in g.items for g in skills)]
    if homeless:
        home = next((g for g in reversed(skills) if g.group_id != "languages"), None)
        if home is None:
            first = next((g for g in profile.skill_groups if g.id != "languages"), None)
            if first is not None:
                home = SkillGroupDraft(group_id=first.id, items=[])
                skills.insert(0, home)
        if home is not None:
            home.items += homeless
            findings.append(Finding(rule="structure", severity="warning", where=f"skills:{home.group_id}",
                                    excerpt=", ".join(homeless)[:120], action="repaired",
                                    message=f"These skills were in a group your CV does not have — they are listed under "
                                            f"“{profile.group(home.group_id).label}”."))
    present = {e.entry_id for e in entries}
    return CvDraft(language=draft.language, summary=draft.summary.strip(), entries=entries, skills=skills,
                   rationale=draft.rationale, cv_entries=[c for c in draft.cv_entries if c.entry_id in present],
                   cv_skill_groups=[c for c in draft.cv_skill_groups if any(c.group_id == g.group_id for g in skills)],
                   project_reasons=[r for r in draft.project_reasons if r.entry_id in present],
                   new_project=draft.new_project if draft.new_project and draft.new_project.entry_id in present else None), findings
