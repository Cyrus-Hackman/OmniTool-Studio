"""Dependency detection utilities."""

import shutil
import subprocess
from dataclasses import dataclass
from typing import Dict, List

from src.core.platform_utils import get_subprocess_creationflags


@dataclass
class DepStatus:
    name: str
    available: bool
    version: str = ""
    path: str = ""
    note: str = ""


def check_executable(name: str, version_flag="--version") -> DepStatus:
    path = shutil.which(name)
    if not path:
        return DepStatus(name=name, available=False, note=f"{name} not found in PATH")
    try:
        result = subprocess.run(
            [path, version_flag],
            capture_output=True, text=True, timeout=5,
            creationflags=get_subprocess_creationflags(),
        )
        ver_line = (result.stdout or result.stderr or "").split("\n")[0].strip()
        return DepStatus(name=name, available=True, version=ver_line[:80], path=path)
    except Exception as e:
        return DepStatus(name=name, available=True, path=path, note=str(e))


def check_python_package(import_name: str, display_name: str = "") -> DepStatus:
    display = display_name or import_name
    try:
        mod = __import__(import_name)
        ver = getattr(mod, "__version__", "")
        return DepStatus(name=display, available=True, version=ver)
    except ImportError as e:
        return DepStatus(name=display, available=False, note=str(e))


def detect_hw_acceleration() -> List[str]:
    """Return list of available FFmpeg hw accel methods."""
    supported = []
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-hwaccels"],
            capture_output=True, text=True, timeout=5,
            creationflags=get_subprocess_creationflags(),
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if line and line not in ("Hardware acceleration methods:",):
                supported.append(line)
    except Exception:
        pass
    return supported


def run_all_checks() -> Dict[str, DepStatus]:
    checks = {}

    # CLI tools
    for tool in ["ffmpeg", "ffprobe", "7z", "tesseract", "sox"]:
        checks[tool] = check_executable(tool)

    # LibreOffice (optional — unlocks full Office format conversion & bulk Office -> PDF)
    lo_bin = "soffice" if shutil.which("soffice") else "libreoffice"
    lo_status = check_executable(lo_bin)
    if not lo_status.available:
        lo_status.note = "Optional: install LibreOffice for DOC/DOCX/ODT/XLSX/PPTX conversions"
    checks["libreoffice"] = lo_status

    # Python packages
    py_pkgs = [
        ("PIL", "Pillow"),
        ("cv2", "OpenCV"),
        ("mutagen", "Mutagen"),
        ("soundfile", "SoundFile"),
        ("sounddevice", "SoundDevice"),
        ("pydub", "PyDub"),
        ("py7zr", "py7zr"),
        ("pypdf", "pypdf"),
        ("fitz", "PyMuPDF"),
        ("pdf2docx", "pdf2docx"),
        ("docx", "python-docx"),
        ("pytesseract", "pytesseract"),
        ("qrcode", "qrcode"),
        ("magic", "python-magic"),
        ("psutil", "psutil"),
        ("humanize", "humanize"),
        ("send2trash", "send2trash"),
    ]
    for imp, name in py_pkgs:
        checks[name] = check_python_package(imp, name)

    return checks
