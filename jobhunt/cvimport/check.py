"""The diff check of an import (SPEC D-31): the text that was read is the truth; a proposed bullet bank may
restructure it and add nothing.

`findings(proposal, source_text)` — per string of the proposal:
- `added`: words or numbers that stand nowhere in the source. This blocks the write: only the user may add to
  their own CV, knowingly.
- `reworded`: every word is from the source, but not as one passage — the words were put together anew. Shown
  for reading; restructuring is allowed, so it does not block.
`left_out(proposal, source_text)` — lines of the source that are in no string of the proposal: what was dropped.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from .model import ImportProposal

# a number with its separators is one sign ("12,000", "2.9", "1.4"); anything else: runs of letters and digits
_TOKEN = re.compile(r"\d+(?:[.,]\d+)+|[^\W_]+")
# words the app writes itself as titles of sections and skill groups — no fact about the candidate
STRUCTURE = {"professional", "summary", "profile", "education", "work", "experience", "projects", "project", "skills",
             "technical", "languages", "tools", "other", "and", "further", "additional", "personal", "selected", "key", "core",
             "kurzprofil", "ausbildung", "berufserfahrung", "projekte", "kenntnisse", "sprachen", "und", "weitere"}


def tokens(text: str) -> list[str]:
    """The words and numbers of a text, as they are compared: case, bold markers, TeX leftovers, punctuation
    and the kind of dash or quote do not count; a number keeps its separators."""
    text = unicodedata.normalize("NFKC", text.replace("**", "")).replace("\u00ad", "").casefold()
    return _TOKEN.findall(text)


def _joined(source_text: str) -> str:
    """Words that were hyphenated at a line end (a PDF) put together again."""
    return re.sub(r"(\w)[-‐]\s*\n\s*(\w)", r"\1\2", source_text)


def _squash(words: list[str]) -> str:
    """Words run together: where a word was broken, hyphenated or spaced no longer counts when passages are compared."""
    return "".join(words)


def findings(proposal: ImportProposal, source_text: str) -> list[dict[str, Any]]:
    """`[{path, text, kind: "added" | "reworded", words}]` in the order of the proposal; `words` are the words
    that are not in the source (`added`), as written in the proposal."""
    source_words = tokens(source_text)
    vocabulary = set(source_words) | set(tokens(_joined(source_text)))
    stream = _squash(source_words)
    out = []
    for path, text in proposal.texts():
        last = path.rsplit(".", 1)[-1]
        if path.startswith("sections.") and path.count(".") == 2 and last == "title":
            section = proposal.sections[int(path.split(".")[1])]
            if section.kind in ("education", "work"):         # the app prints its own title for these
                continue
        structural = last in ("title", "label") and ".entries." not in path or path == "skills_title"
        raw = _TOKEN.findall(unicodedata.normalize("NFKC", text.replace("**", "")))
        unknown = [word for word in raw if word.casefold() not in vocabulary
                   and not (structural and word.casefold() in STRUCTURE)]
        if unknown:
            out.append({"path": path, "text": text, "kind": "added", "words": list(dict.fromkeys(unknown))})
            continue
        words = [t for t in tokens(text) if not (structural and t in STRUCTURE and t not in vocabulary)]
        if words and _squash(words) not in stream and not _in_pieces(words, stream):
            out.append({"path": path, "text": text, "kind": "reworded", "words": []})
    return out


def _in_pieces(words: list[str], stream: str, pieces: int = 3) -> bool:
    """Is the text made of at most `pieces` passages of the source, each of three words or more — what leaving
    out a clause or joining two lines gives? Up to three words are a passage of their own when each is there
    (a date with a place, "A (B)", a pair of skills)."""
    if len(words) <= 3:
        return True                                  # each word is in the source: checked before
    at, used = 0, 0
    while at < len(words) and used < pieces:
        least = min(3, len(words) - at)
        length = len(words) - at
        while length >= least and _squash(words[at:at + length]) not in stream:
            length -= 1
        if length < least:
            return False
        at, used = at + length, used + 1
    return at >= len(words)


def blocking(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in found if f["kind"] == "added"]


def left_out(proposal: ImportProposal, source_text: str, min_words: int = 4) -> list[str]:
    """Lines of the source (of `min_words` words or more) of which less than half of the words are in the
    proposal — what the import dropped. For reading; nothing depends on it."""
    taken = {t for _, text in proposal.texts() for t in tokens(text)}
    out = []
    for line in source_text.splitlines():
        words = tokens(line)
        if len(words) >= min_words and sum(w in taken for w in words) < len(words) / 2:
            out.append(line.strip())
    return out
