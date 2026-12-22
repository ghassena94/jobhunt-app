"""tracker.md of the CV repo: its table, read and written line by line. Pure text, no I/O."""
from __future__ import annotations

import re

from .keys import norm

TRACKER_COLUMNS = ("date", "company", "role", "category", "folder", "status", "next_step")
TRACKER_HEADER = """# Applications Tracker

Status: `to-apply` · `applied` · `interview` · `offer` · `rejected` · `ghosted`

Category: `technical` · `hybrid` · `business`

| Date | Company | Role | Category | Folder | Status | Next step |
|------|---------|------|----------|--------|--------|-----------|
"""
_TABLE_RULE = re.compile(r"^\|\s*:?-{3,}")
_TRACKER_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def tracker_cell(text: object) -> str:
    """A value as one table cell: no pipes, no line breaks."""
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()


def tracker_line(row: dict[str, str]) -> str:
    return "|" + "".join(f" {tracker_cell(row.get(c))} |" if tracker_cell(row.get(c)) else " |" for c in TRACKER_COLUMNS)


def parse_tracker_line(line: str) -> dict[str, str] | None:
    """A data row of the tracker table, or None (header, rule, text, malformed row)."""
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|") or _TABLE_RULE.match(stripped):
        return None
    cells = [c.strip() for c in stripped[1:-1].split("|")]
    if len(cells) != len(TRACKER_COLUMNS):
        return None
    row = dict(zip(TRACKER_COLUMNS, cells))
    if not row["company"] or not row["role"] or (row["date"] and not _TRACKER_DATE.match(row["date"])):
        return None
    if not row["date"] and row["company"].lower() == "company":
        return None
    return row


def split_tracker(text: str) -> tuple[str, list[str], str]:
    """(everything up to and including the table's rule line, the table's row lines, the rest)."""
    lines = text.splitlines(keepends=True)
    rule = next((i for i, line in enumerate(lines) if _TABLE_RULE.match(line.strip())), None)
    if rule is None:
        return text, [], ""
    end = rule + 1
    while end < len(lines) and lines[end].strip().startswith("|"):
        end += 1
    head = "".join(lines[: rule + 1])
    return (head if head.endswith("\n") else head + "\n"), lines[rule + 1: end], "".join(lines[end:])


def tracker_key(company: str, role: str) -> str:
    return f"ct:{norm(company)}|{norm(role)}"
