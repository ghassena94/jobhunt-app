"""Targets — what the candidate is looking for, in their own words: "Data analyst", "UX design", "Tax & audit".

A Target has keywords, which sort the Jobs by title, and its own Themes. The candidate's list is in order of importance:
the first Target with a keyword in the title gets the Job, and a Job no Target matches belongs to `OTHER`. No AI and no I/O
here. In the database and in the API a Job's `category` is the key of its Target.

A keyword is plain text: one of up to four letters must stand alone ("SAP", "KI"), a longer one is also found inside a
word ("steuer" in "Steuerberatung"). Case, dashes and slashes of the title do not matter.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

OTHER = "other"                      # the key of "no Target matches", and of "no Theme of the Target matches"
MAX_TARGETS, MAX_THEMES, MAX_KEYWORDS = 5, 20, 60
WHOLE_WORD = 4                       # a keyword of at most this many letters matches as a whole word only
KEY = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")
RESERVED = {OTHER, "all", "latest"}     # taken by the filters and the Universe's addresses


@lru_cache(maxsize=10_000)                                    # a title is asked about by every theme, on every page
def _plain(text: str) -> str:
    return " ".join(re.sub(r"[-‐‑–—_/]+", " ", text.casefold()).split())


def _found(keyword: str, title: str) -> bool:
    word = _plain(keyword)
    if len(word) > WHOLE_WORD:
        return word in title
    return bool(word) and re.search(rf"(?<!\w){re.escape(word)}(?!\w)", title) is not None


class _Named(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    name: str
    keywords: tuple[str, ...] = ()

    @field_validator("key")
    @classmethod
    def _a_key(cls, value: str) -> str:
        if not KEY.fullmatch(value) or value in RESERVED:
            raise ValueError("a key is lower-case letters, digits and dashes")
        return value

    @field_validator("name", mode="before")
    @classmethod
    def _a_name(cls, value: Any) -> str:
        name = " ".join(str(value).split()) if isinstance(value, str) else ""
        if not 1 <= len(name) <= 40:
            raise ValueError("a name of 1 to 40 characters")
        return name

    @field_validator("keywords", mode="before")
    @classmethod
    def _some_words(cls, value: Any) -> tuple[str, ...]:
        if not isinstance(value, (list, tuple)) or not all(isinstance(k, str) for k in value):
            raise ValueError("must be a list of keywords")
        words = {_plain(k): " ".join(k.split()) for k in reversed(value)}
        words.pop("", None)
        if len(words) > MAX_KEYWORDS or any(len(k) > 40 for k in words.values()):
            raise ValueError(f"at most {MAX_KEYWORDS} keywords of at most 40 characters")
        return tuple(reversed(words.values()))

    def matches(self, title: str) -> bool:
        plain = _plain(title)
        return any(_found(k, plain) for k in self.keywords)


class Theme(_Named):
    """What the work of a Job is about, inside its Target."""


class Target(_Named):
    color: int = Field(default=0, ge=0, lt=MAX_TARGETS)      # its colour and its place in the Universe
    search: str = ""                     # what to search for on a job site besides "Werkstudent"; "": no search of its own
    themes: tuple[Theme, ...] = ()

    @field_validator("search", mode="before")
    @classmethod
    def _a_search(cls, value: Any) -> str:
        text = " ".join(value.split()) if isinstance(value, str) else ""
        if len(text) > 60:
            raise ValueError("a search of at most 60 characters")
        return text

    @field_validator("themes")
    @classmethod
    def _themes(cls, value: tuple[Theme, ...]) -> tuple[Theme, ...]:
        if len(value) > MAX_THEMES or len({t.key for t in value}) != len(value):
            raise ValueError(f"at most {MAX_THEMES} themes, each with its own key")
        return value


class Targets(BaseModel):
    """The candidate's list, the most important first."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[Target, ...] = ()

    @model_validator(mode="after")
    def _a_list(self) -> "Targets":
        for what in ("key", "color"):
            if len({getattr(t, what) for t in self.items}) != len(self.items):
                raise ValueError(f"two targets have the same {what}")
        if len(self.items) > MAX_TARGETS:
            raise ValueError(f"at most {MAX_TARGETS} targets")
        return self


def by_key(targets: Iterable[Target], key: str | None) -> Target | None:
    return next((t for t in targets if t.key == key), None)


def known(targets: Iterable[Target], key: str) -> bool:
    return key == OTHER or by_key(targets, key) is not None


def sort_title(title: str, targets: Iterable[Target]) -> str:
    """The key of the first Target that matches the title, else `OTHER`."""
    return next((t.key for t in targets if t.matches(title)), OTHER)


def theme_of(title: str, target: Target | None) -> str:
    """The key of the Target's first Theme that matches the title, else `OTHER`. Themes with the same name are one: the first."""
    themes = target.themes if target else ()
    name = next((t.name for t in themes if t.matches(title)), None)
    return next((t.key for t in themes if t.name == name), OTHER)


def name_of(targets: Sequence[Target], key: str) -> str:
    """What the pages call the group with this key: "" for a Target that is gone."""
    if key == OTHER:
        return "Other jobs" if targets else "All jobs"
    target = by_key(targets, key)
    return target.name if target else ""


# ---- the starting CVs: one for every Target, and a Target's own when it has one --------------------------------------
STARTING_CV = "application_cvs/base_cv.tex"


def own_cv(key: str) -> str:
    return f"application_cvs/{key}/base_cv.tex"


def starting_cv(cv_repo: Path, key: str) -> str:
    """The file (relative to the CV repo) a CV for this Target starts from: its own, else the general one. A CV repo from
    before there was a general one has one per category: then any of them serves a Target without its own."""
    if KEY.fullmatch(key) and (cv_repo / own_cv(key)).is_file():
        return own_cv(key)
    if not (cv_repo / STARTING_CV).is_file():
        old = next((own_cv(k) for k in ("hybrid", "technical", "business") if (cv_repo / own_cv(k)).is_file()), None)
        if old:
            return old
    return STARTING_CV


def starting_cvs(cv_repo: Path, targets: Sequence[Target]) -> list[tuple[str, str]]:
    """Every starting CV in use, once: (the key it is loaded with, its file). `OTHER` stands for the general one."""
    out = [(t.key, own_cv(t.key)) for t in targets if (cv_repo / own_cv(t.key)).is_file()]
    general = starting_cv(cv_repo, OTHER)
    return out if general in {path for _, path in out} else [(OTHER, general), *out]


# ---- an install from before Targets keeps its three categories -------------------------------------------------------
def _words(text: str) -> tuple[str, ...]:
    return tuple(w.strip() for w in text.split(","))


_THEMES = tuple(Theme(key=key, name=name, keywords=_words(words)) for key, name, words in (
    ("sap", "SAP & ERP", "sap, s/4, s/4hana, erp, odoo, salesforce, dynamics"),
    ("security", "Security & Risk", "secur, sicherheit, cyber, audit, compliance, governance, risk, riskmanagement, risk management, risiko, datenschutz, privacy"),
    ("ai", "AI & Machine Learning", "ai, ki, ml, llm, llms, genai, mlops, nlp, machine learning, deep learning, intelligenz, artificial, "
                                    "computer vision, agents, agentic, agenten, agent engineer, agent develop, agent system, agent platform"),
    ("automation", "Automation & Processes", "automati, n8n, workflow, prozess, prozeß, process"),
    ("data", "Data & Analytics", "data, database, databricks, dataroom, datawarehouse, datacenter, daten, analyt, analys, bi, business intelligence, reporting, statisti"),
    ("cloud", "Cloud & IT Operations", "cloud, devops, infrastru, platform, plattform, systemadmin, systemtechnik, systemplan, systembetreu, systems, design system, systemintegration, "
                                       "systementwick, system engineer, systems engineer, administrat, support, servicedesk, service desk, "
                                       "netzwerk, network, sre"),
    ("software", "Software Development", "software, developer, development, entwickl, engineer, backend, frontend, fullstack, full stack, web, "
                                         "app, apps, mobile, python, java, javascript, testing, qa, quality assurance"),
    ("finance", "Finance & Controlling", "financ, finanz, controlling, account, buchhalt, rechnung, pricing, m&a, tax, steuer, treasury, invest"),
    ("growth", "Sales & Marketing", "sales, vertrieb, marketing, growth, gtm, go to market, customer, kunden, commerce, content, media"),
    ("product", "Product & Projects", "product, produkt, projekt, project, pmo, innovation, ux, design"),
    ("people", "People & HR", "hr, human resources, recruit, talent, payroll, personalwesen, personalabteilung, staffing"),
    ("consulting", "Consulting & Transformation", "consult, berat, advisory, transformation, digitalis, digitaliz, strateg"),
    ("research", "Research & Science", "research, forsch, wissenschaft, science, hilfskraft, hiwi, student assistant, robot, quantum, "
                                       "simulation, im labor, laborant, laborhilf, forschungslabor, testlabor"),
    ("it", "Cloud & IT Operations", "it, iot, tech"),
    ("operations", "Operations & Office", "operation, supply, logisti, einkauf, purchas, inventory, zoll, versand, office, assist, admin, "
                                          "aushilfe, founder, quality, qualität, management"),
))

# In the order that sorts a new Job most like the old rules did; the colours keep their places in the sky.
FORMER_CATEGORIES = (
    Target(key="technical", name="Technical", color=0, search="Softwareentwicklung", themes=_THEMES, keywords=_words(
        "ai engineer, engineer, entwickl, developer, software, backend, fullstack, full stack, machine learning, ml, mlops, data scien, "
        "python, platform, agent development, llm, genai, devops, cloud")),
    Target(key="business", name="Business / IS", color=2, search="Consulting", themes=_THEMES, keywords=_words(
        "consult, beratung, berater, sap, erp, odoo, prozess, process, transformation, strategy, strategie, wirtschaftsinformatik, "
        "governance, compliance, controlling, audit, it management")),
    Target(key="hybrid", name="Hybrid", color=1, search="Data Analytics", themes=_THEMES, keywords=_words(
        "automati, n8n, workflow, enablement, product, produkt, solution, forward deployed, gtm, bi, business intelligence, analytics, "
        "analyst, data analy, projektmanag, project manag, operations, digitalisierung, ki, ai")),
)
ADOPT_KEY = "adopt_former_categories"        # app_state: set by the database update of an install that had Jobs


def adopt_former_categories(store, config) -> None:
    """Once, at the first start with Targets: an install that had Jobs gets its three categories as Targets. A new one has none."""
    if store.get_state(ADOPT_KEY) != "1":
        return
    if not config.load().targets:
        config.update(targets=[t.model_dump() for t in FORMER_CATEGORIES])
    store.set_state(ADOPT_KEY, "0")
