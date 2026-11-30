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
_MONTH = re.compile(r"(?:jan|feb|mär|mar|apr|mai|may|jun|jul|aug|sep|okt|oct|nov|dez|dec)", re.IGNORECASE)
_STOP = re.compile(r"[.!?]+(?=\s|$)")


def _goes_on(text: str, stop: re.Match) -> bool:
    """Is the full stop at `stop` part of an abbreviation, an initial or a day — the sentence goes on after it?"""
    if stop.group() != "." or stop.end() >= len(text):
        return False
    token = re.split(r"[\s(\[„“\"'/]", text[:stop.start()])[-1].casefold()
    after = text[stop.end():].lstrip()
    if not token or not after:
        return False
    if token in _NEVER_ENDS or (len(token) == 1 and token.isalpha()):
        return True
    if token in _MAY_END:
        return not after[0].isupper()
    if token == "no":
        return after[0].isdigit()
    if token.isdigit() and len(token) <= 2 and 1 <= int(token) <= 31:        # "1. März", "am 15. dieses Monats", "01. 03. 2027"
        return bool(_MONTH.match(after)) or after[0].islower() or after[0].isdigit()
    return False


def split_sentences(block: str) -> list[str]:
    """The sentences of one run of text (line breaks are spaces)."""
    flat, out, start = " ".join(block.split()), [], 0
    for stop in _STOP.finditer(flat):
        if _goes_on(flat, stop):
            continue
        out.append(flat[start:stop.end()].strip())
        start = stop.end()
    out.append(flat[start:].strip())
    return [s for s in out if s]


def sentences(text: str | None) -> list[str]:
    """Every sentence of the text; a blank line ends one too."""
    return [s for block in re.split(r"\n\s*\n", text or "") for s in split_sentences(block)]
