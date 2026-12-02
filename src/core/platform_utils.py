"""Cross-platform OS helpers for Linux, Windows, and macOS compatibility."""

import getpass
import os
import re
import subprocess
import sys
from pathlib import Path


def current_user_id() -> str:
    """Return a filesystem-safe user identifier on both POSIX and Windows."""
    if hasattr(os, "getuid"):
        return str(os.getuid())
    raw = getpass.getuser() or "user"
    return re.sub(r"[^A-Za-z0-9_-]", "_", raw)


def get_subprocess_creationflags() -> int:
    """Suppress flashing console windows for background tools on Windows."""
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def open_path(target: str | Path) -> None:
    """Open a file, folder, URL, or mailto link using the OS default handler."""
    s = str(target)
    if sys.platform == "win32":
        os.startfile(s)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", s])
    else:
        subprocess.Popen(["xdg-open", s])


def prepend_bundled_bin_to_path() -> None:
    """Prepend any bundled `bin/` folder (e.g., ffmpeg.exe on Windows) to PATH."""
    candidates = [
        Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "bin",
        Path(sys.executable).resolve().parent / "bin",
    ]
    existing = os.environ.get("PATH", "")
    parts = existing.split(os.pathsep) if existing else []
    for c in reversed(candidates):
        if c.is_dir():
            cs = str(c)
            if cs not in parts:
                parts.insert(0, cs)
    os.environ["PATH"] = os.pathsep.join(parts)
