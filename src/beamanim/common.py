"""Small cross-platform helpers (macOS, Linux, Windows)."""
from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from pathlib import Path


def open_path(path: Path | str) -> None:
    """Open a file with the system's default application; never fails the caller."""
    path = str(path)
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        elif os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606
        else:
            subprocess.run(["xdg-open", path], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        print(f"(could not open {path} automatically)")


@contextlib.contextmanager
def file_lock(path: Path):
    """Exclusive inter-process lock held for the duration of the `with` block.
    Blocks until the lock is free. fcntl on POSIX, msvcrt on Windows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as fh:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            while True:
                try:
                    msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:           # LK_LOCK gives up after ~10 s: keep waiting
                    continue
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)
