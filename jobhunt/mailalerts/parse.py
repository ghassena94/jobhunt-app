"""Job-alert e-mails → jobs (T191). Pure, no AI: an alert e-mail is a list of cards — title, company, place, link.

LinkedIn sends a plain-text part ("Jobangebot ansehen: <link>" / "View job: <link>" under each card). Indeed and
Glassdoor are read from the HTML part: every link to a job page (Indeed `jk=<id>`, Glassdoor `jl=` / `jobListingId=`)
is one card; its link text (or the first text of the card) is the title, the next texts are company and place.

StepStone (T203) is different: a card's link is a personal click-tracking link that names no job. `parse_stepstone`
returns the cards with that link in `link` and no `url` / `key` yet; `stepstone.py` asks the link once for the job
id (the only network step — this module stays pure). The text part is read first (it cuts long titles later than
the HTML does), the HTML part otherwise. Only the matches of the user's search are cards: the block "Andere
Bewerber interessierten sich auch für diese Jobs" and every link after it (more jobs, settings, unsubscribe,
footer) are never returned — so they can never be requested.

Security: alert links carry one-time login tokens (otpToken, midToken, …). Only the job's own clean address is kept.
"""
from __future__ import annotations

import html as htmlmod
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlsplit

SOURCES = ("linkedin", "indeed", "glassdoor", "stepstone")
LABEL = {"linkedin": "LinkedIn alert", "indeed": "Indeed alert", "glassdoor": "Glassdoor alert", "stepstone": "StepStone alert"}


@dataclass(frozen=True)
class AlertJob:
    source: str              # "linkedin" | "indeed" | "glassdoor" | "stepstone"
    title: str
    company: str
    location: str
    url: str                 # the clean job address — never a tracking or login link ("" until `link` is resolved)
    key: str                 # dedupe key: "li:<id>", "in:<jk>", "gd:<id>", "ss:<id>"
    link: str = ""           # StepStone only: the card's personal click link, to be asked once for the job id — never stored


def source_of(sender: str) -> str | None:
    s = (sender or "").casefold()
    for name in SOURCES:
        if f"{name}." in s or f"@{name}" in s:
            return name
    return None


def _line(text: str) -> str:
    return re.sub(r"\s+", " ", htmlmod.unescape(text or "")).strip()


# ---- LinkedIn (plain text) ---------------------------------------------------------------------------------------

_LI_VIEW = re.compile(r"(?:Jobangebot ansehen|View job|Job anzeigen)\s*:\s*(\S+)", re.IGNORECASE)
_LI_ID = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#\s]*?-)?(\d{6,})")
_LI_SKIP = ("ihre jobbenachrichtigung", "your job alert", "neue jobs", "new jobs")


def parse_linkedin(text: str) -> list[AlertJob]:
    jobs: list[AlertJob] = []
    for block in re.split(r"\n-{10,}\s*\n", text or ""):
        m = _LI_VIEW.search(block)
        if not m:
            continue
        ident = _LI_ID.search(m.group(1))
        if not ident:
            continue
        lines = [_line(l) for l in block[:m.start()].splitlines() if _line(l)]
        lines = [l for l in lines if not l.casefold().startswith(_LI_SKIP)]
        if len(lines) < 2:
            continue
        title, company = lines[0], lines[1]
        location = lines[2] if len(lines) > 2 else ""
        jobs.append(AlertJob("linkedin", title, company, location, f"https://www.linkedin.com/jobs/view/{ident.group(1)}/",
                             "li:" + ident.group(1)))
    return jobs


# ---- HTML cards (Indeed, Glassdoor) ------------------------------------------------------------------------------

class _Tokens(HTMLParser):
    """The HTML as a flat list: ("text", t) and ("link", href, text). Style and script are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[tuple] = []
        self._href: str | None = None
        self._link_text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head"):
            self._skip += 1
        elif tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._link_text = []

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head"):
            self._skip = max(0, self._skip - 1)
        elif tag == "a" and self._href is not None:
            self.out.append(("link", self._href, _line(" ".join(self._link_text))))
            self._href = None

    def handle_data(self, data):
        if self._skip:
            return
        text = _line(data)
        if not text:
            return
        if self._href is not None:
            self._link_text.append(text)
        else:
            self.out.append(("text", text))


def _tokens(html: str) -> list[tuple]:
    parser = _Tokens()
    parser.feed(html or "")
    parser.close()
    return parser.out


def _query_value(href: str, *names: str) -> str | None:
    """A parameter of the link — also inside a redirect link that carries the job address as a parameter."""
    for _ in range(3):
        parts = urlsplit(href)
        query = parse_qs(parts.query)
        for name in names:
            value = (query.get(name) or [""])[0]
            if re.fullmatch(r"[A-Za-z0-9_-]{4,40}", value):
                return value
        inner = next((unquote(v[0]) for v in query.values() if v and v[0].startswith(("http", "%2F", "/"))), None)
        if not inner:
            return None
        href = inner
    return None


def _indeed_id(href: str) -> str | None:
    if "indeed." not in href.casefold():
        return None
    return _query_value(href, "jk", "vjk")


def _glassdoor_id(href: str) -> str | None:
    if "glassdoor." not in href.casefold():
        return None
    value = _query_value(href, "jl", "jobListingId")
    if value:
        return value
    m = re.search(r"[_-]JV_[A-Z0-9_]*?KO\d+,\d+_KE\d+,\d+\.htm\?jl=(\d+)|/job-listing/[^?#]*?-(\d{6,})\.htm", href)
    return next((g for g in (m.groups() if m else ()) if g), None)


_NOISE = re.compile(r"^(neu|new|jetzt bewerben|apply now|schnell bewerben|easy apply|einfach bewerben|"
                    r"\d+\s*(tag|tage|day|days|std|h|stunden|hours?)\b.*|vor \d+.*|heute|today|gerade (veröffentlicht|eingestellt)|"
                    r"\d[\d.,]*\s*★?|[★☆]+.*|\d+[.,]\d\s*★?|bewertung.*)$", re.IGNORECASE)


def _cards(html: str, source: str, ident) -> list[AlertJob]:
    tokens = _tokens(html)
    jobs: dict[str, AlertJob] = {}
    for i, token in enumerate(tokens):
        if token[0] != "link":
            continue
        job_id = ident(token[1])
        if not job_id or f"{source}:{job_id}" in jobs:
            continue
        texts: list[str] = []
        for later in tokens[i + 1:]:
            if later[0] == "link" and ident(later[1]) not in (None, job_id):
                break                                    # the next card
            text = later[1] if later[0] == "text" else later[2]
            if text and not _NOISE.match(text) and text not in texts:
                texts.append(text)
            if len(texts) >= 4:
                break
        title = token[2] if token[2] and not _NOISE.match(token[2]) else (texts.pop(0) if texts else "")
        texts = [t for t in texts if t != title]
        if not title or not texts:
            continue
        company, location = texts[0], texts[1] if len(texts) > 1 else ""
        url = (f"https://de.indeed.com/viewjob?jk={job_id}" if source == "indeed"
               else f"https://www.glassdoor.de/job-listing/j?jl={job_id}")
        key = ("in:" if source == "indeed" else "gd:") + job_id
        jobs[f"{source}:{job_id}"] = AlertJob(source, title, company, location, url, key)
    return list(jobs.values())


def parse_indeed(html: str) -> list[AlertJob]:
    return _cards(html, "indeed", _indeed_id)


def parse_glassdoor(html: str) -> list[AlertJob]:
    return _cards(html, "glassdoor", _glassdoor_id)


# ---- StepStone: cards with a click link ----------------------------------------------------------------------------

_SS_LINK = re.compile(r"https://click\.stepstone\.de/\S+")
# A whole line that ends the matches: the recommendations ("other applicants …") and the links below the cards.
# (A whole line, not a word: "Werkstudent Datenschutz" is a job.)
_SS_END = re.compile(r"andere bewerber\S* interessier.*|other (applicants|candidates) (were )?also.*|weitere passende jobs.*|(show |view )?more matching jobs.*|"
                     r"e-mail-einstellungen.*|(manage )?e-?mail settings|diese e-mail abbestellen|unsubscribe.*|nutzungsbedingungen|datenschutzerklärung|"
                     r"kontakt|impressum|-{10,}", re.IGNORECASE)
# Never the title of a card, whatever the layout becomes: a link that changes the subscription must not be requested.
_SS_NEVER = re.compile(r"abbestell|abmeld|unsubscribe|opt.?out|einstellungen|settings|deaktivier|pausier|löschen|kündig", re.IGNORECASE)


def _ss_end(text: str) -> bool:
    return bool(_SS_END.fullmatch(text))


def _ss_title(text: str) -> str:
    """StepStone cuts a long title with "..." — kept as one "…"."""
    return re.sub(r"\s*(\.{3}|…)$", "…", text)


def _ss_card(title: str, company: str, location: str, link: str) -> AlertJob | None:
    if not title or not company or _ss_end(title) or _SS_NEVER.search(title) or _SS_LINK.match(company) or not _SS_LINK.fullmatch(link):
        return None
    return AlertJob("stepstone", _ss_title(title), company, location, "", "", link)


def _stepstone_text(text: str) -> list[AlertJob]:
    """Text part: a title line, the click link on the next line, then company and place — up to the first end mark."""
    lines = [_line(l) for l in (text or "").splitlines()]
    start = next((i for i, l in enumerate(lines) if _SS_LINK.fullmatch(l)), len(lines))       # the rule under the headline is no end
    end = next((i for i in range(start, len(lines)) if _ss_end(lines[i])), len(lines))
    cards = []
    for i in range(max(start, 1), end):
        if not _SS_LINK.fullmatch(lines[i]) or i + 1 >= end:
            continue
        place = lines[i + 2] if i + 2 < end and not _SS_LINK.match(lines[i + 2]) else ""
        card = _ss_card(lines[i - 1], lines[i + 1], place, lines[i])
        if card:
            cards.append(card)
    return cards


def _stepstone_html(html: str) -> list[AlertJob]:
    """HTML part: a click link with a text (the title; the logo link before it has none), then company and place."""
    tokens = _tokens(html)
    cards = []
    for i, token in enumerate(tokens):
        text = token[1] if token[0] == "text" else token[2]
        if _ss_end(text):
            break
        if token[0] != "link" or not token[2]:
            continue
        after = []
        for later in tokens[i + 1:i + 3]:
            if later[0] != "text" or _ss_end(later[1]):
                break
            after.append(later[1])
        if len(after) == 2:
            card = _ss_card(token[2], after[0], after[1], token[1])
            if card:
                cards.append(card)
    return cards


def parse_stepstone(text: str, html: str) -> list[AlertJob]:
    """The cards of a StepStone alert — each with its click `link`, without `url` and `key` (see `stepstone.py`)."""
    cards, other = _stepstone_text(text), _stepstone_html(html)
    if not cards:
        return other
    if len(other) == len(cards):                 # the same cards twice: the part that cut the title later has more of it
        cards = [c if len(c.title) >= len(o.title) or (c.company, c.location) != (o.company, o.location)
                 else AlertJob(c.source, o.title, c.company, c.location, "", "", c.link) for c, o in zip(cards, other)]
    return cards


# ---- one e-mail --------------------------------------------------------------------------------------------------

CONFIRMATION = re.compile(r"aktiviert|activated|bestätig|confirm|synchronisiert|willkommen|welcome|bewertungen|reviews", re.IGNORECASE)


def parse_mail(sender: str, subject: str, text: str, html: str) -> tuple[str | None, list[AlertJob], bool]:
    """(source, jobs, is_alert): `is_alert` is False for a mail of the site that is no job list (a confirmation,
    a newsletter) — it yields no job and is not counted as unreadable."""
    source = source_of(sender)
    if source is None:
        return None, [], False
    if source == "linkedin":
        jobs = parse_linkedin(text)
    elif source == "indeed":
        jobs = parse_indeed(html)
    elif source == "stepstone":
        jobs = parse_stepstone(text, html)
    else:
        jobs = parse_glassdoor(html)
    return source, jobs, bool(jobs) or not CONFIRMATION.search(subject or "")

