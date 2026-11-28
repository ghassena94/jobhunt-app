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


def slug(text: str) -> str:
    """ASCII, lower-case, words joined by '-': the id form of a title or label."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
