"""Facts the candidate states in a comment (T101) — the one rule, in one place.

A comment or a feedback may state something the Bank does not have yet ("add that I built an end-to-end
pipeline …"). The rule (SPEC D-35): such a fact **may be used in this CV** — it is the candidate's own
statement — **and is offered as a bullet for the Bank**; it reaches the Bank only when the candidate clicks
"Add to bank". The AI hands it over as a `ProposedBullet`; `adopt` decides, deterministically, whether it
really is what the candidate wrote: an entry of the Bank, one bullet's length, every number / tool / name /
rank and every content word from the comments or the Bank (a typo of the comment may be corrected). What
passes becomes a bullet of this CV's Profile (`Profile.with_bullets`, origin "comment") under the id it will
have in the Bank, so the fact-guard checks its wording like any other bullet's. What does not pass is not in
the CV and is reported with the reason.
"""
from __future__ import annotations

import difflib
import re
from typing import Sequence

from pydantic import BaseModel

from ..profile import Profile, bullet_id
from ..words import _STOP as _WORD_STOP
from .draft import MAX_BULLET, ProposedBullet
from .guard import _STOP as _GUARD_STOP, check_text, content_words, misattributed

TYPO = 0.8              # how close a word must be to a word of the comment to count as its corrected spelling
# Words that state nothing: a bullet may use them whether the comment did or not.
_FUNCTION = frozenset("""an to of in on at by as or if so it is be am do did does done up via per than then thus
between within without against toward towards among along around after before since until upon including included
include such well new one two based order end-to-end out off further furthermore moreover addition additionally
i my me we us you they he she
der die das und oder mit für von auf bei aus ein eine zu zum zur im am um als wie sowie durch über unter nach vor
seit bis ohne gegen ich mein meine wir""".split()) | _WORD_STOP | _GUARD_STOP


class CommentBullet(BaseModel):
    """A bullet the candidate stated in a comment, not (yet) in the Bank. `bullet_id` is the id it gets there."""

    bullet_id: str
    entry_id: str
    text: str


class Proposal(CommentBullet):
    used: bool = False              # is it a bullet of this CV version?


MIN_STATED = 2          # a fact of the comment has at least this many content words of the comment
_DENIES = re.compile(r"\b(?:not|never|no|cannot|dont|didnt|wasnt|havent|nicht|nie|kein\w*)\b|n't\b", re.IGNORECASE)
_WITHOUT = re.compile(r"\b(?:without|ohne)\b.*", re.IGNORECASE | re.DOTALL)     # "… in Python without Docker": the rest is denied
_KEYWORD_LINE = re.compile(r"^\s*work in:", re.IGNORECASE)      # written by the "+ keyword" chip: the posting's words (T67)


def stated(said: Sequence[str]) -> list[str]:
    """What of the comments counts as the candidate's own statement: not the lines the "+ keyword" chip wrote
    (they are the posting's words), and no clause that denies something ("I did not lead the team")."""
    out = []
    for text in said:
        for line in (text or "").splitlines():
            if _KEYWORD_LINE.match(line):
                continue
            out += [kept for clause in re.split(r"(?<=[.;!?])\s+", line.replace("’", "'").replace("‘", "'"))
                    if (kept := _WITHOUT.sub("", clause)).strip() and not _DENIES.search(kept)]
    return out


def _stems(text: str) -> set[str]:
    return {word for word in content_words(text) if word not in _FUNCTION}


def _entry_stems(profile: Profile, entry_id: str) -> set[str]:
    entry = profile.entry(entry_id)
    if entry is None:
        return set()
    return _stems(" ".join([entry.title, entry.line2_left, *(b.text for b in entry.bullets if b.origin != "comment")]))


def unknown_words(text: str, said: Sequence[str], profile: Profile, entry_id: str = "") -> list[str]:
    """The words of `text` (as written) that the candidate did not state: in neither the comments nor the
    entry the bullet is for. A word of the Bank passes elsewhere only as the corrected spelling of a word of
    the comment ("exteneded" → "extended") — never as a different word the comment merely resembles."""
    theirs = _stems(" ".join(said))
    own = _entry_stems(profile, entry_id)
    bank = _stems(" ".join(profile.vocabulary))
    out = []
    for raw in re.findall(r"[^\W\d_]+", text.replace("**", "")):
        if raw.casefold() in _FUNCTION:
            continue
        for stem in _stems(raw):
            typo_of = stem in bank and any(w not in bank and w[0] == stem[0] for w in difflib.get_close_matches(stem, theirs, n=3, cutoff=TYPO))
            if stem not in theirs and stem not in own and not typo_of and raw not in out:
                out.append(raw)
    return out


def refusal(text: str, entry_id: str, profile: Profile, said: Sequence[str]) -> str | None:
    """Why a proposed bullet is not a fact of the comment — a sentence for the user — or None when it is one."""
    entry = profile.entry(entry_id)
    if entry is None:
        return "It names an entry your bullet bank does not have — a new job, degree or project is added in master_cv.tex itself."
    if not text or len(text) > MAX_BULLET or "\n" in text:
        return f"A bullet is one line of at most {MAX_BULLET} characters."
    said = stated(said)
    if not said:
        return "You stated nothing new in a comment, so nothing can be added from one."
    errors = [f for f in check_text(text, profile, entry_id, allowed=tuple(said), strict_names=True) if f.severity == "error"]
    if errors:
        named = ", ".join(dict.fromkeys(f"“{f.excerpt}”" for f in errors))
        return f"{named} {'is' if len(errors) == 1 else 'are'} neither in your comment nor in your bullet bank."
    told = {form.casefold() for s in said for token in re.findall(r"[\w+#.%/-]+", s) for form in (token, *re.split(r"[/-]", token))}
    elsewhere = [excerpt for excerpt, _ in misattributed(text, profile, entry_id) if excerpt.casefold().strip(".") not in told]
    if elsewhere:                             # a number or a tool of another entry of the Bank, which the comment does not state
        named = ", ".join(dict.fromkeys(f"“{w}”" for w in elsewhere))
        return f"{named} {'is' if len(elsewhere) == 1 else 'are'} in your bullet bank at another entry, and your comment does not say it of this one."
    unknown = unknown_words(text, said, profile, entry_id)
    if unknown:
        named = ", ".join(f"“{w}”" for w in unknown[:6])
        return f"{named} {'is' if len(unknown) == 1 else 'are'} neither in your comment nor in this entry of your bullet bank — the bullet says more than you wrote."
    if len(_stems(text) & _stems(" ".join(said))) < MIN_STATED and len(_stems(text) - _entry_stems(profile, entry_id)) < MIN_STATED:
        return "It states nothing that you wrote in a comment."
    return None


def adopt(proposals: Sequence[ProposedBullet], profile: Profile, said: Sequence[str], added: dict[str, str] | None = None
          ) -> tuple[dict[str, str], list[CommentBullet], list[tuple[ProposedBullet, str]]]:
    """(the AI's handle → the bullet's id, the accepted bullets that are new to `profile`, the refused ones each
    with its reason). A proposal that is word for word a bullet `profile` has is that bullet; one the user
    already added to the Bank in other words (`added`: its id → the Bank bullet's) is that Bank bullet."""
    added = added or {}
    ids: dict[str, str] = {}
    accepted: list[CommentBullet] = []
    refused: list[tuple[ProposedBullet, str]] = []
    for proposal in proposals:
        text = re.sub(r"\s+", " ", proposal.text).strip()
        if proposal.id in profile.bullets:    # a handle is the AI's own name for a new bullet, never an id of the Bank
            continue
        real_id = bullet_id(proposal.entry_id, text)
        if real_id in added:
            ids[proposal.id] = added[real_id]
            continue
        if real_id in profile.bullets or any(b.bullet_id == real_id for b in accepted):
            ids[proposal.id] = real_id
            continue
        reason = refusal(text, proposal.entry_id, profile, said)
        if reason is not None:
            refused.append((proposal.model_copy(update={"text": text}), reason))
            continue
        ids[proposal.id] = real_id
        accepted.append(CommentBullet(bullet_id=real_id, entry_id=proposal.entry_id, text=text))
    return ids, accepted, refused
