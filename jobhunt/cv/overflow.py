"""Lines that stick out of the right margin (T52).

TeX says so itself: a line it could not break is an "Overfull \\hbox" in the log (`compile.overfull_lines`).
This module decides which of them matter (`body_overfull`), offers the one repair that changes no word
(`loosen` — TeX may stretch the spaces of a paragraph further before it lets a word stick out) and
names the bullet behind what is left (`margin_findings`). Pure; nothing here compiles or calls an AI.

Found by eye in a real German run (VERIFICATION §7): two lines ran 7 and 26 pt past the margin and
nothing in the app said so.
"""
from __future__ import annotations

import re
from typing import Callable, Iterable, Sequence

from ..richtext import tex_to_rich
from .compile import Overfull
from .draft import Finding

MIN_POINTS = 1.0                    # less than this is not visible on paper (TeX itself reports from 0.1 pt)
LONG_WORD = 25                      # letters: a word this long is the likely cause and is shown as the excerpt
LOOSE = ("% a line stuck out of the right margin: spaces may stretch further before a word does (JobHunt)\n"
         "\\emergencystretch=3em\n")
_BEGIN = "\\begin{document}"
_FIRST_SECTION = "\\begin{rSection}"


def body_overfull(tex: str, overfull: Iterable[Overfull]) -> list[Overfull]:
    """The lines a reader sees sticking out, in the part of the CV the app writes: at least
    `MIN_POINTS` too wide and read from a source line after the first section starts. What the header
    block does (name, address lines) is the owner's own class and preamble — not reported."""
    start = next((n for n, line in enumerate(tex.splitlines(), start=1) if line.lstrip().startswith(_FIRST_SECTION)), None)
    if start is None:
        return []
    return [o for o in overfull if o.points >= MIN_POINTS and o.last_line > start and o.first_line >= start]


def loosen(tex: str) -> str:
    """The same CV with `\\emergencystretch` set (once): plain TeX, so Overleaf compiles it too."""
    if LOOSE in tex or _BEGIN not in tex:
        return tex
    at = tex.rindex(_BEGIN)
    return tex[:at] + LOOSE + tex[at:]


def _plain(tex_line: str) -> str:
    line = re.sub(r"^\\item\s*", "", tex_line.strip())
    try:
        return tex_to_rich(line).replace("**", "").strip()
    except ValueError:
        return line


def _source_line(lines: Sequence[str], wide: Overfull) -> str:
    """The source line the paragraph starts on: the first `\\item` of the range, else its first line with text."""
    span = [lines[n - 1] for n in range(wide.first_line, min(wide.last_line, len(lines)) + 1) if 0 < n <= len(lines)]
    return next((l for l in span if l.lstrip().startswith("\\item")), next((l for l in span if l.strip()), ""))


def margin_findings(tex: str, overfull: Iterable[Overfull], where_of: Callable[[str], str]) -> list[Finding]:
    """One warning per line that is too wide. `where_of(source line)` → the Finding's `where`
    (a bullet's source id, "summary", …)."""
    lines = tex.splitlines()
    out: list[Finding] = []
    for wide in overfull:
        source = _source_line(lines, wide)
        text = _plain(source)
        longest = max(text.split(), key=len, default="")
        excerpt = (longest[:60] + ("…" if len(longest) > 60 else "")) if len(longest) >= LONG_WORD else text[:120]
        hint = "shorten the long word in it or write it as several words" if len(longest) >= LONG_WORD else "shorten it a little"
        out.append(Finding(rule="margin", severity="warning", where=where_of(source), excerpt=excerpt,
                           message=f"A line of this text sticks {wide.points:.0f} pt out of the right margin of the PDF — {hint}."))
    return out
