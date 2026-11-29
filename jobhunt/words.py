"""Tokenising CV text — shared by the Profile vocabulary and the fact-guard so both see the same words."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

_TOKEN = re.compile(r"[\w+#./-]+")
_SPLIT = re.compile(r"[/-]")


def tokens(text: str) -> list[str]:
    """Words of a rich-text string, case kept: `Node.js`, `C#`, `JavaScript/TypeScript`, `B.Sc`, `50`."""
    out = []
    for raw in _TOKEN.findall(text.replace("**", " ")):
        token = raw.strip("./-_")
        if token.strip("+#"):
            out.append(token)
    return out


def forms(token: str) -> set[str]:
    """Lower-cased vocabulary forms of a token: itself and its `/`- and `-`-separated parts."""
    lower = token.casefold()
    return {lower, *(p.strip(".") for p in _SPLIT.split(lower) if p.strip("."))}


def vocabulary(texts) -> set[str]:
    vocab: set[str] = set()
    for text in texts:
        for token in tokens(text):
            vocab |= forms(token)
    return vocab


# ---- do two bullets make the same point? ---------------------------------------------------------
# The Bank lists other wordings of a bullet as "alternatives" without saying of which one, so
# variants are recognised by their words: a shared run of three content words ("multidisciplinary
# student team", "Docker and Google Apps Script") or half of the shorter bullet's words in common.
# Checked on the owner's Bank: every base/alternative pair a reader would call a variant is found
# and no two bullets of a Base CV entry are.

_STOP = frozenset("""a an the and or of in on to for with by from at as into across is are was were be that which
their its it this these those using used use via within while during also""".split())
_SUFFIXES = ("isation", "ization", "ations", "ation", "ments", "ment", "ings", "ing", "ised", "ized", "ises",
             "izes", "ise", "ize", "ed", "es", "s", "e")
SAME_POINT_RUN = 3
SAME_POINT_OVERLAP = 0.5
_MIN_WORDS = 4


def _stem(word: str) -> str:
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[:-len(suffix)]
    return word


def content_words(text: str) -> list[str]:
    """The words that carry a bullet's point, in order: lower-cased, stop words dropped, crudely stemmed."""
    return [_stem(t) for t in (token.casefold() for token in tokens(text)) if t not in _STOP]


def same_point(a: str, b: str) -> bool:
    """True when two bullets are wordings of the same thing (see above)."""
    words_a, words_b = content_words(a), content_words(b)
    if not words_a or not words_b:
        return False
    set_a, set_b = set(words_a), set(words_b)
    smaller = min(len(set_a), len(set_b))
    if smaller >= _MIN_WORDS and len(set_a & set_b) / smaller >= SAME_POINT_OVERLAP:
        return True
    run = [0] * (len(words_b) + 1)                      # longest common run of consecutive words
    for word_a in words_a:
        previous = 0
        for j, word_b in enumerate(words_b, start=1):
            previous, run[j] = run[j], previous + 1 if word_a == word_b else 0
            if run[j] >= SAME_POINT_RUN:
                return True
    return False


# ---- which of two wordings of one point says more? ------------------------------------------------
# Found in a real run: of "Initiated and led a multidisciplinary student team building a project
# management web app (React-based UIX framework, Node.js, PostgreSQL)" and "Managed a multidisciplinary
# student team across planning, system design, implementation, and milestone tracking" the second was
# in the CV. A wording says more when it uses more of the posting's words and names more concrete
# things: tools, products and numbers (a capital letter or a digit, not counting the first word).

def informativeness(text: str, posting_words: frozenset[str] | set[str] = frozenset(), *, any_name: bool = True) -> int:
    """Posting words the text uses (stems, each once) + concrete terms it names (each once): numbers and
    names (a tool, a product). `any_name` False — a CV for a business role: a name counts only when the
    posting has it too. Found in a real run for a consulting job (VERIFICATION §12): "React", "Node.js" and
    "PostgreSQL" made a wording "more informative" for a posting that asks for none of them, and the Bank
    wording the AI had chosen for it ("… across planning, system design, implementation, and milestone
    tracking") was swapped out."""
    covered = set(content_words(text)) & posting_words
    concrete = {t.casefold() for t in tokens(text)[1:]
                if any(c.isdigit() for c in t)
                or (any(c.isupper() for c in t) and (any_name or set(content_words(t)) & posting_words))}
    return len(covered) + len(concrete)


def slug(text: str) -> str:
    """ASCII, lower-case, words joined by '-': the id form of a title or label."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


# ---- keyword matching (keyword coverage, the ATS check) -----------------------------------------------

def norm_word(word: str) -> str:
    """A word as keywords are compared: case and a plural -s do not matter."""
    word = word.casefold()
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def text_words(text: str) -> set[str]:
    """Every comparable word of a text, compounds also by their parts (`CI/CD-Pipelines` → ci, cd, pipeline)."""
    return {norm_word(form) for token in tokens(text) for form in forms(token)}


def keyword_words(keyword: str) -> set[str]:
    """The words a keyword needs: `CI/CD` needs ci and cd, `Node.js` needs node.js."""
    needed: set[str] = set()
    for token in tokens(keyword):
        parts = forms(token) - {token.casefold()} or {token.casefold()}
        needed |= {norm_word(p) for p in parts}
    return needed


# ---- German word forms and compounds (T53) ----------------------------------------------------------------
# A posting says "Automatisierung", the CV "automatisiert"; the posting "Qualitätssicherung", the CV
# "Sicherung der Qualität". A reader — and an ATS that stems — takes these as the same; a strict keyword
# search does not. So there are two answers, never one: "exact" (the word as it stands) and "form".
# Light on purpose, with no dictionary: one ending is removed, nothing is guessed about prefixes
# ("getestet" is not "testen") or strong verbs. It only ever makes a keyword count as *found in another
# form*; the fact-guard does not use it, so a word form never makes a claim allowed.

_FOLD = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})
_IER = ("ierungen", "ierung", "ierten", "iertes", "ierter", "iertem", "ierte", "ieren", "iert", "iere")
_ENDINGS = ("ungen", "ung", "en", "es", "e", "n", "s")
_LINKS = ("", "s", "es", "n", "en", "e")            # what German puts between the parts of a compound
MIN_STEM_WORD = 6                                    # a shorter word keeps its ending ("Daten" is not "Date")
MIN_COMPOUND = 10
MIN_PART = 5                                         # "java" + "script" is not a German compound


def german_stem(word: str) -> str:
    """A word without its German ending, umlauts folded: Automatisierung / automatisiert / automatisieren →
    automatis, Analyse / analysieren → analys, Entwicklung / entwickeln → entwickl, Prozesse → prozess."""
    w = word.casefold().translate(_FOLD)
    if len(w) < MIN_STEM_WORD or not w.isalpha():
        return w
    for ending in _IER:
        if w.endswith(ending) and len(w) - len(ending) >= 4:
            return w[:-len(ending)]
    for ending in _ENDINGS:
        if w.endswith(ending) and len(w) - len(ending) >= 4 and not (ending == "s" and w.endswith("ss")):
            w = w[:-len(ending)]
            break
    return w[:-2] + "l" if w.endswith("el") and len(w) > 5 else w


def word_runs(text: str) -> list[list[str]]:
    """The words of a text in order, as runs of words that stand next to each other: a run ends at a line
    break, at a full stop and at any sign between two words other than a space, a hyphen or a slash.
    "process-management" and "process / management" are one run; "process. Management", "process, management"
    and two bullets are two."""
    runs: list[list[str]] = [[]]
    end = None
    for m in _TOKEN.finditer(text.replace("**", " ")):
        raw = m.group(0)
        if end is not None and text.replace("**", " ")[end:m.start()].strip(" \t"):
            runs.append([])
        parts = [norm_word(p.strip(".")) for p in _SPLIT.split(raw.strip("./-_").casefold()) if p.strip(".").strip("+#")]
        runs[-1] += parts
        end = m.end()
        if raw.endswith("."):                               # the token took the full stop with it
            runs.append([])
    return [run for run in runs if run]


class WordSet:
    """The comparable words of a text (`text_words`), ready to be asked for keywords. With `texts` (the
    text the words came from, one string per piece — a CV, or every bullet of the Bank) it also knows which
    words stand next to each other (`has_phrase`, T65)."""

    def __init__(self, words: set[str], texts: Iterable[str] | None = None):
        self.words = set(words)
        self.stems = {german_stem(w) for w in self.words}
        self.runs = None if texts is None else [run for text in texts for run in word_runs(text)]

    def has_phrase(self, phrase: str) -> bool:
        """The words of `phrase` stand in the text next to each other and in that order (other German word
        forms count). One word: as `match`. Without the text (`texts` not given): every word, anywhere."""
        wanted = [word for run in word_runs(phrase) for word in run]
        if len(wanted) < 2 or self.runs is None:
            return self.match(keyword_words(phrase)) is not None
        stems = [german_stem(word) for word in wanted]
        for run in self.runs:
            for i in range(len(run) - len(wanted) + 1):
                if all(run[i + k] == wanted[k] or german_stem(run[i + k]) == stems[k] for k in range(len(wanted))):
                    return True
        return False

    def _has(self, word: str) -> bool:
        return word in self.words or german_stem(word) in self.stems

    def _from_parts(self, word: str, parts: int = 0) -> bool:
        """`word` is a chain of words of the text: qualitat-s-sicherung."""
        if parts and self._has(word):
            return True
        for cut in range(MIN_PART, len(word) - MIN_PART + 1):
            if not self._has(word[:cut]):
                continue
            for link in _LINKS:
                rest = word[cut:]
                if rest.startswith(link) and len(rest) - len(link) >= MIN_PART and self._from_parts(rest[len(link):], parts + 1):
                    return True
        return False

    def match(self, needed: set[str]) -> str | None:
        """How a keyword (`keyword_words`) is in the text: "exact" — every word as it stands; "form" —
        every word, at least one of them only as another German form or as the parts of a compound;
        None — a word is missing."""
        if not needed:
            return None
        if needed <= self.words:
            return "exact"
        for word in needed - self.words:
            folded = word.translate(_FOLD)
            if german_stem(word) in self.stems:            # a short word is its own stem: "Agent" ~ "Agenten"
                continue
            if len(folded) >= MIN_COMPOUND and folded.isalpha() and self._from_parts(folded):
                continue
            return None
        return "form"
