"""Small helper for replacing files atomically across threads.

Writing directly to a fixed ``.tmp`` name lets two threads race: one replaces it and
the other's rename then fails with FileNotFoundError.  Every write here gets its own
temporary file in the target folder, and writes to the same target are serialised.
"""
from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path

_GUARD = threading.Lock()
_LOCKS: dict[str, threading.RLock] = {}


def lock(path: os.PathLike | str) -> threading.RLock:
    """A process-local re-entrant lock for one target path."""
    key = os.path.abspath(os.fspath(path))
    with _GUARD:
        found = _LOCKS.get(key)
        if found is None:
            found = _LOCKS[key] = threading.RLock()
        return found


def write_text(path: os.PathLike | str, text: str, encoding: str = "utf-8") -> None:
    """Replace ``path`` with ``text`` without sharing the temporary name with anyone."""
    target = Path(path)
    with lock(target):
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
        try:
            with os.fdopen(fd, "w", encoding=encoding, newline="") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, target)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise


def write_bytes(path: os.PathLike | str, data: bytes) -> None:
    """Replace ``path`` with ``data`` without sharing the temporary name with anyone."""
    target = Path(path)
    with lock(target):
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, target)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise
