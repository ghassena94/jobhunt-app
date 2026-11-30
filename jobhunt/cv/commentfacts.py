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

from ..profile import Profile, bullet_id, normalise_text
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
_DENIES = re.compile(r"\b(?:not|never|no|cannot|dont|didnt|wasnt|havent|nothing|none|nicht|nie|nichts|kein\w*)\b|n't\b", re.IGNORECASE)
# a word of denial inside a positive statement denies nothing: "a no-code tool", "so no one had to", "not only … but
# also", "never loses data" (T125)
_NO_DENIAL = re.compile(r"\bno[nt]?-\w+|\bnot\s+(?:only|just)\b|\b(?:so|that|where|and|until|bis|sodass|damit)\s+(?:that\s+)?(?:no\s+one|nobody|niemand)\b|"
                        r"\bnever\s+(?:loses?|lost|fails?|failed|crash\w*|breaks?|broke|drops?|dropped|miss(?:es|ed)?|stops?|stopped|goes\s+down|"
                        r"went\s+down|sleeps?|blocks?|repeats?|duplicates?|overwrites?|exceeds?)\b|"
                        r"\b(?:with|has|have|had|and|needs?|mit)\s+no\s+(?:manual|downtime|data\s+loss|extra|additional|human)\b", re.IGNORECASE)
# "… in Python without Docker", "… everything except Kafka", "a student who wants to …": the rest is denied or wished
_WITHOUT = re.compile(r"\b(?:without|ohne|except|excluding|apart\s+from|außer)\b.*|"
                      r"\b(?:who|that|and)\s+(?:wants?|hopes?|plans?|wishes|would\s+like|is\s+looking|will)\b.*", re.IGNORECASE | re.DOTALL)
_ABBREVIATION = re.compile(r"\b(e\.g|i\.e|z\.B|etc|vs|ca|bzw|incl|approx|usw)\.(?=\s)", re.IGNORECASE)      # no end of a sentence
_KEYWORD_LINE = re.compile(r"^\s*work in:", re.IGNORECASE)      # written by the "+ keyword" chip: the posting's words (T67)


# ---- what a comment states (T117, T125–T127) -------------------------------------------------------------------
# A comment is mostly instructions ("emphasize SAP", "shorter summary"). A FACT of it is only what the candidate
# says they did. Each sentence is read in parts (at a comma, "and", "but" …); a part is
#   a statement   — first person with a verb of doing in the past / perfect ("I built", "we have used", "ich habe …
#                   gebaut"), or in the present for a short list of verbs ("I use", "ich nutze"); "I have experience
#                   with …", "I was the …"; a line that starts with such a past form ("built an …", "Thesis: extended
#                   …"); "my part was …"; or an "add …" that says what was done ("add a pipeline to test …", "add that
#                   I built …", "add my …") — never an "add" with a bare list of tools
#   nothing       — a wish or a plan ("I want to learn", "TODO: …", "planned for January"), somebody else's work ("my
#                   teammate built"), a request to emphasise ("highlight SAP"), an instruction ("Build something small
#                   with Spark"), an "add" of what the posting asks for
#   a continuation of the part before it — anything else ("… and Airflow at CarOnSale").
# A question states nothing (a statement before it does: "I built X at Y, could you add it?"), nor does a sentence
# that says the thing is not made (yet) — that also takes back the sentence before when it has no subject of its own
# ("… with GE checks. Not built yet.").
_PART_HARD = r"\s*[(){}\[\]–—]\s*|\s+-\s+|\s+(?:but|while|whereas|although|though|because|aber|während|obwohl|weil)\s+"
_PART = re.compile(rf"({_PART_HARD}|\s*,\s*|\s+(?:and|und|sowie)\s+)", re.IGNORECASE)
_PART_GERMAN = re.compile(rf"({_PART_HARD})", re.IGNORECASE)     # "Ich habe Python, SQL und Docker verwendet": one part
_QUESTION = re.compile(r"\?\s*$|^\W*(?:is\s+it|would\s+it|can\s+(?:i|we|you)|could\s+(?:i|we|you)|should\s+(?:i|we|you)|may\s+i|shall\s+(?:i|we)|"
                       r"do\s+you|what\s+if|darf\s+ich|kann\s+ich|k[oö]nnte\s+ich|soll(?:te)?\s+ich|ist\s+es)\b", re.IGNORECASE)
# where the question of a sentence starts: "I created a dashboard at Flavity, could you add it?"
_ASKS = re.compile(r"\b(?:(?:could|can|would|will|should)\s+(?:you|i|we)|may\s+i|is\s+it|would\s+it|do\s+you|what\s+if|"
                   r"(?:kannst|könntest|würdest)\s+du|(?:darf|kann|soll|sollte|könnte)\s+ich|ist\s+es)\b", re.IGNORECASE)
_ME = r"(?:i|we|ich|wir)"
_WISH = re.compile(rf"\b{_ME}\s+(?:\w+\s+)?(?:want|wanted|would|wish|wished|hope|hoped|plan|planned|intend|intended|will|shall|aim|"
                   rf"möchte|möchten|will|wollen|wollte|würde|würden|plane|planen|werde|werden|hoffe|hoffen|hätte|hätten|wäre|wären)\b|"
                   rf"\b(?:i|we)['’](?:d|ll)\b|\bi['’]?m\s+(?:going|planning|hoping|learning|interested|"
                   rf"eager|keen|about)\b|\b(?:am|are)\s+(?:going\s+to|planning|hoping|learning|interested|eager|keen)\b|"
                   rf"\b(?:would|'d)\s+(?:like|love)\b|\b(?:looking\s+forward|interested\s+in|eager\s+to|keen\s+to|in\s+order\s+to\s+learn|"
                   rf"lerne\s+gerade|habe\s+vor|vorhabe|interessiere)\b", re.IGNORECASE)
# a plan without its "I": a label ("TODO: …", "Idea: …"), the first word ("Want to build …", "Going to …", "Would …"),
# or said of the thing ("… planned for January", "work in progress") — T125
_PLAN_WORD = (r"(?:todo|to-do|to\s+do|to\s+build|ideas?|plans?|planned|goals?|wish|wishlist|next|next\s+(?:steps?|projects?)|later|someday|maybe|"
              r"perhaps|upcoming|future|future\s+work|backlog|roadmap|proposal|pending|tbd|idee|ideen|geplant|ziel|vorhaben|später|"
              r"vielleicht|demnächst|nächster\s+schritt|nächste\s+schritte)")
# the label of a plan: "TODO: …", "Idea: …", "Goal for this month - …" — what follows it in the text is the plan
_PLAN_LABEL = re.compile(rf"^\W*(?:(?:my|the|a|an|next|new|future|meine?|die|der|das)\s+)?{_PLAN_WORD}(?:\s+(?:for|für|in)\s+[\w ]{{1,20}})?\s*(?::|\s[-–—]\s|$)",
                         re.IGNORECASE)
_NOT_A_PLAN = r"(?!\s+(?:app|apps|list|lists|manager|tool|cli|bot|board|tracker)\b)"
_PLAN = re.compile(_PLAN_LABEL.pattern + "|" +
                   r"^\W*(?:want|wants|wanted|wanna|going|gonna|would|will|shall|should|could|might|must|planning|plan|plans|hope|hoping|"
                   r"intend|intending|aim|aiming|thinking|considering|let's|lets|let\s+us|möchte|würde|werde|plane|soll|sollte)\b|"
                   rf"\b(?:todo|to-do){_NOT_A_PLAN}|\b(?:wip|work\s+in\s+progress|in\s+planning|still\s+to\s+do|to\s+be\s+(?:built|done|written|"
                   r"implemented|started|finished)|planned\s+(?:for|to|in|next)|(?:is|are|it's)\s+(?:still\s+)?planned|in\s+arbeit|in\s+planung|"
                   r"someday|eventually|future\s+work|pending|tbd|on\s+(?:my|the|our)\s+(?:list|backlog|roadmap))\b|"
                   r"\b(?:the|my|our)\s+(?:plan|idea|goal|next\s+(?:step|project))\s+(?:is|was)\b|\ba\s+planned\b|\bplanned\s+[A-Z]|"
                   # what must, should or will be done — or would, could, was going to: nobody has done it
                   r"\b(?:have|has|need|needs|needed|ought|meant|mean|going|about)\s+to\b(?!\s+(?:also\s+)?(?:mention|say|add|note|tell|point|stress|admit)\b)|"
                   r"\b(?:i|we|you|it|this|that|they|ich|wir|es|(?:the|a|an|der|die|das)\s+[\w-]+)\s+(?:\w+\s+)?(?:must|should|could|might|shall|"
                   r"will|would|sollte\w*|könnte\w*|müsste\w*|würde\w*|werde\w*|wird|soll\w*|muss|möchte\w*|plante\w*|hoffte\w*|wollte\w*)\b"
                   r"(?!\s+(?:also\s+)?(?:mention|say|add|note|tell|point|stress|admit)\b)|"
                   r"\b(?:soll|wird|sollen|sollte|könnte|müsste)\b.*\b(?:werden|bauen|lernen|nutzen|einsetzen|machen)\b|"
                   r"\b(?:offered|promised|agreed|volunteered)\s+to\b|\bdream\w*\s+of\b|\b(?:working\s+on|am|i'm|currently|started)\s+learning\b|"
                   # not meant as a claim: "make it sound like I built", "suppose I had built"
                   r"\b(?:like|as\s+though|as\s+if|suppose|supposing|assume|assuming|imagine|say|pretend\w*)\s+(?:that\s+)?(?:i|we)\b",
                   re.IGNORECASE)
_SAY = r"(?!\s+(?:also\s+)?(?:mention|say|add|note|tell|point|stress|admit)\b)"         # "I should mention I built …" plans nothing
_MODAL_ONLY = re.compile(rf"\b(?:have|has|need|needs|needed|ought|meant|mean|going|about)\s+to\b{_SAY}|"
                         rf"\b(?:must|should|could|might|shall|will|would|sollte\w*|könnte\w*|müsste\w*|würde\w*|werde\w*|wird|soll\w*|muss|"
                         rf"möchte\w*|plante\w*|hoffte\w*|wollte\w*)\b{_SAY}|\b(?:offered|promised|agreed|volunteered)\s+to\b|\bdream\w*\s+of\b|"
                         r"\b(?:working\s+on|am|i'm|currently|started)\s+learning\b|^\W*(?:let's|lets|let\s+us)\b|"
                         r"\b(?:like|as\s+though|as\s+if|suppose|supposing|assume|assuming|imagine|say|pretend\w*)\s+(?:that\s+)?(?:i|we)\b",
                         re.IGNORECASE)
# … said of the thing, it is a plan for the whole sentence — like "not built yet"
_PLAN_OF = re.compile(rf"\b(?:todo|to-do){_NOT_A_PLAN}|\b(?:wip|work\s+in\s+progress|in\s+planning|still\s+to\s+do|to\s+be\s+(?:built|done|written|"
                      r"implemented|started|finished)|(?<!\bi\s)(?<!\bwe\s)planned|geplant(?!\s+und\b)|in\s+arbeit|in\s+planung|someday|eventually|"
                      r"future\s+work|pending|tbd|just\s+an?\s+(?:idea|plan|draft|concept)|(?:only|still)\s+an?\s+(?:idea|plan|draft|concept)|"
                      r"on\s+(?:my|the|our)\s+(?:list|backlog|roadmap)|0\s*%(?:\s+done)?)", re.IGNORECASE)
_HYPOTHETICAL = re.compile(r"\b(?:sound\s+like|as\s+though|as\s+if|suppose|supposing|assume|assuming|imagine|let's\s+say|pretend\w*)\b"
                           r"[^.;]*\b(?:i|we)\b", re.IGNORECASE)
_ONLY_PLAN = re.compile(r"^\W*(?:just\s+|only\s+|still\s+)?(?:an?\s+)?(?:idea|plan|draft|concept|planned|future\s+work|pending|tbd)\W*$", re.IGNORECASE)
# somebody else made it: a subject that is not the candidate, a verb of making, and its object ("Our vendor built the
# pipeline") — not a description ("Pipeline built with Airflow")
_MAKING = (r"(?:built|developed|implemented|created|wrote|designed|made|set\s+up|deployed|led|ran|did|managed|maintained|trained|tested|"
           r"automated|migrated|launched|delivered|shipped|programmed|coded)")
_THIRD_DID = re.compile(rf"^\W*(?:(?:the|a|an|our|another|der|die|das|unser\w*|ein\w*)\s+)(?:[\w-]+\s+){{1,2}}?{_MAKING}\s+"
                        r"(?:the|a|an|our|my|its|this|that|it|them|all|\d|das|die|den|ein\w*)\b", re.IGNORECASE)
_GERMAN_THIRD = re.compile(r"\b(?:hat|hatte)\b", re.IGNORECASE)                        # "Tom hat … gebaut": never "ich"
_AFTER_PARTICIPLE = r"(?:with|in|on|for|using|at|to|from|via|during|by|mit|in|bei|für)"
# the thing is not made (yet): this denies what it refers to — the whole sentence when the part has no subject of its own
_UNMADE = re.compile(r"(?:\b(?:not|never|nicht|nie)|n't)\s+(?:\w+\s+){0,2}?(?:start(?:ed)?|begun|built|build|done|do|finish(?:ed)?|implement(?:ed)?|"
                     r"completed?|ready|written|write|made|make|created?|develop(?:ed)?|begonnen|angefangen|gebaut|fertig|gemacht|"
                     r"umgesetzt|implementiert|geschrieben)\b|\bnot\s+yet\b|\bnoch\s+nicht\b|\byet\s+to\s+(?:be\s+)?\w+|"
                     r"\bnothing\s+(?:\w+\s+)?(?:built|done|written|yet|so\s+far)\b|\bnoch\s+nichts\b|\bunfinished\b|"
                     r"(?:\b(?:have|has)\s*n't|\bhavent|\b(?:have|has)\s+not|\bnot)\s+(?:gotten|got|had\s+time|come)\b|"
                     r"\bnot\s+(?:really|actually)\b|\bnicht\s+wirklich\b", re.IGNORECASE)
_NO_SUBJECT = frozenset("it this that these those i we have has had is was are were did do does am been still but and yet so far "
                        "though however das es dies ich wir ist war wurde habe haben hat aber noch und doch".split())
# not done, not really, or not meant as a claim: nothing of such a part is a fact
_NOT_DONE = re.compile(r"\b(?:tried|try(?:ing)?\s+to|failed\s+to|attempted\s+to|hardly|barely|scarcely|supposed\s+to|pretend\w*|soon|tomorrow|"
                       r"bald|morgen|demnächst|beinahe|kaum|versucht\w*)\b|"
                       r"\b(?:almost|nearly)\s+(?!zero\b|no\b|none\b|all\b|every\w*\b|always\b|real\b|instant\w*\b|\d|half\b|twice\b|double\b|"
                       r"as\b|the\s+same\b)|\bfast\s+(?:fertig|ge\w+|nicht|nie|kein\w*|alle\w*)\b|"
                       r"\b(?:is|it's|that's|was|ist)\s+(?:false|untrue|wrong|not\s+true|falsch)\b|^\W*(?:false|untrue|wrong|falsch)\b|"
                       r"^\W*(?:(?:please|bitte)\s+)?(?:stop|remove|delete|drop|lösche\w*|entferne\w*|streiche\w*)\b|"
                       r"\b(?:next|coming|nächste\w*|kommende\w*)\s+(?:week|month|semester|term|year|woche|monat|semester|jahr)\b|"
                       r"^\W*(?:if|wenn|falls)\b|\b(?:if|wenn|falls)\s+(?:i|we|ich|wir)\b", re.IGNORECASE)
_THAT_I = re.compile(rf"\b(?:that|dass)\s+(?={_ME}\b)", re.IGNORECASE)
_OTHER = (r"(?:(?:my|our|mein\w*|unser\w*|a|an|the|another|other|that|ein\w*|der|die|das)\s+(?:\w+\s+)?(?:team[\s-]?mates?|colleagues?|"
          r"co-?workers?|team\s+lead\w*|boss|manager|supervisor|professor|advisor|friends?|classmates?|fellow\s+students?|"
          r"brother|sister|predecessor|interns?|team|company|department|kolleg\w+|chef\w*|betreuer\w*|teamleiter\w*|freund\w*|kommiliton\w+|"
          r"vorgänger\w*|mitarbeiter\w*|firma|abteilung)|he|she|they|someone|somebody|someone\s+else|jemand)")
_OTHERS = re.compile(rf"\b{_OTHER}\b", re.IGNORECASE)
# "built by the platform team" — not "reduced by 30%", "by hand", "by automating …"
_BY_OTHER = re.compile(r"\bby\s+(?!me\b|myself\b|us\b|hand\b|default\b|design\b|far\b|then\b|now\b|day\b|night\b|[\d~<>]|\w+ing\b|about\b|around\b|"
                       r"over\b|up\s+to\b|more\b|almost\b|nearly\b|roughly\b|half\b|a\s+(?:factor|third|quarter|half)\b|an?\s+order\b|means\b|"
                       r"the\s+(?:end|start|time|way)\b|step\b|two\b|three\b|one\b|mid\b|early\b|late\b|"
                       r"(?:january|february|march|april|may|june|july|august|september|october|november|december)\b)|"
                       rf"\b(?:von|durch)\s+{_OTHER}\b|\b(?:wurde|wurden|worden)\b.*\b(?:von|durch)\b(?!\s+(?:mir|uns)\b)|"
                       r"\b(?:von|durch)\b(?!\s+(?:mir|uns)\b).*\b(?:wurde|wurden|worden)\b", re.IGNORECASE)
# … and what others do WITH the candidate's work is no work of theirs on it: "a tool used by 50 people"
_USED_BY = re.compile(r"\b(?:used|adopted|read|visited|consumed|trusted|downloaded|viewed|accessed|requested|funded|sponsored|supervised|"
                      r"reviewed|approved|awarded|followed|supported|cited|attended|praised|selected|accepted|triggered|powered|orchestrated|"
                      r"scheduled|backed|driven|served|hosted|managed|monitored|genutzt|verwendet|benutzt)\s+"
                      r"(?:\w+\s+){0,2}$", re.IGNORECASE)
_NAME_FIRST = re.compile(r"^\W*(?!(?:I|We|Ich|Wir|My|Our|Mein\w*|Then|Also|Later|First|Finally|And|But|Additionally|Thesis|Project|Coursework)\b)"
                         r"([A-ZÄÖÜ][\w-]+)\s+([^\W\d_]+)")
_EMPHASIS = re.compile(r"^\W*(?:please\s+|bitte\s+|also\s+|then\s+|just\s+|you\s+(?:can|could|should)\s+)*(?:emphasi[sz]e|highlight|stress|"
                       r"underline|focus|feature|foreground|showcase|prioriti[sz]e|lead\s+with|play\s+up|bring\s+out|betone|"
                       r"betonen|hervorheben|hebe|fokus\w*|more\s+(?:on|about|of))\b", re.IGNORECASE)
# "add …" hands over a fact of the candidate's only when it says what was done (T126)
_ADD = re.compile(r"\b(?:add(?:ing)?|include|insert|hinzufügen|hinzuzufügen|ergänze\w*|ergänzen|füge|aufnehmen)\b"
                  r"(?!\s*:?\s*(?:(?:it|them|this|that\s+one|these|those|es|sie|das)\b\W*(?:$|to\b|in\b)|more\b|some\b|keywords?\b|about\b|"
                  r"mehr\b|stichw\w+|schlagw\w+|etwas\b))", re.IGNORECASE)
_ADD_ANY = re.compile(r"\b(?:add(?:ing)?|include|insert|hinzufügen|hinzuzufügen|ergänze\w*|ergänzen|füge|aufnehmen)\b", re.IGNORECASE)
_ADD_MINE = re.compile(r"^\W*(?:that\s+|dass\s+|:\s*)?(?:my|our|mein\w*|unser\w*)\b(?!\s+(?:cv|resume|résumé|lebenslauf|skills?|profile?|summary|"
                       r"application|bewerbung|kenntnisse|fähigkeiten)\b)", re.IGNORECASE)
# … and never when the sentence talks about what the posting asks for or what is missing: those are its words
_POSTING_TALK = re.compile(r"\b(?:missing|lacking|posting|job\s+(?:ad|offer|description)|advert\w*|asks?\s+for|asked\s+for|required?|requires|"
                           r"requirements?|wants?|needs?|(?<![-\w])learn(?![-\w])|looking\s+for|skills?|keywords?|buzzwords?|preferred|desired|demanded|listed|"
                           r"described|nice\s+to\s+have|gewünscht\w*|fehlend\w*|fehlen|fehlt|"
                           r"stellenanzeige|anzeige|ausschreibung|gefordert\w*|verlangt\w*|anforderung\w*|lernen|kenntnisse|fähigkeiten)\b", re.IGNORECASE)
# past forms that are no "-ed": the doing a CV is made of
_IRREGULAR = frozenset("""built led wrote written made ran run did done won taught gave given held took taken grew grown cut sold spoke
spoken kept brought drove driven got began begun chose chosen sent spent drew drawn set rebuilt rewrote rewritten oversaw overseen
undertook""".split())
# "-ed" words that are no doing ("I need", "I am interested", "I wanted", "I tried")
_NO_DOING = frozenset("""need needed speed feed seed indeed hundred interested excited motivated thrilled pleased delighted wanted wished
hoped planned intended wondered considered liked loved watched noticed supposed required expected allowed based called named advanced
skilled related detailed experienced asked seemed looked sounded attached mentioned exceed proceed red bed shed tried failed attempted
pretended believed assumed guessed imagined decided preferred listed demanded limited proposed advertised desired embed
offered promised dreamed agreed volunteered described suggested recommended""".split())
_BASE = (r"(?:use|work|build|develop|maintain|lead|run|manage|write|design|implement|test|automate|analy[sz]e|own|support|operate|deploy|"
         r"train|create)")
_PRESENT = (r"(?:us(?:e|ing)|work(?:ing)?|build(?:ing)?|develop(?:ing)?|maintain(?:ing)?|lead(?:ing)?|run(?:ning)?|manag(?:e|ing)|"
            r"writ(?:e|ing)|design(?:ing)?|implement(?:ing)?|test(?:ing)?|automat(?:e|ing)|analy[sz](?:e|ing)|own|support(?:ing)?|"
            r"operat(?:e|ing)|deploy(?:ing)?|train(?:ing)?|creat(?:e|ing)|nutze|verwende|arbeite|entwickle|baue|leite|betreue|schreibe|teste)")
# between the subject and its verb: auxiliaries and adverbs — nothing that changes what is said
_BETWEEN = (r"(?:(?:have|had|has|'ve|am|are|was|were|been|have\s+been|'ve\s+been|also|then|later|first|recently|already|successfully|"
            r"personally|both|just|currently|still|regularly|daily|mainly|mostly|initially|originally|not\s+only|not\s+just|derzeit|aktuell|"
            r"täglich|auch|bereits)\s+){0,3}")
_SUBJECT = r"\b(?:i|we)(?:\s+|(?='))"
_I_DID = re.compile(rf"{_SUBJECT}{_BETWEEN}([^\W\d_]+)", re.IGNORECASE)
_I_HAVE_BASE = re.compile(rf"{_SUBJECT}(?:have|had|'ve)\s+(?:also\s+|already\s+)?{_BASE}\b", re.IGNORECASE)        # the typo "I've build a …"
_I_M_DOING = re.compile(rf"\b(?:i['’]?m|we['’]?re|i['’]ve\s+been|we['’]ve\s+been)\s+(?:\w+\s+)?{_PRESENT}\b", re.IGNORECASE)
_I_DO_NOW = re.compile(rf"\b(?:i|we|ich|wir)\s+{_BETWEEN}{_PRESENT}\b", re.IGNORECASE)
_RESPONSIBLE = re.compile(r"\b(?:i|we)\s+(?:am|are|was|were)\s+(?:also\s+)?(?:responsible|in\s+charge)\b|"
                          r"\b(?:ich|wir)\s+(?:war|waren|bin|sind)\b.*\b(?:verantwortlich|zuständig)\b", re.IGNORECASE)
# what the candidate has or is: "I have experience with Docker", "I was the scrum master", "I am a tutor" (T127)
_I_HAVE = re.compile(rf"{_SUBJECT}(?:also\s+)?(?:have|had|'ve|got|gained|bring)\s+(?!(?:\w+\s+)?(?:little|limited|zero|hardly|barely|basic|insufficient|poor|to)\b)"
                     r"(?:\w+\s+){0,3}?(?:experience|knowledge|background|expertise|certificat\w+|degree)\b|"
                     r"\b(?:ich|wir)\s+(?:habe|haben|hatte|hatten)\s+(?!(?:\w+\s+)?(?:wenig|kaum|geringe)\b)(?:\w+\s+){0,3}?(?:erfahrung\w*|kenntnisse)\b",
                     re.IGNORECASE)
_I_AM = re.compile(r"\b(?:i\s+(?:am|was)|i['’]m|we\s+(?:are|were)|i\s+(?:have|had)\s+been|i['’]ve\s+been|i\s+(?:worked|served|acted|work|serve)\s+as|"
                   r"ich\s+(?:bin|war)|ich\s+(?:arbeite|arbeitete)\s+als)\s+(?:also\s+|currently\s+|derzeit\s+|aktuell\s+)?(?:a|an|the|ein|eine|der|die)\s+"
                   r"(?!(?:big|huge|great|real|true|total)?\s*(?:fan|beginner|newbie|novice|believer|bit|little|lot|aspiring|future|"
                   r"person|someone|anfänger\w*)\b)[^\W\d_]", re.IGNORECASE)
_I = re.compile(rf"\b{_ME}\b(?!\.e)", re.IGNORECASE)
_GERMAN_DONE = re.compile(r"\b(?:ge\w{2,}(?:t|en)|\w{3,}iert|(?:be|ver|ent|er|zer|über|unter|auf|ein|aus|um|an|ab|mit|vor)\w{3,}(?:t|en))\b", re.IGNORECASE)
_GERMAN_LINE = re.compile(r"\b(?:ge\w{2,}(?:t|en)|\w{3,}iert)\W*$", re.IGNORECASE)                 # "… Dashboard gebaut"
_GERMAN_HAVE = re.compile(r"\b(?:habe|haben|hab|hatte|hatten)\b", re.IGNORECASE)
_GERMAN_PAST = re.compile(r"\b(?:ich|wir)\s+(?!(?:soll|könn|müss|woll|möch|plan|hoff|dürf|hät|wür|wär)\w*\b)(?:\w{3,}ten?|schrieb\w*|hielt\w*|entwarf\w*|schuf\w*|übernahm\w*|gewann\w*|lief\w*|"
                          r"fand\w*|gab\w*|nahm\w*)\b", re.IGNORECASE)
_MY_PART = re.compile(r"\b(?:my|our|mein\w*)\s+(?:own\s+)?(?:part|role|task|tasks|job|responsibilit\w+|contribution|work|focus|aufgabe\w*|teil|"
                      r"rolle|beitrag|schwerpunkt)\b[^.;]*?\b(?:was|were|included|covered|war|waren|umfasste)\b", re.IGNORECASE)
_LEAD_IN = re.compile(r"^\W*(?:(?:and|und|but|aber|that|also|then|later|first|there|dass|dann|auch|zuerst|additionally|furthermore)\s+)*", re.IGNORECASE)
# the label of a bank-style line: "Thesis: extended …", "My bachelor thesis: benchmarked …", "At CarOnSale: built …"
_LABEL = re.compile(r"^(?:(?:in\s+|for\s+|during\s+|für\s+|in\s+)?(?:my|our|the|mein\w*|unser\w*)\s+)?(?:(?:bachelor|master|b\.?sc\.?|m\.?sc\.?|study|side|"
                    r"university|uni|team|group|final|capstone|semester|private|personal|student)(?:['’]?s)?[\s-]+)?(?:thesis|projects?|coursework|"
                    r"course|work|job|internship|role|tasks?|part|hackathon|seminar|bachelorarbeit|masterarbeit|abschlussarbeit|projekt|"
                    r"praktikum|arbeit|studium|studies)\s*:\s*|^(?:at|bei)\s+[A-ZÄÖÜ][\w&.-]*(?:\s+[A-ZÄÖÜ][\w&.-]*)?\s*:\s*", re.IGNORECASE)
# an instruction: its verb first, nobody who did it ("Build something small with Spark …" — an idea's sentence). Words
# that are as often a noun ("Test pipeline …") only before a word that makes them the verb.
_IMPERATIVE = re.compile(r"^\W*(?:(?:please|then|first|next|also|finally|just|now|bitte|dann|zuerst)\s+)*(?:(?:build|create|make|use(?!\s+cases?\b)|write|"
                         r"implement|develop|deploy|train|try|learn|take|pick|publish|compare|evaluate|collect|connect|scrape|ingest|"
                         r"validate|visuali[sz]e|analy[sz]e|automate|fetch|download|finish|ship|explore|reproduce|extend|combine|choose|find|"
                         r"get|grab|simulate|generate|expose|wrap|orchestrate|containeri[sz]e|dockeri[sz]e|baue|erstelle|nutze|verwende|"
                         r"schreibe|implementiere|entwickle|trainiere|lerne)(?![-\w])|"
                         r"(?:test|design|document|store|demo|monitor|record|track|run|host|package|share|load|read|show|measure|schedule|"
                         r"transform|extract|clean|practice|prototype|push|put|keep|model|plot|query|report|benchmark|log|serve|teste)\s+"
                         r"(?:a|an|the|some|something|it|them|this|that|your|one|two|three|quickly|how|what|whether|ein\w*|den|das|die)\b)", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_NOT_BEFORE = re.compile(r"\b(?:not\s+before|no\s+earlier\s+than|nicht\s+vor|frühestens)\b", re.IGNORECASE)


def _done(word: str) -> bool:
    """Is `word` a past form of doing ("extended", "built", a typo like "exteneded")?"""
    low = word.casefold()
    return low in _IRREGULAR or (len(low) >= 4 and low.endswith("ed") and low not in _NO_DOING
                                 and not (low.startswith("un") and low[2:] not in ("ited", "ified"))) 


def _by_other(part: str) -> bool:
    """"built by the platform team" — but not what others do with the candidate's work ("a tool used by 50 people")."""
    return any(not _USED_BY.search(part[:by.start()] + " ") for by in _BY_OTHER.finditer(part))


def _other_did(part: str) -> bool:
    """Does the part tell what somebody else did? "my teammate built", "Tom built", "built by the platform team",
    "our vendor built the pipeline", "Tom hat das Dashboard gebaut"."""
    if _by_other(part) or _THIRD_DID.search(part):
        return True
    if _GERMAN_THIRD.search(part) and not re.search(r"\bich\b", part, re.IGNORECASE):
        return True
    for other in _OTHERS.finditer(part):
        before = part[:other.start()].rstrip().casefold()
        if before.endswith((" for", " with", " to", " für", " mit", " an", " by", " von")) or re.match(r"\s+(?:and|und|&)\s+(?:i|me|ich|we|wir)\b", part[other.end():], re.IGNORECASE):
            continue                                        # "for my team", "my teammate and I"
        after = _WORD.findall(part[other.end():])[:3]
        if any(_done(w) or w.casefold() in ("has", "have", "had", "did", "does", "is", "was", "hat", "haben", "hatte") for w in after):
            return True
    name = _NAME_FIRST.match(part)                          # "Tom built data pipelines" — not "Pipeline built with Airflow"
    return bool(name and _done(name.group(2)) and not _done(name.group(1))
                and not re.match(rf"\s+{_AFTER_PARTICIPLE}\b", part[name.end():], re.IGNORECASE))


def _i_did(part: str) -> bool:
    """First person with its verb: a past form of doing right after the subject (auxiliaries and adverbs between),
    a present form of the short list, German perfect / simple past, "I was responsible for", "I have experience
    with", "I was the …"."""
    if any(_done(m.group(1)) for m in _I_DID.finditer(part)) or _I_HAVE_BASE.search(part):
        return True
    if _I_DO_NOW.search(part) or _I_M_DOING.search(part) or _RESPONSIBLE.search(part) or _GERMAN_PAST.search(part):
        return True
    if _I_HAVE.search(part) or _I_AM.search(part):
        return True
    return bool(re.search(r"\b(?:ich|wir)\b", part, re.IGNORECASE) and _GERMAN_HAVE.search(part) and _GERMAN_DONE.search(part))


def _add_states(part: str) -> bool:
    """Does the "add …" of `part` say what was done? A thing with its doing ("a pipeline to test …", "a dashboard built
    with Grafana") or something of the candidate's ("my dashboard") — not a tool ("add Spark, Airflow", "add Kafka for
    testing", "add Spark as listed")."""
    rest = part[_ADD.search(part).end():]
    if _ADD_MINE.match(rest):
        return True
    words = _WORD.findall(rest)
    made = any(_done(w) and re.search(rf"(?<!\bas\s){re.escape(w)}\s+{_AFTER_PARTICIPLE}\b", rest, re.IGNORECASE) for w in words) \
        or any(_done(w) for w in words[-1:]) or bool(_I.search(rest) and any(_done(w) for w in words))
    thing = re.match(r"\W*(?:an?|the|ein\w*|eine?n?)\s+[a-zäöü]", rest)            # "an end to end pipeline to test …"
    return made or bool(thing and re.search(rf"\b(?:to|for|zum|zur)\s+{_PRESENT}\b", rest, re.IGNORECASE)) \
        or bool(_GERMAN_LINE.search(rest) and thing)


def _states(part: str, wishes: bool = False, *, asked: bool = False, after_other: bool = False) -> bool | None:
    """True: the part states something the candidate did; False: it states nothing; None: it continues the part
    before. `wishes`: a wish is not "nothing" (a letter's comment: "I would like to start on 1 March"), and an
    instruction is read as before ("write that I can start on …"). `asked`: the sentence talks about what the posting
    asks for — only a first-person statement counts in it. `after_other`: a part before it told of somebody else's
    work — a line without a subject continues that."""
    dated = wishes and re.search(r"\d", part)               # a letter's wish with a date or hours in it: "start on 1 March"
    wish = _WISH.search(part)
    if wish:
        that = _THAT_I.search(part, wish.end())             # "I want you to add that I built …": what follows "that"
        if that:
            return _states(part[that.end():], wishes, asked=asked)
        if not dated:
            return False
    if _NOT_DONE.search(part) or _other_did(part):
        return False
    if not dated and _PLAN_LABEL.search(part):              # "My idea: I built a bot …" — only a statement after the label counts
        part = _PLAN_LABEL.sub("", part)
        if not (_i_did(part) or _MY_PART.search(part)) or _MODAL_ONLY.search(part):
            return False
    if not dated and _MODAL_ONLY.search(part):              # must / have to / would / "suppose I built": nobody has done it
        return False
    if _i_did(part) or _MY_PART.search(part):
        return True                                         # "I built a to-do app in one day": a word of a plan in a statement
    if (_PLAN.search(part) and not dated) or _EMPHASIS.search(part):
        return False
    if _ADD.search(part) and (wishes or (_add_states(part) and not asked)):
        return True                                         # a letter's "add that I can start on 1 March" is read as before
    if not wishes and (_ADD_ANY.search(part) or _IMPERATIVE.search(part)):
        return False
    rest = _LABEL.sub("", _LEAD_IN.sub("", part))
    first = _WORD.findall(rest)[:1]
    if not after_other and not asked and ((first and _done(first[0]) and not _by_other(" ".join(rest.split()[:4])))
                                          or (_GERMAN_LINE.search(part) and not _I.search(part))):
        return True
    return None


def _denies(part: str) -> bool:
    return bool(_DENIES.search(_NO_DENIAL.sub(" ", part)))


def _unmade(part: str) -> bool:
    """Does the part say the thing is not made (yet) or only planned — without a subject of its own, so of what stands
    around it? "(not started yet)", "planned for January", "(idea)"."""
    part = _NO_DENIAL.sub(" ", part)
    if _ONLY_PLAN.match(part):
        return True
    found = _UNMADE.search(part) or _PLAN_OF.search(part)
    return bool(found) and all(w.casefold() in _NO_SUBJECT for w in _WORD.findall(part[:found.start()]))


def _german_perfect(sentence: str) -> bool:
    """"Ich habe Python, SQL und Docker verwendet": the verb is the last word, the list before it is one part."""
    last = _WORD.findall(sentence)[-1:]
    return bool(last and _GERMAN_DONE.fullmatch(last[0]) and _GERMAN_HAVE.search(sentence) and re.search(r"\b(?:ich|wir)\b", sentence, re.IGNORECASE))


def _stated_of(sentence: str, default: bool, wishes: bool) -> list[str] | None:
    """The stating stretches of one sentence: its parts, each joined to the next while both state something. After
    a part that denies, nothing of the sentence states anything any more. None: the sentence says that the thing is
    not made, from its first word on — that is said of the sentence before it as well."""
    if _HYPOTHETICAL.search(sentence) and not wishes:      # "write it as though I led a team": no claim at all
        return []
    pieces = (_PART_GERMAN if _german_perfect(sentence) else _PART).split(sentence)
    parts = pieces[::2]
    unmade = [i for i, part in enumerate(parts) if _unmade(part)]
    if unmade:
        found = _UNMADE.search(_NO_DENIAL.sub(" ", sentence)) or _PLAN_OF.search(sentence)
        alone = found is None or not [w for w in _WORD.findall(sentence[found.end():]) if w.casefold() not in _NO_SUBJECT and len(w) > 2]
        return None if alone and not any(p.strip() for p in parts[:unmade[0]]) else []
    asked = bool(_POSTING_TALK.search(sentence))
    if asked and not wishes:
        default = False                                     # "the posting asks for Spark, Airflow and dbt": its words, not theirs
    if default and not wishes and (_MODAL_ONLY.search(sentence) or _PLAN.search(sentence)) and not any(_i_did(p) for p in parts):
        default = False                                     # "The pipeline will use Spark and Kafka": the description of a plan
    out, run, state, denied, other = [], "", default, False, False
    for i in range(0, len(pieces), 2):
        part, glue = pieces[i], pieces[i - 1] if i else ""
        if _denies(part):
            denied = True
        verdict = False if denied else _states(part, wishes, asked=asked, after_other=other) if part.strip() else None
        other = other or _other_did(part)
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
    tried, almost done or hypothetical, nobody else's work, no request to emphasise, to remove or to add keywords.
    A text that is about the candidate's own work by its place — "You said" of the Projects panel, the comment of a
    cover letter (`own_text` True): everything but those and an instruction ("Build something small …"). `wishes` (the
    letter and the answers): a wish that names a number counts — there a start date is said as one ("I would like to
    start on 1 March"), and "not before 1 March" denies nothing."""
    out: list[list[str]] = []
    for text in said:
        first = len(out)                                    # "Not built yet." takes back the sentence before — of this text
        planning = False                                    # after "TODO:" / "Idea: …" a description is the plan's — until the text ends
        for line in (text or "").splitlines():
            if _KEYWORD_LINE.match(line):
                continue
            line = _ABBREVIATION.sub(r"\1", line.replace("’", "'").replace("‘", "'"))
            for clause in re.split(r"(?<=[.;!?])\s+", line):
                kept = _WITHOUT.sub("", clause)
                if wishes:
                    kept = _NOT_BEFORE.sub("from", kept)
                strict = False
                if kept.strip().endswith("?"):              # "I created a dashboard at Flavity, could you add it?"
                    asks = _ASKS.search(kept)
                    kept, strict = (kept[:asks.start()].rstrip(" ,;:-–—") if asks else ""), True
                if not kept.strip() or _QUESTION.search(kept.strip()):
                    continue
                found = _stated_of(kept, own_text and not strict and not planning, wishes)
                planning = planning or (bool(_PLAN_LABEL.search(kept)) and not wishes)
                if found is None:
                    del out[max(first, len(out) - 1):]
                else:
                    out.append(found)
    return [run for sentence in out for run in sentence]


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
    else they did to it? "My part was the rules", "I built the rules" and "add a pipeline to test …" do; "I reviewed
    the rules" and "I maintain the pipeline" (another action) and a text that tells of somebody else's work do not.
    "Worked" needs only a statement ("I have experience with Docker", "I use SAP every day")."""
    low = raw.casefold()
    if low not in NEUTRAL_VERBS:
        return False
    theirs = stated(said)
    if not theirs or any(_OTHERS.search(text or "") or _by_other(text or "") for text in said):
        return False
    words = [w.casefold() for clause in theirs for w in _WORD.findall(clause)]
    did = {w for w in words if _done(w)}
    if did:
        return did <= NEUTRAL_VERBS
    return low == "worked" or any(w in NEUTRAL_VERBS for w in words) or any(_MY_PART.search(c) or _ADD.search(c) for c in theirs)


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
    theirs = _stems(" ".join(said)) | {w.casefold() for w in re.findall(r"[^\W\d_]+", " ".join(said)) if shouted(w)}     # "GE"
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
        again = _said_before(text, proposal.entry_id, profile, accepted)
        if again:                             # T129: the fact of an earlier comment, said again — one fact, one "Add to bank"
            ids[proposal.id] = again
            continue
        reason = refusal(text, proposal.entry_id, profile, said)
        if reason is not None:
            refused.append((proposal.model_copy(update={"text": text}), reason))
            continue
        ids[proposal.id] = real_id
        accepted.append(CommentBullet(bullet_id=real_id, entry_id=proposal.entry_id, text=text))
    return ids, accepted, refused
