"""The import as the routes use it: read → propose → review → write, over the CV repo folder.

What was read is kept here, in memory, under an id — the text the check compares against never comes back from
the browser. A restart forgets it; the wizard then reads the file again."""
from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from .check import blocking, findings, left_out
from .model import ImportProposal
from .propose import clean, propose
from .source import CvSource, SourceError, read_source
from .write import WriteError, problems, write_bank

MAX_INPUT_BYTES = 1024 * 1024
KEPT = 4


class UnknownSource(Exception):
    pass


def _inside(folder: Path, name: str) -> Path | None:
    """`name` as a file inside `folder` — None when it points anywhere else (.., an absolute path, a link out)."""
    try:
        root = folder.resolve()
        path = (root / name).resolve()
    except (OSError, ValueError):
        return None
    return path if path.is_file() and root in path.parents else None


class ImportService:
    def __init__(self, folder: Callable[[], Path]):
        self._folder = folder
        self._sources: dict[str, CvSource] = {}
        self._uploads: dict[str, tuple[str, bytes]] = {}        # source id → the uploaded file, kept beside the bank on write
        self._lock = threading.Lock()

    def _keep(self, source: CvSource) -> str:
        with self._lock:
            source_id = uuid.uuid4().hex[:12]
            self._sources[source_id] = source
            for old in list(self._sources)[:-KEPT]:
                del self._sources[old]
                self._uploads.pop(old, None)
        return source_id

    def source(self, source_id: str) -> CvSource:
        try:
            return self._sources[source_id]
        except KeyError:
            raise UnknownSource() from None

    def read_workspace_file(self, name: str) -> tuple[str, CvSource]:
        """A `.tex` of the workspace folder, with the files it inputs."""
        folder = self._folder()
        path = _inside(folder, name)
        if path is None or path.suffix.lower() != ".tex":
            raise SourceError("That is not a .tex file of your workspace")

        def resolve(rel: str) -> str | None:
            target = _inside(folder, str(Path(name).parent / rel)) or _inside(folder, rel)
            if target is None or target.suffix.lower() not in (".tex", ".ltx", ".sty", ".cls") or target.stat().st_size > MAX_INPUT_BYTES:
                return None
            return target.read_text(encoding="utf-8", errors="replace")
        source = read_source(name, path.read_bytes(), resolve)
        return self._keep(source), source

    def read_upload(self, name: str, data: bytes) -> tuple[str, CvSource]:
        name = Path(name.replace("\\", "/")).name or "cv"
        source = read_source(name, data)
        source_id = self._keep(source)
        with self._lock:
            self._uploads[source_id] = (name, data)
        return source_id, source

    def review(self, source_id: str, proposal: ImportProposal) -> dict[str, Any]:
        """What the review screen shows beside the proposal: findings of the diff check, what was left out, what
        must be changed before it can be written."""
        source = self.source(source_id)
        found = findings(proposal, source.text)
        return {"findings": found, "blocking": len(blocking(found)), "left_out": left_out(proposal, source.text),
                "problems": problems(proposal)}

    def propose(self, source_id: str, provider, use_ai: bool = False) -> dict[str, Any]:
        source = self.source(source_id)
        proposal, how = propose(source, provider, use_ai=use_ai)
        return {"proposal": proposal.model_dump(), "how": how, **self.review(source_id, proposal)}

    def write(self, source_id: str, proposal: ImportProposal, allow_added: bool = False) -> list[str]:
        """Write the bank. `allow_added`: the user has read the words that are not in the CV and states them
        as their own — nobody else may. WriteError says what stands in the way."""
        source = self.source(source_id)
        proposal = clean(proposal)
        added = blocking(findings(proposal, source.text))
        if added and not allow_added:
            words = ", ".join(dict.fromkeys(w for f in added for w in f["words"]))
            raise WriteError(f"{len(added)} item{'s' if len(added) != 1 else ''} say something your CV does not: {words[:300]}. "
                             "Change or remove them — or confirm that they are true and yours.")
        folder = self._folder()
        folder.mkdir(parents=True, exist_ok=True)                 # data/cv_repo on a fresh install
        written = write_bank(folder, proposal)
        upload = self._uploads.get(source_id)
        if upload is not None:
            kept = keep_upload(folder, *upload)
            if kept:
                written.append(kept)
        return written


def keep_upload(folder: Path, name: str, data: bytes) -> str | None:
    """The uploaded CV beside its bank in the CV repo (data/cv_repo), under its own name — never over another file:
    the same file again is not written twice, another one with that name gets "-2", "-3" … → the name written, or None."""
    stem, suffix = Path(_safe_name(name)).stem or "cv", Path(_safe_name(name)).suffix.lower()
    for n in range(1, 100):
        target = folder / f"{stem}{'' if n == 1 else f'-{n}'}{suffix}"
        if target.exists():
            if target.is_file() and target.read_bytes() == data:
                return None
            continue
        target.write_bytes(data)
        return target.name
    return None


def _safe_name(name: str) -> str:
    """Letters, digits, dot, dash and underscore of a file name; nothing that could leave the folder."""
    import re
    cleaned = re.sub(r"[^\w.-]+", "_", Path(name).name).strip("._") or "cv"
    return cleaned[:80]
