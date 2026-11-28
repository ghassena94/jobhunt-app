"""Fact-guard — deterministic check of a CV draft against the Profile (DESIGN §3.7).

`check` is pure and never edits the draft; the pipeline acts on the report. An error means "this
text states something your bullet bank does not"; the worst outcome of a false positive is that a
bullet falls back to the user's own wording.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, computed_field

from ..profile import Profile
from ..words import forms, tokens
from .draft import CvDraft, Finding

__all__ = ["check", "check_text", "Finding", "GuardReport"]

MAX_BULLET_LEN = 200
MAX_SUMMARY_LEN = 550
DRIFT_OVERLAP = 0.3


class GuardReport(BaseModel):
    findings: list[Finding] = []

    @computed_field
    @property
    def ok(self) -> bool:
        """No error that is still standing (repaired / reverted / removed ones are history)."""
        return not any(f.severity == "error" and f.action == "flagged" for f in self.findings)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error" and f.action == "flagged"]


# ---- vocabulary of the rules --------------------------------------------------------------------

_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?:\s?%)?")
_PURE_NUMBER = re.compile(r"^\d+(?:[.,]\d+)*%?$")
_WORD = re.compile(r"[\w+#./-]+")
_ABBREVIATIONS = {"e.g", "i.e", "u.s", "a.k.a", "z.b", "u.a", "d.h", "o.ä", "bzw", "vs"}
_DE_EQUIVALENT = {"ki": "ai"}            # German abbreviations of a term the Bank has in English

# Names that are technology wherever they appear capitalised, even without digits or odd casing.
KNOWN_TECH = frozenset("""
kubernetes terraform rust golang java python scala kotlin swift ruby php perl haskell elixir erlang
clojure typescript javascript react angular vue svelte django flask fastapi spring rails laravel
docker podman helm ansible jenkins gitlab github bitbucket jira confluence kafka rabbitmq redis
mongodb mysql postgresql postgres oracle snowflake databricks spark hadoop airflow tableau looker
grafana prometheus kibana elasticsearch splunk datadog azure salesforce odoo servicenow hubspot figma
pytorch tensorflow keras pandas numpy langchain openai llama linux bash powershell excel scrum
kanban selenium cypress playwright graphql nginx bigquery redshift matlab abap hana cobol fortran
unity blender openshift rancher istio argo vercel netlify supabase firebase heroku dynamodb
cassandra neo4j sqlite mariadb celery pyspark flink dbt mlflow kubeflow sagemaker vertex bedrock
huggingface streamlit gradio nextjs nuxt tailwind bootstrap webpack vite jest pytest junit maven
gradle groovy lua dart flutter xamarin ionic electron qt opencv scikit sklearn xgboost lightgbm
""".split())

_SENIORITY = [re.compile(p, re.IGNORECASE) for p in (
    r"\bsenior\b", r"\bexperts?\b", r"\bexpertise\b", r"\blead\b", r"\bprincipal\b", r"\bseasoned\b",
    r"\bveteran\b", r"\b\d+\+?\s*(?:years?|yrs?|jahren?)\b", r"\bph\.?d\b", r"\bdoctorate\b", r"\bmba\b",
    r"\bdiplom\w*\b", r"\bm\.?sc\b", r"\bb\.?sc\b", r"\bmaster(?:'s)?\b", r"\bbachelor(?:'s)?\b",
    r"\bexpert(?:e|in)\b", r"\bleitende\w*\b", r"\bpromotion\b", r"\bdoktor\w*\b")]

_GENERIC_ORG_WORDS = {"gmbh", "ag", "se", "kg", "inc", "ltd", "llc", "co", "university", "universität",
                      "hochschule", "the", "and", "of", "for"}
_STOP = set("""
the and for with that this from into onto over under about across through using used use per via are was
were has have had been being will would can could should may might must not but also than then them their
its our your his her who whom which what when where while during each every all any some more most other
such own same both few many much very just only too out off down again further once here there why how
und der die das mit für von auf bei aus ein eine einer eines den dem des ist war sind wird wurden als
""".split())


def plain(text: str) -> str:
    return text.replace("**", "")


def numbers(text: str) -> list[tuple[str, str, bool]]:
    """Numeric tokens as (excerpt, value, is_percent); `50 %` and `50%` are the same token."""
    out = []
    for m in _NUMBER.finditer(plain(text)):
        token = re.sub(r"\s", "", m.group(0))
        out.append((token, token.rstrip("%").replace(",", "."), token.endswith("%")))
    return out


def words(text: str) -> list[tuple[str, bool]]:
    """(word, starts_a_sentence) for every word part; `/` and `-` separate parts (CI/CD, AI-driven)."""
    out = []
    clean = plain(text)
    for m in _WORD.finditer(clean):
        before = clean[:m.start()].rstrip()
        first = not before or before[-1] in ".:;!?(„\"“"
        for i, part in enumerate(p for p in re.split(r"[/-]", m.group(0)) if p.strip("._")):
            token = part.strip("._")
            if token.strip("+#"):
                out.append((token, first and i == 0))
    return out


def tech_shaped(token: str, keywords: frozenset[str] | set[str]) -> bool:
    low = token.casefold()
    if _PURE_NUMBER.match(token) or low in _ABBREVIATIONS:
        return False
    letters = [c for c in token if c.isalpha()]
    return (any(c.isdigit() for c in token)
            or any(c in "+#." for c in token)
            or (len(letters) >= 2 and all(c.isupper() for c in letters))
            or bool(re.search(r"[a-zäöüß][A-ZÄÖÜ]", token))
            or (low in KNOWN_TECH and token[0].isupper())
            or low in keywords)


def in_vocabulary(token: str, vocab: set[str], language: str) -> bool:
    low = token.casefold()
    if low in vocab:
        return True
    if language == "de" and _DE_EQUIVALENT.get(low) in vocab:
        return True
    parts = forms(token) - {low}
    return bool(parts) and parts <= vocab


def content_words(text: str) -> set[str]:
    out = set()
    for token in tokens(text):
        for part in re.split(r"[/-]", token.casefold()):
            if len(part) >= 3 and part.isalpha() and part not in _STOP:
                for suffix in ("ing", "ed", "es", "s"):
                    if part.endswith(suffix) and len(part) - len(suffix) >= 3:
                        part = part[: -len(suffix)]
                        break
                out.add(part)
    return out


class _Facts:
    """What the rules look up, derived once per check from the Profile."""

    def __init__(self, profile: Profile):
        self.vocab = profile.vocabulary
        headers = {e.id: " ".join((e.title, e.right, e.line2_left, e.line2_right)) for e in profile.entries}
        self.header = headers
        all_bullets = [b.text for e in profile.entries for b in e.bullets]
        summaries = [s.text for s in profile.summaries]
        self.summary_numbers = {(v, p) for text in summaries + all_bullets + list(headers.values())
                                for _, v, p in numbers(text)}
        self.summary_reference = " ".join(summaries + list(headers.values())).casefold()
        # name → entries that mention it (organisation, product, tool); global names belong to no entry
        self.global_names = {w.casefold() for text in summaries for w, _ in words(text)}
        for group in profile.skill_groups:
            self.global_names |= {w.casefold() for item in group.items + [group.label] for w, _ in words(item)}
        self.names: dict[str, set[str]] = {}
        for entry in profile.entries:
            own = [w for w, _ in words(entry.line2_left)]
            if entry.section in ("education", "projects"):
                own += [w for w, _ in words(entry.title)]
            for bullet in entry.bullets:
                own += [w for w, first in words(bullet.text) if tech_shaped(w, frozenset()) or (w[0].isupper() and not first)]
            for word in own:
                low = word.casefold()
                if len(low) >= 3 and low not in _GENERIC_ORG_WORDS:
                    self.names.setdefault(low, set()).add(entry.id)


def check(draft: CvDraft, profile: Profile, posting_keywords: set[str] | frozenset[str] = frozenset()) -> GuardReport:
    facts = _Facts(profile)
    keywords = frozenset(k.casefold() for k in posting_keywords)
    english = draft.language == "en"
    findings: list[Finding] = []
    seen: set[tuple[str, str, str]] = set()

    def add(rule: str, severity: str, where: str, excerpt: str, message: str) -> None:
        if (rule, where, excerpt.casefold()) not in seen:
            seen.add((rule, where, excerpt.casefold()))
            findings.append(Finding(rule=rule, severity=severity, where=where, excerpt=excerpt, message=message))

    def check_numbers(text: str, where: str, allowed: set[tuple[str, bool]], origin: str) -> None:
        for excerpt, value, percent in numbers(text):
            if not any(v == value and (p or not percent) for v, p in allowed):
                add("number", "error", where, excerpt, f"The number {excerpt} is not in {origin}.")

    def check_terms(text: str, where: str) -> set[str]:
        flagged = set()
        for word, _ in words(text):
            if tech_shaped(word, keywords) and not in_vocabulary(word, facts.vocab, draft.language):
                flagged.add(word.casefold())
                add("term", "error", where, word, f"“{word}” is not in your bullet bank.")
        return flagged

    def check_seniority(text: str, where: str, reference: str) -> None:
        clean = plain(text)
        for pattern in _SENIORITY:
            for m in pattern.finditer(clean):
                if m.group(0).casefold() not in reference:
                    add("seniority", "error", where, m.group(0),
                        f"“{m.group(0)}” claims a level, duration or degree your bullet bank does not state.")

    def check_capitalised(text: str, where: str, skip: set[str]) -> None:
        for word, first in words(text):
            low = word.casefold()
            if (not first and word[0].isupper() and low not in skip and not tech_shaped(word, keywords)
                    and not in_vocabulary(word, facts.vocab, draft.language)):
                add("new-capitalised", "warning", where, word, f"“{word}” looks like a name that is not in your bullet bank.")

    # ---- summary
    check_numbers(draft.summary, "summary", facts.summary_numbers, "your bullet bank")
    flagged = check_terms(draft.summary, "summary")
    check_seniority(draft.summary, "summary", facts.summary_reference)
    if len(plain(draft.summary)) > MAX_SUMMARY_LEN:
        add("length", "warning", "summary", plain(draft.summary)[:60] + "…",
            f"The summary has {len(plain(draft.summary))} characters (more than {MAX_SUMMARY_LEN}).")
    if english:
        check_capitalised(draft.summary, "summary", flagged)

    # ---- bullets
    for entry_draft in draft.entries:
        entry = profile.entry(entry_draft.entry_id)
        for bullet in entry_draft.bullets:
            source = profile.bullets.get(bullet.source_id)
            if entry is None or source is None:
                add("structure", "error", bullet.source_id, bullet.text[:60], "Bullet does not come from your bullet bank.")
                continue
            where = bullet.source_id
            check_numbers(bullet.text, where, {(v, p) for _, v, p in numbers(source.text)}, "the bank bullet it is based on")
            flagged = check_terms(bullet.text, where)
            source_words = {w.casefold() for w, _ in words(source.text)}
            for word, _ in words(bullet.text):
                low = word.casefold()
                homes = facts.names.get(low)
                if (homes and entry.id not in homes and low not in facts.global_names and low not in source_words
                        and (word[0].isupper() or tech_shaped(word, keywords))):
                    add("attribution", "error", where, word,
                        f"“{word}” belongs to another entry of your CV, not to {entry.line2_left or entry.title}.")
                    flagged.add(low)
            check_seniority(bullet.text, where, (source.text + " " + facts.header[entry.id]).casefold())
            if english:
                mine, theirs = content_words(bullet.text), content_words(source.text)
                if mine and len(mine & theirs) / len(mine) < DRIFT_OVERLAP:
                    add("drift", "warning", where, plain(bullet.text)[:60] + "…", "Heavily reworded — please read it.")
            if len(plain(bullet.text)) > MAX_BULLET_LEN:
                add("length", "warning", where, plain(bullet.text)[:60] + "…",
                    f"The bullet has {len(plain(bullet.text))} characters (more than {MAX_BULLET_LEN}).")
            if english:
                check_capitalised(bullet.text, where, flagged | source_words)
    return GuardReport(findings=findings)


def check_text(text: str, profile: Profile, where: str, *, language: str = "en",
               allowed: tuple[str, ...] = ()) -> list[Finding]:
    """The `number` and `term` rules for free text that has no source bullet (a cover letter):
    a number must be somewhere in the Bank, a technology-shaped word must be in its vocabulary.
    `allowed` are texts whose words and numbers are fine too (company, job title, the user's name).
    Coarser than `check`: a Bank number passes whatever it is attached to."""
    facts = _Facts(profile)
    extra_words = {form for a in allowed for w, _ in words(a) for form in forms(w)}
    extra_numbers = {(v, p) for a in allowed for _, v, p in numbers(a)}
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()

    def add(rule: str, excerpt: str, message: str) -> None:
        if (rule, excerpt.casefold()) not in seen:
            seen.add((rule, excerpt.casefold()))
            findings.append(Finding(rule=rule, severity="error", where=where, excerpt=excerpt, message=message))

    for excerpt, value, percent in numbers(text):
        if not any(v == value and (p or not percent) for v, p in facts.summary_numbers | extra_numbers):
            add("number", excerpt, f"The number {excerpt} is not in your bullet bank.")
    for word, _ in words(text):
        if (tech_shaped(word, frozenset()) and word.casefold() not in extra_words
                and not in_vocabulary(word, facts.vocab, language)):
            add("term", word, f"“{word}” is not in your bullet bank.")
    return findings
