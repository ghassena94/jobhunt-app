"""One lock per name — for work on a file that two requests must not do at the same moment (T150).

The app's routes run in a thread pool: two requests for the PDF of one document both found no cached file, both
compiled, and the cleanup of one deleted the file the other was being served from (a 500, now and then). `named(key)`
gives the same lock for the same key, so the second request waits and then finds what the first one made. Locks of
different keys do not wait for each other. In this process only — the app is one process.
"""
from __future__ import annotations

import os
import threading
import uuid
from pathlib import Path

_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}


def named(key: str) -> threading.Lock:
    with _guard:
        return _locks.setdefault(key, threading.Lock())


def write_whole(path: Path, data: bytes) -> None:
    """`data` at `path`, there at once and whole: written beside it under a name nobody else has (process, thread, a
    random part), then moved over. A reader sees the old file or the new one, never half of one — and no gap."""
    partial = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.part")
    try:
        partial.write_bytes(data)
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)
