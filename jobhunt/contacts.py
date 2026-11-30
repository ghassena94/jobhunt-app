"""The people of a job (T166): the recruiter or hiring manager a posting names — with an e-mail address and a LinkedIn
profile when it gives them — and the user's own list once they edit it. Follow-ups and thank-yous are addressed to
them. `people_search` is a link to LinkedIn's people search for the company: a URL the user opens, nothing is fetched."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from .leads.view import _LEGAL_FORMS

MAX_CONTACTS, MAX_NAME, MAX_ROLE, MAX_EMAIL, MAX_LINK = 5, 120, 60, 200, 300
FIELDS = ("name", "role", "email", "linkedin")
EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")
LINKEDIN = re.compile(r"^https://(?:[a-z]{2,3}\.)?linkedin\.com/[\w%./?=&-]+$", re.IGNORECASE)

_EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LINKEDIN_IN_TEXT = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[\w%-]+", re.IGNORECASE)
_NOT_A_PERSON_MAIL = re.compile(r"^(?:datenschutz|privacy|dsgvo|gdpr|no-?reply|noreply|legal|impressum|abuse|presse|press)\b", re.IGNORECASE)
_SHARED_MAIL = re.compile(r"^(?:jobs?|karriere|career|careers|bewerbung\w*|recruiting|hr|personal|talent|people|info|kontakt|contact|hello|hallo)\b",
                          re.IGNORECASE)
_TITLE = r"(?:(?:Frau|Herrn?|Ms\.?|Mrs\.?|Mr\.?|Mx\.?|Dr\.?|Prof\.?)\s+)"
_WORD = r"(?:O'|D')?[A-ZÄÖÜ][a-zäöüßéèáó]+(?:-[A-ZÄÖÜ][a-zäöüßéèáó]+)?"
_NAME = rf"(?:{_TITLE}+{_WORD}(?:\s+{_WORD}){{0,2}}|{_WORD}\s+(?:(?:von|van|de|del|zu)\s+)?{_WORD}(?:\s+{_WORD})?)"
# a word for a person ("Ansprechpartnerin: …", "Hiring Manager: …") — and a looser word for getting in touch ("Kontakt",
# "reach out to"), after which a name counts only with a title, a role behind it or an address that carries it
# (review 18: "Contact Us Today", "Kontakt: Berlin Mitte", "Kontakt: Deutsche Bahn AG" named "people")
_PERSON_KEY = (r"(?:ansprechpartner(?:[:*_/]?in)?|ansprechperson|kontaktperson|contact\s+person|your\s+contact|recruiter(?:[:*_/]?in)?|"
               r"hiring\s+manager|talent\s+(?:acquisition\s+)?(?:manager|partner))")
_LOOSE_KEY = (r"(?:kontakt|contact|fragen\s+beantwortet\s+(?:dir|ihnen|euch)(?:\s+gerne?)?|"
              r"wende\s+dich\s+(?:gerne?\s+)?an|wenden\s+sie\s+sich\s+(?:gerne?\s+)?an|reach\s+out\s+to|get\s+in\s+touch\s+with|melde\s+dich\s+bei)")
_NAMED = re.compile(rf"(?:(?P<person>(?i:\b{_PERSON_KEY}))\s*(?:[:\-–—]|(?i:ist|is|für\s+\w+\s+ist))|(?P<titled>(?i:\b{_PERSON_KEY}))(?=\s+{_TITLE})"
                    rf"|(?P<loose>(?i:\b{_LOOSE_KEY}))\s*[:\-–—]?)\s*(?P<name>{_NAME})")
_HAS_TITLE = re.compile(rf"^{_TITLE}")
_ROLE_BEHIND = re.compile(r"^\s*[,(–—-]\s*\(?\s*(?:recruit\w*|hiring\s+manager|hr\b|human\s+resources|talent\w*|people\b|personal\w*|team\s*lead\w*|head\s+of)", re.I)
_NO_NAME = frozenset("""team recruiting human resources people talent karriere bewerbung unser unsere dein deine ihr ihre das die der
our your the personalabteilung hr abteilung department acquisition bei fragen questions kontakt contact gerne jetzt hier
us today now apply developer engineer engineering software python machine learning operations data wanted gmbh ag se""".split())
_ROLE_NEAR = ((re.compile(r"hiring\s+manager|teamleit\w*|team\s+lead|head\s+of|fachbereich", re.I), "hiring manager"),
              (re.compile(r"recruit\w*|talent|hr\b|human\s+resources|people|personal\w*|ansprechpartner\w*", re.I), "recruiter"))


def extract_contacts(text: str | None) -> list[dict[str, str]]:
    """The people a posting names as contacts — `[{name, role, email, linkedin}]`, at most five. A name counts only
    after a contact word ("Ansprechpartnerin:", "Your contact:", "wende dich an") and only when it is a person's
    (a title and a surname, or two or three capitalised words — not "Recruiting Team"). An address or a LinkedIn
    profile near the name is theirs; a shared address for applications (jobs@…) is a contact of its own; the
    data-protection address is none."""
    text = text or ""
    out: list[dict[str, str]] = []
    used: set[str] = set()
    for m in _NAMED.finditer(text):
        name = " ".join(m.group("name").split())
        words = [w.casefold().rstrip(".") for w in name.split()]
        if any(w in _NO_NAME for w in words) or any(c["name"] == name for c in out):
            continue
        near = text[max(0, m.start() - 40):m.end() + 220]
        carried = any(words[-1].replace("'", "") in e.casefold().replace("'", "") for e in _EMAIL_IN_TEXT.findall(near))
        if m.group("loose") and not (_HAS_TITLE.match(name) or _ROLE_BEHIND.match(text[m.end():m.end() + 40]) or carried):
            continue
        role = next((role for pattern, role in _ROLE_NEAR if pattern.search(text[max(0, m.start() - 10):m.end() + 60])), "recruiter")
        surname = words[-1]
        mail = next((e for e in _EMAIL_IN_TEXT.findall(near) if not _NOT_A_PERSON_MAIL.match(e) and not _SHARED_MAIL.match(e)
                     and (surname in e.casefold() or len(_EMAIL_IN_TEXT.findall(near)) == 1)), "")
        link = next(iter(_LINKEDIN_IN_TEXT.findall(near)), "")
        used.update(x for x in (mail, link) if x)
        out.append({"name": name[:MAX_NAME], "role": role, "email": mail, "linkedin": link.replace("http://", "https://")})
    for mail in dict.fromkeys(_EMAIL_IN_TEXT.findall(text)):
        mail = mail.rstrip(".")
        if mail in used or _NOT_A_PERSON_MAIL.match(mail):
            continue
        out.append({"name": "", "role": "applications" if _SHARED_MAIL.match(mail) else "contact", "email": mail, "linkedin": ""})
    return out[:MAX_CONTACTS]


def company_name(company: str) -> str:
    """A company as people search for it: without its legal form ("Horn & Company GmbH" → "Horn & Company")."""
    parts = re.sub(r"\(.*?\)", " ", company or "").split()
    while len(parts) > 1 and re.sub(r"\W", "", parts[-1]).casefold() in _LEGAL_FORMS:
        parts.pop()
    return " ".join(parts)


def people_search(company: str) -> dict[str, str]:
    """Links to LinkedIn's people search for the company — the recruiters, and everybody. Only URLs: the app never
    opens them, reads LinkedIn or sends anything."""
    base, name = "https://www.linkedin.com/search/results/people/?keywords=", company_name(company)
    return {"recruiters": base + quote(f"{name} recruiter", safe=""), "team": base + quote(name, safe="")}


def clean_contacts(contacts: Any) -> list[dict[str, str]]:
    """The user's list as it is stored. Raises ValueError: more than five, an unknown field, a text that is too long,
    an address that is none, a link that is not an https LinkedIn address."""
    if not isinstance(contacts, list) or len(contacts) > MAX_CONTACTS:
        raise ValueError(f"contacts: a list of at most {MAX_CONTACTS}")
    out = []
    for contact in contacts:
        if not isinstance(contact, dict) or set(contact) - set(FIELDS) or not all(isinstance(v, str) for v in contact.values()):
            raise ValueError(f"contacts: each has {', '.join(FIELDS)} as text")
        clean = {field: " ".join(contact.get(field, "").split()) for field in FIELDS}
        for field, limit in (("name", MAX_NAME), ("role", MAX_ROLE), ("email", MAX_EMAIL), ("linkedin", MAX_LINK)):
            if len(clean[field]) > limit:
                raise ValueError(f"contacts: {field} has at most {limit} characters")
        if clean["email"] and not EMAIL.match(clean["email"]):
            raise ValueError("contacts: that is not an e-mail address")
        if clean["linkedin"] and not LINKEDIN.match(clean["linkedin"]):
            raise ValueError("contacts: the link must be an https://www.linkedin.com/… address")
        if any(clean.values()):
            out.append(clean)
    return out


def people_view(store, lead: dict, posting: dict | None) -> dict[str, Any]:
    """`{contacts, source, search}` of a job: the user's list when they edited it ("you"), else what the posting
    names ("posting"), else nothing ("none")."""
    own = store.get_lead_people(lead["id"])["contacts"]
    found = extract_contacts((posting or {}).get("text")) if own is None else []
    return {"contacts": own if own is not None else found, "source": "you" if own is not None else "posting" if found else "none",
            "search": people_search(lead["company"])}


def first_contact(people: dict[str, Any]) -> dict[str, str] | None:
    """Whom an e-mail about the application goes to: the first contact that is a person, else None."""
    return next((c for c in people["contacts"] if c.get("name")), None)
