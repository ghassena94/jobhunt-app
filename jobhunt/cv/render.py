"""render_cv — Profile + CV draft → a complete cv.tex.

Header facts (titles, dates, employers, places) and the preamble come from the Profile; only bullet
texts, the summary and the skills order come from the draft, all through `rich_to_tex`. The output
uses only rSection / rSubsection / \\item / \\textbf, like a hand-written cv.tex.
"""
from __future__ import annotations

import re

from ..profile import Profile
from ..richtext import rich_to_tex, tex_escape
from .draft import CvDraft

RULE = "%" + "-" * 70 + "\n"

# What the app translates itself. Entry titles, employers, places and project types stay in the
# Bank's language (D-19); bullet texts and the summary come translated from the AI.
I18N = {
    "en": {
        "sections": {"summary": "Professional Summary", "education": "Education", "work": "Work Experience"},
        "titles": {},        # section and skills titles that are translated; others are kept
        "dates": {},
    },
    "de": {
        "sections": {"summary": "Kurzprofil", "education": "Ausbildung", "work": "Berufserfahrung"},
        "titles": {"AI Projects": "KI-Projekte", "Projects": "Projekte", "Technical Skills": "Technische Kenntnisse",
                   "Skills": "Kenntnisse", "Programming": "Programmierung", "AI / ML": "KI / ML",
                   "AI / Automation": "KI / Automatisierung", "Data / Cloud": "Daten / Cloud", "Data": "Daten",
                   "Business / Product": "Business / Produkt", "Technical": "Technik", "Languages": "Sprachen"},
        "dates": {"Mar": "Mär", "March": "März", "May": "Mai", "Oct": "Okt", "October": "Oktober", "Dec": "Dez",
                  "December": "Dezember", "January": "Januar", "February": "Februar", "June": "Juni", "July": "Juli",
                  "Present": "heute", "present": "heute", "Now": "heute", "now": "heute", "Today": "heute",
                  "today": "heute", "Since": "seit", "since": "seit"},
    },
}
_IS_DATE = re.compile(r"\b(?:19|20)\d\d\b")
_DATE_WORD = re.compile(r"[A-Za-z]+")


def _dates(text: str, i18n: dict) -> str:
    """Month names and "Present" of a date range in the CV's language; anything else is left alone."""
    if not i18n["dates"] or not _IS_DATE.search(text):
        return text
    return _DATE_WORD.sub(lambda m: i18n["dates"].get(m.group(0), m.group(0)), text)


def _section(title: str, body: str) -> str:
    return f"{RULE}\\begin{{rSection}}{{{rich_to_tex(title)}}}\n{body}\\end{{rSection}}\n\n"


def render_cv(profile: Profile, draft: CvDraft) -> str:
    i18n = I18N.get(draft.language, I18N["en"])
    preamble = profile.preamble
    if draft.language == "de":
        preamble = preamble.replace("[english]{babel}", "[ngerman]{babel}")

    def title(text: str) -> str:
        return i18n["titles"].get(text, text)

    def entries_block(entries) -> str:
        out = []
        for entry, bullets in entries:
            header = "".join(f"{{{rich_to_tex(v)}}}" for v in
                             (entry.title, _dates(entry.right, i18n), entry.line2_left, entry.line2_right))
            items = "".join(f"\\item {rich_to_tex(b.text)}\n" for b in bullets)
            out.append(f"\\begin{{rSubsection}}{header}\n{items}\\end{{rSubsection}}\n")
        return "\n" + "\n".join(out) + "\n"

    drafted = []                                   # (Entry, bullets) for entries the draft includes
    for entry_draft in draft.entries:
        entry = profile.entry(entry_draft.entry_id)
        if entry is not None and entry_draft.bullets:
            drafted.append((entry, entry_draft.bullets))

    parts = [preamble, "\n", _section(i18n["sections"]["summary"], rich_to_tex(draft.summary) + "\n")]
    for kind in ("education", "work"):
        chosen = [(e, b) for e, b in drafted if e.section == kind]
        if chosen:
            parts.append(_section(i18n["sections"][kind], entries_block(chosen)))
    project_titles = list(dict.fromkeys(e.section_title for e, _ in drafted if e.section == "projects"))
    for section_title in project_titles:
        chosen = [(e, b) for e, b in drafted if e.section == "projects" and e.section_title == section_title]
        parts.append(_section(title(section_title), entries_block(chosen)))

    lines = []
    for group_draft in draft.skills:
        group = profile.group(group_draft.group_id)
        if group is not None and group_draft.items:
            items = ", ".join(tex_escape(i) for i in group_draft.items)
            lines.append(f"\\textbf{{{tex_escape(title(group.label))}:}} {items}")
    if lines:
        parts.append(_section(title(profile.skills_title), " \\\\\n".join(lines) + "\n"))
    parts.append("\\end{document}\n")
    return "".join(parts)
