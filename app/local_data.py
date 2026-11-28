"""Clear every per-user LibreLions artifact on the next application start."""
from __future__ import annotations

import os
import shutil
import stat
import tempfile
import time

_DATA_DIR_NAME = "LibreLions"
_FLAG_NAME = "LibreLions-reset.flag"


def data_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, _DATA_DIR_NAME)


def reset_flag_path() -> str:
    return os.path.join(tempfile.gettempdir(), _FLAG_NAME)


def request_reset() -> str:
    """Mark a reset for the next process; returns the flag path."""
    path = reset_flag_path()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("1\n")
    return path


def reset_pending() -> bool:
    return os.path.exists(reset_flag_path())


def _nuke_target(target: str) -> None:
    """Remove one tree; tolerate read-only files left by caches/logs."""
    if not os.path.exists(target):
        return
    def _onexc(func, path, exc):
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except OSError:
            raise exc
    shutil.rmtree(target, onexc=_onexc)


def consume_reset_request(timeout: float = 3.0) -> bool:
    """Delete the app data tree if a reset was requested; return True if done.

    Called after the GUI single-instance lock is acquired and before logging is
    configured, so this process holds no file handles inside the data tree.  A
    short retry covers the previous process still closing its log/QML caches.
    """
    flag = reset_flag_path()
    if not os.path.exists(flag):
        return False
    target = data_dir()
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        try:
            _nuke_target(target)
            try:
                os.remove(flag)
            except OSError:
                pass
            return True
        except OSError:
            if time.monotonic() >= deadline:
                # Keep the flag: the next launch retries instead of silently
                # leaving stale settings behind.
                return False
            time.sleep(0.15)
