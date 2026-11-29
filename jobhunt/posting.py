"""Posting — the text of a job ad: fetched from the job link when the site allows it, and checked
for the things that rule a job out for a working student (DESIGN §4.4, §7).

`fetch_posting` is the only place where the app requests a URL that came from outside, so the SSRF
rules live here: http/https only, public addresses only (checked again on every redirect, which is
followed by hand), 10 s, 2 MB, no cookies, no credentials, a plain browser User-Agent.
The page is untrusted: only its visible text is kept.
"""
from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Callable, Iterable
from urllib.parse import urljoin, urlsplit

import httpx

MIN_CHARS = 400
MAX_BYTES = 2_000_000
MAX_REDIRECTS = 3
TIMEOUT = 10.0
MAX_LINKS = 3                       # links of one lead tried per click
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/130.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}
# Never requested: the site forbids automated reading and answers with a login wall anyway.
NEVER_FETCH = {"linkedin.com": "LinkedIn"}
_BOARDS = ("linkedin", "indeed", "stepstone", "xing", "glassdoor", "arbeitsagentur", "join.", "monster", "kununu",
           "jobware", "workwise", "jobteaser", "stellenanzeigen", "jooble", "google.")


class PostingError(Exception):
    pass


class PostingBlocked(PostingError):
    """The posting could not be read (refused URL, login wall, error status, too little text)."""


class PostingTooLarge(PostingError):
    """The page is larger than 2 MB."""


@dataclass(frozen=True)
class PostingText:
    text: str
    url: str                        # where the text finally came from (after redirects)


# ---- SSRF guard ---------------------------------------------------------------------------------

def _system_resolve(host: str) -> list[str]:
    return [info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _checked(url: str, resolve: Callable[[str], Iterable[str]]) -> str:
    """The URL if it is http(s) to a public host — else PostingBlocked. No request is made."""
    try:
        parts = urlsplit(url.strip())
        host, _ = parts.hostname, parts.port                      # .port raises on a malformed port
    except ValueError:
        raise PostingBlocked("not a valid link") from None
    if parts.scheme not in ("http", "https") or not host:
        raise PostingBlocked("only http and https links can be fetched")
    if parts.username is not None or parts.password is not None:
        raise PostingBlocked("links with a user name are not fetched")
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise PostingBlocked("local addresses are not fetched")
    try:
        ipaddress.ip_address(host)
        addresses = [host]
    except ValueError:
        try:
            addresses = list(resolve(host))
        except OSError:
            raise PostingBlocked(f"{host} could not be found") from None
    if not addresses or not all(_is_public(a) for a in addresses):
        raise PostingBlocked("local and private addresses are not fetched")
    return parts.geturl()


# ---- HTML → visible text ------------------------------------------------------------------------

_SKIP = {"script", "style", "noscript", "template", "svg", "iframe", "nav", "header", "footer", "aside", "form",
         "button", "select", "head", "dialog"}
_BLOCK = {"p", "div", "section", "article", "main", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "tr",
          "blockquote", "pre", "dl", "dt", "dd", "hr", "figure", "body"}
_VOID = {"br", "hr", "img", "input", "meta", "link", "source", "wbr", "area", "base", "col", "embed", "track"}


class _Text(HTMLParser):
    """Collects the visible text of a page: all of it, and what is inside <main> / <article>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: dict[str, list[str]] = {"all": [], "main": [], "article": []}
        self.inside = {"main": 0, "article": 0}
        self.skipping: list[str] = []
        self.json_ld: list[str] = []
        self._ld: list[str] | None = None

    def _emit(self, text: str) -> None:
        self.parts["all"].append(text)
        for region, depth in self.inside.items():
            if depth:
                self.parts[region].append(text)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "script" and dict(attrs).get("type", "").lower().strip() == "application/ld+json":
            self._ld = []
        if tag in _VOID:
            if tag == "br" and not self.skipping:
                self._emit("\n")
            return
        if self.skipping or tag in _SKIP:
            self.skipping.append(tag)
            return
        if tag in self.inside:
            self.inside[tag] += 1
        if tag == "li":
            self._emit("\n- ")
        elif tag in _BLOCK:
            self._emit("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._ld is not None:
            self.json_ld.append("".join(self._ld))
            self._ld = None
        if self.skipping:
            if tag in self.skipping:                               # tolerate unclosed tags inside
                while self.skipping.pop() != tag:
                    pass
            return
        if tag in _BLOCK:
            self._emit("\n\n")
        if tag in self.inside and self.inside[tag]:
            self.inside[tag] -= 1

    def handle_data(self, data: str) -> None:
        if self._ld is not None:
            self._ld.append(data)
        elif not self.skipping:
            self._emit(data)

    def text(self, region: str = "all") -> str:
        return _tidy("".join(self.parts[region]))


def _tidy(raw: str) -> str:
    """One paragraph per block, single blank lines, `- ` list items; no control characters."""
    raw = "".join(ch for ch in raw.replace("\xa0", " ").replace("\r", "\n") if ch >= " " or ch == "\n")
    lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in raw.split("\n")]
    out: list[str] = []
    for line in lines:
        if not line:
            if out and out[-1] != "":
                out.append("")
        elif out and out[-1] == "-":                              # "<li><p>text</p></li>"
            out[-1] = f"- {line}"
        elif len(out) >= 2 and out[-1] == "" and out[-2] == "-":
            out[-2:] = [f"- {line}"]
        else:
            out.append(line)
    return "\n".join(line for line in out if line != "-").strip()


# Tags that are still in the text after one pass: the markup was (partly) escaped twice, as in
# db.jobs' "&lt;p&gt;<p>…". Only real HTML tags — "List<String>" and "a < b" are text.
_LEFTOVER_TAG = re.compile(r"</?(?:p|br|ul|ol|li|div|span|strong|b|i|em|u|h[1-6])\s*/?>", re.IGNORECASE)


def html_to_text(markup: str) -> str:
    parser = _Text()
    parser.feed(markup)
    parser.close()
    text = parser.text()
    if _LEFTOVER_TAG.search(text):
        again = _Text()
        again.feed(text)
        again.close()
        text = again.text()
    return text


def pdf_to_text(data: bytes) -> str | None:
    """The text of a PDF posting (some employers link a PDF). None when it has less than 400
    characters (a scan) or cannot be read. Untrusted input: at most 10 pages, text only."""
    import io
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return None
        text = _tidy("\n\n".join((page.extract_text() or "") for page in list(reader.pages)[:10]))
    except Exception:                                             # a broken file is a blocked posting
        return None
    return text if len(text) >= MIN_CHARS else None


def _job_posting_description(node: Any, depth: int = 0) -> str | None:
    if depth > 6:
        return None
    if isinstance(node, list):
        return next((d for d in (_job_posting_description(n, depth + 1) for n in node) if d), None)
    if not isinstance(node, dict):
        return None
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    if "JobPosting" in kinds and isinstance(node.get("description"), str):
        return node["description"]
    return _job_posting_description(node.get("@graph"), depth + 1)


def extract_posting(markup: str) -> str | None:
    """The posting text of an HTML page: JSON-LD `JobPosting.description` if it has one, else the
    visible text of <main>, <article> or the body. None when there is less than 400 characters."""
    parser = _Text()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:                                             # a broken page is a blocked page
        return None
    for block in parser.json_ld:
        try:
            description = _job_posting_description(json.loads(block))
        except (ValueError, RecursionError):
            continue
        if description:
            if "<" not in description and "&lt;" in description:  # HTML escaped twice
                description = html.unescape(description)
            text = html_to_text(description)
            if len(text) >= MIN_CHARS:
                return text
    for region in ("main", "article", "all"):
        text = parser.text(region)
        if len(text) >= MIN_CHARS:
            return text
    return None


# ---- fetch --------------------------------------------------------------------------------------

def fetch_posting(url: str, http: httpx.Client | None = None,
                  resolve: Callable[[str], Iterable[str]] = _system_resolve) -> PostingText:
    """Read the posting text behind a job link. Raises PostingBlocked / PostingTooLarge.
    `http` and `resolve` are the seams tests use (an httpx client on a mock transport, a fake DNS)."""
    own = http is None
    client = http or httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False)
    try:
        current = _checked(url, resolve)
        for _ in range(MAX_REDIRECTS + 1):
            client.cookies.clear()
            request = client.build_request("GET", current, headers=HEADERS, timeout=TIMEOUT)
            try:
                response = client.send(request, stream=True, follow_redirects=False)
            except httpx.HTTPError as exc:
                raise PostingBlocked(f"the site did not answer ({type(exc).__name__})") from None
            try:
                if response.status_code in (301, 302, 303, 307, 308) and response.headers.get("location"):
                    current = _checked(urljoin(current, response.headers["location"]), resolve)
                    continue
                if response.status_code != 200:
                    raise PostingBlocked(f"the site answered {response.status_code}")
                kind = response.headers.get("content-type", "text/html").split(";")[0].strip().lower()
                if kind not in ("text/html", "application/xhtml+xml", "application/pdf"):
                    raise PostingBlocked(f"not a web page ({kind})")
                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > MAX_BYTES:
                    raise PostingTooLarge("the page is larger than 2 MB")
                chunks, size = [], 0
                try:
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise PostingTooLarge("the page is larger than 2 MB")
                        chunks.append(chunk)
                except httpx.HTTPError as exc:
                    raise PostingBlocked(f"the site stopped answering ({type(exc).__name__})") from None
                body = b"".join(chunks)
                markup = body.decode(response.charset_encoding or "utf-8", errors="replace")
            finally:
                response.close()
            if kind == "application/pdf":
                text = pdf_to_text(body)
                if text is None:
                    raise PostingBlocked("the PDF has no readable text (a scan?)")
                return PostingText(text=text, url=current)
            text = extract_posting(markup)
            if text is None:
                raise PostingBlocked("the page shows no posting text (a login wall, or it needs JavaScript)")
            return PostingText(text=text, url=current)
        raise PostingBlocked("too many redirects")
    finally:
        if own:
            client.close()


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def candidate_links(lead: dict) -> tuple[list[str], list[str]]:
    """(links worth trying — the company's own site before job boards, names of sites never fetched)."""
    urls = [lead.get("url") or ""] + [p.get("url") or "" for p in lead.get("platforms") or []]
    names = {(p.get("url") or ""): (p.get("name") or "") for p in lead.get("platforms") or []}
    wanted, never = [], []
    for url in dict.fromkeys(u for u in urls if u):
        host = _host(url)
        blocked = next((label for domain, label in NEVER_FETCH.items() if host == domain or host.endswith("." + domain)), None)
        if blocked:
            never.append(blocked)
        elif host:
            wanted.append(url)

    def is_board(url: str) -> bool:
        if re.search(r"company|career|karriere|unternehmen", names.get(url, ""), re.IGNORECASE):
            return False
        return any(board in _host(url) + "." for board in _BOARDS)

    return sorted(wanted, key=is_board), list(dict.fromkeys(never))


def fetch_for_lead(lead: dict, fetch: Callable[[str], PostingText], limit: int = MAX_LINKS) -> PostingText:
    """Try the lead's links in order until one gives the posting. PostingBlocked names what was tried."""
    links, never = candidate_links(lead)
    tried: list[str] = []
    for url in links[:limit]:
        try:
            return fetch(url)
        except PostingError:
            tried.append(_host(url))
    parts = []
    if tried:
        parts.append("tried " + ", ".join(tried))
    if never:
        parts.append(" and ".join(never) + " does not allow automated reading")
    raise PostingBlocked("Could not read the posting" + (f" ({'; '.join(parts)})" if parts else " (this job has no link)")
                         + ". Open the job page and paste the text here.")


# ---- working-student check ----------------------------------------------------------------------

MAX_HOURS = 20
_WS = re.compile(r"werkstudent|werkstudierende|working[\s-]*student|student\s+assistant|studentische[rs]?\s+\w+|"
                 r"student(?:en)?job|studentenjob|enrolled\s+(?:at|in)\b|immatrikuliert|eingeschrieben", re.IGNORECASE)
_FULL_TIME = re.compile(r"\bvollzeit|\bfull[\s-]?time\b", re.IGNORECASE)
_INTERNSHIP = re.compile(r"prakti(?:kum|kant|ka)\w*|\binternships?\b|\binterns?\b", re.IGNORECASE)
_NUM = r"(\d{1,2}(?:[.,]\d)?)"
_HOURS = re.compile(
    _NUM + r"(?:\s*(?:-|–|—|bis|to)\s*" + _NUM + r")?\s*"
    r"(?:(?P<weekly_unit>wochenstunden)|h|hrs?|hours?|std|stunden)\b\.?"
    r"(?P<week>\s*(?:/|per|pro|je|a|die|in der)?\s*(?:week|woche|wk)\b)?", re.IGNORECASE)


@dataclass(frozen=True)
class WsCheck:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    hours: str | None = None        # e.g. "16–20 h/week"

    def to_dict(self) -> dict:
        return {"ok": self.ok, "reasons": list(self.reasons), "hours": self.hours}


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def _fmt(value: float) -> str:
    return str(int(value)) if value == int(value) else str(value)


def _weekly_hours(text: str) -> tuple[float, float] | None:
    """(low, high) hours per week the posting states. A figure without "per week" only counts when
    it is a typical full-time week (35–42), so "24 Stunden am Tag" is not read as a week."""
    fallback = None
    for m in _HOURS.finditer(text):
        low = _number(m.group(1))
        high = _number(m.group(2)) if m.group(2) else low
        if m.group("week") or m.group("weekly_unit"):
            return (min(low, high), max(low, high))
        if fallback is None and 35 <= high <= 42 and low == high:
            fallback = (low, high)
    return fallback


def working_student_check(text: str) -> WsCheck:
    """Deterministic: does the posting look like something a working student (≤ 20 h/week) can take?"""
    reasons: list[str] = []
    is_ws = bool(_WS.search(text))
    week = _weekly_hours(text)
    hours = None
    if week:
        low, high = week
        hours = (f"{_fmt(low)}–{_fmt(high)}" if low != high else _fmt(high)) + " h/week"
        if high > MAX_HOURS:
            reasons.append(f"Asks for {hours} — a working student may work at most {MAX_HOURS} h/week during the semester.")
    if _FULL_TIME.search(text) and not is_ws:
        reasons.append("Looks like a full-time role: it says full-time / Vollzeit and never mentions working students.")
    if _INTERNSHIP.search(text) and not is_ws:
        reasons.append("Looks like an internship (Praktikum), not a working-student job.")
    return WsCheck(ok=not reasons, reasons=reasons, hours=hours)


def save_posting(store, lead_id: int, text: str, source: str, at: str, url: str | None = None) -> dict:
    """Store the posting of a lead together with its working-student check."""
    return store.put_posting(lead_id, text, source, at, url=url, ws_check=working_student_check(text).to_dict())
