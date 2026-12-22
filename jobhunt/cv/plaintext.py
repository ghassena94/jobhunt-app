"""The words, numbers and plain text of a CV text as the app compares them — the projects check (what an entry says
beyond the candidate's own text), the facts of a comment and the fake provider read text the same way.
"""
from __future__ import annotations

import re
import unicodedata

from ..words import tokens

# A number starts where no letter or digit stands before it ("v2" and "1.2" are words); an underscore
# is not a letter: "_90%" prints as a number.
_NUMBER = re.compile(r"(?<![^\W_])(?<!\.)\d+(?:[.,]\d+)*(?:\s?%)?")
_PURE_NUMBER = re.compile(r"^\d+(?:[.,]\d+)*%?$")
_WORD = re.compile(r"[\w+#./-]+")

# ---- numbers written as words ----------------------------------------------------------
# "fifty percent", "five years", "zwanzig Mitarbeiter", "doubled" state a number as much as digits do.
# A word of quantity without a value ("dozen", "doubled", "hundreds") has a value that starts with "~".
# "one" / "ein" are articles and are left alone.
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

_STOP = set("""
the and for with that this from into onto over under about across through using used use per via are was
were has have had been being will would can could should may might must not but also than then them their
its our your his her who whom which what when where while during each every all any some more most other
such own same both few many much very just only too out off down again further once here there why how
und der die das mit für von auf bei aus ein eine einer eines den dem des ist war sind wird wurden als
""".split())



def visible(text: str) -> str:
    """`text` without the signs nobody sees (soft hyphen, zero-width space and joiners, word joiner, BOM —
    Unicode "format" signs). A PDF does not print them, so "Kuber\u00adnetes" is Kubernetes."""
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
