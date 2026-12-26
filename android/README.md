# OmniTool Studio — Android Companion (Kotlin + Jetpack Compose)

A lightweight, **100% offline** Android companion app for OmniTool Studio.

- **Zero internet permission** (`android.permission.INTERNET` is intentionally omitted).
- **Built entirely in GitHub Actions** (`.github/workflows/android-apk.yml`) — no local Android SDK or Gradle required.

## Included Tools (All 12 Modules)
- **Image Suite** — JPEG / WEBP / PNG convert & compress, resize, crop (Free, 1:1, 16:9, 4:3, 9:16), rotate/flip, brightness/contrast/saturation, text watermark, EXIF inspector & strip.
- **PDF Suite** — Merge, Split / Extract (page ranges), Rotate, Compress, Images → PDF, PDF → PNG, Text & Info extraction (powered by `pdfbox-android` + `PdfRenderer`).
- **Audio Suite** — Cut/Trim, Extract from Video, WAV Tools (peak normalize, speed, silence remover), Microphone Recorder, Metadata Inspector.
- **Video Suite** — Cut/Trim (lossless stream copy), Video → GIF (pure-Kotlin GIF89a encoder), Frame & 3×3 Thumbnail Sheet, Extract Audio, Metadata Inspector.
- **Archive Manager** — Create ZIP & TAR.GZ, browse archives, extract safely (ZIP & GZ) with Zip-Slip path validation.
- **Bulk Document Converter** — Multi-select TXT/MD/HTML/CSV → PDF/HTML/TXT via the background queue with per-file error isolation.
- **File Manager** — SAF folder browser & size analyzer with Share action.
- **Utilities Hub** — Checksums (MD5/SHA-1/SHA-256/SHA-512), QR Code Generator, Text Utilities, SHA-256 Duplicate Finder, Batch Renamer, File Splitter & Joiner, Color Picker.
- **Processing Queue** — Coroutine-backed queue with live progress, cancel, and clear finished.
- **History** — Persistent local SQLite history (`omnitool_studio.db`).
- **Dashboard & Settings** — Live processed counts, free storage display, persistent Dark/Light theme toggle.

> **Platform notes (100% offline, zero `INTERNET` permission):**
> Legacy Office conversion (`.doc`/`.docx`/`.xlsx`/`.pptx` via LibreOffice) and hardware transcoding / full subtitle burn-in (via FFmpeg CLI) remain desktop-only because they require large external binaries.

## Download the APK
Download `OmniToolStudio-*-Android.apk` from:
- **GitHub Releases** (on every `v*` tag), or
- **GitHub Actions → `Build Android Companion (.apk)` → Artifacts**.
