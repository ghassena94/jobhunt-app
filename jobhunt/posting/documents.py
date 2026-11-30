"""Required documents (T165) — what a posting asks the applicant to send, read from its text: CV, cover letter (or the
note that none is needed), certificates, a transcript of records, a certificate of enrolment, a portfolio, references,
a work permit — and what it wants stated (salary expectation, earliest start). Deterministic; each one only if the
posting says so, with the sentence that says it. The Apply checklist shows them (`applications.apply_checklist`)."""
from __future__ import annotations

import re
from typing import Any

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
_NOT_BEFORE = re.compile(r"(?:\b(?:kein\w*|no|without)\s+(?:\w+\s+)?|\b(?:do|does)\s+not\s+(?:require|need|want|expect)\s+(?:an?\s+|your\s+|any\s+)?"
                         r"|\bverzichten\s+(?:\w+\s+){0,2}auf\s+(?:(?:ein\w*|dein\w*)\s+)?(?:\w+\s+und\s+)?"
                         r"|\b(?:not|nicht)\s+(?:required|needed|necessary|nötig|notwendig|erforderlich):?\s+(?:an?\s+|ein\w*\s+)?)$", re.I)
_NOT_AFTER = re.compile(r"^\s*(?:\([^)]*\)\s*)?(?:(?:ist|sind|is|are)\s+)?(?:(?:nicht|not)\s+(?:nötig|notwendig|erforderlich|required|needed|necessary)|optional\b|freiwillig\b)", re.I)
_NEEDED_ANYWAY = re.compile(r"\b(?:ohne|without)\s+(?:\w+\s+)?$", re.I)      # "ohne Lebenslauf geht es nicht": it is needed


def required_documents(text: str | None) -> list[dict[str, Any]]:
    """`[{key, label, needed, said}]` in a fixed order — `needed` False where the posting says the document is not
    wanted ("kein Anschreiben nötig"), `said` the sentence that says it (cut to 160 characters)."""
    out: dict[str, dict[str, Any]] = {}
    for sentence in _paragraph_sentences(text or ""):
        for key, label, names, applying in _DOCUMENTS:
            if key in out:
                continue
            m = names.search(sentence)
            if not m or (applying and not _APPLYING.search(sentence)):
                continue
            unwanted = bool(_NOT_BEFORE.search(sentence[:m.start()]) or _NOT_AFTER.search(sentence[m.end():]))
            said = " ".join(sentence.split())
            out[key] = {"key": key, "needed": not unwanted, "said": said if len(said) <= MAX_SAID else said[:MAX_SAID - 1].rstrip() + "…",
                        "label": f"{label.split(' (')[0]} — the posting says none is needed" if unwanted else label}
    return [out[key] for key, *_ in _DOCUMENTS if key in out]


def _paragraph_sentences(text: str) -> list[str]:
    """Sentences of the text; a line break inside a sentence (a wrapped line) does not end it, a blank line does."""
    out = []
    for block in re.split(r"\n\s*\n", text):
        flat = " ".join(block.split())
        out += [s.strip() for s in re.findall(r"[^.!?]+(?:[.!?]+(?=\s|$)|$)", flat) if s.strip()]
    return out
