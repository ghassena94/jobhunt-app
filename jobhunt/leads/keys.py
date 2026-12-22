"""The dedupe keys of a job: what makes two alerts, two links or a job added by hand the same job."""
from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

LINKEDIN_ID = re.compile(r"(\d{8,})/?$")
GENDER = re.compile(r"[(\[]\s*(?:all genders|[mwfdx]\s*(?:[/|]\s*[mwfdx*]\s*){1,3})[)\]]"
                    r"|\b[mwfdx]\s*/\s*[mwfdx]\s*/\s*[mwfdx]\b", re.IGNORECASE)

TRACKING = re.compile(r"^(utm_.*|ref|refid|trk|trackingid|src|source|origin|position|pagenum|gh_src)$",
                      re.IGNORECASE)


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
    """The dedupe keys of a job — never empty: a lead without a key could never be found again. A job with no usable link whose company or title has no letter or digit ("—", "???")
    is known by its two texts as they are written."""
    keys = {k for k in (url_key(u) for u in urls if u) if k}
    if norm(company) and norm(title):
        keys.add(f"ct:{norm(company)}|{norm(title)}")
    if not keys:
        as_written = "|".join(re.sub(r"\s+", " ", text).strip().casefold() for text in (company, title))
        keys.add("raw:" + hashlib.sha1(as_written.encode("utf-8")).hexdigest()[:20])
    return keys


def clean_url(url: str) -> str:
    """A link as it may stand in a table cell: http(s), no spaces, pipes or brackets. ValueError otherwise."""
    url = (url or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc or re.search(r"\s", url):
        raise ValueError("the link must start with http:// or https://")
    return url.replace("|", "%7C").replace("(", "%28").replace(")", "%29").replace("[", "%5B").replace("]", "%5D")
