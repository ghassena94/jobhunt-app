"""Fact-guard — deterministic check of a CV draft against the Profile (DESIGN §3.7).

`check` is pure and never edits the draft; the pipeline acts on the report. An error means "this
text states something your bullet bank does not"; the worst outcome of a false positive is that a
bullet falls back to the user's own wording.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

from pydantic import BaseModel, computed_field

from .. import factcheck
from ..profile import Profile
from ..words import forms, tokens
from .derived import derive, mask, semesters_beyond
from .draft import CvDraft, Finding

__all__ = ["check", "check_text", "errors_and_warnings", "misattributed", "Finding", "GuardReport"]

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

# A number starts where no letter or digit stands before it ("v2" and "1.2" are words); an underscore
# is not a letter: "_90%" prints as a number (review 2).
_NUMBER = re.compile(r"(?<![^\W_])(?<!\.)\d+(?:[.,]\d+)*(?:\s?%)?")
_PURE_NUMBER = re.compile(r"^\d+(?:[.,]\d+)*%?$")
_WORD = re.compile(r"[\w+#./-]+")
_ABBREVIATIONS = {"e.g", "i.e", "u.s", "a.k.a", "z.b", "u.a", "d.h", "o.ä", "bzw", "vs"}
_DE_EQUIVALENT = {"ki": "ai"}            # German abbreviations of a term the Bank has in English

# ---- numbers written as words (review 2) ----------------------------------------------------------
# "fifty percent", "five years", "zwanzig Mitarbeiter", "doubled" state a number as much as digits do.
# A word with a value passes when the source has that value (as a word or in digits); a word of
# quantity without one ("dozen", "doubled", "hundreds") passes when the source has a word of the same
# kind; "half" also passes for a source that says 50%. "one" / "ein" are articles and are left alone.
_UNITS_EN = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
             "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
_TENS_EN = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_UNITS_DE = ("zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf", "zwölf", "dreizehn",
             "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn", "neunzehn")
_TENS_DE = ("zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig")
_NUMBER_WORDS: dict[str, str] = {
    **{word: str(n) for n, word in enumerate(_UNITS_EN, start=2)}, **{word: str(n * 10) for n, word in enumerate(_TENS_EN, start=2)},
    **{word: str(n) for n, word in enumerate(_UNITS_DE, start=2)}, **{word: str(n * 10) for n, word in enumerate(_TENS_DE, start=2)},
    "dreissig": "30", "fuenf": "5", "zwoelf": "12",
    "hundred": "100", "hundert": "100", "thousand": "1000", "tausend": "1000",
    "million": "1000000", "billion": "1000000000", "milliarde": "1000000000",
    **dict.fromkeys(("half", "halved", "halving", "halves", "hälfte", "halbiert", "halbierte", "halbierung", "halbieren"), "~half"),
    **dict.fromkeys(("double", "doubled", "doubling", "doubles", "twice", "twofold", "verdoppelt", "verdoppelte", "verdoppelung",
                     "verdopplung", "verdoppeln", "doppelt", "doppelte", "zweifach", "zweimal"), "~double"),
    **dict.fromkeys(("triple", "tripled", "tripling", "thrice", "threefold", "verdreifacht", "verdreifachung", "dreifach",
                     "dreimal"), "~triple"),
    **dict.fromkeys(("quadrupled", "quadrupling", "fourfold", "vervierfacht", "vierfach", "fivefold", "tenfold", "zehnfach",
                     "hundredfold", "hundertfach", "thousandfold", "tausendfach"), "~manifold"),
    **dict.fromkeys(("dozen", "dozens", "dutzend", "dutzende"), "~dozen"),
    **dict.fromkeys(("hundreds", "hunderte", "hunderten"), "~hundreds"),
    **dict.fromkeys(("thousands", "tausende", "tausenden"), "~thousands"),
    **dict.fromkeys(("millions", "millionen", "billions", "milliarden"), "~millions"),
}
_DE_COMPOUND = re.compile(r"^(ein|" + "|".join(_UNITS_DE[:8]) + r")und(" + "|".join(_TENS_DE) + r")$")
_LETTERS = re.compile(r"[^\W\d_]+")


def number_words(text: str) -> list[tuple[str, str]]:
    """(excerpt, value) for every number that is written as a word — or as a sign such as ½, ² or Ⅻ,
    whose value is the sign itself. Values of quantity words start with "~"."""
    out = []
    clean = plain(text)
    for m in _LETTERS.finditer(clean):
        low = m.group(0).casefold()
        value = _NUMBER_WORDS.get(low)
        if value is None and (compound := _DE_COMPOUND.match(low)):
            unit = 1 if compound.group(1) == "ein" else int(_NUMBER_WORDS[compound.group(1)])
            value = str(int(_NUMBER_WORDS[compound.group(2)]) + unit)
        if value is not None:
            out.append((m.group(0), value))
    out += [(ch, ch) for ch in clean if unicodedata.category(ch) in ("No", "Nl")]
    return out


def stated_values(text: str) -> set[str]:
    """Every value a text states, in digits or in words — what a number word of a rewording may say."""
    values = {value for _, value, _ in numbers(text)} | {value for _, value in number_words(text)}
    if any(value == "50" and percent for _, value, percent in numbers(text)):
        values.add("~half")
    return values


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

# Technology names that are also ordinary English or German words: only these need their capital
# letter to count as technology. "kubernetes" in lower case is still Kubernetes (review 2).
_ALSO_A_WORD = frozenset("""
rust swift ruby spring rails flask helm oracle spark excel unity blender argo vertex bedrock electron dart
flutter ionic jest bootstrap tailwind vite celery cypress playwright kanban scrum react angular vue svelte
pandas flink snowflake tableau looker azure confluence airflow rancher elixir selenium redshift llama lua
groovy maven gradle
""".split())

_SENIORITY = [re.compile(p, re.IGNORECASE) for p in (
    r"\bsenior\b", r"\bexperts?\b", r"\bexpertise\b", r"\blead\b", r"\bprincipal\b", r"\bseasoned\b",
    r"\bveteran\b", r"\b\d+\+?\s*(?:years?|yrs?|jahren?)\b", r"\bph\.?d\b", r"\bdoctorate\b", r"\bmba\b",
    r"\bdiplom\w*\b", r"\bm\.?sc\b", r"\bb\.?sc\b", r"\bmaster(?:'s)?\b", r"\bbachelor(?:'s)?\b",
    r"\bexpert(?:e|in)\b", r"\bleitende\w*\b", r"\bpromotion\b", r"\bdoktor\w*\b",
    # titles of rank and credentials (review 2): "as head of engineering", "Teamleiter", "certified" — nouns only,
    # "led" and "managed" stay the user's verbs
    r"\bhead of\b", r"\bdirector\b", r"\bvice president\b", r"\bchief\b", r"\bmanager(?:in)?\b", r"\barchitect\b",
    r"\b(?:co)?founder\b", r"\bcertifi(?:ed|cations?|cates?)\b", r"\b\w*leiter(?:in)?\b", r"\bleitung\b",
    r"\bführungs\w+\b", r"\bgeschäftsführ\w+\b", r"\b(?:mit)?gründer(?:in)?\b", r"\bdirektor(?:in)?\b",
    r"\bzertifi\w+\b")]

_GENERIC_ORG_WORDS = {"gmbh", "ag", "se", "kg", "inc", "ltd", "llc", "co", "university", "universität",
                      "hochschule", "the", "and", "of", "for"}
_STOP = set("""
the and for with that this from into onto over under about across through using used use per via are was
were has have had been being will would can could should may might must not but also than then them their
its our your his her who whom which what when where while during each every all any some more most other
such own same both few many much very just only too out off down again further once here there why how
und der die das mit für von auf bei aus ein eine einer eines den dem des ist war sind wird wurden als
""".split())


# ---- names of organisations and people (T60, review 2 R2-5) -----------------------------------------
# English capitalises names only, so there every new capitalised word is looked at (`new-capitalised`).
# German capitalises every noun: a word counts as a name only by its context — after a preposition that
# takes an organisation ("bei / für / von Globex und Siemens"), before a company suffix ("Initrode AG"),
# after a form of address ("Frau Weber") — and when it is not an ordinary noun. No dictionary: a short
# list of nouns a CV uses, the endings that make nouns, and compounds that end in one of them. What this
# misses is not flagged; what it flags wrongly is a warning unless the owner switched `strict_names` on.
_NAME = r"[A-ZÄÖÜ][\w&'.-]*"
_NAME_RUN = rf"{_NAME}(?:\s+{_NAME})*"
_NAME_LIST = rf"{_NAME_RUN}(?:(?:\s*,\s*|\s+(?:and|und|&|sowie|or|oder)\s+){_NAME_RUN})*"
_ORG_CONTEXT = {
    "en": re.compile(rf"\b(?i:at|for|from|joined|clients?|customers?)\s+(?:(?i:the|a|an)\s+)?({_NAME_LIST})"),
    "de": re.compile(rf"\b(?i:bei|beim|für|fuer|von|vom|firma|kunden?)\s+(?:(?i:der|dem|den|die|das|einer|einem|eines)\s+)?"
                     rf"({_NAME_LIST})"),
}
_ORG_SUFFIX = re.compile(rf"({_NAME_RUN})\s+(?:GmbH|AG|SE|KG|KGaA|UG|Inc\.?|Ltd\.?|LLC|Corp\.?|Group|Gruppe|Holding)(?!\w)")
_ADDRESSED = re.compile(rf"\b(?:Mr|Ms|Mrs|Mx|Herr|Herrn|Frau)\.?\s+((?:(?:Dr|Prof)\.?\s+)*{_NAME})")
_NAME_PART = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")
_CALENDAR = frozenset("""january february march april may june july august september october november december monday
tuesday wednesday thursday friday saturday sunday januar februar märz mai juni juli oktober dezember montag dienstag
mittwoch donnerstag freitag samstag sonntag""".split())
_GERMAN_NOUNS = """kunde partner team projekt daten system prozess abteilung fachabteilung unternehmen firma vertrieb support
entwickler nutzer anwender mitarbeiter kollege studierende zweck einsatz bereich betrieb praxis aufgabe anfrage ablauf
aufwand agent modul werkzeug tool plattform anwendung dienst lösung schnittstelle bericht fehler ticket test produkt
funktion plugin skript workflow migration release version umgebung produktion kontext rahmen grundlage basis ziel
ergebnis erfolg qualität sicherheit leistung zeit woche monat jahr tag stunde start ende beginn studium kurs
universität hochschule fakultät lehrstuhl werkstudent praktikant student absolvent bewerber stelle rolle position
management leitung führung planung konzept design architektur code software hardware cloud web backend frontend
datenbank tabelle export import pipeline modell agentur behörde verein verband gruppe markt branche handel
einkauf verkauf finanzen personal buchhaltung logistik lager händler lieferant dienstleister auftraggeber
stakeholder endkunde fachbereich geschäft geschäftsführung vorstand kundschaft nachfrage bedarf wunsch problem
anfang interesse freude grund hilfe seite frage antwort chance thema idee blick sicht wissen stärke schwerpunkt fokus
alltag umfeld kultur mission vision wert wachstum zukunft herz gespräch rückmeldung termin anschreiben lebenslauf
bewerbung anzeige ausschreibung website webseite karriereseite homepage portal haus hand kopf weg schritt teil art
weise fall beispiel einblick überblick eindruck ansatz methode technik technologie sprache wort text nachricht
aufbau ausbau umbau entwurf einstieg umstieg wechsel abschluss betreuung übergang vergleich rollout
zahl mandant klient analyse workshop mensch strategie industrie kollegin meeting feedback""".split()
# Capitalised words of a formal German letter that are never a name.
_GERMAN_ADDRESS = frozenset("sie ihr ihre ihrem ihren ihrer ihres ihnen".split())
_NOUN_ENDINGS = ("ung", "ungen", "heit", "heiten", "keit", "keiten", "schaft", "schaften", "tion", "tionen", "sion",
                 "sionen", "ität", "itäten", "ment", "ments", "nis", "nisse", "nissen", "ismus", "tum", "logie", "logien",
                 "wesen", "arbeit", "arbeiten", "ik", "iken")


_UMLAUTS = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})
# every listed noun in the forms German gives it (plural, dative, genitive); umlauts folded: Abläufe ~ Ablauf + e
_NOUN_FORMS = tuple(sorted({noun.translate(_UMLAUTS).removesuffix("e") + ending for noun in _GERMAN_NOUNS
                            for ending in ("", "e", "en", "n", "s", "es", "er", "ern", "se", "sen")}, key=len, reverse=True))


def ordinary_german_noun(word: str) -> bool:
    """A noun a German CV uses, by its ending or as (the last part of) a listed noun: "Endanwendern",
    "Supportanfragen", "Automatisierung" — not "Globex", "Siemens", "Telekom"."""
    low = word.casefold()
    # "Datenvalidierungs-Tools": the first part of a hyphenated compound keeps its linking s
    return (low in _GERMAN_ADDRESS or low.endswith(_NOUN_ENDINGS) or low.removesuffix("s").endswith(_NOUN_ENDINGS)
            or low.translate(_UMLAUTS).endswith(_NOUN_FORMS))


# Words that are capitalised only because they start a sentence, or that join names: "Bei Initech GmbH", "Die
# Siemens AG", "At Acme Motors" — the company-suffix rule would take them into the name (found by reading a
# screenshot of a German letter; with strict names on, a true sentence was removed).
_NEVER_A_NAME = frozenset("""dr prof and und sowie or oder i'm i've i'd i'll
bei beim für fuer von vom mit ohne die der das den dem des ein eine einer einem einen eines seit als im in an am zu zum zur
nach vor durch während auch aber denn dort hier dann danach zuvor bereits ihre ihr ihrem ihren ihrer ihres meine meiner
meinem meinen unsere unserer unserem unseren diese dieser diesem diesen dieses
at for from with without the a an on as since during after before by my our your their its his her this that these those
both all while when where there here then also and""".split())


# A run of capitalised words ends where its sentence ends: "… von Datenqualitäts-Tools. Praktische Erfahrung …"
# is no name "Tools Praktische" (found in a real German CV, VERIFICATION §11). A dot after an abbreviation or an
# initial ("Dr.", "Inc.", "J.") ends nothing.
_ABBREVIATION = frozenset("dr prof mr ms mrs mx inc ltd corp co st jr sr nr no dipl ing".split())


def _within_sentence(run: str) -> str:
    kept = []
    for token in run.split():
        kept.append(token)
        bare = token.rstrip(".!?")
        if token != bare and not (token.endswith(".") and (bare.casefold() in _ABBREVIATION or len(bare) == 1)):
            break
    return " ".join(kept)


def named(text: str, language: str) -> list[str]:
    """Words that stand where a name of an organisation or a person stands, each once, in order."""
    clean = plain(text)
    runs = [m.group(1) for m in _ORG_CONTEXT["de" if language == "de" else "en"].finditer(clean)]
    runs += [m.group(1) for m in _ORG_SUFFIX.finditer(clean)] + [m.group(1) for m in _ADDRESSED.finditer(clean)]
    out: list[str] = []
    for run in runs:
        for part in _NAME_PART.findall(_within_sentence(run)):
            if (part[0].isupper() and len(part) > 1 and part not in out      # "At Acme Motors I built": "I" is no name
                    and part.casefold() not in _NEVER_A_NAME):
                out.append(part)
    return out


# ---- experience claims (T35) ----------------------------------------------------------------------
# A word of the coursework line or the skills list is in the Bank, so the `term` rule lets it pass —
# also in "eingesetzt in Projekten" (found in a real run, VERIFICATION §5). Where the Bank has a term:
# "work" (a bullet or header of a job or project), "study" (only a bullet of a degree), "listed" (only
# the skills list). A sentence is flagged when it claims more than that; it is never removed.
_USED = re.compile(
    r"\b(?:used?(?![\s-]+cases?\b)|using|utili[sz]\w+|built|build|building|worked with|working with|experienced?\s+(?:with|in)|hands-on|"
    r"deployed|implemented|developed|trained|projects?|eingesetzt|einsetzen|verwendet|genutzt|nutze|gearbeitet|"
    r"entwickelt|umgesetzt|erfahrung(?:en)?\s+(?:mit|in)|projekt(?:e|en)?|praktisch\w*|praxis)\b", re.IGNORECASE)
_AT_WORK = re.compile(
    r"\b(?:at work|on the job|in production|professional(?:ly)?|in my (?:job|role|position)s?|as a working student|"
    r"working[- ]student (?:job|role|position)s?|employers?|beruflich\w*|im job|in der praxis|"
    r"als werkstudent(?:in)?|werkstudententätigkeit\w*|berufserfahrung|produktiv\w*|im unternehmen|bei der arbeit)\b",
    re.IGNORECASE)
_STUDYING = re.compile(
    r"\b(?:course\w*|universit\w+|stud(?:y|ies|ied|ying)|degree|bachelor\w*|master\w*|thesis|semester\w*|lectures?|"
    r"academic\w*|studium|studiums|\w+studium|studien\w*|studierend\w*|lehrveranstaltung\w*|kurs\w*|vorlesung\w*|uni|"
    r"hochschul\w*|abschlussarbeit|seminar\w*|"
    r"module?n?)\b", re.IGNORECASE)
_DENIED = re.compile(r"\b(?:not|never|no|without|nicht|nie|kein\w*|ohne)\b|n't\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_WORKLIKE = ("work", "projects")


# A German noun that says what an English verb of the Bank says: "Leitung eines Teams" is "led a team", no
# rank the Bank lacks (found in a real German CV, VERIFICATION §11: the true bullet was put back in English).
# Only the activity — "Teamleiter", "leitende" stay claims of rank.
_LED = re.compile(r"\b(?:led|leading|headed|geleitet|leitete|leiten)\b", re.IGNORECASE)
# T75: "Projektleiter" is what a German letter calls the Bank's "Project Manager"; "Führungserfahrung" is what
# having led or managed a team gives (English "leadership experience" was never a finding).
_PROJECT_MANAGER = re.compile(r"\bproje[ck]t[\s-]?manager(?:in)?\b|\bproje[ck]t[\s-]?(?:lead|leiter(?:in)?)\b", re.IGNORECASE)
_LED_A_TEAM = re.compile(r"\b(?:led|leading|headed|managed|geleitet|leitete|geführt)\b[^.;]{0,60}\bteams?\b", re.IGNORECASE)
_SAME_CLAIM = {"leitung": _LED, "projektleiter": _PROJECT_MANAGER, "projektleiterin": _PROJECT_MANAGER,
               "führungserfahrung": _LED_A_TEAM, "führungserfahrungen": _LED_A_TEAM}


def _claim_stated(phrase: str, reference: str) -> bool:
    """`phrase` (a seniority word) is in `reference` as a word of its own — or the reference says the same in
    the other language."""
    same = _SAME_CLAIM.get(phrase.casefold())
    return _stands_alone(phrase, reference) or (same is not None and same.search(reference) is not None)


def _stands_alone(phrase: str, reference: str) -> bool:
    """Is `phrase` in `reference` as words of its own ("lead" is not in "leading")?"""
    return re.search(r"(?<!\w)" + re.escape(phrase.casefold()) + r"(?!\w)", reference) is not None


def visible(text: str) -> str:
    """`text` without the signs nobody sees (soft hyphen, zero-width space and joiners, word joiner, BOM —
    Unicode "format" signs). A PDF does not print them, so "Kuber\u00adnetes" is Kubernetes (independent review 3)."""
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


def plain(text: str) -> str:
    return visible(text).replace("**", "")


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
            or (low in KNOWN_TECH and (token[0].isupper() or low not in _ALSO_A_WORD))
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
        self.summary_values = set().union(*(stated_values(text) for text in summaries + all_bullets + list(headers.values())), set())
        # a number the Bank writes as a word may be written in digits
        self.summary_numbers |= {(v, False) for v in self.summary_values if not v.startswith("~")}
        self.summary_reference = " ".join(summaries + list(headers.values())).casefold()
        self.bank_reference = " ".join(summaries + list(headers.values()) + all_bullets).casefold()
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
        # where the Bank has a word (T35): in a job or project, only in a degree's bullets, only in the skills list
        def all_forms(texts) -> set[str]:
            return {form for text in texts for w, _ in words(text) for form in forms(w)}

        self.entry_words = {e.id: all_forms([headers[e.id], *(b.text for b in e.bullets)]) for e in profile.entries}
        self.work_words = set().union(*(self.entry_words[e.id] for e in profile.entries if e.section in _WORKLIKE), set())
        self.study_words = all_forms(b.text for e in profile.entries if e.section == "education" for b in e.bullets)
        self.skill_words = all_forms(item for g in profile.skill_groups if g.id != "languages" for item in g.items)
        self.employers = [e.line2_left.casefold() for e in profile.entries if e.section == "work" and e.line2_left]

    def evidence(self, word: str) -> str | None:
        low = word.casefold()
        return ("work" if low in self.work_words else "study" if low in self.study_words
                else "listed" if low in self.skill_words else None)

    def experience_claims(self, text: str, skip: set[str] = frozenset()) -> list[tuple[str, str]]:
        """(terms, message) for every sentence of `text` that turns a course or skill word into project
        or work experience — one finding per sentence, naming all its terms."""
        out = []
        own_summaries = re.sub(r"\s+", " ", plain(self.summary_reference))
        for sentence in (s for s in _SENTENCE_END.split(plain(text)) if s.strip()):
            if _DENIED.search(sentence):
                continue
            if re.sub(r"\s+", " ", sentence).casefold().strip(" .") in own_summaries:
                continue                                      # a sentence of the Bank's own summary is the user's claim (T79)
            studying = bool(_STUDYING.search(sentence))
            # An employer's name is a claim of work — unless the sentence speaks of studying: a university can be
            # both (real run: "im Bachelor an der TU Berlin … in den Modulen …").
            at_work = bool(_AT_WORK.search(sentence)) or (
                not studying and any(_stands_alone(name, sentence.casefold()) for name in self.employers))
            if not (at_work or _USED.search(sentence)):
                continue
            terms, kinds = [], set()
            for word, first in words(sentence):
                low = word.casefold()
                if low in skip or word in terms or not (tech_shaped(word, frozenset()) or (word[0].isupper() and not first)):
                    continue
                evidence = self.evidence(word)
                if evidence == "listed" or (evidence == "study" and (at_work or not studying)):
                    terms.append(word)
                    kinds.add(evidence)
            if terms:
                has = ("only in your skills list" if kinds == {"listed"} else "only in a bullet of your studies" if kinds == {"study"}
                       else "only in your skills list or in a bullet of your studies")
                claims = "work experience" if at_work else "something you used in projects"
                named = ", ".join(terms)
                out.append((named, f"“{named}” {'is' if len(terms) == 1 else 'are'} {has}, but this sentence presents "
                                   f"{'it' if len(terms) == 1 else 'them'} as {claims}: “{sentence.strip()}” "
                                   "— the sentence is kept; read it before you send it."))
        return out


def check(draft: CvDraft, profile: Profile, posting_keywords: set[str] | frozenset[str] = frozenset(), *,
          strict_names: bool = False, comment: str = "") -> GuardReport:
    """`strict_names` (a setting, T60): a name the Bank does not have (`new-capitalised`) is an error
    instead of a warning — the pipeline then repairs the text or puts the owner's wording back.
    `comment` (T101): what the candidate wrote in the comment and the feedback. An English bullet of the
    Bank that now says something of it which neither its Bank bullet nor its entry says gets a
    `comment-fact` warning — the candidate's own statement, kept, and shown as "from your comment"."""
    facts = _Facts(profile)
    said = content_words(comment) if comment.strip() else set()
    entry_says: dict[str, set[str]] = {}
    name_severity = "error" if strict_names else "warning"
    keywords = frozenset(k.casefold() for k in posting_keywords)
    english = draft.language == "en"
    findings: list[Finding] = []
    seen: set[tuple[str, str, str]] = set()

    def add(rule: str, severity: str, where: str, excerpt: str, message: str) -> None:
        if (rule, where, excerpt.casefold()) not in seen and factcheck.reported(rule):
            seen.add((rule, where, excerpt.casefold()))
            findings.append(Finding(rule=rule, severity=factcheck.severity(severity), where=where, excerpt=excerpt, message=message))

    def check_numbers(text: str, where: str, allowed: set[tuple[str, bool]], origin: str, values: set[str]) -> None:
        for excerpt, value, percent in numbers(text):
            if not any(v == value and (p or not percent) for v, p in allowed):
                add("number", "error", where, excerpt, f"The number {excerpt} is not in {origin}.")
        for excerpt, value in number_words(text):                 # "fifty percent", "five years", "doubled" (review 2)
            if value not in values:
                add("number", "error", where, excerpt, f"The number “{excerpt}” is not in {origin}.")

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
                # "bachelor's thesis" where the header says "B.Sc." is the same degree (a real run spent a repair on it)
                if not _claim_stated(m.group(0), reference) and not _degree_stated(m.group(0), reference):
                    add("seniority", "error", where, m.group(0),
                        f"“{m.group(0)}” claims a level, duration or degree your bullet bank does not state.")

    def check_capitalised(text: str, where: str, skip: set[str]) -> None:
        if english:                                   # every new capitalised word that does not start a sentence
            found = [word for word, first in words(text) if not first and word[0].isupper()]
        else:                                         # German: only where a name stands, and no ordinary noun (T60)
            found = [word for word in named(text, "de") if not ordinary_german_noun(word)]
        for word in found:
            if (word.casefold() not in skip and not tech_shaped(word, keywords)
                    and not in_vocabulary(word, facts.vocab, draft.language)):
                add("new-capitalised", name_severity, where, word, f"“{word}” looks like a name that is not in your bullet bank.")

    # ---- summary
    check_numbers(draft.summary, "summary", facts.summary_numbers, "your bullet bank", facts.summary_values)
    flagged = check_terms(draft.summary, "summary")
    check_seniority(draft.summary, "summary", facts.summary_reference)
    if len(plain(draft.summary)) > MAX_SUMMARY_LEN:
        add("length", "warning", "summary", plain(draft.summary)[:60] + "…",
            f"The summary has {len(plain(draft.summary))} characters (more than {MAX_SUMMARY_LEN}).")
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
            in_source = stated_values(source.text)
            check_numbers(bullet.text, where, {(v, p) for _, v, p in numbers(source.text)}
                          | {(v, False) for v in in_source if not v.startswith("~")}, "the bank bullet it is based on", in_source)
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
            for word, _ in words(bullet.text):                   # a skill word that becomes work at this entry (T35)
                low = word.casefold()
                low = _DE_EQUIVALENT.get(low, low) if draft.language == "de" else low
                if (tech_shaped(word, frozenset()) and low not in flagged and low not in source_words
                        and low in facts.vocab and not forms(low) & facts.entry_words[entry.id]):
                    add("experience", "warning", where, word,
                        f"“{word}” is in your bullet bank, but in no bullet of {entry.line2_left or entry.title} — "
                        "the bullet now says you used it there. Please read it.")
            if english and said and source.origin != "comment":
                if entry.id not in entry_says:
                    entry_says[entry.id] = content_words(" ".join([facts.header[entry.id], *(b.text for b in entry.bullets)]))
                told = sorted((content_words(bullet.text) - content_words(source.text) - entry_says[entry.id]) & said)
                if len(told) >= 2:
                    add("comment-fact", "warning", where, ", ".join(told)[:120],
                        "This bullet now says something from your comment that its bank bullet does not say. It is your "
                        "own statement, so it is kept in this CV — add it to your bullet bank to keep it for the next one.")
            if english:
                mine, theirs = content_words(bullet.text), content_words(source.text)
                if mine and len(mine & theirs) / len(mine) < DRIFT_OVERLAP:
                    add("drift", "warning", where, plain(bullet.text)[:60] + "…", "Heavily reworded — please read it.")
            if len(plain(bullet.text)) > MAX_BULLET_LEN:
                add("length", "warning", where, plain(bullet.text)[:60] + "…",
                    f"The bullet has {len(plain(bullet.text))} characters (more than {MAX_BULLET_LEN}).")
            check_capitalised(bullet.text, where, flagged | source_words)
    return GuardReport(findings=findings)


# ---- free text: a cover letter, a form answer, a follow-up e-mail (review 3) --------------------------
# Words of the seniority list that in a letter are often not about the candidate ("your expertise",
# "which lead to"): a warning, the sentence is kept. Every other one costs the sentence, as in a CV.
_SOFT_IN_PROSE = {"lead", "expert", "experts", "expertise"}
# What a letter may call the reader without claiming anything.
_NEUTRAL_PHRASES = "hiring manager hiring team recruiting manager talent manager"
# The sentence speaks about the job that is advertised — a word of the job title is then a name, not a claim.
_ABOUT_THE_JOB = re.compile(
    r"\b(?:appl(?:y|ying|ied|ication)|position|role|vacancy|opening|posting|advertised|job|stelle|bewerb\w*|"
    r"ausschreibung|stellenanzeige|ausgeschrieben\w*)\b", re.IGNORECASE)


_DEGREES = (re.compile(r"\bb\.?\s?sc\b|\bbachelor", re.IGNORECASE), re.compile(r"\bm\.?\s?sc\b|\bmaster", re.IGNORECASE))


def _degree_stated(word: str, reference: str) -> bool:
    """A letter says "my Bachelor" where the CV header says "B.Sc." — the same degree."""
    return any(degree.search(word) and degree.search(reference) for degree in _DEGREES)


# Independent review 3 — what the lists above do not reach in prose. Each is a claim only the Bank (or the
# user's comment) can make; one that stands there in the same words passes.
# A span of time without a digit or a number word: "over a decade", "several years", "mehrjährige Berufserfahrung".
_VAGUE_SPAN = re.compile(
    r"\b(?:decades?|jahrzehnt\w*|(?:several|many|numerous|multiple|countless|a\s+couple\s+of|a\s+few)\s+years|"
    r"long-?standing|longtime|mehrjährig\w*|langjährig\w*|jahrelang\w*|"
    r"(?:viele[nr]?|mehrere[nr]?|etliche[nr]?|zahlreiche[nr]?|einige[nr]?)\s+jahren?|"
    r"(?:a|one)\s+year\s+and\s+a\s+half|(?:one|two|three)\s+and\s+a\s+half\s+years|anderthalb|eineinhalb|zweieinhalb)\b",
    re.IGNORECASE)
# A share written as a word: "by a third", "ein Viertel" — followed by "of" or the end of the phrase, so
# "a third project" (an ordinal) and "im dritten Quartal" are left alone.
_SHARE = re.compile(
    r"\b(?:a|one|two|three|four)[\s-]+(?:thirds?|quarters?|fifths?|tenths?)\b(?=\s+(?:of|less|more)\b|\s*[.,;:!?)]|\s*$)|"
    r"\b(?:ein|einem|zwei|drei|vier)\s+(?:drittel|viertel|fünftel|zehntel)\b", re.IGNORECASE)
# An honour: a grade, a prize, a grant.
_HONOUR = re.compile(
    r"\b(?:with\s+(?:distinction|hono[u]?rs)|(?:summa|magna)\s+cum\s+laude|cum\s+laude|top\s+of\s+(?:my|the|our)\s+(?:class|year|cohort)|"
    r"best\s+in\s+(?:my|the)\s+(?:class|year)|valedictorian|scholarships?|fellowships?|stipendi\w+|"
    r"(?:first|second|third|1st|2nd|3rd|ersten?|zweiten?|dritten?)\s+(?:prize|place|preis|platz)|prize[- ]?winn\w+|award[- ]?winn\w+|"
    r"(?:won|received|earned|was\s+awarded|awarded)\s+(?:\w+\s+){0,3}(?:awards?|prizes?|medals?)|preisträger\w*|"
    r"mit\s+auszeichnung|ausgezeichnet\s+mit|jahrgangsbeste\w*|klassenbeste\w*|bestnote\w*|dean'?s\s+list)\b", re.IGNORECASE)
# A language somebody speaks. English and German names; a name the Bank has in either passes.
_LANGUAGE_NAMES = {
    "english": "englisch", "german": "deutsch", "french": "französisch", "spanish": "spanisch", "italian": "italienisch",
    "portuguese": "portugiesisch", "dutch": "niederländisch", "russian": "russisch", "polish": "polnisch",
    "turkish": "türkisch", "arabic": "arabisch", "chinese": "chinesisch", "mandarin": "mandarin", "japanese": "japanisch",
    "korean": "koreanisch", "hindi": "hindi", "swedish": "schwedisch", "danish": "dänisch", "norwegian": "norwegisch",
    "finnish": "finnisch", "greek": "griechisch", "czech": "tschechisch", "hungarian": "ungarisch", "romanian": "rumänisch",
    "ukrainian": "ukrainisch", "persian": "persisch", "hebrew": "hebräisch", "vietnamese": "vietnamesisch",
}
_LANGUAGE = re.compile(r"(?<!\w)(" + "|".join(sorted({*_LANGUAGE_NAMES, *_LANGUAGE_NAMES.values()}, key=len, reverse=True))
                       + r")(?:e[nrsm]?|kenntniss?e?n?|sprachig\w*)?(?!\w)", re.IGNORECASE)
_SPEAKS = re.compile(
    r"\b(?:fluen\w+|speak\w*|spoken|spoke|native|mother\s+tongue|proficien\w+|\w+lingual|language\s+skills?|"
    r"fließend\w*|flüssig\w*|sprech\w*|spreche|spricht|sprach\w+|muttersprach\w*|verhandlungssicher\w*|\w*kenntniss?e?n?|"
    r"beherrsch\w*|[abc][12])\b", re.IGNORECASE)


def _language_stated(name: str, reference: str) -> bool:
    english = name if name in _LANGUAGE_NAMES else next(en for en, de in _LANGUAGE_NAMES.items() if de == name)
    return any(re.search(rf"(?<!\w){re.escape(form)}", reference) for form in (english, _LANGUAGE_NAMES[english]))


def unstated_claims(text: str, reference: str, skills: str = "") -> list[tuple[str, str, str]]:
    """(rule, excerpt, message) for spans of time, shares, honours and spoken languages of free text that
    `reference` (the Bank and what the user wrote, casefolded) does not state. `skills`: the skills list
    (casefolded) — where a CV names its languages."""
    out = []
    for rule, pattern, message in (
            ("seniority", _VAGUE_SPAN, "“{0}” claims a span of time your bullet bank does not state."),
            ("number", _SHARE, "The share “{0}” is not in your bullet bank."),
            ("seniority", _HONOUR, "“{0}” claims an honour your bullet bank does not state.")):
        for m in pattern.finditer(text):
            phrase = re.sub(r"\s+", " ", m.group(0))
            if not _stands_alone(phrase, reference):
                out.append((rule, phrase, message.format(phrase)))
    for sentence in (s for s in _SENTENCE_END.split(text) if _SPEAKS.search(s)):
        for m in _LANGUAGE.finditer(sentence):
            if not _language_stated(m.group(1).casefold(), f"{reference} {skills}"):
                out.append(("term", m.group(1), f"“{m.group(1)}” is a language your bullet bank does not list."))
    return out


# T71 — advice about an answer, not a fact about the candidate: "in three sentences", "name two examples",
# "2–3 bullet points". Only parts of an answer count; a unit that can measure work (minutes, steps, points,
# lines) is left to the number rule: "saved 30 minutes per ticket" is a claim.
_ANSWER_UNIT = (r"(?:sentences?|examples?|words?|questions?|stor(?:y|ies)|(?:bullet|key|talking|main)[\s-]points?|"
                r"sätzen?|beispielen?|wörtern?|worten?|fragen|geschichten|stichpunkten?|stichworten?|kernpunkten?)")
_ADVICE_NUMBER = r"(?:\d{1,2}|" + "|".join(sorted((re.escape(w) for w, v in _NUMBER_WORDS.items() if v.isdigit()),
                                                  key=len, reverse=True)) + ")"
_ADVICE = re.compile(rf"(?<![\w.,%])(?P<a>{_ADVICE_NUMBER})(?:\s*(?:-|–|or|to|oder|bis)\s*(?P<b>{_ADVICE_NUMBER}))?"
                     rf"(?:\s+(?:short|brief|concrete|good|clear|own|kurzen?|knappen?|konkreten?|guten?))?\s+{_ANSWER_UNIT}\b(?!\s*[-/])",
                     re.IGNORECASE)


# T75 — a count of what the text itself lists is no fact about the candidate: "Two things draw me to this
# role: …", "aus zwei Gründen", "both sides". Only small numbers and only nouns that count nothing one could
# have done ("three projects", "two clients", "three points" stay numbers to check).
_RHETORIC = re.compile(
    r"(?<![\w.,%])(?P<a>[2-4]|two|three|four|zwei|drei|vier)(?:\s+(?:main|key|good|simple|big|other|more|further|"
    r"wesentlichen?|wichtigen?|guten?|weiteren?|zentralen?))?\s+"
    r"(?:things|reasons|aspects|sides|ways|perspectives|worlds|goals|strengths|topics|themes|qualities|"
    r"dinge[n]?|gründe[n]?|aspekte[n]?|seiten|perspektiven|welten|ziele[n]?|stärken|themen|eigenschaften)\b(?!\s*[-/])",
    re.IGNORECASE)
# Abbreviations of everyday business language that name no technology and no skill (T75): "As my CV shows",
# "between business and IT", "KMU". Only in free text, and only in capitals; a CV bullet keeps the strict rule.
_EVERYDAY_ABBREVIATIONS = frozenset({"IT", "CV", "EU", "USA", "UK", "OK", "PS", "KMU", "SME", "SMEs", "B2B", "B2C", "DACH"})
_ORDINAL_TOKEN = re.compile(r"^\d{1,2}(?:st|nd|rd|th)$", re.IGNORECASE)      # "1st": its digit is the number rule's


# Found in a real run (VERIFICATION §12): "Brightline Advisory … introduces the systems behind them: ERP, CRM and
# AI assistants" lost the letter its sentence about the company — CRM is in the posting, not in the Bank, and the
# sentence never said the candidate knows it. A tool the posting names is no claim where the sentence speaks of
# the employer ("you", "your", "Sie", "Ihr", the company's name) before it and of the candidate ("I", "my",
# "ich", "mein") not before it, and where no word says whose skill it is.
_ME = re.compile(r"(?<![\w'’])(?:I|me|my|mine|myself|we|us|our|ich|mich|mir|mein\w*|wir|uns|unser\w*)(?![\w])|\bI['’]", re.IGNORECASE)
_YOU_DE = re.compile(r"(?<!\w)(?:Sie|Ihr|Ihre[nmrs]?|Ihnen)(?!\w)")
_YOU_EN = re.compile(r"\b(?:you|your|yours)\b", re.IGNORECASE)
_WHOSE_SKILL = re.compile(
    r"\b(?:experienced?|hands-on|skills?|skilled|proficien\w+|expertise|knowledge|background|familiar\w*|"
    r"erfahrung\w*|erfahren\w*|kenntniss?e?n?|\w+kenntniss?e?n?|fundiert\w*|vertraut\w*|praxis\w*|kompetenz\w*)\b", re.IGNORECASE)


def _about_the_employer(sentence: str, at: int, employer_words: set[str]) -> bool:
    """Does `sentence` speak of the employer — and not of the candidate — up to position `at`?"""
    before = sentence[:at]
    if _ME.search(before) or _WHOSE_SKILL.search(sentence):
        return False
    return bool(_YOU_EN.search(before) or _YOU_DE.search(before)
                or any(part.casefold() in employer_words for part in _NAME_PART.findall(before)))


def _sentences_at(clean: str):
    """(offset, sentence) for every sentence of a text."""
    at = 0
    for m in _SENTENCE_END.finditer(clean):
        if clean[at:m.start()].strip():
            yield at, clean[at:m.start()]
        at = m.end()
    if clean[at:].strip():
        yield at, clean[at:]


def _tokens(clean: str):
    """(offset, token) for every word of a text as `words` reads it."""
    return ((m.start(), m.group(0)) for m in _WORD.finditer(clean))


def _blanked(text: str, pattern: re.Pattern, groups: tuple[str, ...]) -> str:
    """`text` with the named groups of every match of `pattern` blanked (same length)."""
    chars = list(text)
    for m in pattern.finditer(text):
        for group in groups:
            if m.group(group):
                chars[m.start(group):m.end(group)] = " " * (m.end(group) - m.start(group))
    return "".join(chars)


def _without_advice(text: str) -> str:
    """`text` with the numbers of advice about the answer blanked (same length)."""
    return _blanked(text, _ADVICE, ("a", "b"))


def check_text(text: str, profile: Profile, where: str, *, language: str = "en",
               allowed: tuple[str, ...] = (), mention_only: tuple[str, ...] = (), known: tuple[str, ...] = (),
               strict_names: bool = False, today: date | None = None, advice: bool = False,
               employer: str = "") -> list[Finding]:
    """The rules for free text that has no source bullet (a cover letter, a form answer):
    - `number`: a number — in digits or as a word ("ten years", "doubled", "zwanzig") — must be somewhere
      in the Bank, or be a span of time or a count that the Bank's dates and entries give ("in the last two
      years", "two working-student roles" — `derived`, T64; `today` is the day a running entry is counted to);
    - `term`: a technology-shaped word must be in its vocabulary;
    - `seniority`: a rank, credential, degree or duration the Bank does not state (review 3);
    - `experience` (a warning, T35): a sentence that turns a word the Bank has only in the skills list
      or in a coursework bullet into something used in projects or at work.
    `allowed` are texts whose words and numbers are fine too (the company, the user's name, the user's
    comment and application facts). `mention_only` are texts whose words may be *named* but are no
    experience (the job title): "the DevOps (Kubernetes) position" passes, "I have used Kubernetes"
    is a `term` error — a warning when the sentence is about the position itself.
    - `new-capitalised` (T60): an employer or a person named where a name stands ("worked at Siemens",
      "with Ms. Weber") that is in no text the letter may take names from — the Bank, `allowed`,
      `mention_only` and `known` (the posting). A warning; an error when `strict_names` is on.
    `advice` (T71, the prep sheet only): the text tells the user how to answer — "in three sentences",
    "name two examples" are then no numbers to check. A letter or an answer never passes it.
    `employer` (the company the text is written to): a tool that `known` (the posting) names is no `term`
    error in a sentence that speaks of that company or of "you" and not of the candidate (a real run, §12).
    Coarser than `check`: a Bank number passes whatever it is attached to."""
    facts = _Facts(profile)
    own_words = {form for a in allowed for w, _ in words(a) for form in forms(w)}
    job_words = {form for a in mention_only for w, _ in words(a) for form in forms(w)} - own_words
    extra_words = own_words | job_words
    outside = (*allowed, *mention_only)
    extra_numbers = {(v, p) for a in outside for _, v, p in numbers(a)}
    extra_values = set().union(*(stated_values(a) for a in outside), set())
    reference = " ".join((facts.bank_reference, *outside, _NEUTRAL_PHRASES)).casefold()
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()

    def add(rule: str, excerpt: str, message: str, severity: str = "error") -> None:
        if (rule, excerpt.casefold()) not in seen and factcheck.reported(rule):
            seen.add((rule, excerpt.casefold()))
            findings.append(Finding(rule=rule, severity=factcheck.severity(severity), where=where, excerpt=excerpt, message=message))

    # what the Bank's dates give is no claim to check (T64): those numbers are blanked for the number rules
    clean = plain(text)
    # a tool the posting names, in a sentence about the employer: no term to check, and no number ("S/4HANA")
    posting_words = {form for text_ in known for w, _ in words(text_ or "") for form in forms(w)}
    employer_words = {part.casefold() for part in _NAME_PART.findall(employer)
                      if len(part) >= 4 and part.casefold() not in _GENERIC_ORG_WORDS}
    theirs: dict[int, int] = {}
    for start, sentence in _sentences_at(clean):
        for m in _WORD.finditer(sentence):
            named_there = [w for w, _ in words(m.group(0)) if tech_shaped(w, frozenset())]
            if (posting_words and named_there and all(w.casefold() in posting_words for w in named_there)
                    and _about_the_employer(sentence, m.start(), employer_words)):
                theirs[start + m.start()] = start + m.end()
    derived = derive(profile, today)
    without_theirs = list(clean)
    for start, end in theirs.items():
        without_theirs[start:end] = " " * (end - start)
    stated = _blanked(mask("".join(without_theirs), derived, _NUMBER_WORDS), _RHETORIC, ("a",))
    if advice:
        stated = _without_advice(stated)
    for excerpt, value, percent in numbers(stated):
        if not any(v == value and (p or not percent) for v, p in facts.summary_numbers | extra_numbers):
            add("number", excerpt, f"The number {excerpt} is not in your bullet bank.")
    for excerpt, value in number_words(stated):                     # "ten years", "doubled", "a dozen" (review 3)
        if value not in facts.summary_values | extra_values:
            add("number", excerpt, f"The number “{excerpt}” is not in your bullet bank.")
    for excerpt in semesters_beyond(stated, derived):               # "in my third semester" of a degree begun in October
        add("number", excerpt, f"“{excerpt}” is later than the dates of your studies in the bullet bank give.")
    for at, token in _tokens(clean):
        if at in theirs:
            continue
        for word, _ in words(token):
            if (tech_shaped(word, frozenset()) and word.casefold() not in extra_words
                    and word not in _EVERYDAY_ABBREVIATIONS and not _ORDINAL_TOKEN.match(word)
                    and not in_vocabulary(word, facts.vocab, language)):
                add("term", word, f"“{word}” is not in your bullet bank.")
    for sentence in (s for s in _SENTENCE_END.split(plain(text)) if s.strip()):      # a job-title word as experience
        if _DENIED.search(sentence) or not (_USED.search(sentence) or _AT_WORK.search(sentence)):
            continue
        about_the_job = bool(_ABOUT_THE_JOB.search(sentence))
        for word, _ in words(sentence):
            if (word.casefold() in job_words and tech_shaped(word, frozenset())
                    and not in_vocabulary(word, facts.vocab, language)):
                if about_the_job:
                    add("term", word, f"“{word}” is in the job title, not in your bullet bank — make sure this sentence does "
                                      f"not say you have used it: “{sentence.strip()}”", "warning")
                else:
                    add("term", word, f"“{word}” is in the job title, not in your bullet bank, and this sentence presents "
                                      "it as something you have used.")
    for pattern in _SENIORITY:                                      # "senior", "certified", "Teamleiter", "PhD" (review 3)
        for m in pattern.finditer(stated):
            if not _claim_stated(m.group(0), reference) and not _degree_stated(m.group(0), reference):
                if m.group(0).casefold() in _SOFT_IN_PROSE:
                    add("seniority", m.group(0), f"“{m.group(0)}” can read as a level your bullet bank does not state — "
                                                 "the sentence is kept; read it before you send it.", "warning")
                else:
                    add("seniority", m.group(0),
                        f"“{m.group(0)}” claims a level, duration or degree your bullet bank does not state.")
    skills = " ".join(item for group in profile.skill_groups for item in [group.label, *group.items]).casefold()
    for rule, excerpt, message in unstated_claims(stated, reference, skills):       # independent review 3
        add(rule, excerpt, message)
    may_be_named = extra_words | {part.casefold() for text_ in known for part in _NAME_PART.findall(text_ or "")}
    for word in named(text, language):
        low = word.casefold()
        if (low in may_be_named or low in _CALENDAR or tech_shaped(word, frozenset()) or in_vocabulary(word, facts.vocab, language)
                or (language == "de" and ordinary_german_noun(word))):
            continue
        add("new-capitalised", word, f"“{word}” looks like a name that is in neither your bullet bank nor the posting — "
                                     "an employer or a person nobody named?", "error" if strict_names else "warning")
    for word, message in facts.experience_claims(text, extra_words):
        if ("experience", word.casefold()) not in seen and factcheck.reported("experience"):
            seen.add(("experience", word.casefold()))
            findings.append(Finding(rule="experience", severity="warning", where=where, excerpt=word, message=message))
    return findings


def misattributed(text: str, profile: Profile, entry_id: str, *, language: str = "en",
                  today: date | None = None) -> list[tuple[str, str]]:
    """(excerpt, message) for what a text about ONE entry of the Bank (a role text of the LinkedIn kit, T79) takes
    from another entry: a number the Bank has, but not there ("50 %" at the employer whose bullets say 90 %); a
    tool or a name the Bank has, but in no bullet or header of this entry. What the Bank does not have at all
    is `check_text`'s to find; spans and counts the Bank's dates give (`derived`) are no finding."""
    facts, entry = _Facts(profile), profile.entry(entry_id)
    if entry is None or not factcheck.strict():
        return []
    at = entry.line2_left or entry.title
    own_text = " ".join([facts.header[entry_id], *(b.text for b in entry.bullets)])
    own_numbers = {(v, p) for _, v, p in numbers(own_text)} | {(v, False) for v in stated_values(own_text) if not v.startswith("~")}
    own_words = facts.entry_words[entry_id]
    out: list[tuple[str, str]] = []
    for excerpt, value, percent in numbers(mask(plain(text), derive(profile, today), _NUMBER_WORDS)):
        has = lambda pairs: any(v == value and (p or not percent) for v, p in pairs)
        if has(facts.summary_numbers) and not has(own_numbers):
            out.append((excerpt, f"The number {excerpt} is in your bullet bank, but not at {at}."))
    for word, _ in words(text):
        low = word.casefold()
        low = _DE_EQUIVALENT.get(low, low) if language == "de" else low
        named_elsewhere = low in facts.names and entry_id not in facts.names[low]
        if ((tech_shaped(word, frozenset()) or (named_elsewhere and word[0].isupper())) and low in facts.vocab
                and word not in _EVERYDAY_ABBREVIATIONS and not forms(low) & own_words):
            message = f"“{word}” is in your bullet bank, but in no bullet of {at} — this text says you used it there."
            if (word, message) not in out:
                out.append((word, message))
    return out


def errors_and_warnings(found: list[Finding]) -> tuple[list[Finding], list[Finding]]:
    """What `check_text` found, split: errors cost the sentence, warnings only ask the user to read it."""
    return [f for f in found if f.severity == "error"], [f for f in found if f.severity != "error"]
