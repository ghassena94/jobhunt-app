"""CV draft — the structured content the AI returns (never LaTeX). Field limits are enforced in
code (`normalise`), not in the JSON schema."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class BulletDraft(BaseModel):
    source_id: str          # the Bank bullet this text is a (re)wording of
    text: str               # rich text
    priority: int           # 1 = must keep … 5 = drop first


class EntryDraft(BaseModel):
    entry_id: str
    bullets: list[BulletDraft]


class SkillGroupDraft(BaseModel):
    group_id: str
    items: list[str]


class CvDraft(BaseModel):
    language: Literal["en", "de"]
    summary: str
    entries: list[EntryDraft]
    skills: list[SkillGroupDraft]
    rationale: str
