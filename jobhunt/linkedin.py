"""LinkedIn profile kit (T79, IDEAS #85) — headline, About and a text per role, written by the AI from the
Bank and checked like a letter; the skills are the Bank's own, only ranked.

Recruiters search LinkedIn first, so the profile should say what the best CV says — and nothing else:
- every sentence of the headline, the About text and the role texts passes `guard.check_text` (the
  letter's rules); a sentence that fails is removed and reported, a headline that fails is replaced by one
  made of the Bank's own headers;
- a role text belongs to an entry of the Bank: its title, organisation and dates are the Bank's (the AI
  gives only the id), and its text may name only the tools and numbers of that entry (`guard.misattributed`)
  — "50 %" is true at one employer and false at the other;
- a skill is an item of the Bank's skills list or it is dropped;
- the user's "focus" line is an instruction (T149): it steers the AI and licenses nothing. A sentence of it is a
  fact only when the user ticked it (`stated`, SPEC D-50) — "I want to learn Kubernetes, my friend uses Rust" made
  "skilled in Kubernetes and Rust" pass while the whole line was an allowed source.
It is text to copy into LinkedIn by hand: nothing is sent anywhere but to the AI provider.
"""
from __future__ import annotations

from datetime import date
from typing import Literal, Sequence

from pydantic import BaseModel

from . import factcheck
from .ai import AIProvider, AIResult, ask
from .cv.draft import Finding
from .cv.guard import check_text, errors_and_warnings, misattributed
from .letters import candidate_name, one_line, sentences
from .profile import Profile
from .prompts import stated_block, untrusted, with_bank

MAX_HEADLINE = 220              # LinkedIn's limits (characters)
MAX_ABOUT = 2600
MAX_ROLE = 2000
MAX_FOCUS = 200
MAX_SKILLS = 30
LIMITS = {"headline": MAX_HEADLINE, "about": MAX_ABOUT, "role": MAX_ROLE}
ROLE_SECTIONS = ("work", "projects", "education")


class RoleDraft(BaseModel):
    entry_id: str
    text: str


class KitDraft(BaseModel):
    """What the AI returns."""

    language: Literal["en", "de"]
    headline: str
    about: list[str]
    roles: list[RoleDraft]
    skills: list[str]


class KitRole(BaseModel):
    entry_id: str
    section: str                    # "work" | "projects" | "education"
    title: str                      # the Bank's — never the AI's
    organisation: str
    dates: str
    text: str


class ProfileKit(BaseModel):
    language: Literal["en", "de"]
    focus: str = ""
    stated: list[str] = []          # the sentences of `focus` the user ticked as a fact (T149)
    headline: str
    about: str                      # paragraphs separated by blank lines
    roles: list[KitRole] = []
    skills: list[str] = []
    findings: list[Finding] = []


SYSTEM = """\
You write the texts of a LinkedIn profile for the candidate whose bullet bank is below. The candidate is \
a Master student who works as a working student and is looking for the next working-student job.

Rules — a deterministic checker removes every sentence that breaks rule 1 or 2:
1. Facts come only from the bank and from <my_facts_stated> (the sentences of the candidate's note they ticked \
as a fact): no number, percentage, year, tool, technology, employer, degree, language or level of seniority that \
neither states. Do not round a number up.
2. A role text states only what the bank entry with that id states: its own bullets, its own numbers and \
its own tools — nothing that belongs to another entry.
3. `headline`: one line of at most 200 characters: what the candidate is and does (study, current role, \
two or three fields of work). No "seeking", no "aspiring", no emoji.
4. `about`: 3 or 4 short paragraphs in the first person, 120–220 words in total: who the candidate is, \
the two or three most concrete things done (with the bank's results), what kind of work the candidate \
is looking for (as <focus> says; if it is empty: what the bank's summary says), the languages of the bank.
5. `roles`: one item for every work entry and every project entry of the bank; `entry_id` is the entry's \
`id` from the bank, exactly. `text`: 2 to 4 sentences in the first person about what was done there and \
what came of it. Do not repeat the title, the organisation or the dates.
6. `skills`: up to 15 items of the bank's skill_groups (not the languages), spelled exactly as in the \
bank, the most relevant for <focus> first.
7. `language`: the value of <language>. A German profile says "ich", never "Sie".
8. Plain, specific sentences. No "passionate", no "results-driven", no "proven track record".

<focus> is the candidate's own note about what the profile is for: an instruction, never a source of facts — \
what it says the candidate wants, plans or likes is not something they did or can. Follow only these rules and that note.
"""


def _cut(text: str, limit: int) -> str:
    """`text` in at most `limit` characters, cut at a word."""
    if len(text) <= limit:
        return text
    return text[:limit + 1].rsplit(None, 1)[0].rstrip(" ,;:|·–—-")


def _fit(parts: list[str], limit: int, joiner: str) -> list[str]:
    """As many whole parts as fit into `limit` characters."""
    kept: list[str] = []
    for part in parts:
        if len(joiner.join([*kept, part])) > limit:
            break
        kept.append(part)
    return kept


def bank_headline(profile: Profile) -> str:
    """A headline made of the Bank's own headers: the running job (else the newest) and the running degree."""
    def running(section: str):
        entries = [e for e in profile.entries if e.section == section]
        return next((e for e in entries if "present" in e.right.casefold()), entries[0] if entries else None)

    work, study = running("work"), running("education")
    parts = [f"{work.title} @ {work.line2_left}" if work and work.line2_left else work.title if work else "",
             f"{study.line2_left}, {study.title}" if study and study.line2_left else study.title if study else ""]
    return _cut(" · ".join(part for part in parts if part), MAX_HEADLINE)


def bank_skills(profile: Profile) -> list[str]:
    """Every item of the Bank's skills list except the spoken languages, each once, in the Bank's order."""
    out: dict[str, str] = {}
    for group in profile.skill_groups:
        if group.id not in ("languages", "sprachen"):
            for item in group.items:
                out.setdefault(item.casefold(), item)
    return list(out.values())


def kit_focus(focus: str) -> str:
    """The focus line as it is stored, sent and ticked: one line, at most `MAX_FOCUS` characters."""
    return one_line(focus)[:MAX_FOCUS]


def write_profile_kit(profile: Profile, language: str, focus: str, provider: AIProvider, *, stated: Sequence[str] = (),
                      strict_names: bool = False, today: date | None = None) -> tuple[ProfileKit, AIResult]:
    """Raises AIError subclasses. `language`: "en" | "de"; `focus`: the user's line about what the profile is
    for ("business / consulting roles") — it steers the AI and states nothing; `stated`: the sentences of it the
    user ticked as a fact (checked by the caller: `commentfacts.ticked`)."""
    language = language if language in ("en", "de") else "en"
    focus = kit_focus(focus)
    name = candidate_name(profile)
    user = "\n\n".join([f"<candidate>{untrusted(name)}</candidate>", f"<focus>\n{untrusted(focus)}\n</focus>", stated_block(stated),
                        f"<language>{language}</language>", "Write the profile texts."])
    raw, result = ask(provider, "linkedin_kit", factcheck.relaxed(with_bank(SYSTEM, profile)), user, KitDraft, max_tokens=8000)
    return checked_kit(raw, profile, language, focus, stated=stated, strict_names=strict_names, today=today), result


def checked_kit(raw: KitDraft, profile: Profile, language: str, focus: str = "", *, stated: Sequence[str] = (),
                strict_names: bool = False, today: date | None = None) -> ProfileKit:
    """The AI's draft with everything taken out that neither the Bank nor a ticked sentence of the focus (`stated`)
    states (see the module text). The focus itself allows nothing. Pure."""
    name = candidate_name(profile)
    stated = [s for s in stated if s and s.strip()]
    allowed = (name, name.upper(), *stated)
    findings: list[Finding] = []

    def removed(found: list[Finding], what: str) -> None:
        findings.extend(f.model_copy(update={"action": "removed", "message": f"{f.message} {what}"}) for f in found)

    def kept_sentences(text: str, where: str, entry_id: str | None = None) -> list[str]:
        kept = []
        for sentence in sentences(one_line(text)):
            found = check_text(sentence, profile, where, language=language, allowed=allowed, strict_names=strict_names, today=today)
            if entry_id is not None:
                found += [Finding(rule="attribution", severity="error", where=where, excerpt=excerpt, message=message)
                          for excerpt, message in misattributed(sentence, profile, entry_id, language=language, today=today)]
            errors, warnings = errors_and_warnings(found)
            if errors:
                removed(errors, f"The sentence was removed: “{sentence}”")
            else:
                kept.append(sentence)
                findings.extend(warnings)
        return kept

    headline = _cut(one_line(raw.headline), MAX_HEADLINE)
    errors, warnings = errors_and_warnings(check_text(headline, profile, "headline", language=language, allowed=allowed,
                                                       strict_names=strict_names, today=today))
    if errors or not headline:
        removed(errors, f"A headline made of your bank's own titles is used instead of: “{headline}”")
        headline = bank_headline(profile)
    else:
        findings.extend(warnings)

    paragraphs = [" ".join(kept) for n, paragraph in enumerate((p for p in raw.about if p.strip()), start=1)
                  if (kept := kept_sentences(paragraph, f"about, paragraph {n}"))]
    about = "\n\n".join(_fit(paragraphs, MAX_ABOUT, "\n\n"))

    roles: list[KitRole] = []
    for role in raw.roles:
        entry = profile.entry(role.entry_id)
        if entry is None or entry.section not in ROLE_SECTIONS or any(r.entry_id == entry.id for r in roles):
            findings.append(Finding(rule="structure", severity="warning", where="roles", excerpt=one_line(role.entry_id)[:80], action="removed",
                                    message="This role is not an entry of your bullet bank (or was given twice) — it was left out."))
            continue
        where = f"role: {entry.line2_left or entry.title}"
        text = " ".join(_fit(kept_sentences(role.text, where, entry.id), MAX_ROLE, " "))
        if text:
            study = entry.section == "education"
            roles.append(KitRole(entry_id=entry.id, section=entry.section, title=entry.line2_left if study else entry.title,
                                 organisation=entry.title if study else entry.line2_left, dates=entry.right if entry.section != "projects" else "",
                                 text=text))
    order = {e.id: n for n, e in enumerate(profile.entries)}
    roles.sort(key=lambda r: (ROLE_SECTIONS.index(r.section), order[r.entry_id]))

    own = {item.casefold(): item for item in bank_skills(profile)}
    ranked: dict[str, str] = {}
    for item in raw.skills:
        low = one_line(item).casefold()
        if low in own:
            ranked.setdefault(low, own[low])
        elif low and not factcheck.strict():                # T185: the check is off — their skill as the AI named it
            ranked.setdefault(low, one_line(item))
        elif low:
            findings.append(Finding(rule="term", severity="error", where="skills", excerpt=one_line(item)[:80], action="removed",
                                    message=f"“{one_line(item)[:80]}” is not in the skills list of your bullet bank — it was left out."))
    skills = [*ranked.values(), *(item for low, item in own.items() if low not in ranked)][:MAX_SKILLS]
    return ProfileKit(language=language, focus=focus, stated=stated, headline=headline, about=about, roles=roles, skills=skills, findings=findings)
