"""render_cv — Profile + CV draft → a complete cv.tex.

Header facts (titles, dates, employers, places) and the preamble come from the Profile; only bullet
texts, the summary and the skills order come from the draft, all through `rich_to_tex`. The output
uses only rSection / rSubsection / \\item / \\textbf, like a hand-written cv.tex.
"""
from __future__ import annotations

import re

from ..profile import HEADER_ONLY, Profile
from ..richtext import rich_to_tex, tex_escape
from ..language import percent_style
from .draft import CvDraft
from .layout import FIXED_TITLES, Layout, apply_header

RULE = "%" + "-" * 70 + "\n"

# ATS: tectonic stores an fi / fl / ff ligature as ONE sign (U+FB0x) in the PDF's text, so a strict keyword
# search does not find "workflows" in "workﬂows". Under XeTeX (tectonic) an unbreakable zero-width space between
# f and a following f, i or l keeps the letters apart; pdfLaTeX (Overleaf's default) does not know the primitive
# and skips the line. Glue, not a kern: after an explicit kern TeX gives up hyphenating the word before it, and
# a long German word then sticks out of the margin (seen in a real run).
NO_LIGATURES = ("\\ifdefined\\XeTeXinterchartoks\\XeTeXinterchartokenstate=1 "
                "\\newXeTeXintercharclass\\jobhuntf \\newXeTeXintercharclass\\jobhuntl "
                "\\XeTeXcharclass`\\f=\\jobhuntf \\XeTeXcharclass`\\i=\\jobhuntl \\XeTeXcharclass`\\l=\\jobhuntl "
                "\\XeTeXinterchartoks\\jobhuntf\\jobhuntf={\\nobreak\\hskip0pt\\relax}"
                "\\XeTeXinterchartoks\\jobhuntf\\jobhuntl={\\nobreak\\hskip0pt\\relax}\\fi\n")
_BEGIN = "\\begin{document}"

# What the app translates itself. Entry titles, employers, places and project types stay in the
# Bank's language; bullet texts and the summary come translated from the AI.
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
                   "Business / Product": "Business / Produkt", "Technical": "Technik", "Languages": "Sprachen",
                   # what a section is often renamed to — a title that is not listed is printed as it was typed
                   "Professional Summary": "Kurzprofil", "Summary": "Kurzprofil", "Profile": "Profil",
                   "Education": "Ausbildung", "Work Experience": "Berufserfahrung",
                   "Professional Experience": "Berufserfahrung", "Experience": "Erfahrung",
                   "Selected Projects": "Ausgewählte Projekte", "Personal Projects": "Eigene Projekte",
                   "Research Projects": "Forschungsprojekte", "Data Projects": "Datenprojekte",
                   "Software Projects": "Softwareprojekte", "Thesis": "Abschlussarbeit", "Research": "Forschung"},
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


def untranslated(title: str, language: str) -> str:
    """The title or skill label behind the one a CV of `language` prints ("Projekte" → "Projects"), so that what the
    user types in a German CV is still right when the CV is switched to English; any other text as it is."""
    return next((en for en, own in I18N.get(language, I18N["en"])["titles"].items() if own == title), title)


def item_tex(text: str) -> str:
    """One bullet as a line of cv.tex. `\\item` reads a "[" that follows it as its optional argument — the
    text up to "]" would replace the bullet sign — so a bullet that starts with one gets a
    thin space in front: it ends the search for the argument and is read back as a plain space."""
    tex = rich_to_tex(text)
    return "\\item " + ("\\," if tex.lstrip().startswith("[") else "") + tex


def _section(title: str, body: str) -> str:
    return f"{RULE}\\begin{{rSection}}{{{rich_to_tex(title)}}}\n{body}\\end{{rSection}}\n\n"


def document_preamble(preamble: str, language: str, extra: str = "") -> str:
    """The Base CV's preamble (class, fonts, the name and address header) for a document in `language`:
    German hyphenation for a German one, no ligature signs in the PDF text, and `extra` — lines of the
    app — last before the document begins. The CV and the cover letter both start with it."""
    if language == "de":
        preamble = preamble.replace("[english]{babel}", "[ngerman]{babel}")
    if _BEGIN not in preamble:
        return preamble
    at = preamble.rindex(_BEGIN)
    added = "" if NO_LIGATURES in preamble else \
        "% ATS: no fi/fl/ff ligature signs in the PDF text (XeTeX / tectonic only)\n" + NO_LIGATURES
    return preamble[:at] + added + extra + preamble[at:]


class _Printed:
    """What the app itself writes into a CV of one language: section titles, skill-group labels, the words of
    a date range, the names of languages. `render_cv` prints with it and `printed_text` reads with it, so
    the Keywords tab and the page can not disagree. `layout`: the section titles the user
    renamed — a rename is of the English title and is translated like any title."""

    def __init__(self, language: str, layout: Layout | None = None):
        self.i18n = I18N.get(language, I18N["en"])
        self.language = language
        self.renamed = (layout or Layout()).section_titles

    def section(self, kind: str) -> str:
        renamed = self.renamed.get(FIXED_TITLES[kind])
        return self.title(renamed) if renamed else self.i18n["sections"][kind]

    def section_title(self, text: str) -> str:
        """The printed title of a project section or of the skills section."""
        return self.title(self.renamed.get(text, text))

    def text(self, text: str) -> str:
        """A bullet or the summary as it is printed: per cent the way the CV's language writes it."""
        return percent_style(text, self.language)

    def title(self, text: str) -> str:
        return self.i18n["titles"].get(text, text)

    def date(self, text: str) -> str:
        return _dates(text, self.i18n)

    def skill_items(self, group, items: list[str]) -> list[str]:
        return [_language_item(i, self.i18n.get("languages", {})) for i in items] if group.id == "languages" else list(items)


def _drafted(profile: Profile, draft: CvDraft) -> list:
    """(Entry, bullets) for the entries the draft includes, in its order. An entry of the Base CV that has no
    bullet anywhere (a degree with nothing under it) is a header only: there is nothing to choose,
    so it is printed whatever the draft says, at its place in the Bank's order."""
    out = []
    for entry_draft in draft.entries:
        entry = profile.entry(entry_draft.entry_id)
        # A degree or a job the draft lists without a bullet is a heading; a project without one is not printed
        if entry is not None and (entry_draft.bullets or entry.section != "projects"):
            out.append((entry, entry_draft.bullets))
    order = {e.id: i for i, e in enumerate(profile.entries)}
    for base_entry in profile.base_draft.entries:
        entry = profile.entry(base_entry.entry_id)
        if entry is None or entry.bullets or any(e.id == entry.id for e, _ in out):
            continue
        later = next((i for i, (e, _) in enumerate(out) if e.section == entry.section and e.section_title == entry.section_title
                      and order[e.id] > order[entry.id]), None)
        out.insert(len(out) if later is None else later, (entry, []))
    return out


def _sections(drafted: list, printed: _Printed) -> list[tuple[str, list]]:
    """(printed section title, its entries): education, work, then each project section of the Bank."""
    out = []
    for kind in ("education", "work"):
        chosen = [(e, b) for e, b in drafted if e.section == kind]
        if chosen:
            out.append((printed.section(kind), chosen))
    for section_title in dict.fromkeys(e.section_title for e, _ in drafted if e.section == "projects"):
        out.append((printed.section_title(section_title),
                    [(e, b) for e, b in drafted if e.section == "projects" and e.section_title == section_title]))
    return out


def _skills(profile: Profile, draft: CvDraft, printed: _Printed) -> list[tuple[str, list[str]]]:
    """(printed label, printed items) of every skill group the draft has."""
    out = []
    for group_draft in draft.skills:
        group = profile.group(group_draft.group_id)
        if group is not None and group_draft.items:
            out.append((printed.title(group.label), printed.skill_items(group, group_draft.items)))
    return out


def printed_sections(profile: Profile, draft: CvDraft, layout: Layout | None = None) -> list[tuple[str, list]]:
    """(printed section title, [(Entry, its bullets of the draft)]) as `render_cv` prints them, in the page's order —
    what "Edit this CV" shows."""
    return _sections(_drafted(profile, draft), _Printed(draft.language, layout))


def printed_titles(profile: Profile, language: str, layout: Layout | None = None) -> dict[str, str]:
    """The titles of the summary and of the skills section as the page prints them."""
    printed = _Printed(language, layout)
    return {"summary": printed.section("summary"), "skills": printed.section_title(profile.skills_title)}


def printed_group(group, items: list[str], language: str) -> tuple[str, list[str]]:
    """(label, items) of one skill group as the page prints them."""
    printed = _Printed(language)
    return printed.title(group.label), printed.skill_items(group, items)


def render_cv(profile: Profile, draft: CvDraft, layout: Layout | None = None) -> str:
    """`layout`: the name, contact data and link texts of the header and the section titles the user changed."""
    printed = _Printed(draft.language, layout)
    preamble = apply_header(document_preamble(profile.preamble, draft.language), layout)

    def entries_block(entries) -> str:
        out = []
        for entry, bullets in entries:
            header = "".join(f"{{{rich_to_tex(v)}}}" for v in
                             (entry.title, printed.date(entry.right), entry.line2_left, entry.line2_right))
            items = "".join(f"{item_tex(printed.text(b.text))}\n" for b in bullets) or HEADER_ONLY + "\n"
            out.append(f"\\begin{{rSubsection}}{header}\n{items}\\end{{rSubsection}}\n")
        return "\n" + "\n".join(out) + "\n"

    parts = [preamble, "\n"]
    if draft.summary.strip():                                  # A CV may be without its summary
        parts.append(_section(printed.section("summary"), rich_to_tex(printed.text(draft.summary)) + "\n"))
    for title, chosen in _sections(_drafted(profile, draft), printed):
        parts.append(_section(title, entries_block(chosen)))
    lines = [f"\\textbf{{{tex_escape(label)}:}} {', '.join(tex_escape(i) for i in items)}"
             for label, items in _skills(profile, draft, printed)]
    if lines:
        parts.append(_section(printed.section_title(profile.skills_title), " \\\\\n".join(lines) + "\n"))
    parts.append("\\end{document}\n")
    return "".join(parts)


def printed_text(profile: Profile, draft: CvDraft, layout: Layout | None = None) -> list[str]:
    """Every piece of text `render_cv` puts on the page for this draft, in the page's order and the CV's
    language (rich text, `**bold**` kept): section titles, entry headers, bullets, skill labels and items.
    What reads the CV without the PDF — keyword coverage — reads this."""
    printed = _Printed(draft.language, layout)
    out = [printed.section("summary"), printed.text(draft.summary)] if draft.summary.strip() else []
    for title, chosen in _sections(_drafted(profile, draft), printed):
        out.append(title)
        for entry, bullets in chosen:
            out += [entry.title, printed.date(entry.right), entry.line2_left, entry.line2_right, *(printed.text(b.text) for b in bullets)]
    skills = _skills(profile, draft, printed)
    if skills:
        out.append(printed.section_title(profile.skills_title))
        for label, items in skills:
            out += [label, *items]
    return [piece for piece in out if piece]
