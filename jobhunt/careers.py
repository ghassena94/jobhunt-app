"""The company's own posting for a job whose only link is LinkedIn (T183, IDEAS #158).

LinkedIn is never read, so such a lead has no posting the app may fetch. Most companies list the same job on a
public job board of their own — Personio, Greenhouse, Lever, Ashby, Recruitee, SmartRecruiters, join.com — under an
address that is the company's name. This module

- keeps a **careers source** per company (`company_sources`): seeded from the links of the user's other leads
  (`seed_sources`), confirmed when the user says "this is the job", or pasted by the user;
- **probes** the documented public listing of each board for the names the company may have there (`search`): one
  GET per host, robots.txt respected, answers kept for a day, short timeouts, never linkedin.com — through
  `posting.fetch_page`, the app's one SSRF-guarded door;
- **matches** the lead's title, city and employment against the listing (`candidates`): at most three, best first.

Nothing is stored about a lead and no posting is fetched before the user picks a candidate (`api.careers`). No AI:
everything here is deterministic. The interface is `search`, `seed_sources`, `remember_source`, `board_of`,
`eligible` — the rest (`slug_variants`, `parse_offers`, `candidates`) is exported for its tests.
"""
from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable
from urllib.parse import urlsplit

from .leads.view import _LEGAL_FORMS, company_key
from .letterpdf import subject_title
from .posting import FetchingOff, PostingError, candidate_links
from .posting.fetch import never_fetched
from .posting.extract import html_to_text

CACHE_HOURS = 24
MAX_CANDIDATES = 3
MAX_OFFERS = 300                # of one board that are kept
MAX_TEXT = 12_000               # of one offer's description
MAX_SLUG = 63                   # a name is a host label on Personio and Recruitee: DNS carries no longer one
ROBOTS_AGENT = "JobHunt"
MAX_ROBOTS = 500_000            # characters of a robots.txt that are read (RFC 9309 asks for at least 500 kibibytes)
_GENERIC_LAST = {"group", "gruppe", "deutschland", "germany", "international", "europe", "holding"}
_STUDENT = re.compile(r"werkstud|working[\s_-]*student|student(?:ische|en)?[\s_-]*(?:job|aushilfe|assistant|mitarbeiter)|studentische", re.IGNORECASE)


# ---- the names a company may have on a board ----------------------------------------------------------------------

def _plain(text: str) -> str:
    """Lower case, umlauts written out, accents and signs dropped: "Müller & Söhne" → "mueller & soehne"."""
    text = text.casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _name_words(company: str) -> tuple[list[str], list[str]]:
    """(the words of the company's name, the words of its legal form) — without what stands in brackets."""
    words = re.findall(r"[a-z0-9]+", _plain(re.sub(r"\(.*?\)", " ", company or "")))
    legal: list[str] = []
    while len(words) > 1 and words[-1] in _LEGAL_FORMS:
        legal.insert(0, words.pop())
    return words, legal


def slug_variants(company: str) -> list[str]:
    """The names a board of this company may be listed under, the likeliest first: the name in one word, with
    hyphens, with its legal form ("doc-cirrus-gmbh" — Personio's habit), without a last word like "Group"."""
    words, legal = _name_words(company)
    if not words:
        return []
    hyphen = "-".join(words)
    out = ["".join(words), hyphen]
    if legal:
        out.append("-".join([hyphen, *legal]))
    if len(words) > 1 and words[-1] in _GENERIC_LAST:
        out.append("".join(words[:-1]))
    return [slug for slug in dict.fromkeys(out) if len(slug) <= MAX_SLUG]


def _camel(company: str) -> list[str]:
    """SmartRecruiters' habit: the words of the name as written, legal form and all, in one ("ScalableGmbH")."""
    words = re.findall(r"[A-Za-z0-9]+", unicodedata.normalize("NFKD", re.sub(r"\(.*?\)", " ", company or "")).encode("ascii", "ignore").decode())
    return ["".join(words)] if words and len("".join(words)) <= MAX_SLUG else []


# ---- what each board lists ----------------------------------------------------------------------------------------

def _offer(title: Any, url: Any, location: Any = "", employment: Any = "", text: str = "") -> dict[str, Any] | None:
    title, url = " ".join(str(title or "").split()), str(url or "").strip()
    if not title or not url.startswith("https://"):
        return None
    employment, location = " ".join(str(employment or "").split()), " ".join(str(location or "").split())
    student = bool(_STUDENT.search(title) or _STUDENT.search(employment))
    # the description is kept only where it may become a posting: a job for a student
    return {"title": title[:300], "url": url[:1000], "location": location[:200], "employment": employment[:80], "student": student,
            "text": text.strip()[:MAX_TEXT] if student else ""}


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):                       # nested beyond reading: no listing
        raise ValueError("not JSON") from None


def _blocks(text: str, name: str) -> list[str]:
    """What stands between each `<name>` and its `</name>`, in order — found with `str.find`, so a stranger's file of
    a hundred thousand unclosed tags costs its length, not its square (review 19)."""
    opening, closing, out, at = f"<{name}>", f"</{name}>", [], 0
    while True:
        start = text.find(opening, at)
        if start < 0:
            return out
        end = text.find(closing, start + len(opening))
        if end < 0:
            return out
        out.append(text[start + len(opening):end])
        at = end + len(closing)


def _tag(block: str, name: str) -> str:
    inner = next(iter(_blocks(block, name)), "")
    return html.unescape(inner.replace("<![CDATA[", "").replace("]]>", "")).strip()


def _personio(slug: str, text: str) -> list[dict]:
    """`https://<slug>.jobs.personio.de/xml` — read with patterns, never with an XML parser (the file is a stranger's)."""
    if "<workzag-jobs" not in text:
        raise ValueError("no Personio listing")
    out = []
    for block in _blocks(text, "position")[:MAX_OFFERS]:
        parts = [f"{_tag(d, 'name')}\n{html_to_text(_tag(d, 'value'))}" for d in _blocks(block, "jobDescription")[:20]]
        number = _tag(block, "id")
        out.append(_offer(_tag(block, "name"), f"https://{slug}.jobs.personio.de/job/{number}" if number.isdigit() else "", _tag(block, "office"),
                          f"{_tag(block, 'employmentType')} {_tag(block, 'recruitingCategory')}", "\n\n".join(parts)))
    return out


def _listed(data: Any, key: str) -> list[dict]:
    rows = data.get(key) if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("no listing")
    return rows


def _text_of(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _greenhouse(slug: str, text: str) -> list[dict]:
    return [_offer(j.get("title"), j.get("absolute_url"), (j.get("location") or {}).get("name") if isinstance(j.get("location"), dict) else "")
            for j in _listed(_json(text), "jobs")]


def _ashby(slug: str, text: str) -> list[dict]:
    return [_offer(j.get("title"), j.get("jobUrl"), j.get("location"), j.get("employmentType"), _text_of(j.get("descriptionPlain")))
            for j in _listed(_json(text), "jobs") if j.get("isListed", True)]


def _lever(slug: str, text: str) -> list[dict]:
    rows = _json(text)
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("no listing")
    cat = lambda j: j.get("categories") if isinstance(j.get("categories"), dict) else {}
    return [_offer(j.get("text"), j.get("hostedUrl"), cat(j).get("location"), cat(j).get("commitment"),
                   "\n\n".join(p for p in (_text_of(j.get("descriptionPlain")), _text_of(j.get("additionalPlain"))) if p)) for j in rows]


def _recruitee(slug: str, text: str) -> list[dict]:
    return [_offer(j.get("title"), j.get("careers_url"), j.get("city") or j.get("location"), j.get("employment_type_code"),
                   "\n\n".join(html_to_text(_text_of(j.get(part))) for part in ("description", "requirements") if j.get(part)))
            for j in _listed(_json(text), "offers")]


def _smartrecruiters(slug: str, text: str) -> list[dict]:
    out = []
    for j in _listed(_json(text), "content"):
        company = (j.get("company") or {}).get("identifier") if isinstance(j.get("company"), dict) else None
        where, kind = (j.get(key) if isinstance(j.get(key), dict) else {} for key in ("location", "typeOfEmployment"))
        number = str(j.get("id") or "")
        out.append(_offer(j.get("name"), f"https://jobs.smartrecruiters.com/{company or slug}/{number}" if re.fullmatch(r"[\w-]+", number) else "",
                          where.get("city"), kind.get("label")))
    return out


def _join(slug: str, text: str) -> list[dict]:
    """`https://join.com/companies/<slug>` — the page's own data (`__NEXT_DATA__`), no markup is read."""
    start = text.find('<script id="__NEXT_DATA__"')
    opened = text.find(">", start) if start >= 0 else -1
    end = text.find("</script>", opened) if opened >= 0 else -1
    if end < 0:
        raise ValueError("no join.com company page")
    try:
        rows = _json(text[opened + 1:end])["props"]["pageProps"]["pageData"]["jobs"]["items"]
    except (KeyError, TypeError):
        raise ValueError("no join.com company page") from None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("no listing")
    name = lambda j, key, field: (j.get(key) or {}).get(field) if isinstance(j.get(key), dict) else ""
    return [_offer(j.get("title"), f"https://join.com/companies/{slug}/{j.get('idParam')}" if re.fullmatch(r"[\w-]+", str(j.get("idParam") or "")) else "",
                   name(j, "city", "cityName"), name(j, "employmentType", "name")) for j in rows]


@dataclass(frozen=True)
class Provider:
    kind: str
    name: str
    listing: Callable[[str], str]            # slug → the public listing that is requested
    home: Callable[[str], str]               # slug → the board as a person opens it
    guesses: Callable[[str], list[str]]      # company → the names tried (each on its own host, or one)
    parse: Callable[[str, str], list]
    link: re.Pattern                         # a job or board link of this provider; group "slug"
    empty_is_none: bool = False              # the listing answers 200 with nothing for a name it does not know


_SLUG = r"(?P<slug>[A-Za-z0-9][A-Za-z0-9_-]*)"
PROVIDERS: tuple[Provider, ...] = (
    Provider("personio", "Personio", lambda s: f"https://{s}.jobs.personio.de/xml", lambda s: f"https://{s}.jobs.personio.de/",
             lambda c: slug_variants(c)[:3], _personio, re.compile(rf"^{_SLUG}\.jobs\.personio\.(?:de|com)/", re.I)),
    Provider("join", "join.com", lambda s: f"https://join.com/companies/{s}", lambda s: f"https://join.com/companies/{s}",
             lambda c: slug_variants(c)[:1], _join, re.compile(rf"^join\.com/companies/{_SLUG}(?:[/?#]|$)", re.I)),
    Provider("ashby", "Ashby", lambda s: f"https://api.ashbyhq.com/posting-api/job-board/{s}", lambda s: f"https://jobs.ashbyhq.com/{s}",
             lambda c: slug_variants(c)[:1], _ashby, re.compile(rf"^jobs\.ashbyhq\.com/{_SLUG}(?:[/?#]|$)", re.I)),
    Provider("greenhouse", "Greenhouse", lambda s: f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs",
             lambda s: f"https://job-boards.greenhouse.io/{s}", lambda c: slug_variants(c)[:1], _greenhouse,
             re.compile(rf"^(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/{_SLUG}(?:[/?#]|$)", re.I)),
    Provider("smartrecruiters", "SmartRecruiters", lambda s: f"https://api.smartrecruiters.com/v1/companies/{s}/postings?limit=100",
             lambda s: f"https://jobs.smartrecruiters.com/{s}", _camel, _smartrecruiters,
             re.compile(rf"^(?:jobs|careers)\.smartrecruiters\.com/{_SLUG}(?:[/?#]|$)", re.I), empty_is_none=True),
    Provider("lever", "Lever", lambda s: f"https://api.lever.co/v0/postings/{s}?mode=json", lambda s: f"https://jobs.lever.co/{s}",
             lambda c: slug_variants(c)[:1], _lever, re.compile(rf"^jobs(?:\.eu)?\.lever\.co/{_SLUG}(?:[/?#]|$)", re.I)),
    Provider("recruitee", "Recruitee", lambda s: f"https://{s}.recruitee.com/api/offers", lambda s: f"https://{s}.recruitee.com/",
             lambda c: [s for s in slug_variants(c)[:2] if not _name_words(c)[1] or not s.endswith("-" + "-".join(_name_words(c)[1]))], _recruitee, re.compile(rf"^{_SLUG}\.recruitee\.com/", re.I)),
)
_BY_KIND = {p.kind: p for p in PROVIDERS}


def parse_offers(kind: str, slug: str, text: str) -> list[dict[str, Any]]:
    """The jobs a board's listing names: `[{title, url, location, employment, student, text}]`. Raises ValueError when
    the answer is no listing of that board (an error page, another shape)."""
    try:
        offers = _BY_KIND[kind].parse(slug, text)
    except (AttributeError, TypeError):
        raise ValueError("no listing") from None
    return [o for o in offers if o][:MAX_OFFERS]


def board_of(url: str) -> dict[str, str] | None:
    """The job board a link belongs to — `{kind, slug, url}` (`url`: the board as a person opens it) — or None: a
    link to anything else. Only the host and the path's start are looked at."""
    try:
        parts = urlsplit((url or "").strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    where = f"{host.removeprefix('www.')}{parts.path or '/'}"
    for provider in PROVIDERS:
        m = provider.link.match(where)
        if m:
            return {"kind": provider.kind, "slug": m.group("slug"), "url": provider.home(m.group("slug"))}
    return None


# ---- which job of a board is the lead's -----------------------------------------------------------------------------

_STOP = frozenset("""und and im in der die das fuer for of the bereich with mit als as at bei den dem zur zum oder or area team
mwd wmd fmd mfd mwx gn all genders div job stelle position""".split())
_STUDENT_WORDS = frozenset("werkstudent werkstudentin werkstudenten werkstudierende working student studentin students studentische".split())
_SENIOR = re.compile(r"\b(?:senior|lead(?!\s+(?:gen\w*|management|nurturing|qualif\w*|scoring))|head|principal|director|vp|leiter\w*|leitung)\b",
                     re.IGNORECASE)
_SAME = {"ki": ("ai",), "softwareentwicklung": ("software", "development"), "entwicklung": ("development",), "entwickler": ("developer",),
         "datenanalyse": ("data", "analysis"), "daten": ("data",), "vertrieb": ("sales",), "kuenstliche": ("artificial",),
         "intelligenz": ("intelligence",), "wirtschaftsinformatik": ("business", "informatics"), "informatik": ("informatics",)}


def _title_words(title: str) -> set[str]:
    """What a title is about: its words without the gender suffix, the words for "working student" and small words."""
    words = [w for w in re.findall(r"[a-z0-9]+", _plain(subject_title(title or ""))) if len(w) > 1]
    out: set[str] = set()
    for word in words:
        if word not in _STOP and word not in _STUDENT_WORDS:
            out.update(_SAME.get(word, (word,)))
    return out


def _alike(a: str, b: str) -> bool:
    """The same word, or one with an ending: "agent" / "agents", "engineer" / "engineering" — not "marketing" /
    "marketplace", not "intern" / "international"."""
    short, long = sorted((a, b), key=len)
    return a == b or (len(short) >= 5 and long.startswith(short) and len(long) - len(short) <= 4)


def _covered(words: set[str], by: set[str]) -> float:
    return sum(any(_alike(w, other) for other in by) for w in words) / len(words) if words else 1.0


_CITY = {"munich": "muenchen", "cologne": "koeln", "nuremberg": "nuernberg", "vienna": "wien", "zurich": "zuerich", "hanover": "hannover",
         "brunswick": "braunschweig", "frankfurt": "frankfurt"}
_NO_CITY = frozenset("""remote hybrid germany deutschland german europe europa onsite office home homeoffice anywhere bundesweit deutschlandweit
bavaria bayern hesse hessen saxony sachsen nrw area region metropolitan greater and und oder also others the main week part time full fixed term
bis per pro max start stunden hours""".split())


def _places(location: str) -> set[str]:
    """The words of a location that may name a city — under one spelling ("Munich" is "muenchen")."""
    return {_CITY.get(w, w) for w in re.findall(r"[a-z]{3,}", _plain(location or "")) if w not in _NO_CITY}


def _same_city(lead_location: str, offer_location: str) -> bool | None:
    """True: a place of the offer is one of the lead's; False: both name places and none is shared; None: one of
    them names none (nothing, a country, "remote")."""
    mine, theirs = _places(lead_location), _places(offer_location)
    if not mine or not theirs:
        return None
    return bool(mine & theirs)


def candidates(lead: dict, offers: list[dict]) -> list[dict[str, Any]]:
    """The offers that may be the lead's job, best first, at most three: `[{title, url, location, employment, student,
    score}]`. The title's words must be the offer's (most of them, either way), the city must not be another one, a
    senior role is no working student's job; a job for students ranks before one that is not."""
    wanted, student = _title_words(lead["title"]), bool(_STUDENT.search(lead["title"]))
    found = []
    for offer in offers:
        theirs = _title_words(offer["title"])
        mine, back = _covered(wanted, theirs), _covered(theirs, wanted)
        if not wanted and theirs:                              # "Werkstudent (m/w/d)" names no job: only its like is it
            continue
        city = _same_city(lead.get("location") or "", offer.get("location") or "")
        if mine < 0.6 or 0.6 * mine + 0.4 * back < 0.55 or city is False or (student and _SENIOR.search(offer["title"]) and not _SENIOR.search(lead["title"])):
            continue
        score = 0.6 * mine + 0.4 * back + (0.1 if city else 0) + (0.15 if student and offer["student"] else -0.15 if student else 0)
        found.append({**{k: offer[k] for k in ("title", "url", "location", "employment", "student")}, "score": round(score, 2)})
    return sorted(found, key=lambda c: -c["score"])[:MAX_CANDIDATES]


# ---- the careers source of a company ---------------------------------------------------------------------------------

def eligible(lead: dict) -> bool:
    """Is this a lead the app can read no posting for — no link at all, or only LinkedIn's?"""
    return not candidate_links(lead)[0]


def _source(url: str) -> dict[str, str] | None:
    """What a link says about where a company lists its jobs: a board (`board_of`), else its site (`kind: "site"`)."""
    board = board_of(url)
    if board:
        return board
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return {"kind": "site", "slug": "", "url": parts._replace(fragment="").geturl()[:1000]}


def remember_source(store, company: str, url: str, now: str, origin: str = "user") -> dict[str, Any]:
    """The careers page of a company, as the user gives it (or confirmed with "this is the job"): a board's address
    is kept as that board, anything else as the company's site. Raises ValueError: no http(s) link, or LinkedIn's."""
    source = _source(url)
    if source is None or _never(url):
        raise ValueError("a link to the company's careers page is needed (http or https, not LinkedIn)")
    store.set_company_source(company_key(company), source["kind"], source["slug"], source["url"], origin, now)
    return store.get_company_source(company_key(company))


def _never(url: str) -> bool:
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return True
    return never_fetched(host) is not None


def pickable(url: str) -> bool:
    """May this link become a job's page: http(s) to a named public host, no user name in it, not LinkedIn's. Only the
    link is looked at — the guard checks the address again when it is fetched."""
    import ipaddress
    try:
        parts = urlsplit((url or "").strip())
        host = (parts.hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not host or parts.username is not None or parts.password is not None or _never(url):
        return False
    if host == "localhost" or host.endswith(".localhost") or "." not in host:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


def seed_sources(store, now: str) -> int:
    """T183: every company whose leads link to a place of its own — a job board, or its careers site — gets that as
    its careers source, unless it has one (what the user gave or confirmed is never replaced). A board wins over a
    site; job portals (StepStone, Indeed, …) are no source. Returns how many were added. No request is made."""
    known = {s["company"] for s in store.list_company_sources()}
    best: dict[str, dict[str, str]] = {}
    for lead in store.list_leads(include_gone=True):
        key = company_key(lead["company"])
        if not key or key in known:
            continue
        for url in candidate_links(lead)[0]:
            source = _source(url)
            if source is None or (source["kind"] == "site" and not _own_site(url, lead)):
                continue
            if key not in best or (best[key]["kind"] == "site" and source["kind"] != "site"):
                best[key] = source
    for key, source in best.items():
        store.set_company_source(key, source["kind"], source["slug"], source["url"], "leads", now)
    return len(best)


def _own_site(url: str, lead: dict) -> bool:
    """Is this link the company's own site rather than a job portal: its host carries a word of the company's name."""
    from .posting.fetch import _BOARDS
    host = (urlsplit(url).hostname or "").lower()
    if any(board in host + "." for board in _BOARDS):
        return False
    words = _name_words(lead["company"])[0]
    initials = "".join(w[0] for w in words)                    # "db.jobs" is Deutsche Bahn's
    return any(len(w) >= 3 and w in host.replace("-", "") for w in words) or (len(initials) >= 2 and initials in host.split("."))


# ---- the search --------------------------------------------------------------------------------------------------------

def _fresh(store, key: str, now: datetime) -> Any:
    kept = store.get_cached(key)
    if kept is None:
        return None
    try:
        if now - datetime.fromisoformat(kept["at"]) < timedelta(hours=CACHE_HOURS):
            return json.loads(kept["value"])
    except (TypeError, ValueError):
        pass
    return None


def robots_allow(text: str, url: str, agent: str = ROBOTS_AGENT) -> bool:
    """May `url` be requested, by the rules of this robots.txt (RFC 9309): the group that names the agent, else the
    one for `*`; of the rules that match the path (`*` is any run of characters, `$` the end) the longest decides, an
    `Allow` before a `Disallow` of the same length; no rule: allowed."""
    parts = urlsplit(url)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    groups: dict[str, list[tuple[bool, str]]] = {}
    agents: list[str] = []
    in_rules = False
    for line in text.splitlines():
        key, _, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().casefold(), value.strip()
        if key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value.casefold())
            groups.setdefault(value.casefold(), [])
        elif key in ("allow", "disallow"):
            in_rules = True
            if value:
                for name in agents:
                    groups[name].append((key == "allow", value))
    rules = next((groups[name] for name in groups if name != "*" and name and name in agent.casefold()), groups.get("*", []))
    best: tuple[int, bool] | None = None
    for allow, pattern in rules:
        anchored = pattern.endswith("$")
        expression = ".*".join(re.escape(piece) for piece in pattern.rstrip("$").split("*")) + ("$" if anchored else "")
        if re.match(expression, path) and (best is None or (len(pattern), allow) > best):
            best = (len(pattern), allow)
    return best is None or best[1]


class _Web:
    """The requests of one search: through the cache, robots.txt first, each address at most once — and counted."""

    def __init__(self, store, get: Callable[[str], Any] | None, now: datetime):
        self.store, self.get, self.now, self.requests, self.off = store, get, now, 0, False

    def _ask(self, url: str):
        """One request, counted — unless the app is set to make none (`FetchingOff`: then no further one is tried)."""
        if self.off:
            raise FetchingOff("fetching is switched off")
        try:
            page = self.get(url)
        except FetchingOff:
            self.off = True
            raise
        except PostingError:
            self.requests += 1
            raise
        self.requests += 1
        return page

    def _robots(self, url: str) -> bool | None:
        """May this address be requested? None: not known — no request may be made, or the site did not answer."""
        parts = urlsplit(url)
        robots = f"{parts.scheme}://{parts.netloc}/robots.txt"
        rules = _fresh(self.store, robots, self.now)
        if rules is None:
            if self.get is None:
                return None
            try:
                page = self._ask(robots)
                if page.status == 429 or page.status >= 500:  # busy: allows nothing now, and is asked again next time
                    return None
                # RFC 9309: no robots.txt (4xx) allows everything
                rules = {"status": page.status, "text": page.text[:MAX_ROBOTS] if page.status == 200 else ""}
            except PostingError:
                return None                                    # the site did not answer: not remembered, asked again next time
            self.store.put_cached(robots, self.now.isoformat(timespec="seconds"), json.dumps(rules))
        if rules.get("status") != 200:
            return 400 <= int(rules.get("status") or 599) < 500
        return robots_allow(str(rules.get("text") or ""), url)

    def board(self, provider: Provider, slug: str) -> dict[str, Any] | None:
        """`{status: "board" | "none" | "blocked", offers}` of one board; None: not known and no request may be made
        (or the site did not answer — which is not remembered)."""
        url = provider.listing(slug)
        kept = _fresh(self.store, url, self.now)
        if kept is not None:
            return kept
        allowed = self._robots(url)
        if allowed is None or self.get is None:
            return None
        if not allowed:
            answer = {"status": "blocked", "offers": []}
        else:
            try:
                page = self._ask(url)
            except PostingError:
                return None
            if page.status >= 500 or page.status == 429:       # a busy site says nothing about the board
                return None
            try:
                # a redirect to another host is the provider's own "no such company" page
                same_host = (urlsplit(page.url).hostname or "") == (urlsplit(url).hostname or "")
                offers = parse_offers(provider.kind, slug, page.text) if page.status == 200 and same_host else None
            except ValueError:
                offers = None
            answer = {"status": "none", "offers": []} if offers is None or (not offers and provider.empty_is_none) \
                else {"status": "board", "offers": offers, "cut": _cut(provider.kind, page.text, offers)}
        self.store.put_cached(url, self.now.isoformat(timespec="seconds"), json.dumps(answer, ensure_ascii=False))
        return answer


def _cut(kind: str, text: str, offers: list) -> bool:
    """Did the board list more jobs than were read — SmartRecruiters gives 100 of `totalFound`, any board at most 300?"""
    if len(offers) >= MAX_OFFERS:
        return True
    if kind == "smartrecruiters":
        try:
            return int(json.loads(text).get("totalFound") or 0) > len(offers)
        except (ValueError, TypeError, AttributeError, RecursionError):
            return False
    return False


def _shown(source: dict | None) -> dict[str, Any] | None:
    if not source:
        return None
    name = _BY_KIND[source["kind"]].name if source["kind"] in _BY_KIND else "the company's site"
    return {"kind": source["kind"], "name": name, "url": source["url"], "host": (urlsplit(source["url"]).hostname or ""), "origin": source["origin"]}


def search(lead: dict, store, get: Callable[[str], Any] | None, now: datetime) -> dict[str, Any]:
    """Where the company lists this job. `get`: url → `posting.Page` (the guarded request) — None: only what is
    remembered is read, no request is made (what the page shows before the click).

    A company with a known board (from other leads, confirmed, or pasted) is asked there only; else the boards are
    tried under the names the company may have, until one lists a job that looks like the lead's.
    `{eligible, source, candidates (≤ 3), boards: [{kind, name, url, jobs}], state, message, requests, link}` —
    `state`: "found" | "possibly_gone" (a known board that does not list the job) | "site" (a known careers site the
    app can not list) | "none" (no board under the company's name) | "unknown" (not searched yet)."""
    web = _Web(store, get, now)
    source = store.get_company_source(company_key(lead["company"]))
    out: dict[str, Any] = {"eligible": eligible(lead), "source": _shown(source), "candidates": [], "boards": [], "state": "unknown",
                           "message": "", "requests": 0, "link": lead.get("own_url") or None, "company": lead["company"]}
    known = source is not None and source["kind"] in _BY_KIND
    tries = [(_BY_KIND[source["kind"]], source["slug"])] if known else \
        [(provider, slug) for provider in PROVIDERS for slug in provider.guesses(lead["company"])]
    asked, silent, cut = 0, [], False
    for provider, slug in tries:
        if web.off:
            break
        board = web.board(provider, slug)
        if board is None:
            if provider.name not in silent:
                silent.append(provider.name)
            continue
        asked += 1
        if board["status"] != "board":
            continue
        found = candidates(lead, board["offers"])
        cut = cut or bool(board.get("cut"))
        out["boards"].append({"kind": provider.kind, "name": provider.name, "url": provider.home(slug), "jobs": len(board["offers"])})
        if found:
            out["candidates"] = [{**c, "board": provider.name} for c in found]
            break
    out["requests"] = web.requests
    host = out["source"]["host"] if out["source"] else ""
    quiet = " and ".join(silent) + " did not answer"
    if web.off:
        out["message"] = "The app is set not to request other sites (JOBHUNT_NO_FETCH) — paste the company's careers page or the posting."
    elif out["candidates"]:
        out["state"] = "found"
        out["message"] = f"{out['boards'][-1]['name']} lists {'a job' if len(out['candidates']) == 1 else 'jobs'} that may be this one — nothing is stored until you say which."
    elif not tries:
        out["message"] = "This company has no name the app could look for on a job board — paste its careers page below." if get is not None else ""
    elif asked == 0 and get is None:
        if source is not None and not known:
            out["state"], out["message"] = "site", (f"Your leads point to {host} for this company — the app can not list a company's own "
                                                    "site. Open it, find the job and paste its address below.")
    elif asked == 0:
        out["message"] = "The job boards did not answer — try again later."
    elif known and not out["boards"]:
        # the board was not found, or forbids reading: nothing was listed, so nothing says the job is gone (review 19)
        out["state"] = "none"
        out["message"] = (f"{host} did not show a job list (the board is not there under this name, or it does not allow reading). "
                          "Open the careers page, find the job and paste its address below.")
    elif cut:
        jobs = sum(b["jobs"] for b in out["boards"])
        out["state"] = "none"
        out["message"] = (f"{out['boards'][-1]['name']} lists more jobs than the app reads in one request — only the first {jobs} were looked at and "
                          "none of them looks like this one. Open the board, find the job and paste its address below.")
    elif known:
        jobs = out["boards"][0]["jobs"]
        out["state"] = "possibly_gone"
        out["message"] = (f"{host} lists no open job right now" if not jobs else f"{host} lists {jobs} job{'' if jobs == 1 else 's'} and none looks like this one") + \
            " — the job is possibly gone (LinkedIn shows a posting longer than the company does), or it is listed somewhere else."
    elif source is not None:
        out["state"], out["message"] = "site", (f"No public job board lists this job. Your leads point to {host} for this company — open it, "
                                                "find the job and paste its address below.")
    else:
        answered = [p.name for p in PROVIDERS if p.name not in silent]
        out["state"] = "none"
        out["message"] = ((f"{quiet}; " if silent else "") + ("no" if silent else "No") + " public job board lists this job under the company's name (tried "
                          + ", ".join(answered) + "). " + ("Try again later, or paste" if silent else "Paste")
                          + " the company's careers page below — it is remembered for " + lead["company"] + ".")
    return out


def offer_text(store, url: str, now: datetime) -> str:
    """The description a board's listing gave for the job at `url` — "" when it gave none, or the answer is older
    than a day. The fallback when the job's own page can not be read (it needs JavaScript)."""
    board = board_of(url)
    if not board:
        return ""
    kept = _fresh(store, _BY_KIND[board["kind"]].listing(board["slug"]), now) or {}
    key = lambda u: u.split("?")[0].rstrip("/").lower()
    return next((o.get("text") or "" for o in kept.get("offers") or [] if key(o.get("url") or "") == key(url)), "")
