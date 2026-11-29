"""German ↔ English posting keywords (T58) — a small fixed table for the owner's domain.

Most of the owner's postings are German and the Bank is English: "Automatisierung" is not a word form
of "automation" (T53 stops there), it is a translation. `match(keyword, wordset)` first asks for the
keyword as it stands (`WordSet.match`: exact / form), then for one of its translations.

Used by keyword coverage and the ATS check only. It can make a keyword count as *there in the other
language* — never a claim allowed: the fact-guard does not import this module (a test pins that).
Deterministic: a table, T53's stems, no model, no network.
"""
from __future__ import annotations

from itertools import product

from .words import WordSet, german_stem, keyword_words, tokens

# German term → what an English CV says for it, the most usual first. One word or a fixed phrase; a
# German compound that is not listed is tried by its two parts ("Datenqualität" → Daten + Qualität).
PAIRS: tuple[tuple[str, tuple[str, ...]], ...] = (
    # AI, data
    ("KI", ("AI",)),
    ("Künstliche Intelligenz", ("artificial intelligence", "AI")),
    ("Maschinelles Lernen", ("machine learning", "ML")),
    ("Sprachmodelle", ("LLM", "language models")),
    ("Agenten", ("agents",)),
    ("Daten", ("data",)),
    ("Datenanalyse", ("data analysis", "data analytics", "analytics")),
    ("Datenauswertung", ("data analysis", "data analytics")),
    ("Datenbank", ("database",)),
    ("Datenverarbeitung", ("data processing",)),
    ("Datenvisualisierung", ("data visualization", "data visualisation")),
    ("Datenvalidierung", ("data validation",)),
    ("Datenschutz", ("data protection", "privacy")),
    ("Stammdaten", ("master data",)),
    ("Kennzahlen", ("KPIs", "metrics")),
    ("Berichtswesen", ("reporting",)),
    ("Auswertung", ("analysis", "reporting")),
    ("Analyse", ("analysis", "analytics")),
    ("Statistik", ("statistics",)),
    # processes, business
    ("Automatisierung", ("automation",)),
    ("Prozess", ("process",)),
    ("Geschäftsprozesse", ("business processes",)),
    ("Prozessmanagement", ("process management",)),
    ("Prozessoptimierung", ("process optimization", "process optimisation", "process improvement")),
    ("Optimierung", ("optimization", "optimisation", "improvement")),
    ("Arbeitsabläufe", ("workflows",)),
    ("Abläufe", ("workflows", "processes")),
    ("Digitalisierung", ("digitalization", "digitalisation", "digital transformation")),
    ("Wirtschaftsinformatik", ("information systems", "business informatics")),
    ("Informatik", ("computer science",)),
    ("Betriebswirtschaft", ("business administration",)),
    ("Projektmanagement", ("project management",)),
    ("Produktmanagement", ("product management",)),
    ("Anforderungen", ("requirements",)),
    ("Anforderungsmanagement", ("requirements engineering", "requirements management")),
    ("Anforderungsanalyse", ("requirements analysis", "requirements engineering")),
    ("Vertrieb", ("sales",)),
    ("Personalwesen", ("HR", "human resources")),
    ("Finanzen", ("finance",)),
    ("Buchhaltung", ("accounting",)),
    ("Warenwirtschaft", ("ERP",)),
    ("Kundenbetreuung", ("customer support", "customer success")),
    ("Kundensupport", ("customer support",)),
    ("Beratung", ("consulting",)),
    ("Verwaltung", ("administration", "management")),
    ("Management", ("management",)),
    ("Geschäft", ("business",)),
    ("Kunden", ("customers", "clients")),
    ("Produkt", ("product",)),
    ("Projekt", ("project",)),
    ("Qualität", ("quality",)),
    ("Qualitätssicherung", ("quality assurance", "QA")),
    # software
    ("Entwicklung", ("development", "engineering")),
    ("Softwareentwicklung", ("software development", "software engineering")),
    ("Webentwicklung", ("web development",)),
    ("Programmierung", ("programming",)),
    ("Schnittstelle", ("API", "interface")),
    ("Anwendungen", ("applications",)),
    ("Lösungen", ("solutions",)),
    ("Systeme", ("systems",)),
    ("Verteilte Systeme", ("distributed systems",)),
    ("Systemintegration", ("system integration", "integrations")),
    ("Benutzeroberfläche", ("user interface", "UI")),
    ("Nutzererfahrung", ("user experience", "UX")),
    ("Fehlerbehebung", ("bug fixing", "debugging", "troubleshooting")),
    ("Fehleranalyse", ("debugging", "troubleshooting")),
    ("Tests", ("testing", "tests")),
    ("Testautomatisierung", ("test automation",)),
    ("Bereitstellung", ("deployment",)),
    ("Betrieb", ("operations",)),
    ("Wartung", ("maintenance",)),
    ("Überwachung", ("monitoring",)),
    ("Sicherheit", ("security",)),
    ("Skalierbarkeit", ("scalability",)),
    ("Infrastruktur", ("infrastructure",)),
    ("Skripte", ("scripts", "scripting")),
    ("Dokumentation", ("documentation",)),
    ("Unterstützung", ("support",)),
    # how people work, languages
    ("Zusammenarbeit", ("collaboration",)),
    ("Kommunikation", ("communication",)),
    ("Teamarbeit", ("teamwork",)),
    ("Werkstudent", ("working student",)),
    ("Deutsch", ("German",)),
    ("Englisch", ("English",)),
)
MAX_PHRASES = 12                        # translations tried for one keyword
_LINKS = ("", "s", "es", "n", "en")     # what German puts between the parts of a compound
_MIN_PART = 4


def _key(phrase: str) -> tuple[str, ...]:
    """A phrase as it is looked up: its words, without their endings (T53's stem), in order."""
    return tuple(german_stem(word) for token in tokens(phrase) for word in token.casefold().split("-") if word)


def _index() -> tuple[dict[tuple[str, ...], tuple[str, ...]], dict[tuple[str, ...], tuple[str, ...]]]:
    to_english: dict[tuple[str, ...], tuple[str, ...]] = {}
    to_german: dict[tuple[str, ...], list[str]] = {}
    for german, english in PAIRS:
        to_english[_key(german)] = tuple(e.casefold() for e in english)
        for phrase in english:
            found = to_german.setdefault(_key(phrase), [])
            if german.casefold() not in found:
                found.append(german.casefold())
    return to_english, {key: tuple(value) for key, value in to_german.items()}


_TO_ENGLISH, _TO_GERMAN = _index()


def _word(stem: str) -> tuple[str, ...]:
    """Translations of one word (by its stem), either way; a compound by its two parts."""
    found = _TO_ENGLISH.get((stem,), ()) + _TO_GERMAN.get((stem,), ())
    if found or len(stem) < 2 * _MIN_PART:
        return found
    for cut in range(_MIN_PART, len(stem) - _MIN_PART + 1):
        left = _TO_ENGLISH.get((german_stem(stem[:cut]),)) or _TO_ENGLISH.get((stem[:cut],))
        if not left:
            continue
        for link in _LINKS:
            rest = stem[cut:]
            if not rest.startswith(link) or len(rest) - len(link) < _MIN_PART:
                continue
            right = _TO_ENGLISH.get((rest[len(link):],)) or _TO_ENGLISH.get((german_stem(rest[len(link):]),))
            if right:
                return tuple(f"{a} {b}" for a, b in product(left[:2], right[:2]))
    return ()


def translations(keyword: str) -> list[str]:
    """The phrases of the other language that say what `keyword` says, the most usual first; [] when
    the table does not know it. Lower case. "KI-Agenten" → ["ai agents"]: word by word when the whole
    is not listed — a word without a translation stays as it is, at least one must have one."""
    key = _key(keyword)
    if not key:
        return []
    whole = _TO_ENGLISH.get(key, ()) + _TO_GERMAN.get(key, ())
    out = list(whole)
    if len(key) == 1:
        out += [p for p in _word(key[0]) if p not in out]
    elif not whole:
        plain = [word for token in tokens(keyword) for word in token.casefold().split("-") if word]
        options = [_word(stem) for stem in key]
        if any(options):
            choices = [opts[:3] or (word,) for opts, word in zip(options, plain)]
            out += [" ".join(combo) for combo in product(*choices)]
    return list(dict.fromkeys(out))[:MAX_PHRASES]


def match(keyword: str, words: WordSet) -> tuple[str | None, str | None]:
    """How `keyword` is in a text: ("exact", None) / ("form", None) as `WordSet.match` says, else
    ("translation", phrase) with the phrase of the other language that is there, else (None, None). A phrase
    of two or more words is "there" only where its words stand together (`WordSet.has_phrase`): "process" in one
    bullet and "management" in another is not "process management"."""
    how = words.match(keyword_words(keyword))
    if how:
        return how, None
    for phrase in translations(keyword):
        if words.has_phrase(phrase):               # two words: next to each other, in that order (T65)
            return "translation", phrase
    return None, None
