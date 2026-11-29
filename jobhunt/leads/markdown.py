"""Reading the lead-list markdown tables (DESIGN §4.3). Pure parsing, no I/O beyond the text given."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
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
    """(the day, whether it is approximate) — (None, False) for a cell without a date or with one that
    is no day of the calendar (2026-02-30): everything that reads a stored date relies on it being real."""
    m = DATE.match(cell.strip())
    if not m:
        return None, False
    try:
        date.fromisoformat(m.group(2))
    except ValueError:
        return None, False
    return m.group(2), bool(m.group(1))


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


def page_keys(url: str) -> list[str]:
    """Dedupe keys of the page a user is looking at, best first. LinkedIn shows one job under several
    addresses: /jobs/view/<id>, /jobs/view/<slug>-<id> and ?currentJobId=<id> on search pages."""
    keys: list[str] = []
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return keys
    if (parts.hostname or "").lower().endswith("linkedin.com"):
        current = dict(parse_qsl(parts.query)).get("currentJobId", "")
        if current.isdigit():
            keys.append(f"li:{current}")
    key = url_key(url)
    if key:
        keys.append(key)
    return keys


def lead_keys(company: str, title: str, urls: list[str]) -> set[str]:
    """The dedupe keys of a job — never empty: a lead without a key is a new lead at every import
    (review 2). A job with no usable link whose company or title has no letter or digit ("—", "???")
    is known by its two texts as they are written."""
    keys = {k for k in (url_key(u) for u in urls if u) if k}
    if norm(company) and norm(title):
        keys.add(f"ct:{norm(company)}|{norm(title)}")
    if not keys:
        as_written = "|".join(re.sub(r"\s+", " ", text).strip().casefold() for text in (company, title))
        keys.add("raw:" + hashlib.sha1(as_written.encode("utf-8")).hexdigest()[:20])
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
        if list_name == "app":                    # the app writes "—" for an empty cell
            c = {k: ("" if v == "—" and k in ("fit", "label", "location") else v) for k, v in c.items()}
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


# ---- tracker.md ---------------------------------------------------------------------------------

TRACKER_COLUMNS = ("date", "company", "role", "category", "folder", "status", "next_step")
TRACKER_HEADER = """# Applications Tracker

Status: `to-apply` · `applied` · `interview` · `offer` · `rejected` · `ghosted`

Category: `technical` · `hybrid` · `business`

| Date | Company | Role | Category | Folder | Status | Next step |
|------|---------|------|----------|--------|--------|-----------|
"""
_TABLE_RULE = re.compile(r"^\|\s*:?-{3,}")
_TRACKER_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def tracker_cell(text: object) -> str:
    """A value as one table cell: no pipes, no line breaks."""
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()


def tracker_line(row: dict[str, str]) -> str:
    return "|" + "".join(f" {tracker_cell(row.get(c))} |" if tracker_cell(row.get(c)) else " |" for c in TRACKER_COLUMNS)


def parse_tracker_line(line: str) -> dict[str, str] | None:
    """A data row of the tracker table, or None (header, rule, text, malformed row)."""
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|") or _TABLE_RULE.match(stripped):
        return None
    cells = [c.strip() for c in stripped[1:-1].split("|")]
    if len(cells) != len(TRACKER_COLUMNS):
        return None
    row = dict(zip(TRACKER_COLUMNS, cells))
    if not row["company"] or not row["role"] or (row["date"] and not _TRACKER_DATE.match(row["date"])):
        return None
    if not row["date"] and row["company"].lower() == "company":
        return None
    return row


def split_tracker(text: str) -> tuple[str, list[str], str]:
    """(everything up to and including the table's rule line, the table's row lines, the rest)."""
    lines = text.splitlines(keepends=True)
    rule = next((i for i, line in enumerate(lines) if _TABLE_RULE.match(line.strip())), None)
    if rule is None:
        return text, [], ""
    end = rule + 1
    while end < len(lines) and lines[end].strip().startswith("|"):
        end += 1
    head = "".join(lines[: rule + 1])
    return (head if head.endswith("\n") else head + "\n"), lines[rule + 1: end], "".join(lines[end:])


def tracker_key(company: str, role: str) -> str:
    return f"ct:{norm(company)}|{norm(role)}"


# ---- job_leads_app.md (jobs added in the app) ---------------------------------------------------

APP_LIST_HEAD = """# Job leads added in JobHunt

Jobs added by hand in the app, in the format of `job_leads.md`. JobHunt rewrites this file — add jobs in the app.
"""
APP_TABLE_HEAD = ("| # | Posted | Date | Fit | Company | Role | Label | Location | Status | Platforms |\n"
                  "|---|---|---|---|---|---|---|---|---|---|\n")


def clean_url(url: str) -> str:
    """A link as it may stand in a table cell: http(s), no spaces, pipes or brackets. ValueError otherwise."""
    url = (url or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc or re.search(r"\s", url):
        raise ValueError("the link must start with http:// or https://")
    return url.replace("|", "%7C").replace("(", "%28").replace(")", "%29").replace("[", "%5B").replace("]", "%5D")


def render_app_list(rows: list[LeadRow]) -> str:
    """The text of job_leads_app.md: the columns of the Berlin list, one section per category."""
    def cell(text: str) -> str:
        return tracker_cell(text) or "—"

    out = [APP_LIST_HEAD]
    for category in ("technical", "hybrid", "business"):
        mine = sorted((r for r in rows if r.category == category), key=lambda r: r.num)
        out.append(f"\n## {category.capitalize()} ({len(mine)})\n\n{APP_TABLE_HEAD}")
        for r in mine:
            date = ("≈" if r.date_approx else "") + r.posted_date if r.posted_date else "—"
            role = f"[{tracker_cell(r.title)}]({r.url})" if r.url else tracker_cell(r.title)
            platforms = " · ".join(f"[{tracker_cell(p['name']) or 'Link'}]({p['url']})" for p in r.platforms) or "—"
            out.append(f"| {r.num} | ➕ added | {date} | {cell(r.fit)} | {cell(r.company)} | {role} | {cell(r.label)} | "
                       f"{cell(r.location)} | {cell(r.listing_status)} | {platforms} |\n")
    return "".join(out)
