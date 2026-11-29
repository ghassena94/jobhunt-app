"""Reading a CV written in LaTeX without running LaTeX: a small parser (commands, groups, environments),
`plain` — the text a reader would see — and `outline` — sections, entries and bullets for the classes whose
macros say what is what (moderncv, awesome-cv). Heuristic by design: what is not understood is kept as text,
never dropped, so that the text stays the whole truth of the file."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .model import ImportedEntry, ImportedSection, ImportedSkills, ImportProposal


@dataclass
class Cmd:
    name: str
    args: list[list] = field(default_factory=list)
    opts: list[str] = field(default_factory=list)


@dataclass
class Env:
    name: str
    args: list[list] = field(default_factory=list)
    body: list = field(default_factory=list)


_ACCENTS = {'"': "\u0308", "'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", "c": "\u0327", "v": "\u030c",
            "=": "\u0304", ".": "\u0307", "r": "\u030a", "H": "\u030b", "u": "\u0306", "k": "\u0328"}
_SYMBOLS = {"&": "&", "%": "%", "$": "$", "#": "#", "_": "_", "{": "{", "}": "}", " ": " ", ",": " ", ";": " ", ":": " ",
            "!": "", "-": "", "/": "", "@": "", "\n": " ", "\\": "\n", "|": "‖", ">": " ", "<": ""}
_WORDS = {"cdot": "·", "sim": "~", "bullet": "•", "textbullet": "•", "diamond": "◇", "times": "×", "ldots": "…", "dots": "…",
          "textendash": "–", "textemdash": "—", "LaTeX": "LaTeX", "TeX": "TeX", "hfill": "  ", "quad": " ", "qquad": "  ",
          "newline": "\n", "par": "\n\n", "linebreak": "\n", "textbar": "|", "textasciitilde": "~", "textbackslash": "\\",
          "euro": "€", "texteuro": "€", "EUR": "€", "ss": "ß", "o": "ø", "O": "Ø", "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ",
          "oe": "œ", "OE": "Œ", "l": "ł", "L": "Ł", "i": "ı", "S": "§", "textdegree": "°", "geq": "≥", "leq": "≤",
          "rightarrow": "→", "to": "→", "textregistered": "®", "texttrademark": "™", "copyright": "©", "pm": "±",
          "approx": "≈", "textgreater": ">", "textless": "<", "textquotedbl": '"', "slash": "/", "space": " ",
          "enspace": " ", "thinspace": " ", "nobreakspace": " ", "textperiodcentered": "·", "vline": "|", "sep": " | "}
# commands whose arguments are not text of the CV: (number of {arguments} that are dropped)
_DROP = {"documentclass": 1, "usepackage": 1, "RequirePackage": 1, "geometry": 1, "pagestyle": 1, "thispagestyle": 1,
         "vspace": 1, "hspace": 1, "vskip": 0, "hskip": 0, "setlength": 2, "addtolength": 2, "setstretch": 1, "color": 1,
         "definecolor": 3, "colorlet": 2, "fontsize": 2, "selectfont": 0, "includegraphics": 1, "label": 1, "ref": 1,
         "moderncvstyle": 1, "moderncvcolor": 1, "moderncvtheme": 1, "nopagenumbers": 0, "newcommand": 2, "renewcommand": 2,
         "providecommand": 2, "newenvironment": 3, "renewenvironment": 3, "def": 1, "let": 0, "input": 1, "include": 1,
         "bibliography": 1, "bibliographystyle": 1, "setmainfont": 1, "setsansfont": 1, "setmonofont": 1, "fontdir": 0,
         "colorizelinks": 0, "hypersetup": 1, "titleformat": 5, "titlespacing": 4, "setlist": 1, "pagenumbering": 1,
         "photo": 1, "makecvtitle": 0, "makecvheader": 0, "makecvfooter": 3, "maketitle": 0, "centering": 0, "noindent": 0,
         "raggedright": 0, "raggedleft": 0, "clearpage": 0, "newpage": 0, "pagebreak": 0, "smallskip": 0, "medskip": 0,
         "bigskip": 0, "hrule": 0, "hline": 0, "rule": 2, "vfill": 0, "linespread": 1, "recipient": 2, "date": 1,
         "newcolumntype": 2, "fancyhf": 1, "rhead": 1, "lhead": 1, "cfoot": 1, "AtBeginDocument": 1, "name@size": 0,
         "abovesectionskip": 0, "itemsep": 0, "parskip": 0, "parindent": 0, "baselineskip": 0, "acvSectionColorHighlight": 0,
         "acvHeaderSocialSep": 0, "cvheadersocialsep": 0, "namesize": 0, "addressskip": 0, "addressSep": 0}
_STYLE = {"textbf", "textit", "emph", "underline", "textsc", "texttt", "textrm", "textsf", "textmd", "textup", "textsl",
          "mbox", "hbox", "uppercase", "lowercase", "MakeUppercase", "MakeLowercase", "text", "mathrm", "mathbf", "textnormal",
          "bfseries", "itshape", "scshape", "small", "footnotesize", "scriptsize", "tiny", "normalsize", "large", "Large", "LARGE",
          "huge", "Huge", "bf", "it", "em", "rm", "sc", "tt", "sf", "sl", "upshape", "mdseries", "normalfont", "centerline",
          "underbar", "uline", "textsuperscript", "textsubscript", "cvtag", "footnote", "enquote"}
_SECTION = {"section": "## ", "cvsection": "## ", "section*": "## ", "subsection": "### ", "cvsubsection": "### ",
            "subsection*": "### ", "subsubsection": "#### ", "paragraph": "#### ", "resumeSubHeadingListStart": "",
            "resheading": "## "}
_ENV_ARGS = {"tabular": 1, "tabular*": 2, "tabularx": 2, "longtable": 1, "array": 1, "minipage": 1, "multicols": 1,
             "adjustwidth": 2, "thebibliography": 1, "wrapfigure": 2, "list": 2}
_HEADER = ("name", "firstname", "lastname", "familyname", "title", "position", "address", "phone", "mobile", "email",
           "homepage", "social", "github", "linkedin", "gitlab", "twitter", "extrainfo", "quote", "author", "orcid", "stackoverflow")
MAX_NESTING = 60


def strip_comments(tex: str) -> str:
    """Without `%` comments (an escaped `\\%` is text)."""
    return re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", tex)


class _Parser:
    def __init__(self, text: str):
        self.s, self.i = text, 0

    def _group(self, depth: int) -> list:
        """At `{`: the nodes up to the matching `}`."""
        self.i += 1
        nodes = self.nodes(depth + 1, stop="}")
        if self.i < len(self.s) and self.s[self.i] == "}":
            self.i += 1
        return nodes

    def _optional(self) -> str | None:
        if self.i < len(self.s) and self.s[self.i] == "[":
            end, depth = self.i + 1, 0
            while end < len(self.s) and (self.s[end] != "]" or depth):
                depth += (self.s[end] == "{") - (self.s[end] == "}")
                end += 1
            opt, self.i = self.s[self.i + 1:end], min(end + 1, len(self.s))
            return opt
        return None

    def _args(self, depth: int, limit: int = 8) -> list[list]:
        """The `{…}` groups that follow directly (a line break between them is allowed, an empty line is not)."""
        args = []
        while len(args) < limit:
            m = re.compile(r"[ \t]*\n?[ \t]*").match(self.s, self.i)
            j = m.end() if m else self.i
            if j >= len(self.s) or self.s[j] != "{":
                break
            self.i = j
            args.append(self._group(depth))
        return args

    def nodes(self, depth: int = 0, stop: str | None = None, end_env: str | None = None) -> list:
        out: list = []
        text = []

        def flush() -> None:
            if text:
                out.append("".join(text))
                text.clear()

        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c == stop:
                break
            if depth > MAX_NESTING:                      # hostile nesting: the rest is text
                text.append(s[self.i:])
                self.i = len(s)
                break
            if c == "{":
                flush()
                out.append(self._group(depth))
            elif c == "}":                               # unbalanced: skip
                self.i += 1
            elif c == "$":
                self.i += 1
            elif c == "~":
                text.append(" ")
                self.i += 1
            elif c == "\\":
                m = re.compile(r"\\([A-Za-z@]+\*?)").match(s, self.i)
                if not m:
                    sym = s[self.i + 1:self.i + 2]
                    self.i += 2
                    if sym in _ACCENTS and sym not in " ":
                        text.append(self._accent(sym, depth))
                    elif sym == "\\":
                        self._optional()                 # \\[2pt]
                        text.append("\n")
                    else:
                        text.append(_SYMBOLS.get(sym, sym))
                    continue
                name = m.group(1)
                self.i = m.end()
                if name in ("begin", "end"):
                    m2 = re.compile(r"\s*\{([^{}]*)\}").match(s, self.i)
                    env = m2.group(1).strip() if m2 else ""
                    self.i = m2.end() if m2 else self.i
                    if name == "end":
                        if end_env is not None:          # closes the open environment (or a mismatched one: close anyway)
                            flush()
                            return out
                        continue
                    flush()
                    self._optional()
                    args = self._args(depth, _ENV_ARGS.get(env, 4 if env == "rSubsection" else 1 if env == "rSection" else 0)) \
                        if env in _ENV_ARGS or env in ("rSubsection", "rSection") else []
                    self._optional()
                    out.append(Env(env, args, self.nodes(depth + 1, stop=stop, end_env=env)))
                    continue
                if name in _ACCENTS and len(name) == 1 and s[self.i:self.i + 1] == "{":
                    text.append(self._accent(name, depth))
                    continue
                if name in _WORDS:
                    if s[self.i:self.i + 2] == "{}":
                        self.i += 2
                    elif s[self.i:self.i + 1] == " " and _WORDS[name].strip():
                        self.i += 1                      # the space that ends a control word
                    text.append(_WORDS[name])
                    continue
                flush()
                opts = []
                while (opt := self._optional()) is not None:
                    opts.append(opt)
                if name in ("verb",):
                    continue
                limit = _DROP[name] if name in _DROP else 8
                cmd = Cmd(name, self._args(depth, limit) if limit else [], opts)
                if name in ("newcommand", "renewcommand", "providecommand"):
                    self._optional(), self._optional()
                    cmd.args += self._args(depth, 1)
                out.append(cmd)
            else:
                text.append(c)
                self.i += 1
        flush()
        return out

    def _accent(self, accent: str, depth: int) -> str:
        s = self.s
        while self.i < len(s) and s[self.i] == " ":
            self.i += 1
        if s[self.i:self.i + 1] == "{":
            base = plain(self._group(depth)).strip()
        elif s[self.i:self.i + 2] in ("\\i", "\\j"):
            base, self.i = {"\\i": "i", "\\j": "j"}[s[self.i:self.i + 2]], self.i + 2
        else:
            base, self.i = s[self.i:self.i + 1], self.i + 1
        return unicodedata.normalize("NFC", base[:1] + _ACCENTS[accent] + base[1:]) if base else ""


def parse(tex: str) -> list:
    return _Parser(strip_comments(tex)).nodes()


def _tidy(text: str) -> str:
    text = text.replace("---", "—").replace("--", "–").replace("``", "“").replace("''", "”")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _raw(nodes: list) -> str:
    out = []
    for node in nodes:
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, list):
            out.append(_raw(node))
        elif isinstance(node, Env):
            if node.name in ("rSection",):
                out.append("\n\n## " + " ".join(_raw(a) for a in node.args) + "\n")
            elif node.args and node.name not in _ENV_ARGS:
                out.append("\n" + " | ".join(filter(None, (_tidy(_raw(a)) for a in node.args))) + "\n")
            out.append("\n" + _raw(node.body) + "\n")
        elif node.name in _DROP or re.match(r"fa[A-Z]", node.name):
            continue
        elif node.name == "href" and len(node.args) >= 2:
            url, shown = _tidy(_raw(node.args[0])), _raw(node.args[1])
            bare = re.sub(r"^(mailto:|tel:|https?://)", "", url)
            out.append(shown if bare.rstrip("/") in _tidy(shown) else f"{shown} ({bare})")
            out += [_raw(a) for a in node.args[2:]]
        elif node.name in ("url", "nolinkurl", "httplink"):
            out.append(" ".join(_raw(a) for a in node.args))
        elif node.name == "textcolor" and node.args:
            out.append(_raw(node.args[-1]))
        elif node.name in _STYLE:
            out.append(" ".join(_raw(a) for a in node.args) if len(node.args) != 1 else _raw(node.args[0]))
        elif node.name in _SECTION:
            out.append("\n\n" + _SECTION[node.name] + " ".join(_raw(a) for a in node.args) + "\n")
        elif node.name in ("item", "cvlistitem", "resumeItem", "cvitem*"):
            label = f"{node.opts[0]} " if node.opts else ""
            out.append("\n- " + label + " | ".join(filter(None, (_tidy(_raw(a)) for a in node.args))))
        elif len(node.args) >= 2:                        # an entry-like macro: its parts on one line
            out.append("\n" + " | ".join(filter(None, (_tidy(_raw(a)).replace("\n", " ") if i < len(node.args) - 1 else _tidy(_raw(a))
                                                    for i, a in enumerate(node.args)))) + "\n")
        elif node.args:
            out.append(_raw(node.args[0]))
        elif node.name in ("and",):
            out.append(" · ")
    return "".join(out)


def plain(nodes: list) -> str:
    """The text of parsed TeX as a reader sees it: sections as `## Title`, bullets as `- …`, the parts of an
    entry macro on one line separated by ` | `."""
    return _tidy(_raw(nodes))


def document_class(tex: str) -> str:
    m = re.search(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^{}]+)\}", strip_comments(tex))
    return m.group(1).strip() if m else ""


def split_document(nodes: list) -> tuple[list, list]:
    """(preamble nodes, body nodes) — the body is the `document` environment; a file without one is all body."""
    for i, node in enumerate(nodes):
        if isinstance(node, Env) and node.name == "document":
            return nodes[:i], node.body
    return [], nodes


def header_lines(preamble: list) -> list[tuple[str, str]]:
    """The personal data a class takes in the preamble: `(macro, text)` in the order written."""
    out = []
    for node in preamble:
        if isinstance(node, Cmd) and node.name in _HEADER and node.args:
            sep = " " if node.name == "name" else ", "
            texts = [t for t in (plain(a).replace("\n", ", ") for a in node.args) if t]
            if node.name == "social" and node.opts:
                texts = [f"{node.opts[0]}: {texts[0]}"] if texts else []
            if texts:
                out.append((node.name, sep.join(texts)))
    return out


# ---- outline: what the macros of a known class say -----------------------------------------------------

_KIND = [("summary", r"summary|profile|profil|about|objective|kurzprofil|über mich|zusammenfassung"),
         ("education", r"education|ausbildung|studium|academic|bildung|qualification"),
         ("work", r"experience|employment|work|beruf|career|praxis|positions"),
         ("skills", r"skill|kenntnisse|technolog|language|sprachen|competenc|tools|fähigkeiten|interests|interessen|hobbies")]


def section_kind(title: str) -> str:
    low = title.casefold()
    return next((kind for kind, pattern in _KIND if re.search(pattern, low)), "projects")


def _items(nodes: list) -> tuple[list[str], str]:
    """(the `\\item`s of the lists inside, the text that is not in a list)."""
    bullets, rest = [], []

    def walk(part: list, inside: bool) -> None:
        current: list | None = None
        for node in part:
            if isinstance(node, Cmd) and node.name == "item":
                current = [n for a in node.args for n in a]
                bullets.append(current)
            elif isinstance(node, Env):
                walk(node.body, True)
                current = None
            elif isinstance(node, list) and any(isinstance(n, (Env,)) or (isinstance(n, Cmd) and n.name == "item") for n in node):
                walk(node, inside)
            elif current is not None:
                current.append(node)
            elif not inside:
                rest.append(node)
    walk(nodes, False)
    return [b for b in (plain(b).replace("\n", " ") for b in bullets) if b], plain(rest).replace("\n", " ")


def _one(nodes: list) -> str:
    return plain(nodes).replace("\n", " ").strip()


def _entry(title, dates, subtitle, place, body: list, extra: str = "") -> ImportedEntry:
    bullets, rest = _items(body)
    return ImportedEntry(title=_one(title), dates=_one(dates), subtitle=_one(subtitle), place=_one(place),
                         bullets=[b for b in ([extra] if extra else []) + ([rest] if rest else []) + bullets if b])


def outline(tex_class: str, preamble: list, body: list) -> ImportProposal | None:
    """Sections, entries and bullets as the macros of the class name them — None for a class whose macros do
    not say (plain `article`): that needs a reader who understands the text."""
    if tex_class not in ("moderncv", "awesome-cv"):
        return None
    awesome = tex_class == "awesome-cv"
    head = dict()
    for macro, text in header_lines(preamble):
        head.setdefault(macro, []).append(text)
    name = " ".join(head.get("name") or head.get("firstname", []) + head.get("familyname", []) + head.get("lastname", []))
    contact = [t for macro in ("address", "phone", "mobile", "email", "homepage", "social", "linkedin", "github", "gitlab", "extrainfo")
               for t in head.get(macro, [])]
    proposal = ImportProposal(name=name, contact=contact)
    summary: list[str] = []
    section: ImportedSection | None = None
    section_title, kind = "", "projects"
    skills_titles: list[str] = []

    def skill(label: str, items: str) -> None:
        from ..profile import _split_items
        if items:
            label = label or section_title
            group = next((g for g in proposal.skills if g.label == label), None)
            if group is None:
                group = ImportedSkills(label=label)
                proposal.skills.append(group)
            group.items += [i for i in _split_items(items) if i not in group.items]
            if section_title and section_title not in skills_titles:
                skills_titles.append(section_title)

    def entry_section() -> ImportedSection:
        nonlocal section
        if section is None:
            section = ImportedSection(kind=kind if kind in ("education", "work") else "projects", title=section_title or "Projects")
            proposal.sections.append(section)
        return section

    def loose(text: str) -> None:
        """Text of a section outside an entry macro."""
        if not text:
            return
        if kind == "summary":
            summary.append(text)
        elif kind == "skills":
            label, _, items = text.partition(":")
            skill(label.strip() if items else "", (items or label).strip())
        else:
            target = entry_section()
            if not target.entries:
                target.entries.append(ImportedEntry(title=section_title))
            target.entries[-1].bullets.append(text)

    def walk(nodes: list) -> None:
        nonlocal section, section_title, kind
        pending: list = []

        def flush() -> None:
            text = _one(pending)
            pending.clear()
            loose(text)

        for node in nodes:
            if isinstance(node, Cmd) and node.name in ("section", "cvsection", "section*"):
                flush()
                section_title, section = _one(node.args[0]) if node.args else "", None
                kind = section_kind(section_title)
            elif isinstance(node, Cmd) and node.name == "cventry" and len(node.args) >= 5:
                flush()
                a = node.args
                if awesome:              # {position}{organisation}{location}{dates}{items}
                    made = _entry(a[0], a[3], a[1], a[2], a[4])
                else:                    # {dates}{title}{employer}{city}{grade}{description}
                    made = _entry(a[1], a[0], a[2], a[3], a[5] if len(a) > 5 else [], extra=_one(a[4]))
                if kind == "education" and awesome:      # awesome-cv: {degree}{school} — the school is the heading
                    made.title, made.subtitle = made.subtitle or made.title, made.title if made.subtitle else ""
                entry_section().entries.append(made)
            elif isinstance(node, Cmd) and node.name in ("cvitem", "cvskill", "cvline") and len(node.args) >= 2:
                flush()
                label, text = _one(node.args[0]), _one(node.args[1])
                if kind == "skills" or (kind == "projects" and not (section and section.entries) and label and "," in text):
                    skill(label, text)
                elif kind == "summary":
                    summary.append(text)
                elif label and kind in ("projects", "work", "education"):
                    entry_section().entries.append(ImportedEntry(title=label, bullets=[text] if text else []))
                else:
                    loose(text)
            elif isinstance(node, Cmd) and node.name == "cvitemwithcomment" and len(node.args) >= 2:
                flush()
                parts = [_one(a) for a in node.args]
                skill(section_title, f"{parts[0]} ({', '.join(p for p in parts[1:] if p)})" if any(parts[1:]) else parts[0])
            elif isinstance(node, Cmd) and node.name == "cvdoubleitem" and len(node.args) >= 4:
                flush()
                skill(_one(node.args[0]), _one(node.args[1]))
                skill(_one(node.args[2]), _one(node.args[3]))
            elif isinstance(node, Cmd) and node.name in ("cvlistitem", "cvlistdoubleitem"):
                flush()
                for arg in node.args:
                    loose(_one(arg))
            elif isinstance(node, Cmd) and node.name == "cvhonor" and len(node.args) >= 4:
                flush()
                a = node.args
                entry_section().entries.append(ImportedEntry(title=_one(a[0]), dates=_one(a[3]), subtitle=_one(a[1]), place=_one(a[2])))
            elif isinstance(node, Env) and node.name in ("cventries", "cvskills", "cvhonors", "cvparagraph", "center", "flushleft"):
                flush()
                walk(node.body)
            elif isinstance(node, Env) and node.name in ("itemize", "enumerate", "cvitems", "description"):
                flush()
                for bullet in _items([node])[0]:
                    loose(bullet)
            elif isinstance(node, Cmd) and (node.name in _DROP or node.name in ("subsection", "cvsubsection")):
                flush()
                if node.name in ("subsection", "cvsubsection") and node.args and kind not in ("summary", "skills"):
                    entry_section().entries.append(ImportedEntry(title=_one(node.args[0])))
            else:
                pending.append(node)
        flush()

    walk(body)
    proposal.summary = " ".join(summary)
    proposal.sections = [s for s in proposal.sections if s.entries]
    proposal.skills_title = skills_titles[0] if len(skills_titles) == 1 else "Skills"
    return proposal
