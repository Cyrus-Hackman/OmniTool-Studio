# OmniTool Studio

A fast, offline, local-first desktop media & file utility for **Zorin OS** and Ubuntu-based Linux distributions, built with **Python 3** and **PySide6**.

## Features

- **Dashboard**: Quick-action cards, recently processed files, live queue summary, storage & system telemetry.
- **Audio Tools**: Waveform cutter & middle trimmer, compressor with size estimation, batch converter, merger with silence gaps, video audio extractor, LUFS/Peak normalizer, pitch-preserving speed changer, silence remover, Mutagen metadata & cover art editor, microphone recorder.
- **Video Tools**: Compressor (H.264 / H.265 / AV1, hardware acceleration detection + CPU fallback, **Visually Lossless** vs **True Lossless** modes, never upscales or silently alters FPS), video cutter with preview, merger with compatibility check, batch converter, Video → GIF, rotator/flipper, resizer, screenshot & thumbnail sheets, subtitle extractor/muxer/converter, watermark tool, metadata viewer.
- **Image Tools**: Before & After live preview, compress, convert (JPG, PNG, WEBP, BMP, TIFF), resize, crop, rotate/flip, brightness/contrast/saturation adjustments, text watermark, batch processing, EXIF inspector & privacy stripper.
- **File Compressor & Archive Manager**: Create and extract ZIP, 7Z, TAR, TAR.GZ, TAR.BZ2, TAR.XZ with compression levels, optional passwords, content inspection, selective extraction, and batch extraction.
- **Universal File Converter**: Category-organized conversions across Audio, Video, Images, Documents, and Archives.
- **PDF & Document Tools**: Merge, split, extract pages, compress, rotate, Images → PDF, metadata & scanned-PDF detection with offline Tesseract OCR.
- **File Manager & Everyday Utilities**: Local File Manager (with safe Trash), Batch File Renamer, SHA-256 Duplicate Finder, File Splitter/Joiner, Checksum Generator/Verifier, Metadata Inspector, Folder Size Analyzer, QR Code Generator (PNG/SVG), Text Utilities, Color Picker.
- **Processing Queue & History**: Sequential or 2-worker queue with pause/resume/cancel/retry, progress/speed/ETA, SQLite history, and safe conflict resolution.

## Development Setup

```bash
cd ~/Desktop/OmniTool-Studio
chmod +x scripts/setup.sh scripts/build.sh
./scripts/setup.sh
```

Run the application:
```bash
.venv/bin/python main.py
```

Run automated tests:
```bash
.venv/bin/pytest -v
```

## Packaging (PyInstaller)

```bash
./scripts/build.sh
```
The standalone bundle is created under `dist/OmniToolStudio/`.
# OmniTool-Studio
# OmniTool-Studio
# OmniTool-Studio
