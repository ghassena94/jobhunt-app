"""Tokenising CV text — shared by the Profile vocabulary and the fact-guard so both see the same words."""
from __future__ import annotations

import re
import unicodedata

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

def informativeness(text: str, posting_words: frozenset[str] | set[str] = frozenset()) -> int:
    """Posting words the text uses (stems, each once) + concrete terms it names (each once)."""
    covered = set(content_words(text)) & posting_words
    concrete = {t.casefold() for t in tokens(text)[1:] if any(c.isupper() or c.isdigit() for c in t)}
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
