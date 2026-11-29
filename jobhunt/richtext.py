"""Rich text — the app's only inline format: plain Unicode plus `**bold**`.

TeX is parsed into it (`tex_to_rich`), the AI reads and writes it, and `rich_to_tex` renders it
back. `rich_to_tex` escapes everything, so no input can produce a TeX command.
"""
from __future__ import annotations

import re

_ESCAPES = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#",
    "_": r"\_", "%": r"\%", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    # The CV preamble uses T1 fonts, where the slot of the character ß holds "SS": a literal ß would
    # print "StraSSe". Typographic quotes, the em dash, … and € are not in the font at all (they would vanish); the
    # ligatures and plain spellings are.
    # With [ngerman]{babel} a straight double quote starts a shorthand: "a prints ä, "s prints ß — a quoted
    # word would change its spelling. \textquotedbl is the T1 font's own straight quote in every language.
    '"': r"\textquotedbl{}",
    "ß": r"\ss{}", "„": ",,", "“": "``", "”": "''", "‘": "`", "’": "'", "—": "---", "…": "...", "€": "EUR",
    # Review 2 — the same trap for the signs between U+00A0 and U+00BF, × and ÷: the T1 font has other
    # signs in their places (a non-breaking space printed "ă": "50ă%", × printed "Œ", ² "š", · "ů"), and
    # arrows, ≥, •, − or a non-breaking hyphen are not in the font at all (they were not printed). Each
    # is written so that it prints — under tectonic and under pdfLaTeX alike.
    "\u00a0": "~", "\u202f": " ", "\u2009": " ", "\u200a": " ", "\u2007": " ", "\u2002": " ", "\u2003": " ",
    "\u200b": "", "\u200c": "", "\u200d": "", "\u2060": "", "\ufeff": "", "\u00ad": "",
    "×": "x", "÷": "/", "·": r"\textperiodcentered{}", "•": r"\textperiodcentered{}", "‧": r"\textperiodcentered{}",
    "→": "->", "←": "<-", "↔": "<->", "⇒": "=>", "≥": ">=", "≤": "<=", "≠": "!=", "≈": r"\textasciitilde{}",
    "±": "+/-", "−": "-", "‐": "-", "‑": "-", "‒": "--", "―": "---", "‚": ",", "‹": "<", "›": ">", "«": "<<", "»": ">>",
    "′": "'", "″": "''", "¹": "1", "²": "2", "³": "3", "½": "1/2", "¼": "1/4", "¾": "3/4", "°": " deg", "µ": "u",
    "£": "GBP", "¥": "JPY", "¢": "c", "¤": "", "©": "(c)", "®": "(R)", "™": "(TM)", "§": r"\S{}", "¶": "",
    "¡": "!`", "¿": "?`", "ª": "a", "º": "o", "¬": "-", "¦": "|", "¨": "", "¯": "", "´": "'", "¸": "",
    "✓": "", "✔": "", "★": "", "☆": "",
}
_SYMBOL_MACROS = {"%": "%", "&": "&", "_": "_", "#": "#", "$": "$", "{": "{", "}": "}", " ": " ", ",": " "}
_WORD_MACROS = {"textbackslash": "\\", "textasciitilde": "~", "textasciicircum": "^", "ss": "ß", "textquotedbl": '"',
                "textperiodcentered": "·", "S": "§"}
_MACRO = re.compile(r"\\([A-Za-z]+|.)", re.DOTALL)


def tex_escape(s: str) -> str:
    """Escape every TeX special character; control characters become a space or disappear."""
    out = []
    for ch in s:
        if ch in "\n\r\t":
            out.append(" ")
        elif ord(ch) < 32 or ord(ch) == 127:
            continue
        else:
            out.append(_ESCAPES.get(ch, ch))
    return "".join(out)


def rich_to_tex(rich: str) -> str:
    """Rich text → TeX. Balanced `**x**` becomes `\\textbf{x}`; unbalanced markers are dropped."""
    parts = rich.split("**")
    if len(parts) % 2 == 0:                      # odd number of markers: no bold at all
        return tex_escape("".join(parts)).replace("–", "--")
    out = []
    for i, part in enumerate(parts):
        escaped = tex_escape(part)
        out.append(rf"\textbf{{{escaped}}}" if i % 2 and escaped.strip() else escaped)
    return "".join(out).replace("–", "--")


def _braced(tex: str, i: int) -> tuple[str, int]:
    """The `{...}` group starting at tex[i] → (content, index after the closing brace)."""
    if i >= len(tex) or tex[i] != "{":
        raise ValueError("expected '{'")
    depth, j = 0, i
    while j < len(tex):
        if tex[j] == "\\":
            j += 2
            continue
        if tex[j] == "{":
            depth += 1
        elif tex[j] == "}":
            depth -= 1
            if depth == 0:
                return tex[i + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced braces")


def tex_to_rich(tex: str) -> str:
    """TeX of the CV dialect → rich text. Anything outside the dialect raises ValueError."""
    out: list[str] = []
    i, n = 0, len(tex)
    while i < n:
        ch = tex[i]
        if ch == "\\":
            m = _MACRO.match(tex, i)
            if not m:
                raise ValueError("stray backslash")
            name, i = m.group(1), m.end()
            if name in _SYMBOL_MACROS:
                out.append(_SYMBOL_MACROS[name])
            elif name in _WORD_MACROS:
                out.append(_WORD_MACROS[name])
                if tex.startswith("{}", i):
                    i += 2
            elif name == "textbf":
                arg, i = _braced(tex, i)
                out.append(f"**{tex_to_rich(arg)}**")
            elif name == "href":
                _, i = _braced(tex, i)
                text, i = _braced(tex, i)
                out.append(tex_to_rich(text))
            else:
                raise ValueError(f"unsupported TeX macro \\{name}")
        elif ch == "~":
            out.append(" ")
            i += 1
        elif ch in "{}$^_&#%":
            raise ValueError(f"unsupported TeX character {ch!r}")
        elif tex.startswith("---", i):
            out.append("—")
            i += 3
        elif tex.startswith("--", i):
            out.append("–")
            i += 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()
