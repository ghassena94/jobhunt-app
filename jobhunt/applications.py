"""Applications — a CV version lands in the CV repo's workflow, and status changes reach tracker.md.

`save_version` writes `application_cvs/<category>/<YYYY-MM>_<Company>_<Role>/{cv.tex,cv.pdf,job.md}`;
`set_status` changes an Application. Both keep tracker.md in step (hand edits are read first) and
neither runs git: publishing is a separate, explicit action (`GitRepo`, T15).
"""
from __future__ import annotations

import re
import shutil
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Protocol

from .leads.importer import CATEGORIES, STATUSES, export_tracker, import_tracker
from .leads.markdown import strip_gender
from .store import Store

MAX_SLUG = 40
NOTES_HEADING = "## Notes / interview log"
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


class PathNotAllowed(Exception):
    """A write would land outside `application_cvs/<category>/` of the CV repo."""


class UnknownVersion(LookupError):
    pass


class UnknownLead(LookupError):
    pass


class GitRepo(Protocol):
    """The git seam of the CV repo (real adapter: T15)."""

    def status(self, paths: list[str]) -> list[str]: ...
    def pull_ff(self) -> str: ...
    def commit_push(self, paths: list[str], message: str) -> str: ...


class FakeGitRepo:
    """Records every call; nothing touches a repository."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def status(self, paths: list[str]) -> list[str]:
        self.calls.append(("status", tuple(paths)))
        return []

    def pull_ff(self) -> str:
        self.calls.append(("pull_ff",))
        return "Already up to date."

    def commit_push(self, paths: list[str], message: str) -> str:
        self.calls.append(("commit_push", tuple(paths), message))
        return "ok"


# ---- names and paths ----------------------------------------------------------------------------

def folder_slug(text: str) -> str:
    """A company or role as a folder-name part: ASCII letters and digits, words joined by '-', at most
    40 characters (cut at a word), gender suffix dropped. Never empty, never dots, slashes or a leading dash."""
    plain = strip_gender(text or "").translate(_UMLAUTS)
    plain = unicodedata.normalize("NFKD", plain).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", plain)
    out = ""
    for word in words:
        candidate = f"{out}-{word}" if out else word
        if len(candidate) > MAX_SLUG:
            break
        out = candidate
    return out or (words[0][:MAX_SLUG] if words else "x")


def _today(clock: Callable[[], datetime]) -> date:
    return clock().astimezone().date()


def _confined(cv_repo: Path, relative: str) -> Path:
    """`application_cvs/<category>/<name>` as an absolute path — or PathNotAllowed."""
    parts = Path(relative).parts
    if len(parts) != 2 or parts[0] not in CATEGORIES or parts[1] in ("", ".", "..") or parts[1].startswith((".", "-")):
        raise PathNotAllowed(relative)
    base = (Path(cv_repo) / "application_cvs" / parts[0]).resolve()
    target = (base / parts[1]).resolve()
    if target.parent != base:
        raise PathNotAllowed(relative)
    return Path(cv_repo) / "application_cvs" / parts[0] / parts[1]


def _choose_folder(store: Store, cv_repo: Path, lead: dict, category: str, today: date) -> str:
    name = f"{today:%Y-%m}_{folder_slug(lead['company'])}_{folder_slug(lead['title'])}"
    for n in range(1, 100):
        relative = f"{category}/{name}" if n == 1 else f"{category}/{name}-{n}"
        owner = store.folder_owner(relative)
        taken = owner not in (None, lead["id"]) or (owner is None and _confined(cv_repo, relative).exists())
        if not taken:
            return relative
    raise PathNotAllowed(name)


# ---- job.md -------------------------------------------------------------------------------------

def _inline(text: Any) -> str:
    """Untrusted text as one harmless line."""
    return re.sub(r"\s+", " ", "".join(ch for ch in str(text or "") if ch >= " " or ch in "\n\t")).strip()


def _quoted(text: str) -> str:
    """The Posting as a markdown blockquote, so nothing in it can start a section of job.md."""
    lines = "".join(ch for ch in text if ch >= " " or ch in "\n\t").strip().splitlines()
    return "\n".join(f"> {line}".rstrip() for line in lines)


def _field(existing: str, label: str) -> str:
    m = re.search(rf"^- \*\*{re.escape(label)}:\*\*[ \t]*(.*)$", existing, re.MULTILINE)
    return m.group(1).strip() if m else ""


def _notes(existing: str) -> str:
    """What the user wrote under "Notes / interview log" in an existing job.md."""
    marker = f"\n{NOTES_HEADING}"
    at = existing.rfind(marker)
    if at < 0:
        return ""
    rest = existing[at + len(marker):]
    return rest.split("\n", 1)[1].strip("\n") if "\n" in rest else ""


def _highlights(version: dict) -> str:
    labels = {"reworded": "Reworded", "added": "Swapped in"}
    lines = [_inline(version["draft"].get("rationale"))]
    items = []
    for entry in version["changes"].get("entries", []):
        for bullet in entry["bullets"]:
            if bullet["status"] in labels:
                items.append(f"- {labels[bullet['status']]} ({_inline(entry['title'])}): {_inline(bullet['after'])}")
    return "\n\n".join(part for part in (lines[0], "\n".join(items)) if part)


def render_job_md(lead: dict, posting: dict | None, version: dict, application: dict | None, existing: str = "") -> str:
    """job.md in the structure of `_template/job.md`."""
    found_via = ", ".join(_inline(p["name"]) for p in lead["platforms"]) or ", ".join(
        sorted({o["list"] for o in lead["origins"]}))
    applied_on = _field(existing, "Applied on") or ((application or {}).get("applied_on") or "")
    notes = _notes(existing)
    return "\n".join([
        f"# {_inline(lead['company'])} — {_inline(lead['title'])}",
        "",
        f"- **Link:** {_inline(lead['url'])}",
        f"- **Location / Type:** {_inline(lead['location'])}",
        f"- **Found via:** {found_via}",
        f"- **Applied on:** {applied_on}",
        f"- **Contact:** {_field(existing, 'Contact')}",
        "",
        "## Job description (pasted)",
        "",
        _quoted(posting["text"]) if posting and posting.get("text") else "_No posting text saved._",
        "",
        "## Key requirements → what I highlighted",
        "",
        _highlights(version),
        "",
        NOTES_HEADING,
        "",
    ]) + "\n" + (notes + "\n" if notes else "")


# ---- interface ----------------------------------------------------------------------------------

def save_version(version_id: int, *, store: Store, cv_repo: Path, data_dir: Path,
                 clock: Callable[[], datetime]) -> Path:
    """Write the CV version into its Application folder, make sure the lead has an Application
    (`to-apply`) and rewrite tracker.md. Nothing is committed. Returns the folder.
    Raises UnknownVersion, PathNotAllowed, FileNotFoundError (CV repo or PDF missing)."""
    version = store.get_version(version_id)
    if version is None:
        raise UnknownVersion(version_id)
    cv_repo = Path(cv_repo)
    if not (cv_repo / "application_cvs").is_dir():
        raise FileNotFoundError(f"CV repo not found at {cv_repo}")
    now, today = clock().isoformat(timespec="seconds"), _today(clock)
    import_tracker(cv_repo, store, now)                       # hand edits of tracker.md first
    lead = store.get_lead(version["lead_id"])
    application = store.get_application(lead["id"])
    relative = (application or {}).get("folder") or _choose_folder(store, cv_repo, lead, version["category"], today)
    folder = _confined(cv_repo, relative)

    pdf = (Path(data_dir) / version["pdf_path"]).resolve()
    if not pdf.is_relative_to(Path(data_dir).resolve()) or not pdf.is_file():
        raise FileNotFoundError("The PDF of this CV version is missing")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cv.tex").write_text(version["tex"], encoding="utf-8")
    shutil.copyfile(pdf, folder / "cv.pdf")
    job = folder / "job.md"
    existing = job.read_text(encoding="utf-8") if job.exists() else ""
    job.write_text(render_job_md(lead, store.get_posting(lead["id"]), version, application, existing), encoding="utf-8")

    if application is None:
        store.upsert_application(lead["id"], status="to-apply", folder=relative, now=now, today=today.isoformat())
    else:
        store.upsert_application(lead["id"], folder=relative, now=now)
    store.set_version_saved(version_id, relative)
    store.add_event(lead["id"], now, "cv_saved", f"v{version['n']} → {relative}")
    export_tracker(cv_repo, store)
    return folder


def set_status(lead_id: int, status: str | None, *, applied_on: str | None = None, next_step: str | None = None,
               follow_up_on: str | None = None, notes: str | None = None, store: Store, cv_repo: Path,
               clock: Callable[[], datetime]) -> dict[str, Any]:
    """Change the lead's Application (creating it needs a status) and rewrite tracker.md.
    Becoming `applied` sets applied_on = today and follow_up_on = today + 7 days unless given.
    `status=None` keeps the status. Raises UnknownLead, ValueError."""
    if status is not None and status not in STATUSES:
        raise ValueError(f"unknown status '{status}' — one of {', '.join(STATUSES)}")
    for value in (applied_on, follow_up_on):
        if value:
            date.fromisoformat(value)                         # ValueError for anything but YYYY-MM-DD
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    cv_repo = Path(cv_repo)
    now, today = clock().isoformat(timespec="seconds"), _today(clock)
    has_repo = (cv_repo / "application_cvs").is_dir()
    if has_repo:
        import_tracker(cv_repo, store, now)
    before = store.get_application(lead_id)
    if before is None and status is None:
        raise ValueError("a new application needs a status")
    fields: dict[str, Any] = {}
    if status is not None:
        fields["status"] = status
    becomes_applied = status == "applied" and (before is None or before["status"] != "applied")
    if applied_on is not None:
        fields["applied_on"] = applied_on or None
    elif becomes_applied:
        fields["applied_on"] = today.isoformat()
    if follow_up_on is not None:
        fields["follow_up_on"] = follow_up_on or None
    elif becomes_applied:
        fields["follow_up_on"] = (today + timedelta(days=7)).isoformat()
    if next_step is not None:
        fields["next_step"] = next_step.strip()
    if notes is not None:
        fields["notes"] = notes
    application = store.upsert_application(lead_id, now=now, today=today.isoformat(), **fields)
    old = before["status"] if before else None
    if status is not None and status != old:
        store.add_event(lead_id, now, "status", f"{old} → {status}" if old else status)
    if has_repo:
        export_tracker(cv_repo, store)
    return store.get_application(lead_id) or application
