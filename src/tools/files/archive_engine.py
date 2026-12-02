"""Archive compression & extraction engine supporting ZIP, 7Z, TAR, TAR.GZ, TAR.BZ2, TAR.XZ."""

import os
import shutil
import subprocess
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import humanize
import py7zr

from src.core.file_safety import managed_temp_dir, validate_input_file
from src.core.platform_utils import get_subprocess_creationflags
from src.core.queue_manager import JobContext


@dataclass
class ArchiveEntry:
    name: str
    size: int
    compressed_size: int
    is_dir: bool


def _total_input_size(paths: List[Path]) -> int:
    total = 0
    for p in paths:
        if p.is_file():
            total += p.stat().st_size
        elif p.is_dir():
            for root, _, files in os.walk(p):
                for f in files:
                    fp = Path(root) / f
                    if fp.exists():
                        total += fp.stat().st_size
    return total


def compress_archive(
    input_paths: List[str],
    output_path: str,
    fmt: str = "zip",  # zip, 7z, tar, tar.gz, tar.bz2, tar.xz
    level: int = 6,
    password: str = "",
    ctx: Optional[JobContext] = None,
) -> str:
    if not input_paths:
        raise ValueError("Add at least one file or folder to compress.")
    resolved = [Path(p).expanduser().resolve() for p in input_paths]
    for p in resolved:
        if not p.exists():
            raise FileNotFoundError(f"Path not found: {p}")

    orig_size = _total_input_size(resolved)
    fmt = fmt.lower().lstrip(".")

    if password and fmt not in ("zip", "7z"):
        raise ValueError("Password protection is only supported for ZIP and 7Z archives.")

    if fmt == "zip":
        if password and shutil.which("7z"):
            cmd = ["7z", "a", "-tzip", f"-mx={level}", f"-p{password}", output_path] + [str(p) for p in resolved]
            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=get_subprocess_creationflags())
            if res.returncode != 0:
                raise RuntimeError(res.stderr or res.stdout)
        else:
            if password:
                raise RuntimeError("7z binary is required to create AES-encrypted ZIP archives.")
            comp = zipfile.ZIP_STORED if level == 0 else zipfile.ZIP_DEFLATED
            with zipfile.ZipFile(output_path, "w", compression=comp, compresslevel=level if level > 0 else None) as zf:
                total = len(resolved)
                for idx, item in enumerate(resolved):
                    if ctx:
                        ctx.check_cancelled()
                        ctx.report((idx / max(1, total)) * 90.0, "Compressing", "--:--")
                    if item.is_file():
                        zf.write(item, arcname=item.name)
                    elif item.is_dir():
                        base = item.parent
                        for root, dirs, files in os.walk(item):
                            for d in dirs:
                                dp = Path(root) / d
                                zf.write(dp, arcname=str(dp.relative_to(base)))
                            for f in files:
                                fp = Path(root) / f
                                zf.write(fp, arcname=str(fp.relative_to(base)))

    elif fmt == "7z":
        with py7zr.SevenZipFile(output_path, "w", password=password or None) as sz:
            for idx, item in enumerate(resolved):
                if ctx:
                    ctx.check_cancelled()
                    ctx.report((idx / max(1, len(resolved))) * 90.0, "Compressing", "--:--")
                sz.writeall(item, arcname=item.name)

    elif fmt in ("tar", "tar.gz", "tar.bz2", "tar.xz"):
        mode_map = {
            "tar": "w",
            "tar.gz": "w:gz",
            "tar.bz2": "w:bz2",
            "tar.xz": "w:xz",
        }
        with tarfile.open(output_path, mode_map[fmt]) as tf:
            for idx, item in enumerate(resolved):
                if ctx:
                    ctx.check_cancelled()
                    ctx.report((idx / max(1, len(resolved))) * 90.0, "Archiving", "--:--")
                tf.add(item, arcname=item.name)
    else:
        raise ValueError(f"Unsupported archive format: {fmt}")

    if ctx:
        ctx.report(100.0, "Done", "00:00")
    out_size = Path(output_path).stat().st_size
    ratio = ((orig_size - out_size) / orig_size * 100.0) if orig_size > 0 else 0.0
    return (
        f"{humanize.naturalsize(orig_size, binary=True)} → "
        f"{humanize.naturalsize(out_size, binary=True)} (saved {ratio:.1f}%)"
    )


def list_archive_contents(archive_path: str, password: str = "") -> List[ArchiveEntry]:
    p = validate_input_file(archive_path)
    name_low = p.name.lower()
    entries: List[ArchiveEntry] = []

    if name_low.endswith(".zip"):
        with zipfile.ZipFile(p, "r") as zf:
            for info in zf.infolist():
                entries.append(ArchiveEntry(
                    name=info.filename,
                    size=info.file_size,
                    compressed_size=info.compress_size,
                    is_dir=info.is_dir(),
                ))
    elif name_low.endswith(".7z"):
        with py7zr.SevenZipFile(p, "r", password=password or None) as sz:
            for info in sz.list():
                entries.append(ArchiveEntry(
                    name=info.filename,
                    size=info.uncompressed or 0,
                    compressed_size=info.compressed or 0,
                    is_dir=info.is_directory,
                ))
    elif any(name_low.endswith(ext) for ext in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
        with tarfile.open(p, "r:*") as tf:
            for m in tf.getmembers():
                entries.append(ArchiveEntry(
                    name=m.name,
                    size=m.size,
                    compressed_size=m.size,
                    is_dir=m.isdir(),
                ))
    elif shutil.which("7z"):
        cmd = ["7z", "l", "-slt"]
        if password:
            cmd.append(f"-p{password}")
        cmd.append(str(p))
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=get_subprocess_creationflags())
        if res.returncode != 0:
            raise RuntimeError(res.stderr or "Could not list archive contents.")
        cur = {}
        for line in res.stdout.splitlines():
            if not line.strip() and cur.get("Path"):
                entries.append(ArchiveEntry(
                    name=cur.get("Path", ""),
                    size=int(cur.get("Size", 0) or 0),
                    compressed_size=int(cur.get("Packed Size", 0) or 0),
                    is_dir=cur.get("Folder") == "+",
                ))
                cur = {}
            elif " = " in line:
                k, v = line.split(" = ", 1)
                cur[k.strip()] = v.strip()
        if cur.get("Path"):
            entries.append(ArchiveEntry(
                name=cur.get("Path", ""),
                size=int(cur.get("Size", 0) or 0),
                compressed_size=int(cur.get("Packed Size", 0) or 0),
                is_dir=cur.get("Folder") == "+",
            ))
    else:
        raise ValueError(f"Unsupported archive format: {p.name}")

    return entries


def _extract_with_7z(p: Path, out_dir: Path, password: str = "", selected_members: Optional[List[str]] = None):
    cmd = ["7z", "x", f"-o{out_dir}", "-y"]
    if password:
        cmd.append(f"-p{password}")
    cmd.append(str(p))
    if selected_members:
        cmd.extend(selected_members)
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=get_subprocess_creationflags())
    if res.returncode != 0:
        raise RuntimeError(res.stderr or res.stdout)


def extract_archive(
    archive_path: str,
    dest_dir: str,
    password: str = "",
    selected_members: Optional[List[str]] = None,
    ctx: Optional[JobContext] = None,
) -> str:
    p = validate_input_file(archive_path)
    out_dir = Path(dest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir_resolved = out_dir.resolve()
    name_low = p.name.lower()

    if name_low.endswith(".zip"):
        try:
            with zipfile.ZipFile(p, "r") as zf:
                pwd = password.encode("utf-8") if password else None
                members = selected_members if selected_members else zf.namelist()
                total = max(1, len(members))
                for idx, m in enumerate(members):
                    if ctx:
                        ctx.check_cancelled()
                        ctx.report((idx / total) * 100.0, "Extracting", "--:--")
                    # Prevent zip-slip traversal safely with Path.is_relative_to
                    target = (out_dir / m).resolve()
                    if target != out_dir_resolved and not target.is_relative_to(out_dir_resolved):
                        raise RuntimeError(f"Unsafe archive path detected: {m}")
                    zf.extract(m, path=out_dir, pwd=pwd)
        except NotImplementedError:
            # Python's stdlib zipfile does not support AES-encrypted ZIPs (e.g., created via 7z).
            if shutil.which("7z"):
                _extract_with_7z(p, out_dir, password, selected_members)
            else:
                raise
    elif name_low.endswith(".7z"):
        with py7zr.SevenZipFile(p, "r", password=password or None) as sz:
            if selected_members:
                sz.extract(path=out_dir, targets=selected_members)
            else:
                sz.extractall(path=out_dir)
    elif any(name_low.endswith(ext) for ext in (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
        with tarfile.open(p, "r:*") as tf:
            members = [tf.getmember(m) for m in selected_members] if selected_members else tf.getmembers()
            for m in members:
                target = (out_dir / m.name).resolve()
                if target != out_dir_resolved and not target.is_relative_to(out_dir_resolved):
                    raise RuntimeError(f"Unsafe archive path detected: {m.name}")
            tf.extractall(path=out_dir, members=members)
    elif shutil.which("7z"):
        _extract_with_7z(p, out_dir, password, selected_members)
    else:
        raise ValueError(f"Unsupported archive format: {p.name}")

    if ctx:
        ctx.report(100.0, "Done", "00:00")
    return f"Extracted {p.name} → {out_dir}"


def repack_archive(
    input_archive: str,
    output_archive: str,
    target_fmt: str,
    password: str = "",
    ctx: Optional[JobContext] = None,
) -> str:
    """Convert an archive from one format to another via a managed temporary directory."""
    with managed_temp_dir("repack_") as tmp:
        extract_archive(input_archive, str(tmp), password=password, ctx=ctx)
        items = [str(p) for p in tmp.iterdir()]
        if not items:
            raise ValueError("Source archive is empty.")
        return compress_archive(items, output_archive, fmt=target_fmt, password=password, ctx=ctx)
