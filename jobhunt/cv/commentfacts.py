"""Facts the candidate states in a comment — what of their text a CV may use, and what it may add to the Bank.

A comment or a feedback may state something the Bank does not have yet ("add that I built an end-to-end
pipeline …"). Everything the candidate writes is theirs: `said_sentences` splits their texts into the sentences
(and clauses) the AI is given as <my_facts_stated>. The AI hands a new fact over as a `ProposedBullet`; `adopt`
makes it a bullet of this CV's Profile (`Profile.with_bullets`, origin "comment") under the id it will have in
the Bank — one entry of the Bank, one bullet's length — and it is offered for the Bank, which it reaches only
when the candidate clicks "Add to bank". The projects check (`projects.added_words`) compares an entry with the
candidate's own text through `told_tokens`, `neutral_verb` and `shouted`.
"""
from __future__ import annotations

import re
from typing import Sequence

from pydantic import BaseModel

from ..profile import Profile, bullet_id, normalise_text
from ..words import _STOP as _WORD_STOP
from .draft import MAX_BULLET, ProposedBullet
from .plaintext import _STOP as _GUARD_STOP, content_words, visible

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



_ABBREVIATION = re.compile(r"\b(e\.g|i\.e|z\.B|etc|vs|ca|bzw|incl|approx|usw)\.(?=\s)", re.IGNORECASE)      # no end of a sentence
_KEYWORD_LINE = re.compile(r"^\s*work in:", re.IGNORECASE)      # written by the "+ keyword" chip: the posting's words (T67)


# ---- the sentences of a text -------------------------------------------------------------------------------------
#   `pieces`     splits a text into its sentences, and a sentence into its clauses where one may be the candidate's
#                work and the next not, each piece with its place in the text (deterministic);
#   `sentences`  the pieces alone; `said_sentences` those of several texts, each once.
_SENTENCE_END = re.compile(r"(?<=[.;!?])\s+")
_LINE = re.compile(r"[^\n\x85  ]+")
# where a sentence falls into parts that one person may have done and another not: "…, but …", "… and I …",
# "Ich habe die API gebaut, das Frontend hat mein Kollege gemacht" (a comma before a part with a verb or a subject of
# its own — never the comma of a list: "Python, SQL and Docker")
_OWN_CLAUSE = (r"(?:i|we|he|she|they|my|our|his|her|their|it|this|that|ich|wir|er|sie|es|mein\w*|unser\w*|sein\w*|ihr\w*|"
               r"is|are|was|were|has|have|had|will|would|did|does|ist|sind|war|waren|wurde|wurden|wird|werden|hat|habe|haben|hatte|hatten)")
_CONTRAST = r"(?:but|while|whereas|although|though|however|without|except|aber|jedoch|während|obwohl|sondern|allerdings|ohne|außer)"
_DENIAL = r"(?:not|never|nicht|nie|kein\w*)"
# … where an instruction hands over what was done: "you can add that I extended …" (the statement is the piece) — and
# where it says what to add: "… and add what I did in my thesis" (the piece keeps its "add", T145)
_ADD = r"(?:add|include|mention|ergänze|erwähne)"
_INTRO = r"(?:and|und|you|du|can|could|should|please|also|then|just|bitte|dann)"
# "that I …" is the statement handed over only right after such a verb ("add that I built …"). Anywhere else the clause
# stays with the one that governs it: "It is not true that I built …", "The plan is that I build …" (review 17)
_AFTER_ADD = r"(?:(?<=\badd)|(?<=\binclude)|(?<=\bmention)|(?<=\bergänze)|(?<=\berwähne))"
# (what kind of cut, where). A part of fewer than `_MIN_PART` words stays with its neighbour only across a cut of a
# kind in `_MERGED` — never across a contrast or into a named person's part ("I helped, but Tom built …", T144).
_CUTS = (
    ("contrast", re.compile(rf"\s*,\s*(?=(?:(?:and|und|oder|or)\s+)?{_CONTRAST}\b)|\s+(?={_CONTRAST}\s)|"
                            rf"\s*,\s*(?=(?:(?:and|und|oder|or|but|aber)\s+)?{_DENIAL}\b)|\s+(?=(?:and|und|oder|or)\s+{_DENIAL}\b)", re.IGNORECASE)),
    ("own", re.compile(rf"\s*,(?!\s*(?:that|dass|whether|ob|which|who|what)\b)\s*(?=[^,]*\b{_OWN_CLAUSE}\b)|"
                       rf"\s+(?=(?:and|und)\s+(?:i|we|you|ich|wir|du|my|our|mein\w*|unser\w*|he|she|they|er|sie)\b)", re.IGNORECASE)),
    ("hands", re.compile(rf"(?:\s*,\s*|\s+)(?:{_INTRO}\s+)+(?={_ADD}\b)|\s*,\s*(?={_ADD}\b)|"
                         rf"{_AFTER_ADD}\s*,?\s*(?:that|dass)\s+(?=(?:i|we|ich|wir)\b)", re.IGNORECASE)),
)
_MERGED = ("own", "hands")
# A named person and what they did: a capitalised name — no tool in capitals (SAP) or CamelCase (FastAPI), no word a
# sentence starts with — before a verb in the past or an auxiliary, English and German ("Tom built", "Anna hat … gemacht").
# By the shape of the words (case matters here): "Docker Compose", "Kafka streams" are no person.
_STARTERS = (r"(?:I|We|He|She|They|It|This|That|These|Those|There|Then|Also|Later|Afterwards|Additionally|Finally|First|Next|Now|"
             r"Previously|Already|Just|Since|Still|Here|My|Our|And|But|Yes|No|Recently|Currently|Today|Yesterday|Once|When|While|"
             r"Ich|Wir|Er|Sie|Es|Das|Dies|Dieses|Dann|Danach|Auch|Später|Zuerst|Dabei|Dort|Hier|Heute|Zuletzt|Außerdem|Der|Die|Den|Dem|Ein|Eine)")
_NAME = rf"(?!{_STARTERS}\b)[A-ZÄÖÜ][a-zäöüß]+"
_DID = (r"(?:(?!based\b|driven\b|powered\b|oriented\b|related\b|hosted\b|managed\b|backed\b|enabled\b|integrated\b)[a-z]{2,}ed|"
        r"built|led|wrote|made|ran|did|won|took|set|gave|held|drew|kept|sent|taught|rebuilt|rewrote|oversaw|"
        r"has|had|was|is|does|will|would|hat|hatte|war|macht|"
        r"(?!write\b|site\b|route\b|remote\b|update\b|create\b|complete\b|execute\b|template\b|suite\b|state\b|private\b)[a-zäöüß]{3,}te)")
# … also with a word between ("Tom also built", "Anna dann schrieb"), without a verb of their own ("…, Tom the frontend",
# "und Anna das Frontend": the verb is the first part's)
_THEN = r"(?:(?:also|then|later|already|just|auch|dann|später|bereits)\s+)?"
_STRONG = r"schrieb|hielt|gab|nahm|übernahm|fand|ließ|zog|trug|schuf"
_ACTS = rf"(?:{_THEN}(?:{_DID}|{_STRONG})\b|(?:the|a|an|das|den|die|der|ein\w*)\s)"
_PERSON = re.compile(rf"\b({_NAME})\s+{_THEN}(?:{_DID}|{_STRONG})\b")
_PERSON_CUT = re.compile(rf"\s*,\s*(?=(?:(?:and|und|but|aber|or|oder)\s+)?{_NAME}\s+{_ACTS})|\s+(?=(?:and|und|but|aber|or|oder)\s+{_NAME}\s+{_ACTS})")
_BEFORE_A_THING = frozenset("""the a an my our your his her their this that these those with in on at by from of for to using via
der die das den dem des ein eine einen einem einer mein meine unser unsere mit von für bei im am zum zur""".split())
_MIN_PART = 3           # words: a shorter part stays with its neighbour ("At Acme, I built it")
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
# words that say nothing by themselves: a part made only of them is no piece ("in this case", "and you can", "but not")
_SAYS_NOTHING = frozenset("""a an the this that these those it its in on at of to for by as so if or and but nor not no yes ok okay
case can could should would may might must please also just then now here there too them they he she you your i we me us my our
rather than which what who whom add include mention feel free thanks thank well maybe
der die das dies dieser diese dieses ein eine und oder aber nicht kein keine ja nein bitte auch dann jetzt hier da doch mal
du ich wir es sie er man kann kannst könntest sollte sollst ergänze erwähne danke vielleicht fall diesem""".split())
_DENIES = frozenset("not no never nor neither nicht nie nein weder".split())       # … and kein / keine / keinen
# a piece cut off where it turns: what stands before a "not" / "and" that nothing follows is never a fact (T143)
_DANGLING = re.compile(r"\b(not|no|never|nor|neither|without|but|and|or|except|nicht|nie|kein\w*|ohne|aber|und|oder|sondern|außer)[\W_]*$",
                       re.IGNORECASE)
_WRAPPED = re.compile(r"\b(?:not|no|never|nor|neither|without|nicht|nie|kein\w*|ohne|weder)[ \t]*\n(?=[ \t]*\S)", re.IGNORECASE)
def _flat(text: str) -> str:
    """A text as it is compared: one line, one kind of apostrophe, single spaces."""
    return re.sub(r"\s+", " ", (text or "").replace("’", "'").replace("‘", "'")).strip()


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f￼]")


def _says_nothing(part: str) -> bool:
    """A part made of filler words only, without a number: "in this case", "and you can", "but not"."""
    words = _WORD.findall(part)
    return not re.search(r"\d", part) and all(w.casefold() in _SAYS_NOTHING for w in words)


def _denies(part: str) -> bool:
    """Does a part that says nothing else deny ("Not", "in no case", "but not")? Such a part is never dropped: it
    stays with what it denies, or stands as a piece of its own."""
    return any(w.casefold() in _DENIES or w.casefold().startswith("kein") for w in _WORD.findall(part))


def _cut_off(piece: str) -> str:
    """The word a piece is cut off at — it ends in "not" / "and", or it is nothing but a denial ("Not.", "In no
    case", "Nein.") — or "". Such a piece is never a fact: what it denies or joins is not in it."""
    end = _DANGLING.search(piece)
    if end:
        return end.group(1)
    if _says_nothing(piece) and _denies(piece):
        return next(w for w in _WORD.findall(piece) if w.casefold() in _DENIES or w.casefold().startswith("kein"))
    return ""


def _clauses(sentence: str) -> list[tuple[int, int]]:
    """The parts of one sentence as (start, end) in it. A part that says nothing is left out; a part of fewer than
    `_MIN_PART` words stays with its neighbour, except across a contrast or a named person's part."""
    cuts = sorted(((m.start(), m.end(), kind) for kind, pattern in (*_CUTS, ("person", _PERSON_CUT)) for m in pattern.finditer(sentence)
                   if m.end() > m.start()), key=lambda c: (c[0], c[0] - c[1]))
    spans, start, how = [], 0, ""
    for a, b, kind in cuts:
        if a < start:                       # inside the cut before it
            continue
        spans.append((start, a, how))
        start, how = b, kind
    spans.append((start, len(sentence), how))
    short = lambda a, b: len(_WORD.findall(sentence[a:b])) < _MIN_PART
    parts: list[tuple[int, int]] = []
    joins = -1                              # where the last kept part ended, if the next one may be joined to it
    glue = False                            # the part before denies or is cut off at "not": the next one belongs to it
    for a, b, kind in spans:
        if not _WORD.search(sentence[a:b]):
            continue
        nothing = _says_nothing(sentence[a:b])
        if nothing and not _denies(sentence[a:b]):
            joins = -1
            continue
        if parts and glue:
            parts[-1] = (parts[-1][0], b)
        elif nothing and parts and joins == parts[-1][1]:                    # "… but not": back to what it denies
            parts[-1] = (parts[-1][0], b)
        elif parts and joins == parts[-1][1] and kind in _MERGED and (short(a, b) or short(*parts[-1])):
            parts[-1] = (parts[-1][0], b)
        else:
            parts.append((a, b))
        joins = b
        glue = bool(_cut_off(sentence[parts[-1][0]:parts[-1][1]]))          # also a denial that stands first: "Not, I used Kafka"
    return parts


def pieces(text: str) -> list[tuple[str, int, int]]:
    """The pieces of a text, each with its place: (piece, start, end) — `text[start:end]` is the piece as the
    user wrote it (whatever spaces and line breaks it has inside). The pieces are the text's sentences, and of a
    sentence its clauses where one may be the candidate's work and the next not. Not the lines the "+ keyword" chip
    wrote (the posting's words, T67), no part that says nothing; none empty; none twice (the first place counts)."""
    clean = _CONTROL.sub(" ", text or "")                       # signs nobody sees are spaces (one for one: places stay)
    clean = _WRAPPED.sub(lambda m: m.group(0)[:-1] + " ", clean)             # "I did not⏎build …" is one line (review 17)
    out: list[tuple[str, int, int]] = []
    for line in _LINE.finditer(clean):
        if _KEYWORD_LINE.match(line.group(0)):
            continue
        marked = _ABBREVIATION.sub(lambda m: m.group(0)[:-1] + "\x00", line.group(0))       # "e.g." ends no sentence
        begin = 0
        for end in [*(m.span() for m in _SENTENCE_END.finditer(marked)), (len(marked), len(marked))]:
            sentence = marked[begin:end[0]]
            for a, b in _clauses(sentence):
                raw = sentence[a:b]
                a += len(raw) - len(raw.lstrip(" \t,;"))
                b -= len(raw) - len(raw.rstrip(" \t,;"))
                piece = _flat(sentence[a:b].replace("\x00", "."))
                if _WORD.search(piece) and all(piece != known for known, _, _ in out):
                    out.append((piece, line.start() + begin + a, line.start() + begin + b))
            begin = end[1]
    return out


def sentences(text: str) -> list[str]:
    """The pieces of a text (`pieces`, without their places)."""
    return [piece for piece, _, _ in pieces(text)]


def said_sentences(texts: Sequence[str]) -> list[str]:
    """Every sentence of the candidate's `texts` (their comment and feedback): what they say about themselves."""
    return list(dict.fromkeys(piece for text in texts for piece in sentences(text) if _WORD.search(piece)))


def told_tokens(clauses: Sequence[str]) -> set[str]:
    """Every token of the candidate's text as it is compared: whole ("ci/cd"), in its parts, lower case, and without
    a sign of the sentence at its end — "…on ML." tells "ml"."""
    out = set()
    for clause in clauses:
        for token in re.findall(r"[\w+#.%/-]+", visible(clause).replace("**", "")):
            for form in (token, *re.split(r"[/-]", token)):
                out.add(form.casefold().strip(".-/"))
    return out - {""}


# Verbs that say only THAT the candidate made something, not what or how. A bullet may use one where their
# text states the work as theirs ("my part was the validation rules" → "Wrote the validation rules"). Verb forms
# only — never a noun, a tool, a number or a rank; a verb that says more ("led", "automated", "optimised") is not here.
NEUTRAL_VERBS = frozenset("""wrote built developed implemented designed created made worked
entwickelt gebaut erstellt implementiert geschrieben umgesetzt entworfen""".split())


_IRREGULAR = frozenset("""built led wrote written made ran did done won taught gave given held took taken grew grown cut sold
kept brought drove driven began begun chose chosen sent spent drew drawn rebuilt rewrote rewritten oversaw overseen""".split())
_PAST_DE = re.compile(r"ge\w{2,}(?:t|en)|\w{3,}iert", re.IGNORECASE)


def _past_form(word: str) -> bool:
    """Does `word` look like a past form of a verb ("reviewed", "led", "geprüft")? Only for `neutral_verb`: whether
    the candidate's text names an action of its own. Too many words count ("needed") — then no verb is lent, which is safe."""
    low = word.casefold()
    return low in _IRREGULAR or low in NEUTRAL_VERBS or (len(low) >= 4 and low.endswith("ed")) or bool(_PAST_DE.fullmatch(low))


# what somebody does TO a thing that is there, said without a past form: no making of it
_TAKES_PART = frozenset("mitarbeit mitwirkung unterstützung betreuung pflege wartung support maintenance".split())
_BEING = frozenset("m am are re been was were is be".split())                 # "I'm maintaining", "we're using", "I've been testing"


def _own_action(words: Sequence[str]) -> bool:
    """Does the candidate's text name an action of its own that is no making — a first person with a verb ("I maintain",
    "we're using"), an "-ing" as its verb ("Reviewing pull requests", "I've been testing"), taking part ("Mitarbeit
    an …")? `words`: lower case, a contraction in its parts."""
    if any(w in ("i", "we", "ich", "wir") for w in words) or any(w in _TAKES_PART for w in words):
        return True
    return any(w.endswith("ing") and len(w) >= 6 and (i == 0 or words[i - 1] in _BEING) for i, w in enumerate(words))


def neutral_verb(raw: str, said: Sequence[str]) -> bool:
    """Is `raw` one of `NEUTRAL_VERBS`, and may a text use it for what the candidate wrote (`said`, their sentences)? A
    verb that says only THAT the thing was made is theirs where their text says so itself
    ("I built the rules" lends "Developed") or names the thing and no action at all ("My part was the rules", "a
    dashboard with Grafana"). It is not lent where the text names another action: "I reviewed / I maintain / I'm
    testing / I worked on the rules", "Reviewing pull requests", "Mitarbeit an …". "Worked" needs only a sentence of
    theirs."""
    low = raw.casefold()
    theirs = [text for text in said if text and text.strip()]
    if low not in NEUTRAL_VERBS or not theirs:
        return False
    if low == "worked":
        return True
    for clause in theirs:
        words = [w.casefold() for w in re.findall(r"[^\W\d_]+", clause)]
        did = {w for w in words if _past_form(w)}
        if (did - {"worked"} and did <= NEUTRAL_VERBS) or (not did and not _own_action(words)):
            return True
    return False


def shouted(raw: str) -> bool:
    """A word in capitals is a name, whatever it looks like in lower case: MIT, WHO, US, IT."""
    return len(raw) >= 2 and raw.isupper()


def _stems(text: str) -> set[str]:
    return {word for word in content_words(text) if word not in _FUNCTION}


def refusal(text: str, entry_id: str, profile: Profile) -> str | None:
    """Why a proposed bullet can not be a bullet of this CV — a sentence for the user — or None when it can."""
    if profile.entry(entry_id) is None:
        return "It names an entry your bullet bank does not have — a new job, degree or project is added in master_cv.tex itself."
    if not text or len(text) > MAX_BULLET or "\n" in text:
        return f"A bullet is one line of at most {MAX_BULLET} characters."
    return None


def _said_before(text: str, entry_id: str, profile: Profile, accepted: Sequence[CommentBullet]) -> str | None:
    """The id of a fact of a comment that is this sentence already — under whatever entry: one text, one line in
    "New from your comment", one "Add to bank". Another wording is another proposal (the newer one may be the
    better one); when a CV prints both, it says so and the user keeps one (`projects.duplicates`)."""
    facts = [(b.id, b.entry_id, b.text) for b in profile.bullets.values() if b.origin == "comment"] + \
            [(b.bullet_id, b.entry_id, b.text) for b in accepted]
    for known_id, _, known in facts:
        if normalise_text(known).rstrip(".") == normalise_text(text).rstrip("."):
            return known_id
    return None


def adopt(proposals: Sequence[ProposedBullet], profile: Profile, added: dict[str, str] | None = None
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
        again = _said_before(text, proposal.entry_id, profile, accepted)
        if again:                             # T129: the fact of an earlier comment, said again — one fact, one "Add to bank"
            ids[proposal.id] = again
            continue
        reason = refusal(text, proposal.entry_id, profile)
        if reason is not None:
            refused.append((proposal.model_copy(update={"text": text}), reason))
            continue
        ids[proposal.id] = real_id
        accepted.append(CommentBullet(bullet_id=real_id, entry_id=proposal.entry_id, text=text))
    return ids, accepted, refused
