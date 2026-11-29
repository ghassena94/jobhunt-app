"""FakeProvider — the deterministic adapter for tests, the smoke script and offline demos."""
from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable

from . import AIRefused, AIRequest, AIResult, ProviderStatus

INVENTED = "Increased revenue by 300% using Rust at Globex"
WIDE_WORD = "x" * 130


def _between(text: str, tag: str) -> str | None:
    m = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.DOTALL)
    return m.group(1).strip() if m else None


def _json_between(text: str, tag: str) -> Any:
    body = _between(text, tag)
    try:
        return json.loads(body) if body else None
    except json.JSONDecodeError:
        return None


def _sample(schema: dict) -> Any:
    """The smallest value that is valid for a strict schema."""
    if "enum" in schema:
        return schema["enum"][0]
    if "anyOf" in schema:
        return _sample(schema["anyOf"][0])
    kind = schema.get("type")
    if kind == "object":
        return {name: _sample(sub) for name, sub in schema.get("properties", {}).items()}
    if kind == "array":
        return []
    return {"string": "fake", "integer": 1, "number": 1, "boolean": True, "null": None}.get(kind, "fake")


class FakeProvider:
    """`responses`: a callable(req) → dict, a dict task → response(s), or a list consumed in order.
    A response is a dict (the answer) or an exception (raised). When nothing is scripted — or the
    script has run out — the default behaviour applies:

    - `cv_draft`: the JSON between <base_draft> and </base_draft> of the user prompt, unchanged.
      Directives inside <comment>: `[fake:invent]` adds a false bullet, `[fake:long]` adds every
      Bank alternative (forces Tighten), `[fake:wide]` puts a 130-letter word into the first work
      bullet (a line past the margin, T52), `[fake:refuse]` raises AIRefused; the word
      "German" / "deutsch" (or <language>de</language>) sets the draft's language to "de".
    - `cv_repair`: the JSON between <draft> and </draft>, unchanged.
    - `cv_rationale`: a fixed sentence.
    - any other task: a small object valid for the request's schema.
    """

    name = "fake"
    model = "fake-1"

    def __init__(self, responses: Callable[[AIRequest], dict] | dict | list | None = None):
        self.responses = responses
        self.requests: list[AIRequest] = []

    def check(self) -> ProviderStatus:
        return ProviderStatus(True, "Fake provider (no AI is called)")

    def complete_json(self, req: AIRequest) -> AIResult:
        self.requests.append(req)
        answer = self._scripted(req)
        if answer is None:
            answer = self._default(req)
        if isinstance(answer, BaseException):
            raise answer
        return AIResult(data=copy.deepcopy(answer), model=self.model)

    def _scripted(self, req: AIRequest) -> Any:
        script = self.responses
        if callable(script):
            return script(req)
        if isinstance(script, dict):
            script = script.get(req.task)
            if callable(script):
                return script(req)
            if not isinstance(script, list):
                return script
        if isinstance(script, list) and script:
            return script.pop(0)
        return None

    def _default(self, req: AIRequest) -> Any:
        if req.task == "cv_repair":
            return _json_between(req.user, "draft") or _sample(req.schema)
        if req.task == "fit_analysis":
            return self._fit_analysis(req)
        if req.task == "cover_letter":
            return self._cover_letter(req)
        if req.task == "interview_prep":
            return self._interview_prep(req)
        if req.task == "follow_up":
            return self._follow_up(req)
        if req.task == "form_answers":
            return self._form_answers(req)
        if req.task == "linkedin_kit":
            return self._linkedin_kit(req)
        if req.task == "cv_rationale":
            return {"rationale": "fake (written after the CV was final)"}
        if req.task == "cv_import":
            return self._cv_import(req)
        if req.task != "cv_draft":
            return _sample(req.schema)
        draft = _json_between(req.user, "base_draft")
        if draft is None:
            return _sample(req.schema)
        draft["rationale"] = "fake"
        comment = _between(req.user, "comment") or ""
        if "[fake:refuse]" in comment:
            return AIRefused(category="fake", explanation="the fake provider was told to refuse")
        asked = _between(req.user, "language") or "auto"
        if asked == "de" or (asked == "auto" and re.search(r"\b(german|deutsch)", comment, re.IGNORECASE)):
            draft["language"] = "de"          # the texts stay English: the fake does not translate
        bank = _json_between(req.system, "bank") or {"entries": []}
        unused = self._unused_bank_bullets(draft, bank)
        if "[fake:invent]" in comment:
            entry = next((e for e in draft["entries"] if e["entry_id"].startswith("work-")),
                         draft["entries"][0] if draft["entries"] else None)
            if entry is not None:
                free = unused.get(entry["entry_id"], [])
                source = free.pop(0)["id"] if free else "invented#000000"
                entry["bullets"].append({"source_id": source, "text": INVENTED, "priority": 2})
        if "[fake:wide]" in comment:              # one word no line can hold: sticks out of the right margin (T52)
            entry = next((e for e in draft["entries"] if e["entry_id"].startswith("work-") and e["bullets"]), None)
            if entry is not None:
                entry["bullets"][0]["text"] = entry["bullets"][0]["text"].rstrip(".") + " " + WIDE_WORD + "."
        if "[fake:long]" in comment:
            for entry in draft["entries"]:
                for bullet in unused.get(entry["entry_id"], []):
                    if bullet.get("alternative"):
                        entry["bullets"].append({"source_id": bullet["id"], "text": bullet["text"], "priority": 5})
        return draft

    @staticmethod
    def _cv_import(req: AIRequest) -> dict:
        """The CV between <cv> and </cv>, line by line, into the shape of an import — no word changed: the first
        line is the name, lines with "@" or a phone number are contact, "## Title" opens a section, "- " is a
        bullet, any other line of an entry section opens an entry ("Title | dates | second line | place" or a line
        and the one after it), "Label: a, b" is a skill group. `[fake:invent]` anywhere in the CV adds a skill and
        a number the CV does not have."""
        text = _between(req.user, "cv") or ""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        out = {"name": lines[0].lstrip("# ") if lines else "", "contact": [], "summary": "", "sections": [],
               "skills_title": "Skills", "skills": []}
        kind, section, entry = "head", None, None
        for line in lines[1:]:
            if line.startswith("#"):
                title = line.lstrip("# ").strip()
                low = title.casefold()
                kind = ("summary" if re.search(r"summary|profile|profil|about|objective", low)
                        else "skills" if re.search(r"skill|kenntnisse|language|sprachen|tools", low)
                        else "education" if re.search(r"education|ausbildung|studium", low)
                        else "work" if re.search(r"experience|employment|work|beruf", low) else "projects")
                section = entry = None
                if kind == "skills":
                    out["skills_title"] = title
                elif kind != "summary":
                    section = {"kind": kind, "title": title, "entries": []}
                    out["sections"].append(section)
            elif kind == "head":
                parts = [p.strip() for p in re.split(r"\s[·|•◇]\s|\t|,\s(?=\S+@)", line) if p.strip()]
                out["contact"] += [re.sub(r"^.*\((\S+@\S+)\)$", r"\1", p) for p in parts]
            elif kind == "summary":
                out["summary"] = (out["summary"] + " " + line).strip()
            elif kind == "skills":
                label, colon, items = line.lstrip("- ").partition(":")
                out["skills"].append({"label": label.strip() if colon else out["skills_title"],
                                      "items": [i.strip() for i in (items if colon else label).split(",") if i.strip()]})
            elif line.startswith("- ") and entry is not None:
                entry["bullets"].append(line[2:].strip())
            elif section is not None:
                parts = [p.strip() for p in re.split(r"\s\|\s|\t|\s{2,}", line) if p.strip()]
                if entry is not None and not entry["bullets"] and not entry["subtitle"] and len(parts) <= 2 and "|" not in line:
                    entry["subtitle"], entry["place"] = parts[0], parts[1] if len(parts) > 1 else ""
                else:
                    entry = {"title": parts[0], "dates": parts[1] if len(parts) > 1 else "",
                             "subtitle": parts[2] if len(parts) > 2 else "", "place": parts[3] if len(parts) > 3 else "",
                             "bullets": parts[4:]}
                    section["entries"].append(entry)
        if "[fake:invent]" in text:
            out["skills"].append({"label": "Programming", "items": ["Rust"]})
            first = next((e for s in out["sections"] for e in s["entries"]), None)
            if first is not None:
                first["bullets"].append("Increased revenue by 300%.")
        return out

    @staticmethod
    def _cover_letter(req: AIRequest) -> dict:
        """A plain letter from the job fields and the first bullet of the first two work entries.
        `[fake:invent]` in the comment adds a false sentence."""
        job = dict(line.split(": ", 1) for line in (_between(req.user, "job") or "").splitlines() if ": " in line)
        bank = _json_between(req.system, "bank") or {"entries": []}
        name = _between(req.user, "candidate") or ""
        german = (_between(req.user, "language") or "auto") == "de"
        work = [e for e in bank.get("entries", []) if e.get("section") == "work" and e.get("bullets")][:2]
        done = [f"{'Bei' if german else 'At'} {e['organisation']}: {e['bullets'][0]['text'].replace('**', '')}" for e in work]
        if "[fake:invent]" in (_between(req.user, "comment") or ""):
            done.append(INVENTED + ".")
        title, company = job.get("title", "the position"), job.get("company", "your company")
        if german:
            return {"language": "de", "greeting": "Sehr geehrte Damen und Herren,",
                    "paragraphs": [f"ich bewerbe mich auf die Stelle {title} bei {company}.", " ".join(done),
                                   "Diese Erfahrung möchte ich in Ihr Team einbringen. Über ein Gespräch freue ich mich."],
                    "closing": f"Mit freundlichen Grüßen\n{name}"}
        return {"language": "en", "greeting": "Dear Hiring Team,",
                "paragraphs": [f"I am applying for the {title} position at {company}.", " ".join(done),
                               "I would like to bring this experience to your team. I am happy to tell you more in an interview."],
                "closing": f"Kind regards,\n{name}"}

    @staticmethod
    def _linkedin_kit(req: AIRequest) -> dict:
        """A kit made of the Bank's own sentences: the first summary as the About text, the first two bullets
        of every work and project entry as its role text, the skills list backwards. `[fake:invent]` in
        <focus> adds a false sentence to the About text, a bullet of another employer to the first role and
        a role the Bank does not have."""
        bank = _json_between(req.system, "bank") or {"entries": []}
        plain = lambda text: text.replace("**", "")
        entries = [e for e in bank.get("entries", []) if e.get("section") in ("work", "projects") and e.get("bullets")]
        work = [e for e in entries if e["section"] == "work"]
        summary = plain((bank.get("summaries") or [{"text": ""}])[0]["text"])
        headline = " · ".join([f"{work[0]['title']} @ {work[0]['organisation']}"] if work else []) or "Student"
        about = [summary] + [" ".join(f"At {e['organisation']}: {plain(e['bullets'][0]['text'])}" for e in work[:2])]
        roles = [{"entry_id": e["id"], "text": " ".join(plain(b["text"]) for b in e["bullets"][:2])} for e in entries]
        skills = [item for g in bank.get("skill_groups", []) if g.get("id") != "languages" for item in g.get("items", [])][::-1][:15]
        if "[fake:invent]" in (_between(req.user, "focus") or ""):
            about[-1] += f" {INVENTED}."
            if len(work) > 1 and roles:
                roles[0]["text"] += " " + plain(work[1]["bullets"][0]["text"])
            roles.append({"entry_id": "work-cto-globex", "text": "Led engineering."})
            skills.insert(0, "Rust")
        return {"language": "de" if (_between(req.user, "language") or "en") == "de" else "en", "headline": headline,
                "about": [p for p in about if p], "roles": roles, "skills": skills}

    @staticmethod
    def _form_answers(req: AIRequest) -> dict:
        """One answer per question in <questions>: a bullet of the Bank's work entries, in turn.
        A question about the start or the hours is answered from <my_facts> when that fact is stated
        (T34). `[fake:invent]` in the comment adds a false sentence to the first answer, `[fake:skill]`
        one that presents a skill of the Bank's skills list as project experience (T35)."""
        bank = _json_between(req.system, "bank") or {"entries": []}
        asked = [line for line in (_between(req.user, "questions") or "").splitlines() if line.strip()]
        bullets = [f"At {e['organisation']}: {b['text'].replace('**', '')}" for e in bank.get("entries", [])
                   if e.get("section") == "work" for b in e.get("bullets", [])[:2]] or ["I work carefully."]
        answers = [bullets[i % len(bullets)] for i in range(len(asked))]
        facts = dict(line.split(": ", 1) for line in (_between(req.user, "my_facts") or "").splitlines() if ": " in line)
        for i, question in enumerate(asked):
            low = question.casefold()
            if "Earliest start" in facts and re.search(r"\bstart|anfangen|beginnen", low):
                answers[i] = f"I can start on {facts['Earliest start']}."
            elif "Hours per week" in facts and re.search(r"\bhours\b|stunden", low):
                answers[i] = f"I can work {facts['Hours per week']} hours per week."
        comment = _between(req.user, "comment") or ""
        if answers and "[fake:skill]" in comment:
            skills = [item for g in bank.get("skill_groups", []) if g.get("id") != "languages" for item in g.get("items", [])]
            answers[-1] += f" I used {skills[len(skills) // 3] if skills else 'it'} in several projects."
        if answers and "[fake:invent]" in comment:
            answers[0] += f" {INVENTED}."
        return {"language": "de" if (_between(req.user, "language") or "auto") == "de" else "en", "answers": answers}

    @staticmethod
    def _follow_up(req: AIRequest) -> dict:
        """A plain follow-up from the job fields and the day of the application."""
        job = dict(line.split(": ", 1) for line in (_between(req.user, "job") or "").splitlines() if ": " in line)
        name, day = _between(req.user, "candidate") or "", _between(req.user, "applied_on") or ""
        title, company = job.get("title", "the position"), job.get("company", "your company")
        if (_between(req.user, "language") or "auto") == "de":
            return {"language": "de", "subject": f"Bewerbung als {title} — Nachfrage", "greeting": "Sehr geehrte Damen und Herren,",
                    "paragraphs": [f"am {day} habe ich mich bei {company} als {title} beworben und möchte höflich nachfragen, "
                                   "ob es Neuigkeiten gibt.", "Ich habe weiterhin großes Interesse an der Stelle."],
                    "closing": f"Mit freundlichen Grüßen\n{name}"}
        return {"language": "en", "subject": f"Application as {title} — follow-up", "greeting": "Dear Hiring Team,",
                "paragraphs": [f"I applied for the {title} position at {company} on {day} and wanted to ask whether there "
                               "is any news.", "I am still very interested and happy to send anything you need."],
                "closing": f"Kind regards,\n{name}"}

    @classmethod
    def _interview_prep(cls, req: AIRequest) -> dict:
        """One question per work and project entry, linked to its first bullet; the gaps are the
        well-known technologies of the posting that the Bank does not have. `[fake:claim]` in the posting
        puts two numbers the Bank does not state into the first talking points."""
        bank = _json_between(req.system, "bank") or {"entries": []}
        job = dict(line.split(": ", 1) for line in (_between(req.user, "job") or "").splitlines() if ": " in line)
        questions = [{"question": f"Tell us about your work on {e['title']}"
                                  + (f" at {e['organisation']}" if e.get("organisation") else "") + ".",
                      "why": "They want a concrete example of how you work.",
                      "bullet_ids": [b["id"] for b in e["bullets"][:2]],
                      "talking_points": "Situation, what you did yourself, the result — in a few sentences."}
                     for e in bank.get("entries", []) if e.get("section") in ("work", "projects") and e.get("bullets")]
        gaps = cls._fit_analysis(req)["gaps"]
        if "[fake:claim]" in (_between(req.user, "posting") or "") and questions:      # T66: something the Bank does not state
            questions[0]["talking_points"] += " Say that you cut handling time by 73% across 4000 tickets."
        return {"questions": questions[:6],
                "questions_to_ask": [f"What would my first project at {job.get('company', 'your company')} be?",
                                     "How many hours per week do working students usually work in the team?",
                                     "Who would I work with day to day?"],
                "gaps": [{"topic": g, "how_to_prepare": f"Your bank does not show {g}. Read the basics and name the "
                                                         "closest thing you have done."} for g in gaps]}

    @staticmethod
    def _fit_analysis(req: AIRequest) -> dict:
        """A plausible analysis without a model: keywords are the Bank's skills and well-known
        technology names found in the posting — plus what a line "Stichworte: …" / "Keywords: …" of the
        posting lists (T53: German word forms); the score is the share the Bank has."""
        from ..cv.guard import KNOWN_TECH
        from ..posting import working_student_check
        from ..words import tokens
        posting = _between(req.user, "posting") or ""
        bank = _json_between(req.system, "bank") or {}
        words = {t.casefold() for t in tokens(posting)}
        skills = [item for group in bank.get("skill_groups", []) for item in group.get("items", [])
                  if group.get("id") != "languages"]
        matched = [s for s in skills if all(t.casefold() in words for t in tokens(s))]
        known = {t.casefold() for s in matched for t in tokens(s)}
        gaps = list(dict.fromkeys(t for t in tokens(posting) if t.casefold() in KNOWN_TECH and t.casefold() not in known
                                  and not any(t.casefold() == s.casefold() for s in skills)))
        named = re.search(r"^(?:Stichworte|Keywords):\s*(.+)$", posting, re.MULTILINE)      # the posting's own list, as written
        extra = [k.strip() for k in named.group(1).split(",") if k.strip()] if named else []
        check = working_student_check(posting)
        total = len(matched) + len(gaps)
        return {"working_student": "yes" if check.ok and "student" in posting.casefold() else "no" if not check.ok else "unclear",
                "working_student_evidence": posting[:80], "hours_per_week": (check.hours or "").replace(" h/week", ""),
                "languages_required": [], "must_have": matched + gaps, "nice_to_have": [],
                "keywords": matched + gaps + [k for k in extra if k not in matched + gaps], "matched": matched, "gaps": gaps,
                "score": round(100 * len(matched) / total) if total else 50,
                "category_suggestion": "technical", "red_flags": list(check.reasons),
                "summary": f"Fake analysis: your bank has {len(matched)} of the {total} keywords found in the posting."}

    @staticmethod
    def _unused_bank_bullets(draft: dict, bank: dict) -> dict[str, list[dict]]:
        used = {b["source_id"] for e in draft["entries"] for b in e["bullets"]}
        return {e["id"]: [b for b in e.get("bullets", []) if b["id"] not in used] for e in bank.get("entries", [])}
