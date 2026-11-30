"""Required documents (T165) — what a posting asks the applicant to send, read from its text: CV, cover letter (or the
note that none is needed), certificates, a transcript of records, a certificate of enrolment, a portfolio, references,
a work permit — and what it wants stated (salary expectation, earliest start). Deterministic; each one only if the
posting says so, with the sentence that says it. The Apply checklist shows them (`applications.apply_checklist`)."""
from __future__ import annotations

import re
from typing import Any

from .sentences import sentences

MAX_SAID = 160
# (key, label, what names it, only inside a sentence about applying?)
_APPLYING = re.compile(r"bew[ei]rb|apply|application|unterlagen|send\w*|schick\w*|submit|include|attach|upload|beifüg|"
                       r"link\s+(?:zu|to)|gerne\s+mit|welcome|freuen\s+uns\s+über", re.IGNORECASE)
_DOCUMENTS: tuple[tuple[str, str, re.Pattern, bool], ...] = (
    ("cv", "CV (Lebenslauf)", re.compile(r"\blebenslauf\b|\b(?:cv|résumé|resume|curriculum\s+vitae)\b", re.I), False),
    ("cover_letter", "Cover letter (Anschreiben)",
     re.compile(r"\b(?:an|motivations)schreiben\b|\b(?:cover|motivation(?:al)?)\s+letter\b|\bletter\s+of\s+motivation\b", re.I), False),
    ("certificates", "Certificates (Zeugnisse)",
     re.compile(r"\b(?:arbeits|abitur|schul|hochschul|bachelor|abschluss)?zeugnis(?:se|sen)?\b|\b(?:degree\s+)?certificates\b|\bdiplomas?\b", re.I), False),
    ("transcript", "Transcript of records (Notenspiegel)",
     re.compile(r"\btranscript(?:s)?(?:\s+of\s+records)?\b|\bnotenspiegel\b|\bnotenübersicht\b|\bleistungs(?:übersicht|nachweis\w*)\b|\bgrade\s+report\b", re.I), False),
    ("enrolment", "Certificate of enrolment (Immatrikulationsbescheinigung)",
     re.compile(r"\bimmatrikulations\w*\b|\bstudienbescheinigung\w*\b|\b(?:certificate|proof|confirmation)\s+of\s+enrol+ment\b|\benrol+ment\s+certificate\b", re.I), False),
    ("portfolio", "Portfolio / GitHub link", re.compile(r"\bportfolio\b|\bgithub(?:[\s-]+(?:profil\w*|link|account))?\b|\barbeitsproben?\b|\bwork\s+samples?\b", re.I), True),
    ("references", "References", re.compile(r"\breferenzen\b|\breferences\b|\bempfehlungsschreiben\b|\bletters?\s+of\s+recommendation\b", re.I), True),
    ("work_permit", "Work permit", re.compile(r"\barbeitserlaubnis\b|\baufenthalts(?:titel|erlaubnis)\b|\bwork\s+permit\b", re.I), False),
    ("salary", "Salary expectation", re.compile(r"\bgehaltsvorstellung\w*\b|\bsalary\s+expectations?\b|\bvergütungsvorstellung\w*\b", re.I), False),
    ("start", "Earliest start date", re.compile(r"\b(?:frühest\w*\s*(?:möglich\w*\s+)?)(?:eintritts?\w*|starttermin|start)\b|\beintrittstermin\w*\b|"
                                                r"\bearliest\s+(?:possible\s+)?start(?:ing)?\s+date\b", re.I), False),
)
# "not needed" belongs to the document it stands with (review 18): directly before it ("kein Anschreiben", "do not
# require a cover letter", "verzichten auf Anschreiben und Zeugnisse") or directly after it ("… ist nicht nötig")
_ARTICLE = r"(?:(?:ein\w*|dein\w*|ihr\w*|eure?\w*|an?|your|the|der|die|das|den)\s+)?"
_NOT_BEFORE = re.compile(r"(?:\b(?:kein\w*|no|without)\s+(?:\w+\s+)?|\b(?:do|does)\s+not\s+(?:require|need|want|expect)\s+(?:an?\s+|your\s+|any\s+)?"
                         r"|\bverzichten\s+(?:\w+\s+){0,2}auf\s+(?:(?:ein\w*|dein\w*)\s+)?(?:\w+\s+und\s+)?"
                         r"|\b(?:auch|gerne?)\s+ohne\s+" + _ARTICLE +
                         r"|\b(?:not|nicht)\s+(?:required|needed|necessary|nötig|notwendig|erforderlich):?\s+(?:an?\s+|ein\w*\s+)?)$", re.I)
_BE = r"(?:(?:ist|sind|is|are|wäre\w*|would\s+be)\s+)"
_PLURAL = re.compile(r"^\s*(?:sind|are|wären|können|can|dürfen|may)\b", re.I)
_NOT_AFTER = re.compile(rf"^\s*(?:\([^)]*\)\s*)?{_BE}?(?:nicht|not)\s+(?:nötig|notwendig|erforderlich|required|needed|necessary)", re.I)
# T174 — optional: "(optional)", "ggf. ein Anschreiben", "references if available", "… sind keine Pflicht", "nice to have"
_OPTIONAL_WORD = (r"(?:optional\b|freiwillig\b|kein\w*\s+(?:pflicht|muss|voraussetzung)|not\s+(?:mandatory|a\s+must|obligatory)|(?:an?\s+)?nice[\s-]to[\s-]have"
                  r"|(?:an?|ein)\s+plus\b|(?:,\s*)?(?:if|when|where)\s+(?:available|applicable|you\s+have\s+(?:one|them|any))"
                  r"|(?:,\s*)?(?:falls|wenn|sofern|soweit)\s+vorhanden)")
# "(optional)" — the bracket says only that; "ist bei uns kein Muss" — a word or two between the verb and the word
_OPTIONAL_AFTER = re.compile(rf"^\s*(?:\(\s*{_OPTIONAL_WORD}\s*\)|(?:\([^)]*\)\s*)?(?:{_BE}(?:\w+\s+){{0,2}}?)?{_OPTIONAL_WORD})", re.I)
_OPTIONAL_BEFORE = re.compile(r"(?:\bggfs?\.?|\bgegebenenfalls|\boptional(?:ly)?\b:?|\bfreiwillig\b:?|\bevtl\.?|\beventuell|\bif\s+available,?"
                              r"|\bif\s+you\s+have\s+(?:one|them|any),?|\b(?:falls|wenn|sofern|soweit)\s+vorhanden,?|\bnice\s+to\s+have:?)\s+" + _ARTICLE + r"$", re.I)
# … for later: "die Immatrikulationsbescheinigung reicht später", "kannst du nachreichen", "can be handed in later"
_LATER_AFTER = re.compile(r"^\s*(?:\([^)]*\)\s*)?(?:(?:kann|können|kannst|könnt|can|may|darf|dürfen|darfst)\s+(?:\w+\s+){0,3}?"
                          r"(?:nach(?:ge)?reich\w*|(?:be\s+)?(?:submitted|handed\s+in|provided|sent|added|supplied)\s+later|follow\s+later)"
                          r"|reich\w*\s+(?:(?:auch|uns|noch)\s+){0,2}(?:später|nach)\b"
                          r"|(?:ist|sind|is|are|wird|werden)\s+(?:erst\s+|only\s+)?(?:später|later|bei\s+(?:der\s+)?einstellung|bei\s+vertrags\w+|upon\s+hiring|needed\s+later)"
                          r"|(?:später|later|nachträglich)\s*(?:[.;!)]|$))", re.I)      # "…: Zeugnisse später." — the clause ends there
_LATER_BEFORE = re.compile(r"(?:\bspäter|\bnachträglich|\blater)\s+(?:(?:noch|auch|dann)\s+)?" + _ARTICLE + r"$", re.I)
_JOINED = re.compile(r"\s*(?:\([^)]*\)\s*)?(?:,|und|and|oder|or|sowie|&|/)\s*" + _ARTICLE + r"$", re.I)
_LABEL = {"optional": "{} — optional", "later": "{} — can be handed in later"}


def _status(sentence: str, m: re.Match, found: list[re.Match]) -> str:
    """"needed", "optional", "later" (asked for, not now) or "not_needed" — by the words that stand with this document.
    What stands directly before or behind it is its own; what a plural verb says of a list ("Anschreiben und Zeugnisse
    sind keine Pflicht") is said of each document of the list."""
    before, tails = sentence[:m.start()], [sentence[m.end():]]
    end = m.end()
    for other in found:                                   # the documents joined to this one: "…, Zeugnisse und Referenzen"
        if other.start() > end and _JOINED.fullmatch(sentence[end:other.start()]):
            end = other.end()
            if _PLURAL.match(sentence[end:]):
                tails.append(sentence[end:])
    if _NOT_BEFORE.search(before) or any(_NOT_AFTER.search(tail) for tail in tails):
        return "not_needed"
    if _LATER_BEFORE.search(before) or any(_LATER_AFTER.search(tail) for tail in tails):
        return "later"
    if _OPTIONAL_BEFORE.search(before) or any(_OPTIONAL_AFTER.search(tail) for tail in tails):
        return "optional"
    return "needed"


def required_documents(text: str | None) -> list[dict[str, Any]]:
    """`[{key, label, status, needed, said}]` in a fixed order — `status`: "needed", "optional" ("Anschreiben
    (optional)", "ggf.", "if available"), "later" ("reicht später": asked for, not with the application) or
    "not_needed" ("kein Anschreiben nötig"); `needed` is True for "needed" only. `said`: the sentence that says it
    (cut to 160 characters). The first sentence that names a document decides."""
    out: dict[str, dict[str, Any]] = {}
    for sentence in sentences(text):
        found = sorted((m for _, _, names, _ in _DOCUMENTS for m in names.finditer(sentence)), key=lambda m: m.start())
        for key, label, names, applying in _DOCUMENTS:
            if key in out:
                continue
            m = names.search(sentence)
            if not m or (applying and not _APPLYING.search(sentence)):
                continue
            status = _status(sentence, m, found)
            said = " ".join(sentence.split())
            out[key] = {"key": key, "status": status, "needed": status == "needed",
                        "said": said if len(said) <= MAX_SAID else said[:MAX_SAID - 1].rstrip() + "…",
                        "label": f"{label.split(' (')[0]} — the posting says none is needed" if status == "not_needed"
                        else _LABEL.get(status, "{}").format(label)}
    return [out[key] for key, *_ in _DOCUMENTS if key in out]
