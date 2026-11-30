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
_BARE = {code: re.compile(rf"\b(?:auf|in)\s+{name}\b(?![-/])(?!\s+(?!please\b|bitte\b|and\b|und\b|but\b|aber\b|with\b|mit\b|"
                          rf"schreiben\b|verfassen\b|formulieren\b|halten\b|not\b|nicht\b|instead\b|for\b|für\b|only\b|nur\b|too\b|"
                          rf"auch\b|as\b|wie\b|because\b|weil\b|da\b|so\b|,)[^\W\d_])", re.IGNORECASE)
         for code, name in _NAME_OF.items()}
_ABOUT_ME = re.compile(r"\b(?:fluen\w+|fließend\w*|flüssig\w*|speak\w*|spoke\w*|sprech\w*|spreche|spricht|studied|stud(?:y|ies)|"
                       r"studier\w*|thesis|abschlussarbeit|kommunizier\w*|communicat\w+|level|niveau|\w*kenntnisse|skills|taught|"
                       r"worked|gearbeitet|[abc][12]|native|muttersprach\w*|proficien\w+|certificate|zertifikat\w*)\b", re.IGNORECASE)
_NOT = re.compile(r"\b(?:not|nicht|kein\w*|no|never|don't|do\s+not|nie)\b[^,]{0,25}$", re.IGNORECASE)


# More ways to say it (T120, the independent tester's list): "make it English", "English please", "bitte Deutsch",
# "translate it into German", "use German", "language: German", and the name alone. Never after a possessive ("my
# German, please") and never where a noun follows that the language describes ("use German keywords").
_ITEM = rf"(?:it|this|that|everything|all|es|alles|das|(?:the|this|my|den|das|die|der)\s+{_THING})"
_PLEASE = r"(?![-/])(?!\s+(?!please\b|pls\b|bitte\b|instead\b|now\b)[^\W\d_])"          # nothing follows that the language describes
_MORE = {code: re.compile(
    rf"\b(?:make|turn|keep|want|need|mach\w*|halte)\s+{_ITEM}\s+(?:(?:in|to|into|auf)\s+)?{name}e?[rsnm]?\b{_PLEASE}|"
    rf"^\W*{name}e?[rsnm]?\s*,?\s*(?:please|pls|plz|bitte)\W*$|"                   # the whole clause: "English, please"
    rf"^\W*(?:please|bitte)\s+{name}e?[rsnm]?\W*$|"
    rf"\b(?:into|ins)\s+{name}e?[rsnm]?\b{_PLEASE}|"
    rf"\b(?:use|prefer|bevorzuge|nimm)\s+{name}e?[rsnm]?\b{_PLEASE}|"
    rf"(?<![\w-])(?:language|sprache)\s*(?:[:=–-]|should\s+be|shall\s+be|must\s+be|is|soll\s+\w+\s+sein|ist|to)?\s*{name}e?[rsnm]?\b{_PLEASE}(?!\s*,)|"
    rf"^\W*{name}\W*$", re.IGNORECASE) for code, name in _NAME_OF.items()}
_ANY = r"(?:deutsch|german|englisch|english)e?[rsnm]?"
# a language that is talked about, not asked for: "the working language is English", "programming language"
_OF_SOMETHING = re.compile(r"\b(?:working|team|posting|job|course|programming|office|company|native|first|second|foreign|spoken)\s+language\b|"
                           r"\b\w+sprache\b|\blanguages\b|\bsprachen\b", re.IGNORECASE)
_PAIR = rf"({_ANY})\s*(?:or|oder|and|und|/|&)\s*({_ANY})"
_EITHER = re.compile(rf"\b(?:in|auf|to|into)\s+{_PAIR}\b|\b(?:make|write|mach\w*|schreib\w*)\s+{_ITEM}\s+(?:(?:in|auf)\s+)?{_PAIR}\b|"
                     rf"^\W*{_PAIR}\W*$", re.IGNORECASE)


def _asks_for(code: str, clause: str) -> bool:
    found = [m for m in _ASKS[code].finditer(clause)]
    if not _ABOUT_ME.search(clause):
        found += [m for m in _BARE[code].finditer(clause)]
        other = _NAME_OF["en" if code == "de" else "de"]
        if not _OF_SOMETHING.search(clause) and not re.search(rf"\b{other}", clause, re.IGNORECASE):
            found += [m for m in _MORE[code].finditer(clause.strip())]
    return any(not _NOT.search(clause[:m.start()]) for m in found)


def _clauses(comment: str | None) -> list[str]:
    return [c for c in re.split(r"[.;!?\n]+", comment or "") if c.strip()]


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
        if len(names) == 2 and _code(names[0]) != _code(names[1]) and not _ABOUT_ME.search(clause) and not _OF_SOMETHING.search(clause):
            return clause.strip()
    asking = [clause.strip() for clause in clauses if any(_asks_for(code, clause) for code in LANGUAGES)]
    if len({code for code in LANGUAGES if any(_asks_for(code, clause) for clause in clauses)}) == 2:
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


def title_language(title: str | None) -> str | None:
    """"de" when a job title is German by its words ("Werkstudent (m/w/d) Datenqualität"), else None —
    an English-looking title says nothing ("Working Student" is used in German ads too)."""
    title = title or ""
    if _EN_PARITY.search(title) and not re.search(r"werkstudent|praktik|[äöüß]", title, re.IGNORECASE):
        return None
    return "de" if _DE_TITLE.search(title) else None


def asked_in_comment(comment: str | None) -> str | None:
    """The language a comment or feedback asks for; None when it asks for none or for both (`unclear_request`)."""
    if unclear_request(comment):
        return None
    clauses = _clauses(comment)
    found = [code for code in LANGUAGES if any(_asks_for(code, clause) for clause in clauses)]
    return found[0] if len(found) == 1 else None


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
