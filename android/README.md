# OmniTool Studio — Android App (Kotlin + Jetpack Compose)

A full-feature Android app for OmniTool Studio.

- **Local-first processing** with optional manual **GitHub Update Checker** (`android.permission.INTERNET`).
- **Built entirely in GitHub Actions** (`.github/workflows/android-apk.yml`) — no local Android SDK or Gradle required.

## Included Tools (All 12 Modules)
- **Image Suite** — JPEG / WEBP / PNG / BMP / ICO convert & compress, **batch multi-image conversion**, resize, crop (Free, 1:1, 16:9, 4:3, 9:16), rotate/flip, brightness/contrast/saturation, text watermark, EXIF inspector & strip.
- **PDF Suite** — Merge, Split / Extract (**single & multi-range `;`**), Rotate, Compress, Images → PDF, PDF → PNG, Text & Info extraction, and **PDF → Word (.docx)** export (`pdfbox-android` + `PdfRenderer`).
- **Audio Suite** — Cut/Trim, **Remove Middle (WAV)**, **Merge WAVs**, **Waveform preview**, Extract from Video, WAV Tools (peak normalize, speed, silence remover), Microphone Recorder with **live level meter**, Metadata Inspector.
- **Video Suite** — Cut/Trim (with size estimate), **Merge MP4s**, **Rotate (lossless orientation hint)**, Video → GIF (pure-Kotlin GIF89a encoder), Frame & 3×3 Thumbnail Sheet, **SRT ↔ VTT Subtitle Converter**, Extract Audio, Metadata Inspector.
- **Archive Manager** — Create ZIP & TAR.GZ, **Repack ZIP → TAR.GZ**, browse archives, extract safely (ZIP & GZ) with Zip-Slip path validation.
- **Universal Bulk Document Converter** — Multi-select **DOCX / XLSX / PPTX / TXT / MD / HTML / CSV** → **PDF / DOCX / HTML / TXT** via pure-Kotlin OOXML + coroutine queue with per-file error isolation.
- **File Manager** — SAF folder browser & size analyzer with Share action.
- **Utilities Hub** — Checksums (MD5/SHA-1/SHA-256/SHA-512), QR Code Generator (**PNG & SVG**), Text Utilities, SHA-256 Duplicate Finder, Batch Renamer (**with live Before → After preview**), File Splitter & Joiner, **Generic File Metadata Inspector**, Color Picker.
- **Processing Queue** — Coroutine-backed queue with live progress, cancel, and clear finished.
- **History** — Persistent local SQLite history (`omnitool_studio.db`).
- **Dashboard & Settings** — Live processed counts, free storage display, persistent Dark/Light theme, **Startup Page & Overwrite Policy**, **In-App Log Viewer (`omnitool.log`)**, **Device Codec Diagnostics (`MediaCodecList`)**, and **Manual GitHub Update Checker**.

> **Desktop-only engine note:**
> Full-fidelity visual Office rendering (LibreOffice), hardware HEVC/AV1/VP9 transcoding & subtitle burn-in (FFmpeg CLI), and 7z/RAR archives remain desktop-only because they require large external binaries.

## Download the APK
Download `OmniToolStudio-*-Android.apk` from:
- **GitHub Releases** (on every `v*` tag), or
- **GitHub Actions → `Build Android Companion (.apk)` → Artifacts**.
