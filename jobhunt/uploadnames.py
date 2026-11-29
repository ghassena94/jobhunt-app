"""Upload names — what the two PDFs of an application are called when a recruiter saves them (T69).

`Aicha_Ghassen_CV_Siemens.pdf`, `Aicha_Ghassen_Anschreiben_Siemens.pdf` (German letter) /
`Aicha_Ghassen_Cover_Letter_Siemens.pdf` (English): last name, first names, what it is, the company.
The name is the one in the CV's header (`header_name`), never a constant of the app. Every part is
made of ASCII letters and digits only, so no company name from the internet can make a path.

Pure: no file is touched here.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .leads.markdown import strip_gender

MAX_PART = 40
LETTER_KIND = {"de": "Anschreiben", "en": "Cover_Letter"}
CV_KIND = "CV"

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
_NAME = re.compile(r"\\name\{((?:[^{}]|\{[^{}]*\})*)\}")
# words that belong to the family name when they stand before it ("van Beethoven", "von der Leyen")
_PARTICLES = frozenset("von van de der den del della di da la le zu zur bin ben al el ter ten vom".split())
# legal forms at the end of a company name: a recruiter does not file under "GmbH"
_LEGAL = frozenset("""gmbh ag se kg kgaa co ug mbh ev inc ltd llc plc bv nv sa sarl sas srl oy ab as corp corporation
limited ohg gbr ggmbh""".split())
_EV = re.compile(r"\be\.\s?V\.?(?=\W|$)")


def header_name(tex: str) -> str:
    """The name in the header of a `cv.tex` (or of a preamble), in normal case: "GHASSEN AICHA" → "Ghassen Aicha"."""
    m = _NAME.search(tex or "")
    if not m:
        return ""
    name = re.sub(r"\s+", " ", re.sub(r"\\[A-Za-z]+\s*|[{}]", "", m.group(1))).strip()
    return name.title() if name.isupper() else name


def _words(text: str) -> list[str]:
    plain = (text or "").translate(_UMLAUTS)
    plain = unicodedata.normalize("NFKD", plain).encode("ascii", "ignore").decode()
    return re.findall(r"[A-Za-z0-9]+", plain)


def _joined(words: list[str], limit: int = MAX_PART) -> str:
    """Words joined by "_", at most `limit` characters, cut at a word (a single longer word is cut)."""
    out = ""
    for word in words:
        candidate = f"{out}_{word}" if out else word
        if len(candidate) > limit:
            break
        out = candidate
    return out or (words[0][:limit] if words else "")


def name_part(candidate: str) -> str:
    """"Ghassen Aicha" → "Aicha_Ghassen": the family name (the last word, with the particles before it) first."""
    raw = [w for w in re.split(r"\s+", (candidate or "").strip()) if _words(w)]
    if not raw:
        return ""
    start = len(raw) - 1
    while start > 1 and raw[start - 1].casefold() in _PARTICLES:
        start -= 1
    family, given = raw[start:], raw[:start]
    return _joined([w for part in (*family, *given) for w in _words(part)])


def company_part(company: str) -> str:
    """"Müller & Söhne GmbH" → "Mueller_Soehne": no legal form, no gender suffix, ASCII."""
    words = _words(_EV.sub(" eV ", strip_gender(company or "")))
    kept = list(words)
    while len(kept) > 1 and kept[-1].casefold() in _LEGAL:
        kept.pop()
    if kept and kept[-1].casefold() in _LEGAL and len(words) > 1:      # "GmbH & Co. KG" and nothing else: keep it all
        kept = words
    return _joined(kept)


@dataclass(frozen=True)
class UploadNames:
    cv: str
    letter: str


def upload_names(candidate: str, company: str, language: str = "en") -> UploadNames:
    """The file names of the CV and of the cover letter for this candidate and company. `language`:
    the letter's ("de" → Anschreiben, anything else → Cover_Letter)."""
    person, firm = name_part(candidate), company_part(company)

    def name(kind: str) -> str:
        return "_".join(part for part in (person, kind, firm) if part) + ".pdf"

    return UploadNames(cv=name(CV_KIND), letter=name(LETTER_KIND.get(language, LETTER_KIND["en"])))


_KIND_NAME = {kind: re.compile(rf"^(?:[A-Za-z0-9]+_)*{kind}(?:_[A-Za-z0-9]+)*\.pdf$")
              for kind in (CV_KIND, *LETTER_KIND.values())}


def is_upload_name(filename: str, kind: str) -> bool:
    """True for a name this module could have made for `kind` ("cv" | "letter") — an older name of the
    same file (another language, a renamed company) that a new save replaces."""
    kinds = (CV_KIND,) if kind == "cv" else tuple(LETTER_KIND.values())
    return filename != "cv.pdf" and any(_KIND_NAME[k].match(filename) for k in kinds)
