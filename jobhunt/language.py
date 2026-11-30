"""Language — the one rule for the language of everything written for an application (T63).

A CV, its cover letter, the form answers, the prep sheet and the follow-up of one job are in one
language. `detect` reads the language of a posting once, when it is stored; `resolve` decides, in one
fixed order, what "Auto" means — and every caller that spends an AI request sends the result ("en" or
"de"), never "auto": the AI does not choose.

The order: the EN / DE button → a comment that asks for a language → (on a regenerate) the language of
the version being revised → (for a letter, the answers, the prep sheet and the follow-up, T70) the language
of the CV the job already has → the default of Settings → the posting's language → a German job title when
there is no posting (or its language is not clear) → English.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date as _date

LANGUAGES = ("en", "de")
NAMES = {"en": "English", "de": "German"}

# Function words that are frequent in one language and (almost) absent from the other. Left out on
# purpose: in, an, was, so, also, war, hat, will, am, man, bin, hier, all, fast, gift — words of both.
_DE = frozenset("""der die das den dem des und oder ist sind nicht mit für von wir sie du ein eine einen einem einer
eines auf im zu zum zur sich als auch bei werden wird unser unsere unserem unseren unserer dich dir dein deine deinen
deinem deiner wie sowie über durch nach aus dass ihr ihre ihren ihrem ihnen uns bist hast haben kannst können bieten
suchen sehr gute guten erste ersten bereits während innerhalb eines oder aber wenn dann noch nur mehr diese dieser
dieses diesem unterstützt arbeitest bringst mitbringst""".split())
_EN = frozenset("""the and of to is are not with for from we you your our a on that this these those as at by be will
have has it its their they or an if then than who what which about into within during while can could would should
looking join work working support build help skills experience team role are were been being more most very
strong good""".split())
_WORD = re.compile(r"[^\W\d_]+")
MIN_HITS = 8            # fewer function words than this: too little text to say
MARGIN = 1.5            # the winner has this many times the hits of the other language
MIN_SHARE = 0.18        # … and its function words are at least this share of all words (French text has neither)

# A job title is too short for function words: German by the words German titles are made of.
_DE_TITLE = re.compile(
    r"werkstudent|praktik|studentische|mitarbeiter|entwickl|abschlussarbeit|im\s+bereich|\bfür\b|\bund\b|\bim\b|"
    r"\(\s*[mwd]\s*/\s*[mwd]\s*/\s*[mwd]\s*\)|\b[mwd]\s*/\s*[mwd]\s*/\s*[mwd]\b|[äöüß]|ung\b|tät\b|schaft\b",
    re.IGNORECASE)
_EN_PARITY = re.compile(r"\(\s*[mf]\s*/\s*[mf]\s*/\s*[dx]\s*\)|\b(?:all\s+genders|f\s*/\s*m\s*/\s*[dx])\b", re.IGNORECASE)

# A comment *asks* for a language when it names it as the language of the text — not when it merely
# mentions one ("my German level", "German market").
_THING = r"(?:cv|resume|résumé|version|letter|cover\s+letter|answers?|text|e-?mail|mail|lebenslauf|anschreiben|bewerbung|antworten|fassung)"
_NAME_OF = {"de": r"(?:deutsch|german)", "en": r"(?:englisch|english)"}
# "German CV", "letter in German", "to German", "ins Deutsche": the language of the text
_ASKS = {code: re.compile(rf"\b{name}e?[rsnm]?\s+{_THING}\b|\b{_THING}\s+(?:auf|in)\s+{name}\b|\bto\s+{name}\b|"
                          rf"\bins\s+{name}e\b", re.IGNORECASE) for code, name in _NAME_OF.items()}
# "in German", "auf Deutsch" alone — a request only where nothing follows that it describes ("in German
# universities", "in English-speaking teams") and the clause does not speak about what the candidate can do
# ("fluent in German", "my thesis was written in English") — independent review 3
_BARE = {code: re.compile(rf"\b(?:auf|in)\s+{name}\b(?![-/])(?!\s+(?!please\b|pls\b|plz\b|thanks\b|thx\b|danke\b|bitte\b|and\b|und\b|but\b|aber\b|with\b|mit\b|"
                          rf"schreiben\b|verfassen\b|formulieren\b|halten\b|not\b|nicht\b|instead\b|for\b|für\b|only\b|nur\b|too\b|"
                          rf"auch\b|as\b|wie\b|because\b|weil\b|da\b|so\b|,)[^\W\d_])", re.IGNORECASE)
         for code, name in _NAME_OF.items()}
_ABOUT_ME = re.compile(r"\b(?:fluen\w+|fließend\w*|flüssig\w*|speak\w*|spoke\w*|sprech\w*|spreche|spricht|studied|stud(?:y|ies)|"
                       r"studier\w*|thesis|abschlussarbeit|kommunizier\w*|communicat\w+|level|niveau|\w*kenntnisse|skills|taught|"
                       r"worked|gearbeitet|[abc][12]|native|muttersprach\w*|proficien\w+|certificate|zertifikat\w*)\b", re.IGNORECASE)
# A language that is refused (T128): "dont write it in german", "skip the German version", "not German", "instead of
# German". With two languages, refusing one asks for the other — unless the clause speaks about a skill or the posting.
_NO = (r"(?:not|nicht|no|kein\w*|never|nie|don'?t|doesn'?t|won'?t|do\s+not|skip|avoid|without|ohne|instead\s+of|rather\s+than|"
       r"anything\s+but|statt|anstatt|anstelle\s+von)")
# The refusal must govern the language itself: between it and the language only the words of the request ("dont
# write it in german", "I do not want a German CV") — not "ohne Foto auf Deutsch", "don't forget to write it in
# German", "no reason not to …", "why not in German?" (review 15).
_BETWEEN = (r"(?:(?:write|make|want|have|use|send|do|put|get|need|translate|switch|it|this|that|the|a|an|my|cv|resume|letter|me|to|"
            r"into|please|bitte|schreib\w*|mach\w*|es|den|das|die|der|einen?|will|möchte|haben)\s+){0,5}")
_NOT = re.compile(rf"(?<!reason\s)(?<!why\s)(?<!warum\s)\b{_NO}\s+{_BETWEEN}$", re.IGNORECASE)
_NO_REFUSAL = re.compile(r"\b(?:why|warum|wieso|reason|grund|forget|hesitate|problem|vergiss|zögere)\b", re.IGNORECASE)
_REFUSED = {code: re.compile(rf"(?<!\bam\s)(?<!\bis\s)(?<!\bwas\s)(?<!\bare\s)(?<!\bwere\s)(?<!'m\s)(?<!\bbin\s)(?<!\bist\s)(?<!\bwar\s)"
                             rf"\b{_NO}\s+(?:(?:in|auf|a|an|the|den|die|das|eine?n?)\s+){{0,2}}{name}e?[rsnm]?\b(?:\s+{_THING}\b)?(?![-/])"
                             rf"(?!\s+(?!please\b|pls\b|bitte\b|but\b|aber\b|and\b|und\b|instead\b|use\b|make\b|write\b)[^\W\d_])", re.IGNORECASE)
            for code, name in _NAME_OF.items()}
_ABOUT_IT = re.compile(r"\b(?:posting|job\s+ad|ad|company|team|role|they|website|interview|anzeige|firma|stelle)\s+(?:is|are|was|were|ist|sind|war)\b",
                       re.IGNORECASE)


# More ways to say it (T120, the independent tester's list): "make it English", "English please", "bitte Deutsch",
# "translate it into German", "use German", "language: German", and the name alone. Never after a possessive ("my
# German, please") and never where a noun follows that the language describes ("use German keywords").
_ITEM = rf"(?:it|this|that|everything|all|es|alles|das|(?:the|this|my|den|das|die|der)\s+{_THING})"
_PLEASE = r"(?![-/])(?!\s+(?!please\b|pls\b|plz\b|bitte\b|instead\b|now\b)[^\W\d_])"          # nothing follows that the language describes
_MORE = {code: re.compile(
    rf"\b(?:make|turn|keep|want|need|mach\w*|halte)\s+{_ITEM}\s+(?:(?:in|to|into|auf)\s+)?{name}e?[rsnm]?\b{_PLEASE}|"
    rf"^\W*{name}e?[rsnm]?\s*,?\s*(?:please|pls|plz|bitte)\W*$|"                   # the whole clause: "English, please"
    rf"^\W*(?:please|bitte)\s+{name}e?[rsnm]?\W*$|"
    rf"\b(?:into|ins)\s+{name}e?[rsnm]?\b{_PLEASE}|"
    rf"\b{_THING}\s+(?:should|must|shall|has\s+to|needs\s+to)\s+be\s+(?:in\s+)?{name}e?[rsnm]?\b{_PLEASE}|"         # "the CV should be English"
    rf"\b(?:use|prefer|bevorzuge|nimm)\s+{name}e?[rsnm]?\b{_PLEASE}|"
    # "write English", "dont do german" — never what somebody can do ("I can write German", "we do German reports")
    # only as an instruction: the first words of the clause, or after "please" / "don't" (review 16)
    rf"(?:^\W*|(?<=\bplease\s)|(?<=\bbitte\s)|(?<=\bdont\s)|(?<=\bdon't\s)|(?<=\bdo\snot\s))(?:write|do|schreib\w*)\s+(?:(?:it|this|es)\s+)?{name}e?[rsnm]?\b{_PLEASE}|"
    rf"(?<![\w-])(?:language|sprache)\s*(?:[:=–-]|should\s+be|shall\s+be|must\s+be|is|soll\s+\w+\s+sein|ist|to)?\s*{name}e?[rsnm]?\b{_PLEASE}(?!\s*,)|"
    rf"^\W*{name}\W*$", re.IGNORECASE) for code, name in _NAME_OF.items()}
_ANY = r"(?:deutsch|german|englisch|english)e?[rsnm]?"
# a language that is talked about, not asked for: "the working language is English", "programming language"
_OF_SOMETHING = re.compile(r"\b(?:working|team|posting|job|course|programming|office|company|native|first|second|foreign|spoken)\s+language\b|"
                           r"\b\w+sprache\b|\blanguages\b|\bsprachen\b", re.IGNORECASE)
_PAIR = rf"({_ANY})\s*(?:or|oder|and|und|/|&)\s*({_ANY})"
_EITHER = re.compile(rf"\b(?:in|auf|to|into)\s+{_PAIR}\b|\b(?:make|write|mach\w*|schreib\w*)\s+{_ITEM}\s+(?:(?:in|auf)\s+)?{_PAIR}\b|"
                     rf"^\W*{_PAIR}\W*$", re.IGNORECASE)


def _matches(code: str, piece: str) -> tuple[bool, bool]:
    """(the piece asks for the language, it names it as a request but refuses it: "dont write it in german")."""
    found = [m for m in _ASKS[code].finditer(piece)]
    if not _ABOUT_ME.search(piece):
        found += [m for m in _BARE[code].finditer(piece)]
        other = _NAME_OF["en" if code == "de" else "de"]
        if not _OF_SOMETHING.search(piece) and not re.search(rf"\b{other}", piece, re.IGNORECASE):
            found += [m for m in _MORE[code].finditer(piece.strip())]
    refused = [bool(_NOT.search(piece[:m.start()])) and not _NO_REFUSAL.search(piece[:m.start()]) for m in found]
    return any(not no for no in refused), any(refused)


def _reads(clause: str) -> tuple[set[str], set[str]]:
    """(the languages a clause asks for, the ones it refuses). "make it English, not German": English, German."""
    about = _ABOUT_ME.search(clause) or _ABOUT_IT.search(clause)
    asked, refused, clean = set(), set(), clause
    for code in LANGUAGES:
        hit = _REFUSED[code].search(clause)
        if hit and not _NO_REFUSAL.search(clause[:hit.start()]):
            clean = _REFUSED[code].sub(" ", clean)
            if not about:
                refused.add(code)
    for piece in re.split(r",\s*(?:but|aber)\b", clean):          # "English please, but keep German job titles"
        for code in LANGUAGES:
            yes, no = _matches(code, piece)
            if yes:
                asked.add(code)
            elif no and not about:
                refused.add(code)
    return asked, refused


def _asks_for(code: str, clause: str) -> bool:
    return code in _reads(clause)[0]


# What is conceded about the posting or the company says nothing about the text to write: "… even though the posting
# is German", "Although the company is German, …" (T137) — the concession runs to the next comma or the clause's end.
_SUBJECT_OF = r"(?:posting|job\s+ad|ad|advert|job|role|company|team|anzeige|stellenanzeige|stelle|firma|ausschreibung)"
_CONCEDED = re.compile(rf"\b(?:even\s+though|even\s+if|although|though|whereas|despite|obwohl|auch\s+wenn|obgleich|trotz)\b"
                       # … to the thing conceded and what is said of it ("the posting is German", "die Anzeige englisch ist") —
                       # the request may follow without a comma (review 16); else to the next comma or the clause's end
                       rf"(?:[^,]*?\b{_SUBJECT_OF}\b(?:\s+(?:is|are|was|ist|war)\s+(?:in\s+|auf\s+)?{_ANY}\b|\s+{_ANY}\s+(?:ist|war)\b)?\s*,?|[^,]*,?)",
                       re.IGNORECASE)
# "<language> posting, but …": the posting described, then the request
_DESCRIBED = re.compile(rf"\b{_ANY}\s+(?:posting|job\s+ad|ad|company|anzeige|stelle|firma)\b\s*,?(?:\s*(?:but|aber)\b)?", re.IGNORECASE)
# The buttons' own names for the languages, only where nothing else can be meant: alone ("EN please", "in DE", "write
# it in EN"), or before the thing ("EN version") — never a country ("I moved to DE", "Kunden in DE")
_CODE_ALONE = re.compile(rf"^\W*(?:(?:please|pls|bitte)\s+)?(?:(?:write|make|do|schreib\w*|mach\w*)\s+)?(?:(?:it|this|es|(?:the\s+|my\s+)?{_THING})\s+)?"
                         r"(?:(?:in|auf|to|into)\s+)?(en|de)(?:\s*,?\s*(?:please|pls|plz|bitte))?\W*$", re.IGNORECASE)
_CODE_NAMED = re.compile(rf"\b(EN|DE)\s+(?=(?i:{_THING})\b)")


def _spelled_out(clause: str) -> str:
    """A clause with "EN" / "DE" written as the language's name, where the two letters stand for it."""
    name = lambda code: "English" if code.casefold() == "en" else "German"
    alone = _CODE_ALONE.match(clause)
    if alone and (alone.group(1).isupper() or len(clause.split()) <= 2):       # "en" / "de bitte"; in a longer clause only "EN"
        return f"{name(alone.group(1))} please"
    return _CODE_NAMED.sub(lambda m: name(m.group(1)) + " ", clause)


def _clauses(comment: str | None) -> list[str]:
    said = re.sub(rf"\b({_ANY})\s*\?\s*(?:no|nope|nein|nah|nö)\b", r"not \1", comment or "", flags=re.IGNORECASE)    # "German? no, English"
    clauses = [_spelled_out(_DESCRIBED.sub(" ", _CONCEDED.sub(" ", c)).strip()) for c in re.split(r"[.;!?\n]+", said)]
    return [c for c in clauses if c.strip()]


_TALKS_OF_LANGUAGE = re.compile(r"\b(?:language|sprache|translate[ds]?|übersetz\w*)\b", re.IGNORECASE)


def language_ish(comment: str | None, language: str) -> str | None:
    """The part of a comment that talks about the language of the text although the app reads no request in it — or
    None. "german is fine" on an English CV, "change language", "bitte übersetzen": nothing the app may guess, and
    nothing it may pass over in silence either (T137) — a CV run lists it as "not done". Not what speaks of the
    candidate ("my German skills") or of languages as a subject ("programming languages"), and not a language the
    text is in anyway."""
    if asked_in_comment(comment) or unclear_request(comment):
        return None
    other = _NAME_OF["en" if language == "de" else "de"]
    # the other language named as the language of something — not as a description of a noun ("the german market")
    named = re.compile(rf"\b{other}e?[rsnm]?\b(?=\W*$|\s+(?:is|would|could|should|please|pls|bitte|too|also|as|fine|ok|okay|instead|ist|wäre|geht|auch)\b)",
                       re.IGNORECASE)
    for clause in re.split(r"[.;!?\n]+", comment or ""):
        if _ABOUT_ME.search(clause) or _OF_SOMETHING.search(clause) or re.search(r"\b(?:i|we|ich|wir)\b", clause, re.IGNORECASE):
            continue                                        # what the candidate does or did: a fact, not a request
        if _TALKS_OF_LANGUAGE.search(clause) or named.search(clause):
            return clause.strip()
    return None


def _code(name: str) -> str:
    return "de" if name.casefold().startswith(("deutsch", "german")) else "en"


def unclear_request(comment: str | None) -> str | None:
    """The part of a comment that asks for a language without saying which one — it names both ("in English or
    German", "German version. English version") — or None. Such a comment decides nothing (`asked_in_comment` is
    None); a CV run says so in its "not done" box."""
    clauses = _clauses(comment)
    for clause in clauses:
        both = _EITHER.search(clause.strip())
        names = [g for g in (both.groups() if both else ()) if g]
        if len(names) == 2 and _code(names[0]) != _code(names[1]) and not _ABOUT_ME.search(clause) and not _OF_SOMETHING.search(clause) \
                and not any(_REFUSED[code].search(clause) for code in LANGUAGES):
            return clause.strip()
    asking = [clause.strip() for clause in clauses if _reads(clause)[0]]
    if len({code for clause in clauses for code in _reads(clause)[0]}) == 2:
        return ". ".join(asking)
    return None


def detect(text: str | None) -> str | None:
    """"de" or "en" when the text is clearly one of them, else None (too short, mixed, another language).
    Counts function words; tool names and English job titles in a German posting do not matter."""
    words = [w.casefold() for w in _WORD.findall(text or "")]
    german = sum(w in _DE for w in words)
    english = sum(w in _EN for w in words)
    best, other, language = (german, english, "de") if german >= english else (english, german, "en")
    if best < MIN_HITS or best < MARGIN * other or best < MIN_SHARE * len(words):
        return None
    return language


# ---- du or Sie (T160) -----------------------------------------------------------------------------------------
# lower case, or with a capital as German postings write it ("Du", "Dein") — not "DU", not "du-Kultur", "Dir.", "per du"
_DU = re.compile(r"(?<!per\s)(?<![\w-])(?:[dD]u|[dD]ich|[dD]ir|[dD]ein(?:e[mnrs]?)?|[eE]uch|[eE]uer|[eE]ure[mnrs]?)(?![\w.-]|\s+Pont)")
# a heading of a formal posting: "Ihre Aufgaben", "Ihr Profil" — formal also at the start of a line
_SIE_HEADING = re.compile(r"\bIhr(?:e|en|em|er)?\s+(?:Aufgaben|Profil|Vorteile|Benefits|Qualifikation\w*|Bewerbung|Kontakt|Ansprech\w+|Verantwortung\w*)\b")
# "Sie" / "Ihr" with a capital inside a sentence is the formal address; at its start it may be "they" / "her"
_SIE = re.compile(r"(?<![.!?:•\-–—]\s)(?<!^)(?<!\n)\b(?:Sie|Ihnen|Ihre[mnrs]?|Ihr)\b")
MIN_ADDRESS_HITS = 2


def form_of_address(text: str | None) -> str | None:
    """How a German posting speaks to its reader: "du" or "sie" when it clearly does one (at least two such words
    and twice as many as of the other), else None — also for English text, which has no such choice."""
    text = text or ""
    du = len(_DU.findall(text))
    sie = len({m.start() for pattern in (_SIE, _SIE_HEADING) for m in pattern.finditer(text)})
    if du >= MIN_ADDRESS_HITS and du >= 2 * sie:
        return "du"
    if sie >= MIN_ADDRESS_HITS and sie >= 2 * du:
        return "sie"
    return None


# T181: one form of address per document. A German text that is written in "du" has no "Sie / Ihnen / Ihr" (with a
# capital, inside a sentence — at its start "Sie" may be "she" and "Ihr" is the plural of "du"), one in "Sie" no "du".
_IHNEN = re.compile(r"\bIhnen\b")


def address_mix(text: str | None, expected: str) -> list[str]:
    """The words of `text` that speak in the other form of address than `expected` ("du" | "sie"), in their order."""
    text = text or ""
    if expected == "du":
        hits = {m.start(): m.group() for pattern in (_SIE, _IHNEN) for m in pattern.finditer(text)}
        return [hits[at] for at in sorted(hits)]
    return [m.group() for m in _DU.finditer(text)]


# ---- dates (T181) ---------------------------------------------------------------------------------------------
MONTH_NAMES = {"en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                      "November", "December"),
               "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                      "November", "Dezember")}
_ISO_DAY = re.compile(r"(?<![\w/.=?&#-])(20\d\d)-(\d\d)-(\d\d)(?![\w/-]|\.\d)")


def natural_dates(text: str, language: str) -> str:
    """A day written as a machine writes it ("2026-12-03") the way the language does: "3. Dezember 2026" in German,
    "3 December 2026" in English — at print time, like `percent_style`. What is no day of the calendar, or part of
    a link or a longer number, is left alone."""
    def written(m: re.Match) -> str:
        year, month, day = (int(g) for g in m.groups())
        try:
            _date(year, month, day)
        except ValueError:                                     # 2026-02-31: no day of the calendar
            return m.group()
        name = MONTH_NAMES["de" if language == "de" else "en"][month - 1]
        return f"{day}. {name} {year}" if language == "de" else f"{day} {name} {year}"
    return _ISO_DAY.sub(written, text or "")


# ---- per cent (T162) ------------------------------------------------------------------------------------------
_PERCENT = re.compile(r"(?<=\d)[ \u00a0\u202f]*%(?!\w)")        # not "100%ig", not the "%20" of a link


def percent_style(text: str, language: str) -> str:
    """A number's per cent sign as the language writes it: "50 %" in German (DIN 5008), "50%" in English — so that a
    CV and its letter do not write it two ways. Only the space between a number and its sign changes."""
    return _PERCENT.sub(" %" if language == "de" else "%", text or "")


def title_language(title: str | None) -> str | None:
    """"de" when a job title is German by its words ("Werkstudent (m/w/d) Datenqualität"), else None —
    an English-looking title says nothing ("Working Student" is used in German ads too)."""
    title = title or ""
    if _EN_PARITY.search(title) and not re.search(r"werkstudent|praktik|[äöüß]", title, re.IGNORECASE):
        return None
    return "de" if _DE_TITLE.search(title) else None


def asked_in_comment(comment: str | None) -> str | None:
    """The language a comment or feedback asks for; None when it asks for none or for both (`unclear_request`).
    A language that is only refused ("dont write it in german") asks for the other one."""
    if unclear_request(comment):
        return None
    asked, refused = set(), set()
    for clause in _clauses(comment):
        yes, no = _reads(clause)
        asked |= yes
        refused |= no
    if len(asked) == 1:
        return None if asked == refused else next(iter(asked))
    if not asked and len(refused) == 1:
        return "en" if refused == {"de"} else "de"
    return None


@dataclass(frozen=True)
class Resolved:
    language: str           # "en" | "de"
    reason: str             # chosen | comment | previous | cv | default | posting | title | unknown | fallback


def resolve(asked: str = "auto", *, comment: str = "", default: str = "auto", posting_language: str | None = None,
            has_posting: bool | None = None, title: str = "", previous: str | None = None,
            cv_language: str | None = None) -> Resolved:
    """What `asked` ("auto" | "en" | "de") means for this job. `default`: Settings ("auto" = same as the
    posting); `posting_language`: what `detect` stored; `has_posting`: there is a posting text (defaults to
    "its language is known"); `previous`: the language of the CV version a regenerate revises;
    `cv_language`: the language of the job's newest CV — given for the documents that go out with it
    (letter, answers, prep, follow-up), never for a CV run."""
    if asked in LANGUAGES:
        return Resolved(asked, "chosen")
    wanted = asked_in_comment(comment)
    if wanted:
        return Resolved(wanted, "comment")
    if previous in LANGUAGES:
        return Resolved(previous, "previous")
    if cv_language in LANGUAGES:                # T70: the letter is sent with this CV — one application, one language
        return Resolved(cv_language, "cv")
    if default in LANGUAGES:
        return Resolved(default, "default")
    if posting_language in LANGUAGES:
        return Resolved(posting_language, "posting")
    if title_language(title):                   # no posting, or one too short (or too mixed) to tell
        return Resolved("de", "title")
    return Resolved("en", "unknown" if has_posting else "fallback")


def describe(resolved: Resolved) -> str:
    """The sentence the user reads before generating: "German — the posting is German"."""
    name = NAMES[resolved.language]
    why = {
        "chosen": "you chose it",
        "comment": "your comment asks for it",
        "previous": "like the version you are revising",
        "cv": "like your CV for this job",
        "default": "your default in Settings",
        "posting": f"the posting is {name}",
        "title": "the job title is German (no posting text, or too little to tell)",
        "unknown": "the posting's language is not clear (too little text, or neither German nor English)",
        "fallback": "no posting text yet",
    }[resolved.reason]
    return f"{name} — {why}"


def view(resolved: Resolved) -> dict:
    return {"language": resolved.language, "reason": resolved.reason, "text": describe(resolved)}


def for_lead(lead: dict, posting: dict | None, default: str, asked: str = "auto", *, comment: str = "",
             previous: str | None = None, cv_language: str | None = None) -> Resolved:
    """`resolve` for a stored lead and its stored posting — the one call every route and run makes."""
    return resolve(asked, comment=comment, default=default, posting_language=(posting or {}).get("language"),
                   has_posting=bool(posting), title=lead.get("title") or "", previous=previous, cv_language=cv_language)


def choices(lead: dict, posting: dict | None, default: str, cv_language: str | None = None) -> dict:
    """What the lead detail carries: the posting's language, the default, and what each button gives — for a
    CV (`choices`) and for the documents that follow the job's CV when it has one (`documents`, T70)."""
    return {"posting": (posting or {}).get("language"), "default": default, "cv": cv_language if cv_language in LANGUAGES else None,
            "choices": {asked: view(for_lead(lead, posting, default, asked)) for asked in ("auto", *LANGUAGES)},
            "documents": {asked: view(for_lead(lead, posting, default, asked, cv_language=cv_language))
                          for asked in ("auto", *LANGUAGES)}}
