"""CV draft — the structured content the AI returns (never LaTeX). Field limits are enforced in
code (`normalise`), not in the JSON schema."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ..words import same_point


class BulletDraft(BaseModel):
    source_id: str          # the Bank bullet this text is a (re)wording of
    text: str               # rich text
    priority: int           # 1 = must keep … 5 = drop first


class EntryDraft(BaseModel):
    entry_id: str
    bullets: list[BulletDraft]


class SkillGroupDraft(BaseModel):
    group_id: str
    items: list[str]


class CvDraft(BaseModel):
    language: Literal["en", "de"]
    summary: str
    entries: list[EntryDraft]
    skills: list[SkillGroupDraft]
    rationale: str


class Finding(BaseModel):
    """One result of `normalise` (rule "structure") or of the fact-guard."""

    rule: str
    severity: Literal["error", "warning"]
    where: str                      # "summary" | a bullet source_id | an entry id | "skills:<group>" | "entries"
    excerpt: str
    message: str
    action: Literal["flagged", "repaired", "reverted", "removed"] = "flagged"


MAX_SUMMARY = 700
MAX_BULLET = 300


def source_text(profile, source_id: str) -> str:
    """The user's own wording of a bullet: the Base CV's if the bullet is in it, else the Bank's."""
    for entry in profile.base_draft.entries:
        for bullet in entry.bullets:
            if bullet.source_id == source_id:
                return bullet.text
    return profile.bullets[source_id].text


def _one_per_point(bullets: list[BulletDraft], profile) -> tuple[list[BulletDraft], list[BulletDraft]]:
    """(kept, removed): of the bullets of one entry that make the same point — by their wording in the
    draft or by their Bank wording (a bullet and its alternative) — only the best-ranked stays: the
    lowest `priority` number, then the earlier one. The order of the kept bullets is unchanged."""
    kept: list[int] = []
    for i in sorted(range(len(bullets)), key=lambda i: (bullets[i].priority, i)):
        mine, my_source = bullets[i].text, profile.bullets[bullets[i].source_id].text
        if not any(same_point(mine, bullets[k].text) or same_point(my_source, profile.bullets[bullets[k].source_id].text)
                   for k in kept):
            kept.append(i)
    return ([b for i, b in enumerate(bullets) if i in kept], [b for i, b in enumerate(bullets) if i not in kept])


def normalise(draft: CvDraft, profile) -> tuple[CvDraft, list[Finding]]:
    """Make the draft structurally legal, deterministically. Every fix is one `structure` Finding.
    The input is not modified."""
    findings: list[Finding] = []

    def note(where: str, excerpt: str, message: str, action: str) -> None:
        findings.append(Finding(rule="structure", severity="warning", where=where, excerpt=excerpt[:120],
                                message=message, action=action))

    base_entries = {e.entry_id: e for e in profile.base_draft.entries}
    seen_sources: set[str] = set()
    kept: dict[str, list[BulletDraft]] = {}
    for entry_draft in draft.entries:
        entry = profile.entry(entry_draft.entry_id)
        if entry is None:
            note(entry_draft.entry_id, entry_draft.entry_id, "Entry is not in your bullet bank — removed.", "removed")
            continue
        bullets = kept.setdefault(entry.id, [])
        for bullet in entry_draft.bullets:
            source = profile.bullets.get(bullet.source_id)
            if source is None:
                note(bullet.source_id, bullet.text, "Bullet does not come from your bullet bank — removed.", "removed")
            elif source.entry_id != entry.id:
                note(bullet.source_id, bullet.text, "Bullet belongs to a different entry — removed.", "removed")
            elif bullet.source_id in seen_sources:
                note(bullet.source_id, bullet.text, "Bank bullet used twice — the second one was removed.", "removed")
            else:
                seen_sources.add(bullet.source_id)
                text, priority = bullet.text.strip(), min(5, max(1, bullet.priority))
                if not text or len(text) > MAX_BULLET:
                    note(bullet.source_id, text, "Bullet text was empty or too long — your own wording is used.",
                         "reverted")
                    text = source_text(profile, bullet.source_id)
                if priority != bullet.priority:
                    note(bullet.source_id, str(bullet.priority), "Priority was outside 1–5.", "repaired")
                bullets.append(BulletDraft(source_id=bullet.source_id, text=text, priority=priority))
    for entry_id, bullets in kept.items():
        kept[entry_id], doubles = _one_per_point(bullets, profile)
        for bullet in doubles:
            seen_sources.discard(bullet.source_id)
            note(bullet.source_id, bullet.text, "Says the same as another bullet of this entry — only the "
                 "better-ranked one was kept.", "removed")

    entries: list[EntryDraft] = []
    for entry in profile.entries:                              # Profile order
        bullets = kept.get(entry.id)
        required = entry.section in ("education", "work")
        if bullets:
            entries.append(EntryDraft(entry_id=entry.id, bullets=bullets))
        elif required and (entry.id in base_entries or bullets is not None):
            # Education and every employer of the Base CV are always in the CV.
            if entry.id in base_entries:
                restored = [b.model_copy() for b in base_entries[entry.id].bullets if b.source_id not in seen_sources]
            else:
                restored = [BulletDraft(source_id=b.id, text=b.text, priority=3) for b in entry.bullets[:1]]
            seen_sources.update(b.source_id for b in restored)
            entries.append(EntryDraft(entry_id=entry.id, bullets=restored))
            note(entry.id, entry.title, "Entry was missing or empty — restored from your base CV.", "repaired")
        elif bullets is not None:
            note(entry.id, entry.title, "Project entry had no bullets — removed.", "removed")
    drafted_order = [e.entry_id for e in draft.entries if e.entry_id in kept and any(x.entry_id == e.entry_id for x in entries)]
    final_order = [e.entry_id for e in entries if e.entry_id in drafted_order]
    if list(dict.fromkeys(drafted_order)) != final_order:
        note("entries", "", "Entries were put back into the order of your CV.", "repaired")

    skills: list[SkillGroupDraft] = []
    seen_groups: set[str] = set()
    for group_draft in draft.skills:
        group = profile.group(group_draft.group_id)
        if group is None or group.id in seen_groups:
            note(f"skills:{group_draft.group_id}", group_draft.group_id, "Skill group is not in your bullet bank — removed.",
                 "removed")
            continue
        seen_groups.add(group.id)
        canonical = {item.casefold(): item for item in group.items}
        items: list[str] = []
        for item in group_draft.items:
            real = canonical.get(item.strip().casefold())
            if real is None or real in items:
                note(f"skills:{group.id}", item, "Skill is not in this group of your bullet bank (or listed twice) — removed.",
                     "removed")
            else:
                items.append(real)
        if items:
            skills.append(SkillGroupDraft(group_id=group.id, items=items))
    if not any(g.group_id == "languages" for g in skills) and profile.group("languages") is not None:
        base_languages = next((g.items for g in profile.base_draft.skills if g.group_id == "languages"),
                              profile.group("languages").items)
        skills.append(SkillGroupDraft(group_id="languages", items=list(base_languages)))
        note("skills:languages", "Languages", "The languages line is always kept.", "repaired")

    summary = draft.summary.strip()
    if not summary or len(summary) > MAX_SUMMARY:
        note("summary", summary, "Summary was empty or too long — your base summary is used.", "reverted")
        summary = profile.base_summary

    return CvDraft(language=draft.language, summary=summary, entries=entries, skills=skills,
                   rationale=draft.rationale), findings
