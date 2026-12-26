<div align="center">

<img src="resources/icon.svg" alt="OmniTool Studio" width="120" height="120"/>

# OmniTool Studio

**The all-in-one offline media & file powerhouse for Linux**

[![Version](https://img.shields.io/badge/version-1.5.0-6366f1?style=for-the-badge&logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0xMiAyQzYuNDggMiAyIDYuNDggMiAxMnM0LjQ4IDEwIDEwIDEwIDEwLTQuNDggMTAtMTBTMTcuNTIgMiAxMiAyeiIvPjwvc3ZnPg==)](https://github.com/Cyrus-Hackman/OmniTool-Studio)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![PySide6](https://img.shields.io/badge/PySide6-6.x-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython/)
[![License](https://img.shields.io/badge/license-MIT-f59e0b?style=for-the-badge)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20Android-e11d48?style=for-the-badge)](https://github.com/Cyrus-Hackman/OmniTool-Studio/releases)
[![Tests](https://img.shields.io/badge/tests-20%20passing-22c55e?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
[![Tests](https://img.shields.io/badge/tests-45%20passing-22c55e?style=for-the-badge&logo=pytest&logoColor=white)](tests/)

<br/>

> 🔒 **100% offline.** No account. No cloud. No subscription. Everything runs on your machine.

<br/>

[✨ Features](#-features) · [🚀 Quick Start](#-quick-start) · [📋 Changelog](CHANGELOG.md) · [🛠 Development](#-development) · [📦 Packaging](#-packaging) · [🧪 Testing](#-testing)

</div>

---

## ✨ Features

OmniTool Studio packs **12 fully functional modules** into one polished, dark-themed desktop application.

<table>
<tr>
<td width="50%" valign="top">

### 🎵 Audio Tools
- **Waveform Cutter & Trimmer** — visual waveform, millisecond precision
- **Compressor** — adjustable bitrate, sample rate, mono/stereo, estimated output size
- **Batch Converter** — MP3, WAV, FLAC, AAC, OGG, M4A and more
- **Merger** — reorder tracks, configurable silence gaps
- **Audio Extractor** — rip audio from any video, re-encode or preserve
- **LUFS / Peak Normalizer** — broadcast-standard loudness control
- **Speed Changer** — pitch-preserving tempo adjustment
- **Silence Remover** — smart detection and trimming
- **Metadata Editor** — title, artist, album, year, genre, cover art via Mutagen
- **Microphone Recorder** — device selection, local save

</td>
<td width="50%" valign="top">

### 🎬 Video Tools
- **Compressor** — H.264 / H.265 / AV1, CRF controls, HW acceleration + CPU fallback
  - *Visually Lossless* mode: minimal perceptual quality loss
  - *True Lossless* mode: genuine lossless codecs, no silent changes
  - Never upscales or silently alters frame rate
- **Cutter** — stream-copy or frame-accurate re-encode
- **Merger** — multi-clip with resolution & codec compatibility check
- **Batch Converter** — MP4, MKV, MOV, AVI, WEBM
- **Video → GIF** — region select, frame rate & dimensions
- **Rotator / Flipper** — 90°, 180°, 270°, H/V flip
- **Resizer** — common presets + custom aspect-ratio-safe dimensions
- **Screenshot & Thumbnails** — single frames or full thumbnail sheets
- **Subtitle Tools** — extract, mux, convert SRT / ASS
- **Watermark** — text or image, position, opacity, size

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🖼 Image Tools
- Compress, convert, resize, crop, rotate, flip
- Live **Before / After** side-by-side preview
- Brightness, contrast & saturation sliders
- Text watermarking
- EXIF inspector & **privacy-safe metadata stripper**
- Batch processing across JPEG, PNG, WEBP, BMP, TIFF

</td>
<td width="50%" valign="top">

### 📄 PDF & Document Tools
- Merge · Split · Extract pages · Rotate pages
- **Custom PDF Page Splitting** — enter ranges such as `1-5, 6-10, 11-14`; preview named outputs, choose an output folder, track export progress, and add collision suffixes or overwrite existing files
- Compress PDFs
- **Universal & Bulk Document Converter** — convert 10+ files at once across PDF, DOCX, DOC, ODT, RTF, TXT, MD, HTML, XLSX, XLS, ODS, CSV, PPTX, PPT, ODP, and images with fast shared-profile LibreOffice batching, per-file error isolation, and pure-Python fallbacks
- **PDF → Word (`.docx`)** — single or bulk layout-preserving conversion (headings, paragraphs, tables, borders, columns & images) with offline Tesseract OCR fallback for scanned PDFs
- Images → PDF (EXIF-aware orientation)
- Extract text — offline Tesseract OCR for scanned docs
- PDF metadata viewer

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🗜 File Compressor & Archive Manager
- Create and extract **ZIP · 7Z · TAR · TAR.GZ · TAR.BZ2 · TAR.XZ**
- Password-protected archives (AES where supported)
- Browse archive contents before extracting
- Selective extraction, batch extraction
- Compression ratio & size-savings display
- Zip-slip attack prevention

</td>
<td width="50%" valign="top">

### 🔧 Utilities
- **Batch File Renamer** — find/replace, prefix/suffix, sequential numbering, date-based
- **SHA-256 Duplicate Finder** — hash-based, preview before any action, never auto-deletes
- **File Splitter & Joiner** — configurable chunk sizes
- **Checksum Generator / Verifier** — MD5, SHA-1, SHA-256, SHA-512
- **Metadata Inspector** — deep file info
- **Folder Size Analyzer**
- **QR Code Generator** — PNG & SVG export
- **Text Utilities** — case conversion, word count, encoding tools
- **Color Picker**

</td>
</tr>
</table>

### 📊 Dashboard · ⏳ Processing Queue · 🕒 History · ⚙ Settings

| Module | Highlights |
|--------|-----------|
| **Dashboard** | Quick-access cards, recent files, live queue summary, storage & system telemetry, favourite tools |
| **Processing Queue** | Sequential or 2-worker parallel, pause / resume / cancel / retry, speed & ETA display |
| **History** | SQLite-backed full job log, re-open output folder with one click |
| **Settings** | Dark / Light theme, global output folder (live-refreshes all tabs on save), CPU threads, HW acceleration policy, overwrite conflict resolution |

---

## 🚀 Quick Start

Download the latest installer from [**GitHub Releases**](https://github.com/Cyrus-Hackman/OmniTool-Studio/releases) — choose the format for your system:

| Platform | Package | Install |
|----------|---------|---------|
| **Linux** (Zorin OS / Ubuntu / Debian `amd64`) | `.deb` | `sudo apt install ./omnitool-studio_1.5.0_amd64.deb` |
| **Windows 10 / 11** (`x64`) | `.exe` | Download `OmniToolStudio-1.5.0-Setup.exe` and double-click to install |
| **Android** (`8.0+`, Companion App) | `.apk` | Download `OmniToolStudio-1.5.0-Android.apk` and install on your phone |

### Or install from source (Linux)

```bash
bash ~/Desktop/OmniTool-Studio/install.sh
```

Then launch from your **Zorin OS app menu** — search `OmniTool Studio` — or via terminal:

```bash
omnitool-studio
```

> **Output files** are saved to `~/OmniTool-Output` (on Linux) or `%USERPROFILE%\OmniTool-Output` (on Windows) by default — accessible directly from your file manager. Change it any time in **Settings → Default Output**.

---

## 🛠 Development

### Prerequisites

```bash
# System packages
sudo apt install -y git python3 python3-venv ffmpeg sox flac \
  tesseract-ocr p7zip-full poppler-utils qpdf libmagic1 \
  libsndfile1 libportaudio2 portaudio19-dev libgl1

# Clone & set up
git clone https://github.com/Cyrus-Hackman/OmniTool-Studio.git
cd OmniTool-Studio
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt    # or run scripts/setup.sh
```

### Run from source

```bash
source .venv/bin/activate
python main.py
```

### Project layout

```
OmniTool-Studio/
├── main.py                   # Entry point
├── install.sh                # One-shot Linux desktop installer
├── CHANGELOG.md              # Release notes & version history
├── resources/                # SVG & Windows .ico icons
├── scripts/
│   ├── build_deb.sh          # Build Debian/Ubuntu/Zorin .deb package
│   ├── build_windows.ps1     # Build Windows portable zip & Setup.exe
│   └── omnitool-studio.iss   # Inno Setup Windows installer script
├── src/
│   ├── core/                 # Settings, queue, FFmpeg runner, platform utils, file safety
│   ├── tools/
│   │   ├── audio/            # Audio engine + view
│   │   ├── video/            # Video engine + view
│   │   ├── image/            # Image engine + view
│   │   ├── pdf/              # PDF engine + view
│   │   ├── files/            # Archive, converter, file manager
│   │   └── utils/            # Utilities engine + view
│   └── ui/
│       ├── main_window.py    # Root window & sidebar
│       ├── theme.py          # Dark/Light stylesheet
│       ├── views/            # Dashboard, Queue, History, Settings
│       └── widgets/          # Card, DropZone, FilePickerRow, Toast
└── tests/
    └── test_engines.py       # 20 integration tests
```

---

## 🧪 Testing

```bash
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen pytest -v
```

```
✅ 20 passed  ·  0 failed  ·  ~23s
```

Covers: file safety, zip-slip prevention, audio / video / image / PDF / archive engines, odd-dimension & portrait video compression, true lossless & WebM video handling, processing queue, main window instantiation, EXIF orientation, concurrent Settings writes, empty output-dir fallback, and cross-platform utils.

---

## 📦 Packaging

**Linux (`.deb` installer):**
```bash
source .venv/bin/activate
./scripts/build_deb.sh
```
Produces `dist/omnitool-studio_1.5.0_amd64.deb`.

**Windows (`Setup.exe` + portable `.zip`):**
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -DownloadFFmpeg
```
Produces `dist\OmniToolStudio-1.5.0-Setup.exe` and `dist\OmniToolStudio-1.5.0-Windows-x64.zip`.

---

## 🧰 Tech Stack

| Layer | Technology |
|-------|-----------|
| GUI Framework | PySide6 (Qt 6) |
| Audio / Video | FFmpeg · FFprobe · pydub · sounddevice · Mutagen |
| Image Processing | Pillow · OpenCV (headless) |
| PDF | PyMuPDF · pypdf · pdf2image · pytesseract |
| Archives | py7zr · Python `zipfile` · `tarfile` |
| Storage | SQLite (via Python stdlib) |
| Packaging | PyInstaller |
| Quality | pytest · pytest-qt · ruff |

---

## 🔐 Privacy & Safety

- **Zero network calls** — works fully offline, always
- **Zip-slip protection** — archive extraction is sandboxed with `Path.is_relative_to()`
- **Never auto-deletes** — the duplicate finder and all destructive tools require explicit user action
- **No data collection** — no telemetry, no analytics, no accounts
- **Output safety** — configurable conflict policies: auto-rename, skip, or overwrite

---

## 👤 Author & Contact

<table>
<tr>
<td align="center" width="120">
<img src="https://github.com/Cyrus-Hackman.png" width="80" height="80" style="border-radius:50%"/><br/>
<b>Cyrus Hackman</b>
</td>
<td valign="top" style="padding-left: 16px;">

**OmniTool Studio** is designed, built, and maintained by **Cyrus Hackman**.

| | |
|--|--|
| 🐙 GitHub | [@Cyrus-Hackman](https://github.com/Cyrus-Hackman) |
| 📧 Email | [cyrusapenteng11@gmail.com](mailto:cyrusapenteng11@gmail.com) |
| 📦 Repository | [OmniTool-Studio](https://github.com/Cyrus-Hackman/OmniTool-Studio) |

Found a bug? Have a feature request? Feel free to [open an issue](https://github.com/Cyrus-Hackman/OmniTool-Studio/issues) or reach out by email.

</td>
</tr>
</table>

---

## 📄 License

MIT © 2024–2026 [Cyrus Hackman](https://github.com/Cyrus-Hackman) — [cyrusapenteng11@gmail.com](mailto:cyrusapenteng11@gmail.com)

Permission is hereby granted, free of charge, to any person obtaining a copy of this software to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies, subject to the MIT License terms.

---

<div align="center">

Made with ❤️ for the Linux desktop &nbsp;·&nbsp; Built on Zorin OS

**[⬆ Back to top](#omnitool-studio)**

<br/>

[![GitHub followers](https://img.shields.io/github/followers/Cyrus-Hackman?style=social)](https://github.com/Cyrus-Hackman)
&nbsp;
[![GitHub stars](https://img.shields.io/github/stars/Cyrus-Hackman/OmniTool-Studio?style=social)](https://github.com/Cyrus-Hackman/OmniTool-Studio/stargazers)

</div>
