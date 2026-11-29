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

# ATS (T40): tectonic stores an fi / fl / ff ligature as ONE sign (U+FB0x) in the PDF's text, so a strict keyword
# search does not find "workflows" in "workﬂows". Under XeTeX (tectonic) an unbreakable zero-width space between
# f and a following f, i or l keeps the letters apart; pdfLaTeX (Overleaf's default) does not know the primitive
# and skips the line. Glue, not a kern: after an explicit kern TeX gives up hyphenating the word before it, and
# a long German word then sticks out of the margin (seen in a real run, VERIFICATION §7).
NO_LIGATURES = ("\\ifdefined\\XeTeXinterchartoks\\XeTeXinterchartokenstate=1 "
                "\\newXeTeXintercharclass\\jobhuntf \\newXeTeXintercharclass\\jobhuntl "
                "\\XeTeXcharclass`\\f=\\jobhuntf \\XeTeXcharclass`\\i=\\jobhuntl \\XeTeXcharclass`\\l=\\jobhuntl "
                "\\XeTeXinterchartoks\\jobhuntf\\jobhuntf={\\nobreak\\hskip0pt\\relax}"
                "\\XeTeXinterchartoks\\jobhuntf\\jobhuntl={\\nobreak\\hskip0pt\\relax}\\fi\n")
_BEGIN = "\\begin{document}"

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
        # Language names and levels of the languages line (found in a real run: "Sprachen: Arabic
        # (Native), German (C1) …"). A fixed table, not the model: skill items never pass through the AI.
        # Longest phrase first; what is not listed (C1, an unknown language) is printed as it is.
        "languages": {"Arabic": "Arabisch", "German": "Deutsch", "English": "Englisch", "French": "Französisch",
                      "Spanish": "Spanisch", "Italian": "Italienisch", "Portuguese": "Portugiesisch",
                      "Dutch": "Niederländisch", "Turkish": "Türkisch", "Russian": "Russisch", "Polish": "Polnisch",
                      "Chinese": "Chinesisch", "Mandarin": "Mandarin", "Japanese": "Japanisch", "Korean": "Koreanisch",
                      "Hindi": "Hindi", "Ukrainian": "Ukrainisch", "Greek": "Griechisch", "Swedish": "Schwedisch",
                      "Danish": "Dänisch", "Norwegian": "Norwegisch", "Finnish": "Finnisch", "Czech": "Tschechisch",
                      "Hungarian": "Ungarisch", "Romanian": "Rumänisch", "Persian": "Persisch", "Hebrew": "Hebräisch",
                      "Vietnamese": "Vietnamesisch",
                      "Native speaker": "Muttersprache", "Native language": "Muttersprache", "Mother tongue": "Muttersprache",
                      "Native": "Muttersprache", "Bilingual": "zweisprachig", "Fluent": "fließend",
                      "Business fluent": "verhandlungssicher", "Full professional proficiency": "verhandlungssicher",
                      "Professional working proficiency": "fließend", "Professional": "verhandlungssicher",
                      "Proficient": "fließend", "Advanced": "fortgeschritten", "Upper intermediate": "gute Kenntnisse",
                      "Intermediate": "gute Kenntnisse", "Conversational": "gute Kenntnisse",
                      "Basic knowledge": "Grundkenntnisse", "Basics": "Grundkenntnisse", "Basic": "Grundkenntnisse",
                      "Elementary": "Grundkenntnisse", "Beginner": "Grundkenntnisse"},
    },
}
_IS_DATE = re.compile(r"\b(?:19|20)\d\d\b")
_DATE_WORD = re.compile(r"[A-Za-z]+")


def _dates(text: str, i18n: dict) -> str:
    """Month names and "Present" of a date range in the CV's language; anything else is left alone."""
    if not i18n["dates"] or not _IS_DATE.search(text):
        return text
    return _DATE_WORD.sub(lambda m: i18n["dates"].get(m.group(0), m.group(0)), text)


def _language_item(item: str, table: dict) -> str:
    """"Arabic (Native)" → "Arabisch (Muttersprache)", "English (Fluent)" → "Englisch (fließend)".
    Whole words only, in the table's German spelling (nouns with a capital, adjectives without)."""
    if not table:
        return item
    by_key = {k.casefold(): v for k, v in table.items()}
    phrases = "|".join(re.escape(k) for k in sorted(table, key=len, reverse=True))
    return re.sub(rf"(?<![\w-])(?:{phrases})(?![\w-])", lambda m: by_key[m.group(0).casefold()], item,
                  flags=re.IGNORECASE)


def item_tex(text: str) -> str:
    """One bullet as a line of cv.tex. `\\item` reads a "[" that follows it as its optional argument — the
    text up to "]" would replace the bullet sign (review 2) — so a bullet that starts with one gets a
    thin space in front: it ends the search for the argument and is read back as a plain space."""
    tex = rich_to_tex(text)
    return "\\item " + ("\\," if tex.lstrip().startswith("[") else "") + tex


def _section(title: str, body: str) -> str:
    return f"{RULE}\\begin{{rSection}}{{{rich_to_tex(title)}}}\n{body}\\end{{rSection}}\n\n"


def document_preamble(preamble: str, language: str, extra: str = "") -> str:
    """The Base CV's preamble (class, fonts, the name and address header) for a document in `language`:
    German hyphenation for a German one, no ligature signs in the PDF text, and `extra` — lines of the
    app — last before the document begins. The CV and the cover letter (T69) both start with it."""
    if language == "de":
        preamble = preamble.replace("[english]{babel}", "[ngerman]{babel}")
    if _BEGIN not in preamble:
        return preamble
    at = preamble.rindex(_BEGIN)
    added = "" if NO_LIGATURES in preamble else \
        "% ATS: no fi/fl/ff ligature signs in the PDF text (XeTeX / tectonic only)\n" + NO_LIGATURES
    return preamble[:at] + added + extra + preamble[at:]


def render_cv(profile: Profile, draft: CvDraft) -> str:
    i18n = I18N.get(draft.language, I18N["en"])
    preamble = document_preamble(profile.preamble, draft.language)

    def title(text: str) -> str:
        return i18n["titles"].get(text, text)

    def entries_block(entries) -> str:
        out = []
        for entry, bullets in entries:
            header = "".join(f"{{{rich_to_tex(v)}}}" for v in
                             (entry.title, _dates(entry.right, i18n), entry.line2_left, entry.line2_right))
            items = "".join(f"{item_tex(b.text)}\n" for b in bullets)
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
            items = group_draft.items
            if group.id == "languages":
                items = [_language_item(i, i18n.get("languages", {})) for i in items]
            items = ", ".join(tex_escape(i) for i in items)
            lines.append(f"\\textbf{{{tex_escape(title(group.label))}:}} {items}")
    if lines:
        parts.append(_section(title(profile.skills_title), " \\\\\n".join(lines) + "\n"))
    parts.append("\\end{document}\n")
    return "".join(parts)
