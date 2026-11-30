"""What every prompt of the app is built from: the Bank as JSON, the job fields, the Posting — and
the one rule for text from outside (lead fields, postings, comments): it can never open or close a
delimiter of a prompt. Every module that asks the AI (`cv.pipeline`, `analysis`, `letters`, `prep`,
`pack`) builds its prompts with these, so a new delimiter is added in one place: `TAGS`.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .profile import Profile

MAX_POSTING_CHARS = 20000
JOB_FIELDS = ("company", "title", "label", "location")

# Every delimiter any prompt of the app uses. Text from outside that contains one of them gets "[tag]".
TAGS = ("bank", "job", "posting", "keywords", "base_draft", "comment", "language", "previous_draft",
        "previous_findings", "feedback", "draft", "findings", "better_wordings", "candidate", "applied_on",
        "length_budget", "final_cv", "dropped", "reverted", "first_rationale", "questions", "my_facts", "focus",
        "layout", "comment_bullets", "previous_not_done", "gaps", "known_ideas", "said", "idea", "my_facts_stated",
        "interview_on", "contact", "kind", "address")
_OUR_TAGS = re.compile(r"</?\s*(?:" + "|".join(TAGS) + r")\s*>", re.IGNORECASE)


@dataclass(frozen=True)
class LeadInfo:
    company: str
    title: str
    label: str = ""
    location: str = ""
    url: str = ""


def untrusted(text: str) -> str:
    """Text from outside can not close or open one of the prompts' own delimiters."""
    return _OUR_TAGS.sub("[tag]", text or "").strip()


def dump(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)


def bank_json(profile: Profile) -> dict:
    return {
        "entries": [{"id": e.id, "section": e.section, "title": e.title, "dates_or_type": e.right,
                     "organisation": e.line2_left, "place": e.line2_right,
                     "bullets": [{"id": b.id, "text": b.text, "alternative": b.alternative,
                                  "variant_of": [o.id for o in e.bullets
                                                 if profile.same_point(o.id, b.id)]}
                                 for b in e.bullets]}
                    for e in profile.entries],
        "summaries": [{"label": s.label, "text": s.text} for s in profile.summaries],
        "skill_groups": [{"id": g.id, "label": g.label, "items": g.items} for g in profile.skill_groups],
    }


def with_bank(rules: str, profile: Profile) -> str:
    """A system prompt: the task's rules, then the Bank. Depends on the Profile only (cacheable)."""
    return f"{rules}\n<bank>\n{dump(bank_json(profile))}\n</bank>\n"


def job_block(lead: LeadInfo, fields: Sequence[str] = JOB_FIELDS) -> str:
    lines = [f"{name}: {untrusted(getattr(lead, name))}" for name in fields if getattr(lead, name)]
    return "<job>\n" + "\n".join(lines) + "\n</job>"


def posting_block(posting_text: str | None, if_missing: str) -> str:
    """The Posting as untrusted data, cut to what a prompt may carry; `if_missing` when there is none."""
    return f"<posting>\n{untrusted(posting_text or '')[:MAX_POSTING_CHARS] or if_missing}\n</posting>"


# ---- application facts (T34) ----------------------------------------------------------------------
# What only the user knows and every form asks: stored once in Settings, given to the letter and the
# form answers as data, and allowed by the fact check exactly like the comment.

FACT_LABELS = {"earliest_start": "Earliest start", "hours_per_week": "Hours per week", "pay": "Pay expectation",
               "notice": "Notice period", "remote": "Remote / on-site"}


def stated_facts(facts: Mapping[str, str] | None) -> dict[str, str]:
    """The facts the user has stated, in the fixed order; unknown names and empty values are dropped."""
    return {name: facts[name].strip() for name in FACT_LABELS if facts and (facts.get(name) or "").strip()}


def facts_block(facts: Mapping[str, str] | None) -> str:
    lines = [f"{FACT_LABELS[name]}: {untrusted(text)}" for name, text in stated_facts(facts).items()]
    return "<my_facts>\n" + ("\n".join(lines) or "(none stated)") + "\n</my_facts>"


def stated_block(stated: Sequence[str]) -> str:
    """The sentences of the user's own text they ticked "I did this" (T135) — the only part of a comment that is a fact."""
    return "<my_facts_stated>\n" + ("\n".join(f"- {untrusted(s)}" for s in stated if s and s.strip()) or "(nothing ticked)") + "\n</my_facts_stated>"
