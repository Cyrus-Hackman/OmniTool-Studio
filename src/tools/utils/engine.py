"""Extra Utilities Engine: batch renamer, duplicate finder, splitter/joiner, checksums, metadata inspector, folder analyzer, QR generator, text utils."""

import hashlib
import mimetypes
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import humanize
try:
    import magic  # type: ignore[import-untyped]
except Exception:
    magic = None  # Windows without libmagic falls back to mimetypes
import qrcode
import qrcode.image.svg

from src.core.ffmpeg_runner import probe_media
from src.core.file_safety import validate_input_dir, validate_input_file


def preview_batch_rename(
    paths: List[str],
    find_str: str = "",
    replace_str: str = "",
    prefix: str = "",
    suffix: str = "",
    use_numbering: bool = False,
    start_num: int = 1,
    pad_digits: int = 3,
    prepend_date: bool = False,
) -> List[Tuple[Path, Path]]:
    """Compute (old_path, new_path) pairs without modifying any files."""
    pairs = []
    for idx, p_str in enumerate(paths):
        p = Path(p_str)
        stem = p.stem
        if find_str:
            stem = stem.replace(find_str, replace_str)
        if prepend_date:
            mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d_")
            stem = mtime + stem
        new_stem = f"{prefix}{stem}{suffix}"
        if use_numbering:
            num_str = str(start_num + idx).zfill(pad_digits)
            new_stem = f"{new_stem}_{num_str}"
        pairs.append((p, p.with_name(f"{new_stem}{p.suffix}")))
    return pairs


def apply_batch_rename(pairs: List[Tuple[Path, Path]]) -> int:
    """Apply renames safely, rejecting collisions."""
    targets = [dst for _, dst in pairs]
    if len(set(targets)) != len(targets):
        raise ValueError("Rename plan produces duplicate target filenames.")
    for src, dst in pairs:
        if src != dst and dst.exists():
            raise FileExistsError(f"Target already exists: {dst}")
    renamed = 0
    for src, dst in pairs:
        if src != dst:
            src.rename(dst)
            renamed += 1
    return renamed


def stream_file_hash(path: str | Path, algo: str = "sha256", chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def compute_all_checksums(path: str | Path) -> Dict[str, str]:
    validate_input_file(path)
    algos = ["md5", "sha1", "sha256", "sha512"]
    hashers = {a: hashlib.new(a) for a in algos}
    with open(path, "rb") as f:
        while True:
            buf = f.read(1024 * 1024)
            if not buf:
                break
            for h in hashers.values():
                h.update(buf)
    return {a.upper(): h.hexdigest() for a, h in hashers.items()}


def find_duplicate_files(
    folder: str,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> List[Tuple[int, str, List[Path]]]:
    """
    Scan `folder` recursively:
    1. Group by exact file size (instant).
    2. For size collisions > 1, compute streaming SHA-256.
    Returns list of (file_size, sha256_hex, [paths]) sorted by wasted space descending.
    Never deletes files automatically.
    """
    root_dir = validate_input_dir(folder)
    by_size: Dict[int, List[Path]] = defaultdict(list)
    for r, _, files in os.walk(root_dir):
        for fn in files:
            fp = Path(r) / fn
            try:
                if fp.is_file() and not fp.is_symlink():
                    by_size[fp.stat().st_size].append(fp)
            except OSError:
                continue

    candidates = [(sz, paths) for sz, paths in by_size.items() if len(paths) > 1 and sz > 0]
    by_hash: Dict[Tuple[int, str], List[Path]] = defaultdict(list)

    for idx, (sz, paths) in enumerate(candidates):
        if progress_cb:
            progress_cb(f"Hashing size group {idx + 1}/{len(candidates)} ({humanize.naturalsize(sz, binary=True)})…")
        for fp in paths:
            try:
                digest = stream_file_hash(fp, "sha256")
                by_hash[(sz, digest)].append(fp)
            except OSError:
                continue

    dups = [
        (sz, digest, sorted(plist))
        for (sz, digest), plist in by_hash.items()
        if len(plist) > 1
    ]
    dups.sort(key=lambda item: item[0] * (len(item[2]) - 1), reverse=True)
    return dups


def split_file(input_path: str, output_dir: str, chunk_mb: int) -> List[Path]:
    p = validate_input_file(input_path)
    out_d = Path(output_dir)
    out_d.mkdir(parents=True, exist_ok=True)
    chunk_bytes = max(1, chunk_mb) * 1024 * 1024
    parts: List[Path] = []
    idx = 1
    with open(p, "rb") as src:
        while True:
            remaining = chunk_bytes
            part_path = out_d / f"{p.name}.part{idx:03d}"
            wrote_any = False
            with open(part_path, "wb") as dst:
                while remaining > 0:
                    buf = src.read(min(1024 * 1024, remaining))
                    if not buf:
                        break
                    dst.write(buf)
                    remaining -= len(buf)
                    wrote_any = True
            if not wrote_any:
                part_path.unlink(missing_ok=True)
                break
            parts.append(part_path)
            idx += 1
    return parts


def join_split_files(part_paths: List[str], output_path: str) -> str:
    if not part_paths:
        raise ValueError("Select at least one part file to join.")
    sorted_parts = sorted(part_paths)
    with open(output_path, "wb") as dst:
        for p_str in sorted_parts:
            validate_input_file(p_str)
            with open(p_str, "rb") as src:
                while True:
                    buf = src.read(1024 * 1024)
                    if not buf:
                        break
                    dst.write(buf)
    return f"Joined {len(sorted_parts)} parts -> {Path(output_path).name}"


def inspect_generic_metadata(path: str) -> Dict:
    p = validate_input_file(path)
    st = p.stat()
    mime = "unknown"
    if magic is not None:
        try:
            mime = magic.from_file(str(p), mime=True)
        except Exception:
            pass
    if mime == "unknown":
        guessed, _ = mimetypes.guess_type(str(p))
        if guessed:
            mime = guessed
    info = {
        "Path": str(p),
        "Name": p.name,
        "Size": f"{humanize.naturalsize(st.st_size, binary=True)} ({st.st_size:,} bytes)",
        "MIME Type": mime,
        "Created": datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
        "Modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
    }
    if mime.startswith("image/"):
        try:
            from PIL import Image
            with Image.open(p) as im:
                info["Dimensions"] = f"{im.width} × {im.height} px ({im.format})"
        except Exception:
            pass
    elif mime.startswith(("audio/", "video/")):
        try:
            mi = probe_media(p)
            info["Duration"] = f"{mi.duration:.2f} s"
            if mi.width and mi.height:
                info["Resolution"] = f"{mi.width} × {mi.height}"
            info["Bitrate"] = f"{mi.bit_rate // 1000} kbps"
        except Exception:
            pass
    return info


def analyze_folder_sizes(folder: str, top_n: int = 25) -> Dict:
    root_dir = validate_input_dir(folder)
    total_size = 0
    file_count = 0
    subdir_sizes: Dict[str, int] = defaultdict(int)
    largest_files: List[Tuple[int, Path]] = []

    for r, _dirs, files in os.walk(root_dir):
        rp = Path(r)
        rel = rp.relative_to(root_dir)
        top_bucket = "(Root Files)" if not rel.parts else rel.parts[0]
        for fn in files:
            fp = rp / fn
            try:
                if fp.is_symlink():
                    continue
                sz = fp.stat().st_size
                total_size += sz
                file_count += 1
                subdir_sizes[top_bucket] += sz
                largest_files.append((sz, fp))
            except OSError:
                continue

    largest_files.sort(key=lambda x: x[0], reverse=True)
    buckets = sorted(subdir_sizes.items(), key=lambda x: x[1], reverse=True)
    return {
        "total_size": total_size,
        "file_count": file_count,
        "top_items": buckets[:top_n],
        "largest_files": largest_files[:top_n],
    }


def generate_qr_png(data: str, output_path: str, box_size: int = 10):
    if not data.strip():
        raise ValueError("Enter text or URL for the QR code.")
    qr = qrcode.QRCode(box_size=box_size, border=3)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img.save(output_path)


def generate_qr_svg(data: str, output_path: str, box_size: int = 10):
    if not data.strip():
        raise ValueError("Enter text or URL for the QR code.")
    factory = qrcode.image.svg.SvgPathImage
    img = qrcode.make(data, image_factory=factory, box_size=box_size)
    img.save(output_path)
