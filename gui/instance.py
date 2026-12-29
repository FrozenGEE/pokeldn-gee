"""One GUI window per desktop session.

A second `python gui/main.py` used to open a second 1440 x 900 window on top of the first, so the
app looked pinned to the screen. A named mutex (Windows) or an flock'd file (macOS, Linux) belongs
to this process for its whole life; any later start leaves without showing another window.

The helpers that gui/main.py dispatches before run() (--mcp, --run, --module, --apply-update) never
take the lock, and neither does the update helper's little "Working..." window (gui/updating.py).
"""
import os
import sys

NAME = "pokeldn-gui"
_held = []       # the mutex handle / lock file, kept alive until the process ends


def acquire(name: str = NAME) -> bool:
    """Take the single-instance lock; False when another GUI already holds it."""
    return _win32(name) if sys.platform == "win32" else _posix(name)


def _win32(name: str) -> bool:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
    if not handle:
        return True          # a lock we cannot take must not keep the app from opening
    if ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS
        return False
    _held.append(handle)
    return True


def _posix(name: str) -> bool:
    import fcntl
    from pokeldn.app.paths import DATA

    path = DATA / f"{name}.lock"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        held = open(path, "w", encoding="utf-8")
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    held.write(f"{os.getpid()}\n")
    held.flush()
    _held.append(held)
    return True
