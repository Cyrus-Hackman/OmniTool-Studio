"""File safety, validation, disk space checks, and temporary directory management."""

import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Optional, Tuple
from src.core.settings import Settings
from src.core.logger import logger


class FileSafetyError(Exception):
    """Raised when a file safety check fails."""


def validate_input_file(path: str | Path, allowed_exts: Optional[Iterable[str]] = None) -> Path:
    """Validate that path exists, is a readable regular file (not a directory), and matches allowed extensions."""
    if not path:
        raise FileSafetyError("No input file specified.")
    p = Path(path).expanduser()
    if not p.exists():
        raise FileSafetyError(f"Input file does not exist: {p}")
    if p.is_dir():
        raise FileSafetyError(f"Expected a file, but got a directory: {p}")
    if not os.access(p, os.R_OK):
        raise FileSafetyError(f"Cannot read input file (permission denied): {p}")
    if allowed_exts:
        exts = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in allowed_exts}
        if p.suffix.lower() not in exts:
            raise FileSafetyError(
                f"Unsupported file extension '{p.suffix}' for {p.name}. "
                f"Supported: {', '.join(sorted(exts))}"
            )
    return p


def validate_input_dir(path: str | Path) -> Path:
    """Validate that path exists and is a readable directory."""
    if not path:
        raise FileSafetyError("No directory specified.")
    p = Path(path).expanduser()
    if not p.exists():
        raise FileSafetyError(f"Directory does not exist: {p}")
    if not p.is_dir():
        raise FileSafetyError(f"Expected a directory, but got a file: {p}")
    if not os.access(p, os.R_OK):
        raise FileSafetyError(f"Cannot read directory (permission denied): {p}")
    return p


def check_disk_space(target_dir: str | Path, required_bytes: int = 50 * 1024 * 1024) -> Tuple[bool, int]:
    """Check if target_dir (or its nearest existing parent) has at least required_bytes free."""
    p = Path(target_dir).expanduser().resolve()
    while not p.exists() and p != p.parent:
        p = p.parent
    usage = shutil.disk_usage(p)
    return (usage.free >= required_bytes, usage.free)


def resolve_safe_output(
    input_path: Optional[str | Path],
    output_dir: Optional[str | Path],
    output_name: str,
    policy: Optional[str] = None,
    active_outputs: Optional[set] = None,
) -> Path:
    """
    Resolve a safe output path that:
    - Never equals the input file path.
    - Respects overwrite policy ('rename', 'skip', 'overwrite').
    - Avoids colliding with any currently queued/running output paths.
    """
    settings = Settings()
    # Guard: Path("") resolves to CWD (the app directory), not the output dir.
    # Treat any falsy or whitespace-only string as "not provided".
    _od = str(output_dir).strip() if output_dir is not None else ""
    out_dir = Path(_od) if _od else settings.ensure_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not os.access(out_dir, os.W_OK):
        raise FileSafetyError(f"Output directory is not writable: {out_dir}")

    pol = policy or settings.get("overwrite_policy", "rename")
    target = out_dir / output_name
    # Guard: Path(None) raises TypeError; treat falsy input_path as "no source"
    in_resolved = Path(input_path).resolve() if input_path is not None else None
    active = active_outputs or set()

    def _conflicts(p: Path) -> bool:
        rp = str(p.resolve())
        if in_resolved and p.resolve() == in_resolved:
            return True
        if rp in active:
            return True
        if p.exists() and pol != "overwrite":
            return True
        return False

    if pol == "skip" and target.exists():
        raise FileSafetyError(f"Output file already exists and overwrite policy is 'skip': {target}")

    if _conflicts(target):
        stem = target.stem
        suffix = target.suffix
        counter = 1
        while True:
            candidate = out_dir / f"{stem}_{counter}{suffix}"
            if not _conflicts(candidate):
                target = candidate
                break
            counter += 1

    return target


@contextmanager
def managed_temp_dir(prefix: str = "omnitool_"):
    """Create a temporary directory inside the configured tmp_dir and always clean it up."""
    base_tmp = Settings().ensure_tmp_dir()
    tmp_path = Path(tempfile.mkdtemp(prefix=prefix, dir=str(base_tmp)))
    try:
        yield tmp_path
    finally:
        try:
            shutil.rmtree(tmp_path, ignore_errors=True)
        except Exception as exc:
            logger.warning("Failed to clean temp dir %s: %s", tmp_path, exc)
