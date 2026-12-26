# Changelog

All notable changes to **OmniTool Studio** are documented in this file.

---

## [v1.8.0] — 2026-12-26

### 📱 Android Phase 4 (`OmniToolStudio-1.8.0-Android.apk`)
- **Hardware Video Transcode, Resize & Watermark:** Integrated official **`androidx.media3:media3-transformer:1.4.1`** for **H.264 / H.265 (HEVC)** encoding, **Original / 1080p / 720p / 480p** resize, **text watermark overlay**, and **mute/remove audio**.
- **Archive Expansion:** Integrated **Apache Commons Compress (`1.27.1`) + XZ (`1.10`)** for **Create `7z`**, **Create `TAR.BZ2`**, **Create `TAR.XZ`**, and **`TAR.GZ → ZIP` repack**.
- **GIF Image Export:** Wired `SimpleGifEncoder` into Image Tools (single & batch).
- **OpenDocument & RTF Conversion:** Added pure-Kotlin **`.odt`, `.ods`, `.odp`, and `.rtf`** text extraction → PDF / DOCX / HTML / TXT.
- **Microphone Input Device Selector:** Added `AudioManager` input device picker for recording.

---

## [v1.7.0] — 2026-12-26

### 📱 Android Feature Parity — Phases 1, 2 & 3 (`OmniToolStudio-1.7.0-Android.apk`)
- **Phase 1 — Settings, Utilities, Images, PDF & Archives:**
  - Enabled optional manual **GitHub Update Checker** (`android.permission.INTERNET`), **In-App Log Viewer** (`omnitool.log`), **Startup Page** & **Overwrite Policy** selectors, and **Device Codec Diagnostics** (`MediaCodecList`).
  - Added **QR Code SVG export**, **Batch Rename Before → After preview**, and **Generic File Metadata Inspector** (MIME, exact size, magic header, SHA-256).
  - Added **Batch Multi-Image Conversion** plus pure-Kotlin **BMP** and **ICO** encoders.
  - Added **Multi-Range PDF Splitting** (`;`-separated ranges into named PDFs) and **Archive Repack (ZIP → TAR.GZ)**.
- **Phase 2 — Audio & Video:**
  - Added **WAV Waveform Visualization**, **Remove Middle Section**, **Merge WAVs**, and **Live Microphone Level Meter**.
  - Added **Merge Compatible MP4s**, **Lossless Rotate** (orientation metadata hint), **SRT ↔ VTT Subtitle Converter**, and **Estimated Output Size** readout.
- **Phase 3 — Universal Office OOXML Conversion:**
  - Added pure-Kotlin **`OfficeDocEngine`** enabling **DOCX / XLSX / PPTX / TXT / MD / HTML / CSV → PDF / DOCX / HTML / TXT** and **PDF → Word (.docx)** export with zero external binaries.

---

## [v1.6.0] — 2026-12-26

### 📱 Full-Feature Android App (All 12 Modules, 100% Offline)
- **Expanded Android APK (`OmniToolStudio-1.6.0-Android.apk`):** Upgraded the Kotlin + Jetpack Compose app to cover all 12 OmniTool Studio modules offline with zero `INTERNET` permission.
- **Image Suite:** Convert/compress (JPG/WEBP/PNG), resize, crop (Free, 1:1, 16:9, 4:3, 9:16), rotate/flip, brightness/contrast/saturation, text watermark, and EXIF inspect/strip.
- **PDF Suite:** Merge, Split/Extract by page range, Rotate, Compress, Images → PDF, PDF → PNG, and Text & Info extraction via `pdfbox-android` + `PdfRenderer`.
- **Audio Suite:** Trim, extract from video, WAV tools (peak normalize, speed, silence remover), microphone recorder, and metadata inspector.
- **Video Suite:** Lossless trim, Video → GIF (pure-Kotlin GIF89a encoder), frame capture & 3×3 thumbnail sheet, extract audio, and metadata inspector.
- **Archive Manager:** Create ZIP & TAR.GZ, browse archives, and safely extract (ZIP & GZ) with Zip-Slip protection.
- **Bulk Document Converter:** Multi-select TXT/MD/HTML/CSV → PDF/HTML/TXT via the coroutine queue with per-file error isolation.
- **File Manager & Utilities Hub:** SAF folder browser & size analyzer, Checksums, QR Code, Text Utils, SHA-256 Duplicate Finder, Batch Renamer, File Splitter & Joiner, and Color Picker.
- **Persistence & UI:** Local SQLite database (`omnitool_studio.db`), coroutine Processing Queue, History log, live dashboard counts, and persistent Dark/Light theme toggle.

---

## [v1.5.0] — 2026-12-26

### 📱 Android Companion App (Kotlin + Jetpack Compose)
- **New Offline Android APK (`OmniToolStudio-1.5.0-Android.apk`):** Added a native Kotlin + Jetpack Compose companion app under `android/` with **zero internet permission** — built entirely via GitHub Actions.
- **Included Mobile Tools:**
  - **Image Compressor & Converter** (JPEG / WEBP / PNG, quality slider, max-width resize, Save to Gallery & Share)
  - **PDF Tools** (Images → PDF, Compress PDF, PDF → PNG)
  - **ZIP Compressor** (create & safely extract with Zip-Slip path protection)
  - **Checksum Generator & Verifier** (MD5, SHA-1, SHA-256, SHA-512)
  - **QR Code Generator** (offline PNG export & Share)
  - **Text Utilities** (word/char/line counters, case converters, trim, deduplicate, sort)

---

## [v1.4.1] — 2026-12-25

### 🧰 Diagnostics, Updates & Release Pipeline
- **In-App Log Viewer:** Added a **View Log** button in **Settings** opening a tail viewer for `omnitool.log` (last 500 lines) with **Refresh** and **Open in System App**.
- **Optional Manual Update Checker:** Added a user-triggered **Check for Updates** button in **Settings → About OmniTool Studio** (never runs automatically, keeping the app 100% offline-first).
- **Release Pipeline Hardening:** Updated GitHub Actions to run the **full** `pytest` suite on both Linux and Windows and publish `SHA256SUMS.txt` alongside the `.deb` and `.exe` installers.

---

## [v1.4.0] — 2026-12-23

### 📄 Universal & Bulk Document Converter
- **Multi-Format Document Conversion:** Added full conversion support across `.pdf`, `.docx`, `.doc`, `.odt`, `.rtf`, `.txt`, `.md`, `.html`, `.htm`, `.xlsx`, `.xls`, `.ods`, `.csv`, `.pptx`, `.ppt`, `.odp`, and images → PDF using explicit LibreOffice filters (avoiding CLI filter hangs) plus built-in pure-Python fallbacks (`python-docx` + PyMuPDF `Story`) when LibreOffice is not installed.
- **Fast Bulk Conversion (10+ Docs at Once):** Added a reusable **`BulkDocConverterWidget`** shared between **Universal File Converter → Documents** and **PDF & Document Tools → Convert Docs (Bulk)** with drag-and-drop, **`+ Add Files…`**, **`+ Add Folder…`**, live count/compatibility warnings, collision-safe naming, and per-file error isolation. Compatible Office batches share a single warm LibreOffice headless profile for dramatically faster throughput.
- **Bulk PDF → Word (`.docx`):** Upgraded the **`PDF → Word (.docx)`** tab to accept multiple PDFs at once while keeping single-file custom naming, page ranges, and OCR detection.
- **Smart Routing & Format Safety:** Target format options dynamically show only technically valid conversions for selected files, and **File Manager** now routes Office/text documents straight into the Documents converter tab with the file preloaded.

---

## [v1.3.3] — 2026-12-17

### 📄 Custom PDF Page Splitting
- Added custom page range splitting with validation, output previews, descriptive filenames, selectable overwrite or collision suffix behavior, and queue progress reporting.
- Preserves PDF page content, dimensions, links, annotations, and document metadata where supported. Password-protected PDFs show a clear error.
- Added focused tests for range parsing, boundaries, filenames, collision handling, password protection, and splitting a 20-page PDF.

## [v1.3.2] — 2026-12-13

### 📦 Packaging, Licensing & Software Center Metadata
- **MIT AppStream Metainfo (`io.github.cyrus_hackman.omnitool_studio.metainfo.xml`):** Added `/usr/share/metainfo/` metadata declaring `<project_license>MIT</project_license>`, developer info, and release notes so GNOME Software / Zorin Software Center identifies the app as MIT Open Source instead of showing "Unknown License".
- **Root `LICENSE` & Windows Installer License:** Added MIT `LICENSE` to the repository root and wired it into the Windows Inno Setup wizard (`LicenseFile=..\LICENSE`).
- **Release Pipeline Validation:** Added `appstreamcli validate` checks to `scripts/build_deb.sh` and the GitHub Actions Linux build workflow.

---

## [v1.3.1] — 2026-12-10

### 📄 High-Fidelity PDF → Word (`.docx`) Layout Modes
- **Exact Page Layout Mode (New Default):** Preserves complex multi-column designs, colored banners, sidebars, borders, charts, and images 1:1 on a clean text-stripped background layer while placing all text inside transparent, borderless DrawingML floating textboxes (`wp:anchor`) at exact `(x, y)` coordinates with original font, size, style, and color.
- **LibreOffice Engine Mode:** Added optional `soffice --headless --infilter="writer_pdf_import"` conversion mode for native shapes and frames when LibreOffice is installed.
- **Flowing Document Mode:** Kept `pdf2docx` conversion available as an option for simple single-column documents requiring reflowable paragraphs and Word tables.

---

## [v1.3.0] — 2026-12-10

### 📄 Layout-Preserving PDF → Word (`.docx`) Conversion
- **PDF → Word Engine (`pdf2docx` + `python-docx`):** Converts native PDF documents into real, editable `.docx` files while preserving layout — headings, paragraphs, fonts, colors, tables/borders, columns, and embedded images.
- **Page Range & Scanned PDF OCR Support:** Supports converting specific pages (e.g. `1,3,5-8`) and optional offline Tesseract OCR reconstruction for scanned/image-only PDFs so scanned text becomes editable in Word.
- **New UI & Converter Integration:** Added a dedicated **`PDF → Word (.docx)`** tab in PDF & Document Tools and a **`PDF → Word Document (.docx)`** mode in the Universal File Converter's Documents tab, backed by the background processing queue with progress and cancellation support.

---

## [v1.2.0] — 2026-12-03

### 🎬 Video Compression & Video Tools Fixes
- **Verified Hardware Encoder Probing:** `detect_working_hw_encoders()` now runs a quick 1-frame verification probe (cached per session) so unusable encoders (e.g., unconfigured QSV/VAAPI drivers) are never advertised, and passes proper quality flags (`-global_quality` for QSV, `-cq` for NVENC, `-qp` for VAAPI) with dynamic DRI render-node selection.
- **Stream Mapping Safety:** Video compression, cutting, conversion, rotation, resizing, subtitle burn-in, and watermarking now map `-map 0:V:0` / `-map 0:a? -sn -dn` cleanly so embedded cover-art thumbnails, incompatible subtitle tracks, and `.mov` timecode streams (`tmcd`) no longer crash FFmpeg.
- **Odd-Dimension & 10-bit Video Support:** Automatically enforces even dimensions (`scale=trunc(iw/2)*2:trunc(ih/2)*2`) and `-pix_fmt yuv420p` on lossy/visually-lossless outputs so screen recordings and 10-bit/HDR clips encode reliably and play on phones, browsers, and WhatsApp.
- **Portrait Video Scaling Fix:** Resolution presets (e.g., `720p`, `1080p`) now automatically match portrait vs. landscape orientation instead of shrinking vertical videos into narrow landscape dimensions.
- **True Lossless Container & Audio Compatibility:** Added lossless `alac` audio muxing for `.mp4`/`.mov`, `flac` for `.mkv`, `pcm_s16le` for `.avi`, and `libaom-av1 -lossless 1` support when available.
- **`.webm` Transform Support:** Fixed crashes in Video Rotator, Resizer, Subtitle Burn-in, and Watermark when editing `.webm` files by auto-selecting `libvpx-vp9` + `libopus` instead of hardcoding `libx264`.
- **Better Size Estimates & UI Sync:** Improved compressed size estimates using source bitrate, aligned Visually Lossless CRF calculations, warned when a source is already small, and auto-switched preset tier to `Custom` when adjusting CRF or encoder speed.
- **Duration & Thumbnail Sheet Fixes:** Added stream-level duration fallback in `probe_media()` and fixed short-clip frame sampling in `generate_thumbnail_sheet()`.

### 🧵 Stability & Thread Safety
- Connected cross-thread signals (`ToastBus`, `ProcessingQueue`, `DashboardView`, `AudioToolsView` waveform loader, and `UtilitiesView` duplicate/folder scanners) with explicit `@Slot` decorators and `Qt.QueuedConnection` so background threads never touch GUI widgets directly.
- Guarded `ProcessingQueue` job progress and status updates with locks.

### 🛠 Other Improvements & Cross-Platform Support
- **Image Tools:** Cached live preview base image for smooth slider updates, added live preview for crop and text watermarks, and added cross-platform font fallbacks.
- **Audio, Archive & PDF Tools:** Prevented duplicate extensions (`.mp3.mp3`, `.wav.wav`, `.zip.zip`), drained waveform FFmpeg `stderr` cleanly, avoided blank metadata tags in FLAC/OGG, and validated PDF/image inputs before queuing.
- **Windows Compatibility:** Replaced POSIX-only `os.getuid()`, `SIGSTOP`/`SIGCONT`, and `xdg-open` calls with cross-platform helpers, added `mimetypes` fallback for `python-magic`, bundled multi-size Windows icon (`icon.ico`), and added automated Windows `Setup.exe` + Linux `.deb` release builds.

---

## [v1.0.0] — 2026-11-30

### 🎉 Initial Release
- **12 integrated modules:** Dashboard, Audio Tools, Video Tools, Image Tools, File Compressor & Archive Manager, Universal File Converter, PDF & OCR Tools, File Manager, Everyday Utilities, Processing Queue, History, and Settings.
- **User Attribution & Access:** Added Developer About/Contact panel in Settings and fixed output directory handling (`~/OmniTool-Output` default, live Settings refresh, and quick "Open in File Manager" button).
- **Packaging:** Added Zorin/Ubuntu/Debian `.deb` installer and `install.sh` setup script.
