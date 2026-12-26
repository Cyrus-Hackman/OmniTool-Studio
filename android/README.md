# OmniTool Studio — Android Companion (Kotlin + Jetpack Compose)

A lightweight, **100% offline** Android companion app for OmniTool Studio.

- **Zero internet permission** (`android.permission.INTERNET` is intentionally omitted).
- **Built entirely in GitHub Actions** (`.github/workflows/android-apk.yml`) — no local Android SDK or Gradle required.

## Included Tools
- **Image Compressor & Converter** — JPEG / WEBP / PNG, quality slider, max-width resize, save to Gallery & Share.
- **PDF Tools** — Images → PDF, Compress PDF (raster optimization), PDF → PNG pages.
- **ZIP Compressor** — create ZIP archives and extract safely with Zip-Slip path validation.
- **Checksum Generator & Verifier** — MD5, SHA-1, SHA-256, SHA-512 with paste-to-verify.
- **QR Code Generator** — high-res PNG generation with Save & Share.
- **Text Utilities** — word/character/line counters, case converters, trim, remove blanks, deduplicate, sort.

## Download the APK
Download `OmniToolStudio-*-Android.apk` from:
- **GitHub Releases** (on every `v*` tag), or
- **GitHub Actions → `Build Android Companion (.apk)` → Artifacts**.
