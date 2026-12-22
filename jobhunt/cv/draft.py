"""CV draft — the structured content the AI returns (never LaTeX). Field limits are enforced in
code (`normalise`), not in the JSON schema."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ..words import content_words, informativeness, same_point
from .layout import LayoutRequest


class BulletDraft(BaseModel):
    source_id: str          # the Bank bullet this text is a (re)wording of
    text: str               # rich text
    priority: int           # 1 = must keep … 5 = drop first


class EntryDraft(BaseModel):
    entry_id: str
    bullets: list[BulletDraft]


class CvEntry(BaseModel):
    """An entry as THIS CV prints it (T200). Either an entry the CV has of its own — its id starts with "cv-"; the AI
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


class ProposedBullet(BaseModel):
    """A fact the candidate stated in the comment, as a bullet for the Bank (T101). `id` is the AI's own handle
    ("new-1"): a bullet of the draft that uses the fact carries it as `source_id`."""

    id: str
    entry_id: str
    text: str


class NotDone(BaseModel):
    """One request of the comment or feedback that the AI did not carry out (T102)."""

    request: str
    reason: str
    how_to_fix: str
    kind: Literal["bank", "layout", "language", "other"] = "other"


# What the AI answers besides the CV's content. `generate_cv` takes these out and acts on them; a stored
# draft, and a draft shown in a prompt, is the content only.
REQUEST_FIELDS = ("layout_requests", "proposed_bank_bullets", "not_done")


class CvDraft(BaseModel):
    language: Literal["en", "de"]
    summary: str
    entries: list[EntryDraft]
    skills: list[SkillGroupDraft]
    rationale: str
    cv_entries: list[CvEntry] = []                      # T200: entries and headings of this CV only — content, stored
    layout_requests: list[LayoutRequest] = []           # T99: link texts and section titles — the app applies them
    proposed_bank_bullets: list[ProposedBullet] = []    # T101: facts of the comment, offered for the Bank
    not_done: list[NotDone] = []                        # T102: what was asked and not done

    def content(self) -> dict:
        """The draft as it is stored and shown in a prompt: the CV's content, without the requests."""
        out = self.model_dump(exclude=set(REQUEST_FIELDS))
        if not out["cv_entries"]:             # a CV with nothing of its own is stored as it always was
            del out["cv_entries"]
        return out


class Finding(BaseModel):
    """One result of `normalise` (rule "structure") or of the fact-guard."""

    rule: str
    severity: Literal["error", "warning"]
    where: str                      # "summary" | a bullet source_id | an entry id | "skills:<group>" | "entries"
    excerpt: str
    message: str
    action: Literal["flagged", "repaired", "reverted", "removed"] = "flagged"
    better: str = ""                # rule "variant": the Bank bullet that says more than the one at `where`


MAX_SUMMARY = 700
MAX_BULLET = 300


def source_text(profile, source_id: str) -> str:
    """The user's own wording of a bullet: the Base CV's if the bullet is in it, else the Bank's."""
    for entry in profile.base_draft.entries:
        for bullet in entry.bullets:
            if bullet.source_id == source_id:
                return bullet.text
    return profile.bullets[source_id].text


# A wording of the same point that the AI did not use replaces the one it used only when it is
# clearly more informative: the AI read the posting, so a small difference is its call.
VARIANT_MARGIN = 2


def _informative(profile, text: str, posting_words) -> int:
    """`informativeness` for this Profile: in a business CV a tool's name counts only when the posting asks for it."""
    return informativeness(text, posting_words, any_name=profile.category != "business")


def _same(profile, a: BulletDraft, b: BulletDraft) -> bool:
    """Do two bullets of a draft make the same point? A marker in the Bank decides (T27); without
    one, their wording in the draft or in the Bank does."""
    declared = profile.declared(a.source_id, b.source_id)
    if declared is not None:
        return declared
    # T101: what the candidate stated in a comment is no "other wording" of a Bank bullet — they asked for it
    # to be added (found in a real run: the stated thesis fact fell out against the thesis bullet). Two
    # statements of the same fact, from two comments, are still one point.
    if (profile.bullets[a.source_id].origin == "comment") != (profile.bullets[b.source_id].origin == "comment"):
        return False
    return same_point(a.text, b.text) or same_point(profile.bullets[a.source_id].text, profile.bullets[b.source_id].text)


def _one_per_point(bullets: list[BulletDraft], profile, posting_words) -> tuple[list[BulletDraft], list[BulletDraft]]:
    """(kept, removed): of the bullets of one entry that make the same point — by their wording in the
    draft or by their Bank wording (a bullet and its alternative) — only the best one stays: the one
    the AI ranked higher (lowest `priority` number), then the more informative one for this posting,
    then the Bank's primary bullet before an alternative, then the earlier one. The order of the kept
    bullets is unchanged."""
    def rank(i: int):
        bullet = bullets[i]
        return (bullet.priority, -_informative(profile, bullet.text, posting_words),
                profile.bullets[bullet.source_id].alternative, i)

    kept: list[int] = []
    for i in sorted(range(len(bullets)), key=rank):
        if not any(_same(profile, bullets[i], bullets[k]) for k in kept):
            kept.append(i)
    return ([b for i, b in enumerate(bullets) if i in kept], [b for i, b in enumerate(bullets) if i not in kept])


def _better_variant(bullet: BulletDraft, others: list[BulletDraft], entry, profile, used: set[str], posting_words,
                    english: bool = True):
    """The Bank bullet of this entry that makes the same point as `bullet`, is not in the CV, and is
    clearly more informative for this posting — or None. A bullet of the Base CV is the user's own
    choice and is never replaced. A German bullet is scored by the (English) Bank wording it comes
    from: its own words can not be compared with the Bank's."""
    if any(b.source_id == bullet.source_id for e in profile.base_draft.entries for b in e.bullets):
        return None
    source = profile.bullets[bullet.source_id].text
    best = None
    for position, candidate in enumerate(entry.bullets):
        if candidate.id in used or not profile.same_point(bullet.source_id, candidate.id):
            continue
        text = source_text(profile, candidate.id)
        if any(_same(profile, BulletDraft(source_id=candidate.id, text=text, priority=3), other) for other in others):
            continue
        key = (-_informative(profile, text, posting_words), candidate.alternative, position)
        if best is None or key < best[0]:
            best = (key, candidate.id, text)
    mine = bullet.text if english else source
    if best is None or -best[0][0] < _informative(profile, mine, posting_words) + VARIANT_MARGIN:
        return None
    return best[1], best[2]


def normalise_free(draft: CvDraft, profile) -> tuple[CvDraft, list[Finding]]:
    """T200 — what the app runs (no fact rules, T190): the draft is taken as the AI wrote it, in its order. Only what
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
    homeless: list[str] = []                  # the user, 15 Dec 2026: a skill is never dropped for its group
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
                   rationale=draft.rationale, cv_entries=[c for c in draft.cv_entries if c.entry_id in present]), findings


def normalise(draft: CvDraft, profile, posting: str = "") -> tuple[CvDraft, list[Finding]]:
    """Make the draft structurally legal, deterministically. Every fix is one `structure` Finding.
    The input is not modified. `posting` (posting text, keywords, job title) only decides which of
    two wordings of the same point is the more informative one. In a German draft a more informative
    Bank wording is not swapped in (the Bank is English): it is named in a `variant` Finding
    (`better` = its id) and `generate_cv` asks the AI for it in German."""
    posting_words = set(content_words(posting))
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
        kept[entry_id], doubles = _one_per_point(bullets, profile, posting_words)
        for bullet in doubles:
            seen_sources.discard(bullet.source_id)
            note(bullet.source_id, bullet.text, "Says the same as another bullet of this entry — only the "
                 "better-ranked one was kept.", "removed")
        english = draft.language == "en"
        singles = kept[entry_id]
        for i, bullet in enumerate(singles):
            # a wording the AI had in the draft and ranked lower stays out: that was its choice
            better = _better_variant(bullet, singles[:i] + singles[i + 1:], profile.entry(entry_id), profile,
                                     seen_sources | {d.source_id for d in doubles}, posting_words, english)
            if better is not None and not english:
                seen_sources.add(better[0])                    # one better wording is offered to one bullet only
                findings.append(Finding(
                    rule="variant", severity="warning", where=bullet.source_id, excerpt=bullet.text[:120],
                    better=better[0], message="Your bank has a more informative wording of this point, in English: "
                    f"“{better[1][:160]}”. Regenerate with feedback to use it."))
            elif better is not None:
                seen_sources.discard(bullet.source_id)
                seen_sources.add(better[0])
                singles[i] = BulletDraft(source_id=better[0], text=better[1], priority=bullet.priority)
                note(bullet.source_id, bullet.text, "Your bank has a more informative wording of this point — "
                     f"it is used instead: “{better[1][:160]}”", "repaired")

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
