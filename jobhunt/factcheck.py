"""The "Fact check" setting (T185): is the never-invent rule enforced?

On (the old behaviour, SPEC D-34…D-50): the guards block or revert what the bank / the ticked text does not
state. Off (the default since 30 Nov 2026, the user's request in chat): nothing is blocked or reverted — the
guards' findings become notes to read, every sentence the user writes counts as theirs, and the AI may word
freely. The app installs the setting (`install`); tests force it (`force`)."""
from __future__ import annotations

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
    try:
        return bool(_setting())
    except Exception:          # an unreadable config never blocks the user
        return False


def severity(value: str) -> str:
    """An error of a fact rule is only a warning while the check is off."""
    return value if value != "error" or strict() else "warning"


RELAXED = """

Fact check: OFF. The candidate has switched off the fact check. The rules above about using only the bank, \
never adding facts or words, and keeping to the candidate's statement are relaxed: reword freely and \
professionally, and use what the candidate writes in the comment, the feedback or their own text as true \
statements about them. Nothing you write is reverted. Still keep `source_id` / `entry_id` pointing at the bank \
bullet or entry a bullet belongs to, and follow every other rule (format, length, layout requests, not_done)."""


def relaxed(prompt: str) -> str:
    return prompt if strict() else prompt + RELAXED
