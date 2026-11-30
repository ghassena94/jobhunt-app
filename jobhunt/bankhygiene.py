"""Bank hygiene (T168) — a read-only report on `master_cv.tex`: numbers that more than one bullet states ("50 %" three
times reads like one number told three times), and pairs of bullets that say nearly the same — with the numbers in
which they differ, if they do. The owner decides what to do with it: nothing here writes the bank, and nothing here is
a rule of the fact check."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .profile import read_bank

SIMILAR_PERCENT = 70            # shared words, in per cent of all words of the two bullets
MAX_PAIRS = 40
_NUMBER = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s?(%|x\b|×|k\b|\+|h\b|ms\b)?", re.IGNORECASE)
_WORDS = re.compile(r"[^\W\d_]{3,}")
_STOP = frozenset("the and for with that this from into mit und für der die das von auf den dem ein eine einer using used".split())


def numbers(text: str) -> list[str]:
    """The numbers a bullet states, as it would be said: "50%", "3x", "12" — no years, no single digit without a unit."""
    out = []
    for m in _NUMBER.finditer(text.replace("**", "")):
        value, unit = m.group(1), (m.group(2) or "").lower()
        if not unit and (len(value) < 2 or re.fullmatch(r"(?:19|20)\d\d", value)):
            continue
        out.append(value + unit)
    return list(dict.fromkeys(out))


def _words(text: str) -> set[str]:
    return {w.casefold() for w in _WORDS.findall(text.replace("**", ""))} - _STOP


def bank_report(cv_repo: Path) -> dict[str, Any]:
    """{file, bullets, numbers: [{number, count, where: [{entry, text}]}], similar: [{a, b, similarity, conflict}]}.
    `numbers`: every number that two or more bullets — or a bullet and a summary — state, the most repeated first. `similar`: pairs of bullets that
    share at least `SIMILAR_PERCENT` of their words and that the bank does not mark as wordings of one point
    (`% variant`); `conflict` lists the numbers only one of the two has (sorted), [] when they agree.
    Raises ProfileError (the bank can not be read). Reads only."""
    bank = read_bank(Path(cv_repo))
    bullets = [(entry, bullet) for entry in bank.entries for bullet in entry.bullets]
    place = lambda entry, bullet: {"entry": " · ".join(p for p in (entry.title, entry.line2_left) if p), "text": bullet.text.replace("**", "")}
    stated: dict[str, list[dict[str, str]]] = {}
    summary = bank.section("summary")
    for text in [summary.text if summary else "", *(s.text for s in bank.alternative_summaries)]:
        for number in numbers(text):                          # a number of the summary is said once more
            stated.setdefault(number, []).append({"entry": "Summary", "text": text.replace("**", "")})
    for entry, bullet in bullets:
        for number in numbers(bullet.text):
            stated.setdefault(number, []).append(place(entry, bullet))
    repeated = sorted(({"number": n, "count": len(where), "where": where} for n, where in stated.items() if len(where) >= 2),
                      key=lambda row: (-row["count"], row["number"]))
    similar = []
    for i, (entry_a, a) in enumerate(bullets):
        for entry_b, b in bullets[i + 1:]:
            if entry_a.id == entry_b.id and entry_a.declared.get(frozenset((a.id, b.id))):
                continue                                      # the bank says: two wordings of one point
            words_a, words_b = _words(a.text), _words(b.text)
            if not words_a or not words_b:
                continue
            share = round(100 * len(words_a & words_b) / len(words_a | words_b))
            if share >= SIMILAR_PERCENT:
                similar.append({"a": place(entry_a, a), "b": place(entry_b, b), "similarity": share,
                                "conflict": sorted(set(numbers(a.text)) ^ set(numbers(b.text)))})
    similar.sort(key=lambda pair: (not pair["conflict"], -pair["similarity"]))
    return {"file": "master_cv.tex", "bullets": len(bullets), "numbers": repeated, "similar": similar[:MAX_PAIRS]}
