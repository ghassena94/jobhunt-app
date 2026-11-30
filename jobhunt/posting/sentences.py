"""Sentences of a posting (T174) — for everything that reads a posting sentence by sentence (the documents it asks
for, the start date after "wir suchen …"). A full stop ends a sentence unless it belongs to an abbreviation ("z.B.",
"ggf.", "bzw.", "u.a.", "d.h.", "ca.", "Nr.", "e.g.", "i.e."), an initial ("z. B.", "J. Weber") or a day ("1. März").
A wrapped line does not end a sentence, a blank line does. Deterministic; knows nothing about what a sentence says."""
from __future__ import annotations

import re

# abbreviations a sentence goes on after …
_NEVER_ENDS = frozenset("""z.b ggf bzw d.h ca nr e.g i.e inkl incl evtl bspw sog vgl zzgl mind max min approx vs dr prof mr mrs ms
dipl ing u.a z.t z.zt i.d.r o.g tel str ref abt bzgl ggfs resp betr""".split())
# … and those that often stand last: they end the sentence when a capitalised word follows ("SQL etc. Wir …")
_MAY_END = frozenset("etc usw std u.ä o.ä u.v.m uvm usf".split())
_MONTH = re.compile(r"(?:jan(?:uar|uary)?|feb(?:ruar|ruary)?|märz?|maerz|mar(?:ch)?|apr(?:il)?|mai|may|jun[ie]?|jul[iy]?|aug(?:ust)?|"
                    r"sept?(?:ember)?|okt(?:ober)?|oct(?:ober)?|nov(?:ember)?|dez(?:ember)?|dec(?:ember)?)\b", re.IGNORECASE)
_WINDOW = 40                    # how far back a full stop's word is looked for — a long text costs its length, not its square
_STOP = re.compile(r"[.!?]+(?=\s|$)")


def _goes_on(text: str, stop: re.Match) -> bool:
    """Is the full stop at `stop` part of an abbreviation, an initial or a day — the sentence goes on after it?"""
    if stop.group() != "." or stop.end() >= len(text):
        return False
    words = re.split(r"[\s(\[„“\"'/]", text[max(0, stop.start() - _WINDOW):stop.start()])
    written, token = words[-1], words[-1].casefold()
    after = text[stop.end():stop.end() + _WINDOW].lstrip()
    if not token or not after:
        return False
    if token in _NEVER_ENDS:
        return True
    if len(token) == 1 and token.isalpha():
        # "z. B.", "d. h.": a small letter. A capital is an initial ("Dr. J. Weber", "z. B. Python") when what stands
        # before it is abbreviated too, or nothing does — "Klasse B. Bitte …" ends there.
        before = next((w for w in reversed(words[:-1]) if w), "")
        return written.islower() or not before or before.endswith(".")
    if token in _MAY_END:
        return not after[0].isupper()
    if token == "no":
        return after[0].isdigit()
    if token.isdigit() and len(token) <= 2 and 1 <= int(token) <= 31:        # "1. März", "am 15. dieses Monats", "01. 03. 2027"
        return bool(_MONTH.match(after)) or after[0].islower() or after[0].isdigit()
    return False


def spans(text: str | None) -> list[tuple[int, int]]:
    """Where each sentence stands in the text: (start, end) offsets, in order. A blank line ends a sentence too."""
    text, out = text or "", []
    for block in re.finditer(r"(?:[^\n]|\n(?!\s*\n))+", text):
        part, start = block.group(), 0
        for stop in _STOP.finditer(part):
            if _goes_on(part, stop):
                continue
            out.append((block.start() + start, block.start() + stop.end()))
            start = stop.end()
        out.append((block.start() + start, block.end()))
    return [(a, b) for a, b in out if text[a:b].strip()]


def sentences(text: str | None) -> list[str]:
    """Every sentence of the text, its line breaks and runs of blanks as one space."""
    return [" ".join((text or "")[a:b].split()) for a, b in spans(text)]
