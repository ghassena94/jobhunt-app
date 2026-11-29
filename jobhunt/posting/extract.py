"""A fetched page → the posting's text and the site's structured fields. The page is untrusted: only
its visible text is kept (JSON-LD `JobPosting.description` if there is one, else <main> / <article> / body)."""
from __future__ import annotations

import html
import json
import re
from datetime import date
from html.parser import HTMLParser
from typing import Any



MIN_CHARS = 400                     # less text than this is no posting (a cookie wall, a teaser)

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


def _job_posting(node: Any, depth: int = 0) -> dict | None:
    """The first schema.org JobPosting with a description in a JSON-LD value."""
    if depth > 6:
        return None
    if isinstance(node, list):
        return next((d for d in (_job_posting(n, depth + 1) for n in node) if d), None)
    if not isinstance(node, dict):
        return None
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    if "JobPosting" in kinds and isinstance(node.get("description"), str):
        return node
    return _job_posting(node.get("@graph"), depth + 1)


_UNITS = {"HOUR": "h", "DAY": "day", "WEEK": "week", "MONTH": "month", "YEAR": "year"}


def _amount(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:.2f}"


def money(low: float, high: float, currency: str, unit: str) -> str:
    amount = _amount(low) if low == high else f"{_amount(low)}–{_amount(high)}"
    return f"{amount} {'€' if currency == 'EUR' else currency}/{unit}"


def _number_of(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(str(value).replace(",", ".")) if isinstance(value, (int, float, str)) else None
    except ValueError:
        return None
    return number if number is not None and 0 < number < 10_000_000 else None


def _iso_day(value: Any) -> str | None:
    if not isinstance(value, str) or not re.match(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return None


def _meta(job: dict) -> dict:
    """What a JobPosting states as data: employment type(s), dates, remote, pay. A field that is
    missing or not in the expected shape is left out — nothing is inferred."""
    meta: dict[str, Any] = {}
    kinds = job.get("employmentType")
    kinds = [kinds] if isinstance(kinds, str) else kinds if isinstance(kinds, list) else []
    kinds = [k.strip().upper().replace(" ", "_").replace("-", "_") for k in kinds if isinstance(k, str)]
    kinds = [k for k in kinds if re.fullmatch(r"[A-Z_]{3,20}", k)]
    if kinds:
        meta["employment"] = list(dict.fromkeys(kinds))
    for key, field_name in (("posted", "datePosted"), ("valid_through", "validThrough")):
        day = _iso_day(job.get(field_name))
        if day:
            meta[key] = day
    if job.get("jobLocationType") == "TELECOMMUTE":
        meta["remote"] = True
    salary = job.get("baseSalary")
    value = salary.get("value") if isinstance(salary, dict) else None
    if isinstance(value, dict) and isinstance(salary.get("currency"), str) and re.fullmatch(r"[A-Z]{3}", salary["currency"]):
        unit = _UNITS.get(str(value.get("unitText", "")).upper())
        low = _number_of(value.get("minValue", value.get("value")))
        high = _number_of(value.get("maxValue", value.get("value")))
        if unit and low is not None and high is not None and low <= high:
            meta["pay"] = money(low, high, salary["currency"], unit)
    return meta


def page_posting(markup: str) -> tuple[str | None, dict]:
    parser = _Text()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:                                             # a broken page is a blocked page
        return None, {}
    for block in parser.json_ld:
        try:
            job = _job_posting(json.loads(block))
        except (ValueError, RecursionError):
            continue
        if job:
            description = job["description"]
            if "<" not in description and "&lt;" in description:  # HTML escaped twice
                description = html.unescape(description)
            text = html_to_text(description)
            if len(text) >= MIN_CHARS:
                return text, _meta(job)
    for region in ("main", "article", "all"):
        text = parser.text(region)
        if len(text) >= MIN_CHARS:
            return text, {}
    return None, {}


def extract_posting(markup: str) -> str | None:
    """The posting text of an HTML page: JSON-LD `JobPosting.description` if it has one, else the
    visible text of <main>, <article> or the body. None when there is less than 400 characters."""
    return page_posting(markup)[0]
