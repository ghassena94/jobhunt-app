"""Fetching a posting — the only place where the app requests a URL that came from outside, so the
SSRF rules live here: http/https only, public addresses only (checked again on every redirect, which
is followed by hand — and once more when the connection is made, to the very address that was
checked: `VettedBackend`), 10 s, 2 MB, no cookies, no credentials, a plain browser User-Agent
(DESIGN §7).
"""
from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass, field
from typing import Callable, Iterable
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx

from .extract import MIN_CHARS, page_posting, pdf_to_text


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


class FetchingOff(PostingBlocked):
    """No request was made: the app is set not to request other sites (JOBHUNT_NO_FETCH)."""


class PostingTooLarge(PostingError):
    """The page is larger than 2 MB."""


@dataclass(frozen=True)
class PostingText:
    text: str
    url: str                        # where the text finally came from (after redirects)
    meta: dict = field(default_factory=dict)   # structured fields of a JSON-LD JobPosting (see `_meta`)


def never_fetched(host: str | None) -> str | None:
    """The name of the site ("LinkedIn") when this host is one the app never requests — whatever its case, and with
    or without the dot a full name may end in ("www.linkedin.com.")."""
    host = (host or "").rstrip(".").lower()
    return next((label for domain, label in NEVER_FETCH.items() if host == domain or host.endswith("." + domain)), None)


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
    never = never_fetched(host)
    if never:                                                   # also when a redirect leads there
        raise PostingBlocked(f"{never} is never read")
    _public_addresses(host, resolve)
    return parts.geturl()


def _public_addresses(host: str, resolve: Callable[[str], Iterable[str]]) -> list[str]:
    """The addresses of a host when every one of them is public — else PostingBlocked."""
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise PostingBlocked("local addresses are not fetched")
    try:
        ipaddress.ip_address(host)
        addresses = [host]
    except ValueError:
        try:
            addresses = list(resolve(host))
        except (OSError, UnicodeError):                         # UnicodeError: a label no DNS can carry (empty, or longer than 63)
            raise PostingBlocked(f"{host[:80]} could not be found") from None
    if not addresses or not all(_is_public(a) for a in addresses):
        raise PostingBlocked("local and private addresses are not fetched")
    return addresses


class VettedBackend(httpcore.NetworkBackend):
    """The network of the app's own client (review 2). `_checked` looks a name up before the request;
    the connection would look it up a second time, and a name that answers "public" first and
    127.0.0.1 then (DNS rebinding) would be connected to. Here the name is looked up when the
    connection is made, every answer must be public, and the socket goes to that address — never to
    a second lookup. TLS still names the host of the link (certificate and SNI are unchanged)."""

    def __init__(self, resolve: Callable[[str], Iterable[str]] = _system_resolve, inner: httpcore.NetworkBackend | None = None):
        self._resolve, self._inner = resolve, inner or httpcore.SyncBackend()

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        address = _public_addresses(host, self._resolve)[0].split("%")[0]
        return self._inner.connect_tcp(address, port, timeout=timeout, local_address=local_address,
                                       socket_options=socket_options)

    def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise PostingBlocked("local addresses are not fetched")

    def sleep(self, seconds: float) -> None:
        self._inner.sleep(seconds)


def own_client(resolve: Callable[[str], Iterable[str]] = _system_resolve) -> httpx.Client:
    """The client of a real fetch: no proxy or other setting from the environment, no redirects by
    itself, and connections only through `VettedBackend`."""
    transport = httpx.HTTPTransport(trust_env=False)
    pool = getattr(transport, "_pool", None)
    if not isinstance(pool, httpcore.ConnectionPool) or not hasattr(pool, "_network_backend"):
        raise PostingBlocked("this version of the HTTP library can not be confined to public addresses")   # never fetch unguarded
    pool._network_backend = VettedBackend(resolve)
    return httpx.Client(transport=transport, timeout=TIMEOUT, follow_redirects=False, trust_env=False)


# ---- fetch --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Page:
    """What a public address answered (`fetch_page`): the status, the content type without its parameters, the
    body as text ("" unless the status is 200) and where it finally came from."""
    status: int
    kind: str
    text: str
    url: str


PAGE_TIMEOUT = 5.0                  # a job board's public listing answers fast or is skipped (T183)
PAGE_KINDS = ("application/json", "text/xml", "application/xml", "text/plain", "text/html", "application/xhtml+xml")
PAGE_HEADERS = {**HEADERS, "Accept": "application/json,text/xml,application/xml;q=0.9,text/html;q=0.8,*/*;q=0.5"}


def _download(client: httpx.Client, url: str, resolve: Callable[[str], Iterable[str]], *, kinds: tuple[str, ...],
              headers: dict, timeout: float, any_status: bool = False) -> tuple[int, str, bytes, str | None, str]:
    """One GET under the SSRF rules — every redirect is followed by hand and checked again, at most 2 MB are read.
    (status, content type, body, declared charset, final URL). A status other than 200 is PostingBlocked unless
    `any_status` (then the body is empty). Raises PostingBlocked / PostingTooLarge."""
    current = _checked(url, resolve)
    for _ in range(MAX_REDIRECTS + 1):
        client.cookies.clear()
        request = client.build_request("GET", current, headers=headers, timeout=timeout)
        try:
            response = client.send(request, stream=True, follow_redirects=False)
        except httpx.HTTPError as exc:
            raise PostingBlocked(f"the site did not answer ({type(exc).__name__})") from None
        try:
            if response.status_code in (301, 302, 303, 307, 308) and response.headers.get("location"):
                current = _checked(urljoin(current, response.headers["location"]), resolve)
                continue
            if response.status_code != 200:
                if any_status:
                    return response.status_code, "", b"", None, current
                raise PostingBlocked(f"the site answered {response.status_code}")
            kind = response.headers.get("content-type", "text/html").split(";")[0].strip().lower()
            if kind not in kinds:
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
            return 200, kind, b"".join(chunks), response.charset_encoding, current
        finally:
            response.close()
    raise PostingBlocked("too many redirects")


def _decode(body: bytes, charset: str | None) -> str:
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except LookupError:                                       # a charset Python does not know
        return body.decode("utf-8", errors="replace")


def fetch_posting(url: str, http: httpx.Client | None = None,
                  resolve: Callable[[str], Iterable[str]] = _system_resolve) -> PostingText:
    """Read the posting text behind a job link. Raises PostingBlocked / PostingTooLarge.
    `http` and `resolve` are the seams tests use (an httpx client on a mock transport, a fake DNS)."""
    own = http is None
    client = http or own_client(resolve)
    try:
        _, kind, body, charset, current = _download(client, url, resolve, headers=HEADERS, timeout=TIMEOUT,
                                                    kinds=("text/html", "application/xhtml+xml", "application/pdf"))
    finally:
        if own:
            client.close()
    if kind == "application/pdf":
        text = pdf_to_text(body)
        if text is None:
            raise PostingBlocked("the PDF has no readable text (a scan?)")
        return PostingText(text=text, url=current)
    text, meta = page_posting(_decode(body, charset))
    if text is None:
        raise PostingBlocked("the page shows no posting text (a login wall, or it needs JavaScript)")
    return PostingText(text=text, url=current, meta=meta)


def fetch_page(url: str, http: httpx.Client | None = None,
               resolve: Callable[[str], Iterable[str]] = _system_resolve) -> Page:
    """One GET of a public address that is no posting — a job board's listing, a robots.txt (T183) — under the
    same rules as `fetch_posting`: public addresses only, redirects checked, 2 MB, no cookies, and a shorter
    timeout. Any status is an answer (a 404 says "no such board"). Raises PostingBlocked / PostingTooLarge."""
    own = http is None
    client = http or own_client(resolve)
    try:
        status, kind, body, charset, current = _download(client, url, resolve, headers=PAGE_HEADERS, timeout=PAGE_TIMEOUT,
                                                         kinds=PAGE_KINDS, any_status=True)
    finally:
        if own:
            client.close()
    return Page(status=status, kind=kind, text=_decode(body, charset) if status == 200 else "", url=current)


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
        blocked = never_fetched(host)
        if blocked:
            never.append(blocked)
        elif host:
            wanted.append(url)

    def is_board(url: str) -> bool:
        if re.search(r"company|career|karriere|unternehmen", names.get(url, ""), re.IGNORECASE):
            return False
        return any(board in _host(url) + "." for board in _BOARDS)

    return sorted(wanted, key=is_board), list(dict.fromkeys(never))


def fetch_outlook(lead: dict, limit: int = MAX_LINKS) -> dict:
    """Before a request is spent on a job without a posting (T82): would a run find a link it may read?
    `{fetchable, never: sites never read, hosts: what would be tried, in order}` — no request is made."""
    links, never = candidate_links(lead)
    return {"fetchable": bool(links), "never": never, "hosts": [_host(url) for url in links[:limit]]}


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
