"""The shape of an imported CV — what the AI proposes, the outline of a known class, and what the user edits
before it is written. Plain text throughout (`**bold**` is allowed and kept)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LINE = 400
BULLET = 1200


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ImportedEntry(_Strict):
    """One degree, job or project. The four header facts are printed as the CV prints them:
    `title` left, `dates` right, `subtitle` under the title (employer, or the degree), `place` under the dates."""

    title: str = Field(max_length=LINE)
    dates: str = Field(default="", max_length=LINE)
    subtitle: str = Field(default="", max_length=LINE)
    place: str = Field(default="", max_length=LINE)
    bullets: list[str] = Field(default_factory=list, max_length=40)


class ImportedSection(_Strict):
    kind: Literal["education", "work", "projects"]
    title: str = Field(max_length=LINE)
    entries: list[ImportedEntry] = Field(default_factory=list, max_length=40)


class ImportedSkills(_Strict):
    label: str = Field(max_length=LINE)
    items: list[str] = Field(default_factory=list, max_length=80)


class ImportProposal(_Strict):
    name: str = Field(max_length=LINE)
    contact: list[str] = Field(default_factory=list, max_length=12)      # one item each: address, phone, e-mail, a link
    summary: str = Field(default="", max_length=3000)
    sections: list[ImportedSection] = Field(default_factory=list, max_length=12)
    skills_title: str = Field(default="Skills", max_length=LINE)
    skills: list[ImportedSkills] = Field(default_factory=list, max_length=20)

    def texts(self) -> list[tuple[str, str]]:
        """Every string of the proposal with where it stands — `(path, text)` — for the check and the UI."""
        out = [("name", self.name)] + [(f"contact.{i}", c) for i, c in enumerate(self.contact)] + [("summary", self.summary)]
        for s, section in enumerate(self.sections):
            out.append((f"sections.{s}.title", section.title))
            for e, entry in enumerate(section.entries):
                at = f"sections.{s}.entries.{e}"
                out += [(f"{at}.title", entry.title), (f"{at}.dates", entry.dates), (f"{at}.subtitle", entry.subtitle),
                        (f"{at}.place", entry.place)]
                out += [(f"{at}.bullets.{b}", bullet) for b, bullet in enumerate(entry.bullets)]
        out.append(("skills_title", self.skills_title))
        for g, group in enumerate(self.skills):
            out.append((f"skills.{g}.label", group.label))
            out += [(f"skills.{g}.items.{i}", item) for i, item in enumerate(group.items)]
        return [(path, text) for path, text in out if text.strip()]
