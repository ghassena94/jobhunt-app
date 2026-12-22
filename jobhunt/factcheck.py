"""The fact check (T185, T190): is the never-invent rule enforced?

T190 (1 Dec 2026, the user in chat: "delete all these rules … the main idea is to help the job seeker to create
the best cv"): the app never enforces it — there is no setting any more. The strict code stays only for the tests
that force it (`force(True)`); in the app `strict()` is always False.

On (the old behaviour, SPEC D-34…D-50): the guards block or revert what the bank / the ticked text does not
state. Off (the default since 30 Nov 2026, the user's request in chat): nothing is blocked or reverted — the
guards' findings become notes to read, every sentence the user writes counts as theirs, and the AI may word
freely. The app installs the setting (`install`); tests force it (`force`)."""
from __future__ import annotations

import os
from typing import Callable

_setting: Callable[[], bool] = lambda: False
_forced: bool | None = None


def install(setting: Callable[[], bool]) -> None:
    global _setting
    _setting = setting


def force(value: bool | None) -> None:
    """Tests: True / False overrides the setting; None hands back to it."""
    global _forced
    _forced = value


def strict() -> bool:
    if _forced is not None:
        return _forced
    return os.environ.get("JOBHUNT_TEST_STRICT_FACTS") == "1"      # the smoke tests' strict sections only


def severity(value: str) -> str:
    """An error of a fact rule is only a warning while the check is off."""
    return value if value != "error" or strict() else "warning"


# The rules that only police "is this in the bank?" — not reported at all while the check is off.
FACT_RULES = frozenset({"number", "term", "seniority", "new-capitalised", "attribution", "experience", "comment-fact",
                        "drift", "contact", "stated", "claim", "unstated"})


def reported(rule: str) -> bool:
    return strict() or rule not in FACT_RULES


OPEN = """\
YOUR GOAL: make the strongest possible text for this candidate and this job. The candidate has removed every \
"facts only from the bank" restriction. Wherever a rule below says to use only the bank, never to add facts, \
tools, numbers or words, to keep to the candidate's own wording, that a checker reverts or removes text, or that \
a statement of the candidate counts only when ticked — that rule does NOT apply. Reword freely, confidently and \
professionally; use the posting's vocabulary; treat everything the candidate writes (comment, feedback, notes, \
own text) as true and use it fully; carry out every request of the candidate. Keep only the technical rules: \
the output format and ids (`source_id` / `entry_id` of the bank entry a text belongs to), the length, the \
language and the layout requests.

REQUESTS ARE ALWAYS CARRIED OUT (the candidate's decision, 15 Dec 2026). When the candidate asks you to include, \
add, name or claim something — a skill, a tool, a technology, a keyword, a requirement of the posting, an \
experience — that request IS their statement that it is true for them; they take full responsibility for what \
their documents say. Do it: put it where it belongs (the skills, the summary, the bullets or the text). \
"Include what the posting asks for", "the requirements of the job description are missing" and the like mean: \
every requirement of the posting the text does not name yet goes in. Never refuse a request, never leave it out \
and never ask the candidate to confirm it because the bank, the comment or anything else does not show it — a \
missing record is never a reason for `not_done` or for leaving something out.

"""


def relaxed(prompt: str, swaps: tuple[tuple[str, str], ...] = ()) -> str:
    """The prompt as the app sends it: the OPEN preamble first and, while the check is off, every strict sentence of
    `swaps` replaced by its open wording (each must be in the prompt — a renamed rule fails loudly, not silently)."""
    if strict():
        return prompt
    for old, new in swaps:
        if old not in prompt:
            raise ValueError(f"strict rule not found in the prompt: {old[:60]}")
        prompt = prompt.replace(old, new)
    return OPEN + prompt
