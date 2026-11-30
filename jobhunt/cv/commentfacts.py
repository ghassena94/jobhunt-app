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
from .guard import _STOP as _GUARD_STOP, check_text, content_words, misattributed, visible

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


# ---- what a comment states (T117) ---------------------------------------------------------------------------
# A comment is mostly instructions ("emphasize SAP", "shorter summary"). A FACT of it is only what the candidate
# says they did. Each sentence is read in parts (at a comma, "and", "but" …); a part is
#   a statement   — first person with a verb of doing in the past / perfect ("I built", "we have used", "ich habe …
#                   gebaut"), or in the present for a short list of verbs ("I use", "ich nutze"); a line that starts
#                   with such a past form ("built an …"); "my part was …"; or what follows an "add …" / "hinzufügen"
#   nothing       — a wish or a plan ("I want to learn", "ich möchte"), somebody else's work ("my teammate built"),
#                   a request to emphasise ("highlight SAP")
#   a continuation of the part before it — anything else ("… and Airflow at CarOnSale").
# A question and a sentence that denies state nothing at all.
_PART = re.compile(r"(\s*[,:(){}\[\]–—]\s*|\s+(?:and|but|while|whereas|although|though|because|und|aber|während|obwohl|weil|sowie)\s+)", re.IGNORECASE)
_QUESTION = re.compile(r"\?\s*$|^\W*(?:is\s+it|would\s+it|can\s+(?:i|we|you)|could\s+(?:i|we|you)|should\s+(?:i|we|you)|may\s+i|shall\s+(?:i|we)|"
                       r"do\s+you|what\s+if|darf\s+ich|kann\s+ich|k[oö]nnte\s+ich|soll(?:te)?\s+ich|ist\s+es)\b", re.IGNORECASE)
_ME = r"(?:i|we|ich|wir)"
_WISH = re.compile(rf"\b{_ME}\s+(?:\w+\s+)?(?:want|wanted|would|wish|wished|hope|hoped|plan|planned|intend|intended|will|shall|aim|"
                   rf"might|may|could|should|need|needed|möchte|möchten|will|wollen|wollte|würde|würden|plane|planen|werde|werden|"
                   rf"hoffe|hoffen|könnte|sollte)\b|\b(?:i|we)['’](?:d|ll)\b|\bi['’]?m\s+(?:going|planning|hoping|learning|interested|"
                   rf"eager|keen|about)\b|\b(?:am|are)\s+(?:going\s+to|planning|hoping|learning|interested|eager|keen)\b|"
                   rf"\b(?:would|'d)\s+(?:like|love)\b|\b(?:looking\s+forward|interested\s+in|eager\s+to|keen\s+to|in\s+order\s+to\s+learn|"
                   rf"lerne\s+gerade|habe\s+vor|vorhabe|interessiere)\b", re.IGNORECASE)
_OTHERS = re.compile(r"\b(?:my|our|mein\w*|unser\w*|a|an|the|another|ein\w*|der|die)\s+(?:former\s+|old\s+|new\s+)?(?:team[\s-]?mates?|colleagues?|"
                     r"co-?workers?|team\s+lead\w*|boss|manager|supervisor|professor|advisor|friends?|classmates?|fellow\s+students?|"
                     r"brother|sister|predecessor|interns?|kolleg\w+|chef\w*|betreuer\w*|teamleiter\w*|freund\w*|kommiliton\w+|vorgänger\w*|"
                     r"mitarbeiter\w*)\b|\b(?:my|our|mein|unser)\s+(?:team|company|firma|abteilung|department)\b|"
                     r"\b(?:he|she|they|someone|somebody|someone\s+else|jemand)\b", re.IGNORECASE)
_EMPHASIS = re.compile(r"^\W*(?:please\s+|bitte\s+|also\s+|then\s+|just\s+|you\s+(?:can|could|should)\s+)*(?:emphasi[sz]e|highlight|stress|"
                       r"underline|focus|feature|foreground|showcase|prioriti[sz]e|lead\s+with|play\s+up|bring\s+out|betone|"
                       r"betonen|hervorheben|hebe|fokus\w*|more\s+(?:on|about|of))\b", re.IGNORECASE)
_ADD = re.compile(r"\b(?:add(?:ing)?|include|insert|hinzufügen|hinzuzufügen|ergänze\w*|ergänzen|füge|aufnehmen)\b(?!\s+(?:it|them|this|that\s+one|these|those|es|sie|das)\b\s*(?:$|to\b|in\b))", re.IGNORECASE)
# past forms that are no "-ed": the doing a CV is made of
_IRREGULAR = frozenset("""built led wrote written made ran run did done won taught gave given held took taken grew grown cut sold spoke
spoken kept brought drove driven got began begun chose chosen sent spent drew drawn set rebuilt rewrote rewritten oversaw overseen
undertook""".split())
# "-ed" words that are no doing ("I need", "I am interested", "I wanted")
_NO_DOING = frozenset("""need needed speed feed seed indeed hundred interested excited motivated thrilled pleased delighted wanted wished
hoped planned intended wondered considered liked loved watched noticed supposed required expected allowed based called named advanced
skilled related detailed experienced asked seemed looked sounded attached mentioned exceed proceed red bed shed""".split())
_PRESENT = (r"(?:us(?:e|ing)|work(?:ing)?|build(?:ing)?|develop(?:ing)?|maintain(?:ing)?|lead(?:ing)?|run(?:ning)?|manag(?:e|ing)|"
            r"writ(?:e|ing)|design(?:ing)?|implement(?:ing)?|test(?:ing)?|automat(?:e|ing)|analy[sz](?:e|ing)|own|support(?:ing)?|"
            r"operat(?:e|ing)|deploy(?:ing)?|train(?:ing)?|creat(?:e|ing)|nutze|verwende|arbeite|entwickle|baue|leite|betreue|schreibe|teste)")
_I_DO_NOW = re.compile(rf"\b{_ME}\s+(?:(?:am|are|currently|also|still|regularly|daily|mainly|mostly|derzeit|aktuell|täglich)\s+){{0,2}}{_PRESENT}\b",
                       re.IGNORECASE)
_I = re.compile(rf"\b{_ME}\b(?!\.e)", re.IGNORECASE)
_GERMAN_DONE = re.compile(r"\b(?:ge\w{2,}(?:t|en)|\w{3,}iert|(?:be|ver|ent|er|zer|über|unter|auf|ein|aus|um|an|ab|mit|vor)\w{3,}(?:t|en))\b", re.IGNORECASE)
_GERMAN_HAVE = re.compile(r"\b(?:habe|haben|hab|hatte|hatten)\b", re.IGNORECASE)
_GERMAN_PAST = re.compile(r"\b(?:ich|wir)\s+\w{3,}ten?\b|\b(?:ich|wir)\s+war(?:en)?\s+(?:verantwortlich|zuständig)\b", re.IGNORECASE)
_MY_PART = re.compile(r"\b(?:my|our|mein\w*)\s+(?:own\s+)?(?:part|role|task|tasks|job|responsibilit\w+|contribution|work|focus|aufgabe\w*|teil|"
                      r"rolle|beitrag|schwerpunkt)\b[^.;]*?\b(?:was|were|included|covered|war|waren|umfasste)\b|"
                      r"\b(?:i|we)\s+(?:was|were)\s+(?:responsible|in\s+charge)\b", re.IGNORECASE)
_LEAD_IN = re.compile(r"^\W*(?:(?:and|und|but|aber|that|also|then|later|first|there|dass|dann|auch|zuerst|additionally|furthermore)\s+)*", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")


def _done(word: str) -> bool:
    """Is `word` a past form of doing ("extended", "built", a typo like "exteneded")?"""
    low = word.casefold()
    return low in _IRREGULAR or (len(low) >= 4 and low.endswith("ed") and low not in _NO_DOING)


def _states(part: str) -> bool | None:
    """True: the part states something the candidate did; False: it states nothing; None: it continues the part before."""
    if _WISH.search(part):
        return False
    words = _WORD.findall(part)
    me = _I.search(part)
    if me is not None:
        after = _WORD.findall(part[me.end():])
        if any(_done(w) for w in after) or _I_DO_NOW.search(part) or _GERMAN_PAST.search(part) \
                or (_GERMAN_HAVE.search(part) and _GERMAN_DONE.search(part)):
            return True
    if _MY_PART.search(part):
        return True
    if _OTHERS.search(part):
        return False
    if _EMPHASIS.search(part):
        return False
    if _ADD.search(part):
        return True
    first = _WORD.findall(_LEAD_IN.sub("", part))[:1]
    if first and _done(first[0]):
        return True
    return None


def _stated_of(sentence: str, default: bool) -> list[str]:
    """The stating stretches of one sentence: its parts, each joined to the next while both state something."""
    pieces = _PART.split(sentence)
    out, run, state = [], "", default
    for i in range(0, len(pieces), 2):
        part, glue = pieces[i], pieces[i - 1] if i else ""
        verdict = _states(part) if part.strip() else None
        if verdict is not None:
            state = verdict
        if state and verdict is True and _ADD.search(part) and not (_I.search(part) and any(_done(w) for w in _WORD.findall(part))):
            part = part[_ADD.search(part).start():]                 # "you could remove X and add Y": Y
        if state:
            run += (glue if run else "") + part
        elif run:
            out.append(run)
            run = ""
    if run:
        out.append(run)
    return [text for text in out if text.strip()]


def stated(said: Sequence[str], *, own_text: bool = False) -> list[str]:
    """What of the candidate's texts counts as their own statement of something they did.

    A comment (`own_text` False): only a statement of doing — see `_states`. Not the lines the "+ keyword" chip wrote
    (the posting's words), no question, no clause that denies ("I did not lead the team"), no wish, nobody else's
    work, no request to emphasise.
    A text that is about the candidate's own work by its place — "You said" of the Projects panel, the comment of a
    cover letter (`own_text` True): everything but those."""
    out = []
    for text in said:
        for line in (text or "").splitlines():
            if _KEYWORD_LINE.match(line):
                continue
            for clause in re.split(r"(?<=[.;!?])\s+", line.replace("’", "'").replace("‘", "'")):
                kept = _WITHOUT.sub("", clause)
                if not kept.strip() or _DENIES.search(kept) or _QUESTION.search(kept.strip()):
                    continue
                out += _stated_of(kept, own_text)
    return out


def told_tokens(clauses: Sequence[str]) -> set[str]:
    """Every token of the candidate's text as it is compared: whole ("ci/cd"), in its parts, lower case, and without
    a sign of the sentence at its end — "…on ML." tells "ml" (T118)."""
    out = set()
    for clause in clauses:
        for token in re.findall(r"[\w+#.%/-]+", visible(clause).replace("**", "")):
            for form in (token, *re.split(r"[/-]", token)):
                out.add(form.casefold().strip(".-/"))
    return out - {""}


# T119: verbs that say only THAT the candidate made something, not what or how. A bullet may use one where their
# text states the work as theirs ("my part was the validation rules" → "Wrote the validation rules"). Verb forms
# only — never a noun, a tool, a number or a rank; a verb that says more ("led", "automated", "optimised") is not here.
NEUTRAL_VERBS = frozenset("""wrote built developed implemented designed created made worked
entwickelt gebaut erstellt implementiert geschrieben umgesetzt entworfen""".split())


def neutral_verb(raw: str, said: Sequence[str]) -> bool:
    """Is `raw` one of `NEUTRAL_VERBS`, and does the candidate's text state work of their own?"""
    return raw.casefold() in NEUTRAL_VERBS and bool(stated(said))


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
            if stem not in theirs and stem not in own and not typo_of and raw not in out and not neutral_verb(raw, said):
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
        return ("Your comment states nothing as something you did, so nothing can be added from it. Say it as a fact about "
                "your work — “add that I built …”, “I used … at …” (a request to emphasise, a question, a wish and somebody "
                "else's work are not one).")
    errors = [f for f in check_text(text, profile, entry_id, allowed=tuple(said), strict_names=True) if f.severity == "error"]
    if errors:
        named = ", ".join(dict.fromkeys(f"“{f.excerpt}”" for f in errors))
        return f"{named} {'is' if len(errors) == 1 else 'are'} neither in your comment nor in your bullet bank."
    told = told_tokens(said)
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
