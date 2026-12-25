"""Layout — the things of a CV that are neither a fact nor the AI's to write, and that the app
changes itself: the **text of a header link** ("linkedin.com/in/…" → "LinkedIn"; the address the
link opens is never touched), the **title of a section** ("AI Projects" → "Projects"; its entries
stay), and the **postal address and phone number** of the header (`contact`, set in Settings only —
the AI can not change them).

A `Layout` comes from three places, the later one winning: the default of Settings, what one CV set
(the CV studio, or a request the AI recognised in the comment — a `LayoutRequest`, never LaTeX), and
it is applied by `render_cv`. Everything here is deterministic: a label is plain text of a few signs,
escaped when it is printed, and may only say what the link is; a rename must name a section the CV has.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from ..richtext import tex_escape

MAX_LABEL = 40
# Plain text only: letters, digits, spaces and a few signs. No backslash, brace, $, %, #, ^, ~, * — and
# whatever passes is escaped by `tex_escape` when it is printed.
_LABEL = re.compile(r"^[^\W_][\w .,&/+'()\-–:@]*$")
_TITLE = re.compile(r"^[^\W\d_][^\W\d_ &/+,'\-–]*(?:[ &/+,'\-–]+[^\W\d_]+)*$")
_HREF = re.compile(r"\\href\{([^{}]*)\}\{([^{}]*)\}")
# What a link's text may say besides the words of its own address.
_GENERIC = frozenset("profile profil website web site portfolio page seite my mein on auf code".split())
_SITE_NAMES = {"linkedin": "LinkedIn", "github": "GitHub", "gitlab": "GitLab", "xing": "XING", "orcid": "ORCID",
               "kaggle": "Kaggle", "stackoverflow": "Stack Overflow", "medium": "Medium", "behance": "Behance",
               "huggingface": "Hugging Face"}
MAX_CONTACT = 100
CONTACT_FIELDS = {"address": "Address", "phone": "Phone"}
# A phone number in a header line: digits with spaces, + ( ) - / . — at least six digits (a postcode has five)
_PHONE = re.compile(r"(?<![\w{/.])\+?\(?\d[\d ()\-/.]{4,}\d(?![\w}])")
_PHONE_VALUE = re.compile(r"^\+?[\d ()\-/.]{6,30}$")
_ADDRESS = re.compile(r"\\address\{((?:[^{}]|\{[^{}]*\})*)\}")
FIXED_TITLES = {"summary": "Professional Summary", "education": "Education", "work": "Work Experience"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _key(text: str) -> str:
    return _clean(text).casefold()


def label_problem(label: str) -> str | None:
    """Why `label` can not be the text of a link; None when it can."""
    if not label or len(label) > MAX_LABEL:
        return f"a link text has 1 to {MAX_LABEL} characters"
    if not _LABEL.match(label):
        return "a link text is plain text: letters, digits, spaces and . , & / + ' ( ) - : @"
    return None


def title_problem(title: str) -> str | None:
    """Why `title` can not be a section title; None when it can."""
    if not title or len(title) > MAX_LABEL:
        return f"a section title has 1 to {MAX_LABEL} characters"
    if not _TITLE.match(title):
        return "a section title is plain words (letters, spaces and & / + , ' -), without numbers"
    return None


def contact_problem(field: str, value: str) -> str | None:
    """Why `value` can not be the header's `field` ("address", "phone"); None when it can."""
    if field not in CONTACT_FIELDS:
        return "unknown field"
    if len(value) > MAX_CONTACT:
        return f"the {field} has at most {MAX_CONTACT} characters"
    if re.search(r"[\\{}$%^~\x00-\x1f]", value):
        return f"the {field} is plain text, without \\ {{ }} $ % ^ ~"
    if field == "phone" and (not _PHONE_VALUE.match(value) or sum(c.isdigit() for c in value) < 6):
        return "a phone number is digits, spaces and + ( ) - / . — at least six digits"
    return None


class Layout(BaseModel):
    """`link_labels`: link target ("linkedin", "github") → the text shown. `section_titles`: the title a
    section has in the CV files, in English ("AI Projects", "Work Experience") → the title printed.
    `contact`: "address" / "phone" → the text printed instead of the header's postal address / phone number."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    link_labels: dict[str, str] = {}
    section_titles: dict[str, str] = {}
    contact: dict[str, str] = {}

    @field_validator("contact", mode="before")
    @classmethod
    def _plain_contact(cls, value):
        if not isinstance(value, dict):
            raise ValueError("contact: must be an object")
        out = {}
        for field, text in value.items():
            if not isinstance(field, str) or not isinstance(text, str):
                raise ValueError("contact: texts only")
            text = _clean(text)
            if not text:
                continue                                  # an emptied field: as in the CV file
            problem = contact_problem(field, text)
            if problem:
                raise ValueError(f"contact: {problem}")
            out[field] = text
        return out

    @field_validator("link_labels", mode="before")
    @classmethod
    def _plain_labels(cls, value):
        if not isinstance(value, dict):
            raise ValueError("link_labels: must be an object")
        out = {}
        for target, label in value.items():
            if not isinstance(target, str) or not isinstance(label, str):
                raise ValueError("link_labels: texts only")
            label = _clean(label)
            if not label:
                continue                                  # an emptied field: as in the CV file
            problem = label_problem(label)
            if problem or not re.fullmatch(r"[\w.\-]{1,80}", target.strip()):
                raise ValueError(f"link_labels: {problem or 'unknown link'}")
            out[target.strip().casefold()] = label
        return out

    @field_validator("section_titles", mode="before")
    @classmethod
    def _plain_titles(cls, value):
        if not isinstance(value, dict):
            raise ValueError("section_titles: must be an object")
        out = {}
        for old, new in value.items():
            if not isinstance(old, str) or not isinstance(new, str):
                raise ValueError("section_titles: texts only")
            old, new = _clean(old), _clean(new)
            if not new or new == old:
                continue
            problem = title_problem(new)
            if problem or not old or len(old) > 80:
                raise ValueError(f"section_titles: {problem or 'unknown section'}")
            out[old] = new
        return out

    @classmethod
    def parse(cls, value) -> "Layout":
        """A Layout from stored or posted data. Raises ValueError with one plain sentence."""
        try:
            return cls.model_validate(value)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(part) for part in first["loc"])
            message = str(first["msg"]).removeprefix("Value error, ")
            raise ValueError(message if message.startswith(where.split(".")[0] or "\0") else f"{where}: {message}".strip(": ")) from None

    def merged(self, over: "Layout | None") -> "Layout":
        """This layout with what `over` sets on top."""
        if over is None:
            return self
        return Layout(link_labels={**self.link_labels, **over.link_labels},
                      section_titles={**self.section_titles, **over.section_titles},
                      contact={**self.contact, **over.contact})

    def __bool__(self) -> bool:
        return bool(self.link_labels or self.section_titles or self.contact)


class LayoutRequest(BaseModel):
    """What the AI may ask the app to change in the layout — data, never LaTeX. `link_label`: `target` is the
    link ("linkedin", "github"), `label` the text to show. `section_title`: `target` is the section's title
    as it is now ("AI Projects"), `label` the new title."""

    kind: Literal["link_label", "section_title"]
    target: str
    label: str


@dataclass(frozen=True)
class Link:
    target: str
    url: str
    text: str

    @property
    def name(self) -> str:
        return _SITE_NAMES.get(self.target, self.target)


@dataclass(frozen=True)
class Rejected:
    request: LayoutRequest
    reason: str


def _host(url: str) -> str:
    host = re.sub(r"^[a-z][a-z0-9+.\-]*://", "", url.strip(), flags=re.IGNORECASE).split("/")[0].split("@")[-1]
    return host.split(":")[0].casefold().removeprefix("www.")


def _comment_at(line: str) -> int:
    """Where the comment of a TeX line starts (an unescaped %); its length when it has none."""
    m = re.search(r"(?<!\\)%", line)
    return m.start() if m else len(line)


def _without_comments(text: str) -> str:
    return "\n".join(line[:_comment_at(line)] for line in text.splitlines())


def links(preamble: str) -> list[Link]:
    """The links of the CV's header whose text may be changed, in their order. The mail address is not one
    of them: an applicant-tracking system and a recruiter must be able to read it."""
    out: list[Link] = []
    for url, text in _HREF.findall(_without_comments(preamble or "")):
        if url.strip().casefold().startswith(("mailto:", "tel:")):
            continue
        host = _host(url)
        parts = host.split(".")
        target = parts[-2] if len(parts) >= 2 else host
        if not target or any(link.target == target for link in out):
            target = host
        if target and all(link.target != target for link in out):
            out.append(Link(target, url.strip(), text.strip()))
    return out


def apply_links(preamble: str, labels: dict[str, str]) -> str:
    """`preamble` with the text of every link that has a label replaced; the address stays as it is."""
    if not labels:
        return preamble
    by_url = {link.url: labels[link.target] for link in links(preamble) if link.target in labels}

    def swap(m: re.Match) -> str:
        label = by_url.get(m.group(1).strip())
        return m.group(0) if label is None else f"\\href{{{m.group(1)}}}{{{tex_escape(label)}}}"

    # line by line, and only before a "%": a link in a comment is not printed and is not touched
    out = []
    for line in preamble.splitlines(keepends=True):
        cut = _comment_at(line)
        out.append(_HREF.sub(swap, line[:cut]) + line[cut:])
    return "".join(out)


def _spans(preamble: str):
    """(field, start, end) of the postal address and the phone number in the printed header lines: the
    phone number is the first phone-like text outside a link; the address is the whole first \\address line
    with no link and no phone number in it."""
    found: dict[str, tuple[int, int]] = {}
    pos = 0
    for line in (preamble or "").splitlines(keepends=True):
        printed = line[:_comment_at(line)]
        for m in _ADDRESS.finditer(printed):
            body, at = m.group(1), pos + m.start(1)
            blanked = _HREF.sub(lambda h: " " * len(h.group(0)), body)
            phone = _PHONE.search(blanked)
            if phone and "phone" not in found:
                found["phone"] = (at + phone.start(), at + phone.end())
            elif not phone and "\\href" not in body and body.strip() and "address" not in found:
                lead = len(body) - len(body.lstrip())
                found["address"] = (at + lead, at + len(body.rstrip()))
        pos += len(line)
    return found


def contact(preamble: str) -> dict[str, str]:
    """The postal address and phone number the header prints, as they stand in the CV file (TeX source)."""
    return {field: preamble[a:b] for field, (a, b) in _spans(preamble).items()}


def apply_contact(preamble: str, values: dict[str, str]) -> str:
    """`preamble` with the header's postal address and phone number replaced by `values`; the e-mail and the
    links stay as they are. A field the header does not have is not added."""
    spans = sorted(((a, b, values[f]) for f, (a, b) in _spans(preamble).items() if values.get(f)), reverse=True)
    for a, b, text in spans:
        preamble = preamble[:a] + tex_escape(text) + preamble[b:]
    return preamble


def apply_header(preamble: str, layout: "Layout | None") -> str:
    """The header as `layout` prints it: link texts, postal address and phone number."""
    layout = layout or Layout()
    return apply_links(apply_contact(preamble, layout.contact), layout.link_labels)


def describe_contact(layout: "Layout", profile, before_tex: str) -> list[str]:
    """What the header's address and phone number now print that the CV `before_tex` did not — for the user."""
    have = contact(profile.preamble)
    return [f"The {CONTACT_FIELDS[f].lower()} in the header reads “{layout.contact[f]}”."
            for f in CONTACT_FIELDS if f in have and f in layout.contact and tex_escape(layout.contact[f]) not in (before_tex or "")]


def section_titles(profile) -> list[str]:
    """The section titles a CV of this Profile prints (in English), in the page's order — what a rename names."""
    projects = list(dict.fromkeys(e.section_title for e in profile.entries if e.section == "projects"))
    return [FIXED_TITLES["summary"], FIXED_TITLES["education"], FIXED_TITLES["work"], *projects, profile.skills_title]


def _may_say(label: str, link: Link) -> bool:
    """A link's text may only say what the link is: words of its own address, the site's name, or a plain
    word such as "profile". It is not a place for a claim."""
    own = (link.url + " " + link.text + " " + link.name).casefold()
    words = re.findall(r"[^\W_]+", label.casefold())
    return bool(words) and all(word in own or word in _GENERIC for word in words)


def resolve(requests: Sequence[LayoutRequest], profile) -> tuple[Layout, list[Rejected]]:
    """The valid requests as a Layout, and the ones that can not be done, each with the reason in the user's
    words. Nothing is guessed: a request names a link or a section the CV has, or it is rejected."""
    found = links(profile.preamble)
    titles = {_key(t): t for t in section_titles(profile)}
    labels: dict[str, str] = {}
    renames: dict[str, str] = {}
    rejected: list[Rejected] = []
    for request in requests:
        label, target = _clean(request.label), _key(request.target)
        if request.kind == "link_label":
            link = next((l for l in found if target in (l.target, l.name.casefold(), _host(l.url))), None)
            if link is None and (target in ("email", "e-mail", "mail") or "@" in target or target.startswith("mailto")):
                rejected.append(Rejected(request, "The e-mail address stays as it is: an applicant-tracking system "
                                                  "and a recruiter must be able to read it."))
            elif link is None:
                have = ", ".join(l.name for l in found) or "none"
                rejected.append(Rejected(request, f"Your CV header has no link “{_clean(request.target)[:40]}” (it has: {have})."))
            elif (problem := label_problem(label)) is not None:
                rejected.append(Rejected(request, f"“{label[:60]}” can not be a link text — {problem}."))
            elif not _may_say(label, link):
                rejected.append(Rejected(request, f"The text of the {link.name} link may only name the link "
                                                  f"(for example “{link.name}”), not say something else."))
            elif label != link.text:
                labels[link.target] = label
        else:
            title = titles.get(target)
            if title is None:
                have = ", ".join(titles.values())
                rejected.append(Rejected(request, f"Your CV has no section “{_clean(request.target)[:40]}” (it has: {have})."))
            elif (problem := title_problem(label)) is not None:
                rejected.append(Rejected(request, f"“{label[:60]}” can not be a section title — {problem}."))
            elif label != title:
                renames[title] = label
    return Layout(link_labels=labels, section_titles=renames), rejected


def describe(layout: Layout, profile) -> list[str]:
    """What the layout changes in a CV of this Profile, one sentence each — for the user."""
    out = []
    for link in links(profile.preamble):
        if link.target in layout.link_labels:
            out.append(f"The {link.name} link reads “{layout.link_labels[link.target]}” and still opens {link.url}.")
    for title in section_titles(profile):
        if title in layout.section_titles:
            out.append(f"The section “{title}” is titled “{layout.section_titles[title]}”; its entries are unchanged.")
    return out


def view(profile, default: Layout, own: Layout) -> dict:
    """For the UI: every link and section title with what is printed and why (`source`: "this_cv" — set for
    this CV, "default" — Settings, "cv_file" — as it stands in the CV files); `inherited` is what would be
    printed without this CV's own change."""
    def source(key: str, mine: dict, theirs: dict) -> str:
        return "this_cv" if key in mine else "default" if key in theirs else "cv_file"

    effective = default.merged(own)
    return {
        "links": [{"target": l.target, "name": l.name, "url": l.url, "original": l.text,
                   "label": effective.link_labels.get(l.target, l.text), "inherited": default.link_labels.get(l.target, l.text),
                   "source": source(l.target, own.link_labels, default.link_labels)} for l in links(profile.preamble)],
        "sections": [{"title": t, "printed": effective.section_titles.get(t, t), "inherited": default.section_titles.get(t, t),
                      "source": source(t, own.section_titles, default.section_titles)} for t in section_titles(profile)],
    }
