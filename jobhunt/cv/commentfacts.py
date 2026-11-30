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
_PART = re.compile(r"(\s*[,(){}\[\]–—]\s*|\s+-\s+|\s+(?:and|but|while|whereas|although|though|because|und|aber|während|obwohl|weil|sowie)\s+)", re.IGNORECASE)
_QUESTION = re.compile(r"\?\s*$|^\W*(?:is\s+it|would\s+it|can\s+(?:i|we|you)|could\s+(?:i|we|you)|should\s+(?:i|we|you)|may\s+i|shall\s+(?:i|we)|"
                       r"do\s+you|what\s+if|darf\s+ich|kann\s+ich|k[oö]nnte\s+ich|soll(?:te)?\s+ich|ist\s+es)\b", re.IGNORECASE)
_ME = r"(?:i|we|ich|wir)"
_WISH = re.compile(rf"\b{_ME}\s+(?:\w+\s+)?(?:want|wanted|would|wish|wished|hope|hoped|plan|planned|intend|intended|will|shall|aim|"
                   rf"möchte|möchten|will|wollen|wollte|würde|würden|plane|planen|werde|werden|hoffe|hoffen|hätte|hätten|wäre|wären)\b|"
                   rf"\b(?:i|we)['’](?:d|ll)\b|\bi['’]?m\s+(?:going|planning|hoping|learning|interested|"
                   rf"eager|keen|about)\b|\b(?:am|are)\s+(?:going\s+to|planning|hoping|learning|interested|eager|keen)\b|"
                   rf"\b(?:would|'d)\s+(?:like|love)\b|\b(?:looking\s+forward|interested\s+in|eager\s+to|keen\s+to|in\s+order\s+to\s+learn|"
                   rf"lerne\s+gerade|habe\s+vor|vorhabe|interessiere)\b", re.IGNORECASE)
# not done (yet), not really, or not meant as a claim: nothing of such a part is a fact
_NOT_DONE = re.compile(r"\b(?:tried|try|trying|failed|attempted|almost|nearly|hardly|barely|scarcely|supposed|pretend\w*|false|untrue|wrong|"
                       r"stop|remove|delete|drop|soon|tomorrow|bald|morgen|demnächst|fast|beinahe|kaum|versucht\w*|lösche\w*|entferne\w*|streiche\w*)\b|"
                       r"\b(?:next|coming|nächste\w*|kommende\w*)\s+(?:week|month|semester|term|year|woche|monat|semester|jahr)\b|"
                       r"^\W*(?:if|wenn|falls)\b|\b(?:if|wenn|falls)\s+(?:i|we|ich|wir)\b", re.IGNORECASE)
_THAT_I = re.compile(rf"\b(?:that|dass)\s+(?={_ME}\b)", re.IGNORECASE)
_OTHER = (r"(?:(?:my|our|mein\w*|unser\w*|a|an|the|another|other|that|ein\w*|der|die|das)\s+(?:\w+\s+)?(?:team[\s-]?mates?|colleagues?|"
          r"co-?workers?|team\s+lead\w*|boss|manager|supervisor|professor|advisor|friends?|classmates?|fellow\s+students?|"
          r"brother|sister|predecessor|interns?|team|company|department|kolleg\w+|chef\w*|betreuer\w*|teamleiter\w*|freund\w*|kommiliton\w+|"
          r"vorgänger\w*|mitarbeiter\w*|firma|abteilung)|he|she|they|someone|somebody|someone\s+else|jemand)")
_OTHERS = re.compile(rf"\b{_OTHER}\b", re.IGNORECASE)
_BY_OTHER = re.compile(r"\b(?:by|von|durch)\s+(?!me\b|myself\b|us\b|mir\b|mich\b|uns\b)", re.IGNORECASE)
_NAME_FIRST = re.compile(r"^\W*(?!(?:I|We|Ich|Wir|My|Our|Mein\w*|Then|Also|Later|First|Finally|And|But|Additionally|Thesis|Project|Coursework)\b)"
                         r"([A-ZÄÖÜ][\w-]+)\s+([^\W\d_]+)")
_EMPHASIS = re.compile(r"^\W*(?:please\s+|bitte\s+|also\s+|then\s+|just\s+|you\s+(?:can|could|should)\s+)*(?:emphasi[sz]e|highlight|stress|"
                       r"underline|focus|feature|foreground|showcase|prioriti[sz]e|lead\s+with|play\s+up|bring\s+out|betone|"
                       r"betonen|hervorheben|hebe|fokus\w*|more\s+(?:on|about|of))\b", re.IGNORECASE)
# "add …" hands over a fact of the candidate's — not "add more about / keywords / it"
_ADD = re.compile(r"\b(?:add(?:ing)?|include|insert|hinzufügen|hinzuzufügen|ergänze\w*|ergänzen|füge|aufnehmen)\b"
                  r"(?!\s*:?\s*(?:(?:it|them|this|that\s+one|these|those|es|sie|das)\b\s*(?:$|to\b|in\b)|more\b|some\b|keywords?\b|about\b|"
                  r"mehr\b|stichw\w+|schlagw\w+|etwas\b))", re.IGNORECASE)
# past forms that are no "-ed": the doing a CV is made of
_IRREGULAR = frozenset("""built led wrote written made ran run did done won taught gave given held took taken grew grown cut sold spoke
spoken kept brought drove driven got began begun chose chosen sent spent drew drawn set rebuilt rewrote rewritten oversaw overseen
undertook""".split())
# "-ed" words that are no doing ("I need", "I am interested", "I wanted", "I tried")
_NO_DOING = frozenset("""need needed speed feed seed indeed hundred interested excited motivated thrilled pleased delighted wanted wished
hoped planned intended wondered considered liked loved watched noticed supposed required expected allowed based called named advanced
skilled related detailed experienced asked seemed looked sounded attached mentioned exceed proceed red bed shed tried failed attempted
pretended believed assumed guessed imagined decided""".split())
_PRESENT = (r"(?:us(?:e|ing)|work(?:ing)?|build(?:ing)?|develop(?:ing)?|maintain(?:ing)?|lead(?:ing)?|run(?:ning)?|manag(?:e|ing)|"
            r"writ(?:e|ing)|design(?:ing)?|implement(?:ing)?|test(?:ing)?|automat(?:e|ing)|analy[sz](?:e|ing)|own|support(?:ing)?|"
            r"operat(?:e|ing)|deploy(?:ing)?|train(?:ing)?|creat(?:e|ing)|nutze|verwende|arbeite|entwickle|baue|leite|betreue|schreibe|teste)")
# between the subject and its verb: auxiliaries and adverbs — nothing that changes what is said
_BETWEEN = (r"(?:(?:have|had|has|'ve|am|are|was|were|been|have\s+been|'ve\s+been|also|then|later|first|recently|already|successfully|"
            r"personally|both|just|currently|still|regularly|daily|mainly|mostly|initially|originally|derzeit|aktuell|täglich|auch|bereits)\s+){0,3}")
_I_DID = re.compile(rf"\b(?:i|we)\s+{_BETWEEN}([^\W\d_]+)", re.IGNORECASE)
_I_M_DOING = re.compile(rf"\b(?:i['’]?m|we['’]?re|i['’]ve\s+been|we['’]ve\s+been)\s+(?:\w+\s+)?{_PRESENT}\b", re.IGNORECASE)
_I_DO_NOW = re.compile(rf"\b(?:i|we|ich|wir)\s+{_BETWEEN}{_PRESENT}\b", re.IGNORECASE)
_RESPONSIBLE = re.compile(r"\b(?:i|we)\s+(?:am|are|was|were)\s+(?:also\s+)?(?:responsible|in\s+charge)\b|"
                          r"\b(?:ich|wir)\s+(?:war|waren|bin|sind)\b.*\b(?:verantwortlich|zuständig)\b", re.IGNORECASE)
_I = re.compile(rf"\b{_ME}\b(?!\.e)", re.IGNORECASE)
_GERMAN_DONE = re.compile(r"\b(?:ge\w{2,}(?:t|en)|\w{3,}iert|(?:be|ver|ent|er|zer|über|unter|auf|ein|aus|um|an|ab|mit|vor)\w{3,}(?:t|en))\b", re.IGNORECASE)
_GERMAN_LINE = re.compile(r"\b(?:ge\w{2,}(?:t|en)|\w{3,}iert)\W*$", re.IGNORECASE)                 # "… Dashboard gebaut"
_GERMAN_HAVE = re.compile(r"\b(?:habe|haben|hab|hatte|hatten)\b", re.IGNORECASE)
_GERMAN_PAST = re.compile(r"\b(?:ich|wir)\s+(?:\w{3,}ten?|schrieb\w*|hielt\w*|entwarf\w*|schuf\w*|übernahm\w*|gewann\w*|lief\w*|"
                          r"fand\w*|gab\w*|nahm\w*)\b", re.IGNORECASE)
_MY_PART = re.compile(r"\b(?:my|our|mein\w*)\s+(?:own\s+)?(?:part|role|task|tasks|job|responsibilit\w+|contribution|work|focus|aufgabe\w*|teil|"
                      r"rolle|beitrag|schwerpunkt)\b[^.;]*?\b(?:was|were|included|covered|war|waren|umfasste)\b", re.IGNORECASE)
_LEAD_IN = re.compile(r"^\W*(?:(?:and|und|but|aber|that|also|then|later|first|there|dass|dann|auch|zuerst|additionally|furthermore)\s+)*", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_NOT_BEFORE = re.compile(r"\b(?:not\s+before|no\s+earlier\s+than|nicht\s+vor|frühestens)\b", re.IGNORECASE)


def _done(word: str) -> bool:
    """Is `word` a past form of doing ("extended", "built", a typo like "exteneded")?"""
    low = word.casefold()
    return low in _IRREGULAR or (len(low) >= 4 and low.endswith("ed") and low not in _NO_DOING)


def _other_did(part: str) -> bool:
    """Does the part tell what somebody else did? "my teammate built", "Tom built", "built by the platform team"."""
    if _BY_OTHER.search(part):
        return True
    for other in _OTHERS.finditer(part):
        before = part[:other.start()].rstrip().casefold()
        if before.endswith((" for", " with", " to", " für", " mit", " an")) or re.match(r"\s+(?:and|und|&)\s+(?:i|me|ich|we|wir)\b", part[other.end():], re.IGNORECASE):
            continue                                        # "for my team", "my teammate and I"
        after = _WORD.findall(part[other.end():])[:3]
        if any(_done(w) or w.casefold() in ("has", "have", "had", "did", "does", "is", "was", "hat", "haben", "hatte") for w in after):
            return True
    name = _NAME_FIRST.match(part)
    return bool(name and _done(name.group(2)) and not _done(name.group(1)))


def _i_did(part: str) -> bool:
    """First person with its verb: a past form of doing right after the subject (auxiliaries and adverbs between),
    a present form of the short list, German perfect / simple past, "I was responsible for"."""
    if any(_done(m.group(1)) for m in _I_DID.finditer(part)):
        return True
    if _I_DO_NOW.search(part) or _I_M_DOING.search(part) or _RESPONSIBLE.search(part) or _GERMAN_PAST.search(part):
        return True
    return bool(re.search(r"\b(?:ich|wir)\b", part, re.IGNORECASE) and _GERMAN_HAVE.search(part) and _GERMAN_DONE.search(part))


def _states(part: str, wishes: bool = False) -> bool | None:
    """True: the part states something the candidate did; False: it states nothing; None: it continues the part
    before. `wishes`: a wish is not "nothing" (a letter's comment: "I would like to start on 1 March")."""
    wish = _WISH.search(part)
    if wish:
        that = _THAT_I.search(part, wish.end())             # "I want you to add that I built …": what follows "that"
        if that:
            return _states(part[that.end():], wishes)
        if not wishes or not re.search(r"\d", part):         # a letter's wish with a date or hours in it: "start on 1 March"
            return False
    if _NOT_DONE.search(part) or _other_did(part):
        return False
    if _i_did(part) or _MY_PART.search(part):
        return True
    if _EMPHASIS.search(part):
        return False
    if _ADD.search(part):
        return True
    rest = _LEAD_IN.sub("", part)
    first = _WORD.findall(rest)[:1]
    if (first and _done(first[0]) and not re.match(r"\W*\w+\s+(?:by|von)\b", rest, re.IGNORECASE)) or (_GERMAN_LINE.search(part) and not _I.search(part)):
        return True
    return None


def _stated_of(sentence: str, default: bool, wishes: bool) -> list[str]:
    """The stating stretches of one sentence: its parts, each joined to the next while both state something. After
    a part that denies, nothing of the sentence states anything any more."""
    pieces = _PART.split(sentence)
    out, run, state, denied = [], "", default, False
    for i in range(0, len(pieces), 2):
        part, glue = pieces[i], pieces[i - 1] if i else ""
        if _DENIES.search(part):
            denied = True
        verdict = False if denied else _states(part, wishes) if part.strip() else None
        if verdict is not None:
            state = verdict
        if state and verdict is True and _ADD.search(part) and not _i_did(part):
            part = part[_ADD.search(part).start():]                 # "you could remove X and add Y": Y
        elif state and verdict is True and _WISH.search(part) and _THAT_I.search(part) and not wishes:
            part = part[_THAT_I.search(part).end():]                # "I want you to add that I built Y": I built Y
        if state:
            run += (glue if run else "") + part
        elif run:
            out.append(run)
            run = ""
    if run:
        out.append(run)
    return [text for text in out if text.strip()]


def stated(said: Sequence[str], *, own_text: bool = False, wishes: bool = False) -> list[str]:
    """What of the candidate's texts counts as their own statement of something they did.

    A comment (`own_text` False): only a statement of doing — see `_states`. Not the lines the "+ keyword" chip wrote
    (the posting's words), no question, nothing after a denial ("I did not lead the team"), no wish or plan, nothing
    tried, almost done or hypothetical, nobody else's work, no request to emphasise or to remove.
    A text that is about the candidate's own work by its place — "You said" of the Projects panel, the comment of a
    cover letter (`own_text` True): everything but those. `wishes` (the letter and the answers): a wish that names a number counts —
    there a start date is said as one ("I would like to start on 1 March"), and "not before 1 March" denies nothing."""
    out = []
    for text in said:
        for line in (text or "").splitlines():
            if _KEYWORD_LINE.match(line):
                continue
            for clause in re.split(r"(?<=[.;!?])\s+", line.replace("’", "'").replace("‘", "'")):
                kept = _WITHOUT.sub("", clause)
                if wishes:
                    kept = _NOT_BEFORE.sub("from", kept)
                if not kept.strip() or _QUESTION.search(kept.strip()):
                    continue
                out += _stated_of(kept, own_text, wishes)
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
    """Is `raw` one of `NEUTRAL_VERBS`, and does the candidate's text state the work as theirs without saying what
    else they did to it? "My part was the rules" and "I built the rules" do; "I reviewed the rules" (another
    action) and a text that tells of somebody else's work do not."""
    if raw.casefold() not in NEUTRAL_VERBS:
        return False
    theirs = stated(said)
    if not theirs or any(_OTHERS.search(text or "") or _BY_OTHER.search(text or "") for text in said):
        return False
    did = {w.casefold() for clause in theirs for w in _WORD.findall(clause) if _done(w)}
    return did <= NEUTRAL_VERBS


def shouted(raw: str) -> bool:
    """A word in capitals is a name, whatever it looks like in lower case: MIT, WHO, US, IT."""
    return len(raw) >= 2 and raw.isupper()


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
        if raw.casefold() in _FUNCTION and not shouted(raw):
            continue
        for stem in _stems(raw) or ({raw.casefold()} if shouted(raw) else ()):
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
