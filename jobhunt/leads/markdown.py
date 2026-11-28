"""Reading the lead-list markdown tables (DESIGN §4.3). Pure parsing, no I/O beyond the text given."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit

ROW = re.compile(r"^\| \d+ \|")
SECTION = re.compile(r"^## (Technical|Hybrid|Business)")
LINK = re.compile(r"^\[(.*)\]\((\S+)\)$")           # greedy title: brackets inside a title are fine
DATE = re.compile(r"^(≈?)(\d{4}-\d{2}-\d{2})$")
LINKEDIN_ID = re.compile(r"(\d{8,})/?$")
GENDER = re.compile(r"[(\[]\s*(?:all genders|[mwfdx]\s*(?:[/|]\s*[mwfdx*]\s*){1,3})[)\]]"
                    r"|\b[mwfdx]\s*/\s*[mwfdx]\s*/\s*[mwfdx]\b", re.IGNORECASE)

TRACKING = re.compile(r"^(utm_.*|ref|refid|trk|trackingid|src|source|origin|position|pagenum|gh_src)$",
                      re.IGNORECASE)

# Column names per list, in file order.
COLUMNS = {
    "berlin": ("num", "posted", "date", "fit", "company", "role", "label", "location", "status", "platforms"),
    "remote": ("num", "posted", "date", "fit", "remote", "company", "role", "label", "location", "status",
               "platforms"),
    "alerts": ("num", "posted", "date", "fit", "where", "company", "role", "location", "status", "platforms"),
}
COLUMNS["app"] = COLUMNS["berlin"]


@dataclass
class LeadRow:
    list: str
    num: int
    category: str
    company: str
    title: str
    url: str
    fit: str
    label: str
    location: str
    listing_status: str
    posted_date: str | None
    date_approx: bool
    remote: str                                   # '' | 'fully' | 'remote-first'
    platforms: list[dict[str, str]]
    keys: set[str] = field(default_factory=set)


def parse_link(cell: str) -> tuple[str, str]:
    """`[text](url)` → (text, url); a cell without a link → (cell, '')."""
    m = LINK.match(cell.strip())
    return (m.group(1), m.group(2)) if m else (cell.strip(), "")


def parse_date(cell: str) -> tuple[str | None, bool]:
    m = DATE.match(cell.strip())
    return (m.group(2), bool(m.group(1))) if m else (None, False)


def strip_gender(text: str) -> str:
    return re.sub(r"\s{2,}", " ", GENDER.sub(" ", text)).strip()


def norm(text: str) -> str:
    """Lower-case alphanumerics only, gender suffix removed — the `ct:` key form."""
    return "".join(ch for ch in strip_gender(text).casefold() if ch.isalnum())


def url_key(url: str) -> str | None:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    host, path = parts.netloc.lower(), parts.path.rstrip("/")
    if host.endswith("linkedin.com"):
        m = LINKEDIN_ID.search(path)
        if m:
            return f"li:{m.group(1)}"
    # The query stays (minus tracking noise): on many boards it is the job id (`viewjob?jk=…`).
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if not TRACKING.match(k)))
    return f"url:{host}{path.lower()}" + (f"?{query}" if query else "")


def lead_keys(company: str, title: str, urls: list[str]) -> set[str]:
    keys = {k for k in (url_key(u) for u in urls if u) if k}
    if norm(company) and norm(title):
        keys.add(f"ct:{norm(company)}|{norm(title)}")
    return keys


def parse_lead_list(text: str, list_name: str) -> list[LeadRow]:
    columns = COLUMNS[list_name]
    rows: list[LeadRow] = []
    category: str | None = None
    for line in text.splitlines():
        section = SECTION.match(line)
        if section:
            category = section.group(1).lower()
            continue
        if category is None or not ROW.match(line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) < len(columns):
            continue
        c = dict(zip(columns, cells))
        title, url = parse_link(c["role"])
        platforms = [{"name": n, "url": u} for n, u in map(parse_link, c["platforms"].split(" · ")) if u]
        posted_date, approx = parse_date(c["date"])
        remote = ""
        if list_name == "remote":
            remote = "fully" if "fully" in c["remote"] else "remote-first"
        elif list_name == "alerts" and "remote" in c["where"]:
            remote = "remote-first"
        rows.append(LeadRow(
            list=list_name, num=int(c["num"]), category=category, company=c["company"], title=title,
            url=url, fit=c["fit"], label=c.get("label") or ("from alert" if list_name == "alerts" else ""),
            location=c["location"], listing_status=c["status"], posted_date=posted_date,
            date_approx=approx, remote=remote, platforms=platforms,
            keys=lead_keys(c["company"], title, [url] + [p["url"] for p in platforms])))
    return rows


def alerts_updated(text: str) -> str | None:
    m = re.search(r"Last update \*\*(\d{4}-\d{2}-\d{2})\*\*", text)
    return m.group(1) if m else None
