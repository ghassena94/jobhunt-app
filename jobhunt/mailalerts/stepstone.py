"""StepStone alert cards → the job (T203). The one network step of "Fetch new jobs" besides Gmail.

A card of a StepStone alert links to `https://click.stepstone.de/f/a/<personal token>` — a click-tracking link that
names no job. Asked once, **without following the redirect**, it answers `302` with a `Location` on stepstone.de
whose `returnUrl` parameter is the job page: `/stellenangebote--…-<id>-inline.html`. Only that number is taken.

Rules (the user's):
- That `Location` also carries `magicLink`, a **login token** for the user's StepStone account. It is never followed,
  stored, logged or put in an error — and neither is the click link.
- Only a link of a parsed job card is ever passed in here (`parse.parse_stepstone` returns nothing else — never the
  unsubscribe, settings, "more jobs" or footer links), and only `https://click.stepstone.de/…` is requested.
- One GET per card, no cookies, no proxy or setting from the environment, public addresses only (the posting
  fetcher's own client), a short timeout, the answer's body is not read. A link that does not resolve is `None`.
"""
from __future__ import annotations

import logging
import re
from typing import Callable
from urllib.parse import parse_qs, urlsplit

CLICK_HOST = "click.stepstone.de"
SITE = "stepstone.de"
TIMEOUT = 8.0
_JOB_PAGE = re.compile(r"/stellenangebote--[^/?#]*?-(\d{5,12})-inline\.html")


class _NoPersonalLinks(logging.Filter):
    """The HTTP library logs every request line (`HTTP Request: GET <address>`, at INFO — the app logs at INFO) and,
    at DEBUG, the answer's headers. A record that holds a click link or the login token is dropped."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            text = record.getMessage().casefold()
        except Exception:
            return False
        return CLICK_HOST not in text and "magiclink" not in text


_QUIET = _NoPersonalLinks()
for _name in ("httpx", "httpcore", "httpcore.connection", "httpcore.http11", "httpcore.http2", "httpcore.proxy", "httpcore.socks"):
    logging.getLogger(_name).addFilter(_QUIET)


def is_click_link(link: str | None) -> bool:
    try:
        parts = urlsplit(link or "")
        return (parts.scheme == "https" and parts.hostname == CLICK_HOST and parts.port is None
                and parts.username is None and parts.password is None)
    except ValueError:
        return False


def job_id_of(location: str | None) -> str | None:
    """The job id in the redirect a click link answers with — from `returnUrl` (or the address itself when it is the
    job page). Nothing else of the address is used."""
    try:
        parts = urlsplit(location or "")
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme != "https" or not _on_site(host):
        return None
    for address in (*parse_qs(parts.query).get("returnUrl", [])[:1], parts.path):
        try:
            page = urlsplit(address)
        except ValueError:
            continue
        found = _JOB_PAGE.match(page.path) if not page.netloc or _on_site((page.hostname or "").lower()) else None
        if found:
            return found.group(1)
    return None


def _on_site(host: str) -> bool:
    return host == SITE or host.endswith("." + SITE)


def job_url(job_id: str) -> str:
    return f"https://www.stepstone.de/stellenangebote----{job_id}-inline.html"


def _location(link: str) -> str | None:
    """One GET of the link, redirects not followed: the `Location` header (None when it is no redirect)."""
    from ..posting.fetch import HEADERS, own_client
    with own_client() as client:
        with client.stream("GET", link, headers=HEADERS, timeout=TIMEOUT) as response:      # the body is never read
            return response.headers.get("location") if response.status_code in (301, 302, 303, 307, 308) else None


def resolve_click(link: str | None, *, get: Callable[[str], str | None] | None = None) -> str | None:
    """The job id behind a card's click link, or None. `get` (link → Location header) is the network; tests pass a fake."""
    if not is_click_link(link):
        return None
    try:
        return job_id_of((get or _location)(link))
    except Exception:              # refused, timed out, DNS, TLS, a bad answer — never fatal, and never the link in a message
        return None
