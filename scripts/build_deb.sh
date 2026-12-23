#!/usr/bin/env bash
set -euo pipefail
umask 022

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

if [[ ! -d ".venv" ]]; then
    echo "Error: .venv not found. Run ./scripts/setup.sh first." >&2
    exit 1
fi

if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "Error: dpkg-deb is required to build a .deb package." >&2
    exit 1
fi

source .venv/bin/activate

APP_NAME_PKG="omnitool-studio"
VERSION="$(python -c 'from src.core.constants import APP_VERSION; print(APP_VERSION)')"
ARCH="$(dpkg --print-architecture)"
DIST_BUNDLE="$PROJECT_DIR/dist/OmniToolStudio"
STAGE_DIR="$PROJECT_DIR/build/deb/${APP_NAME_PKG}_${VERSION}_${ARCH}"
DEB_OUT="$PROJECT_DIR/dist/${APP_NAME_PKG}_${VERSION}_${ARCH}.deb"

if [[ "${1:-}" == "--reuse-bundle" ]] && [[ -x "$DIST_BUNDLE/OmniToolStudio" ]]; then
    echo "=== [1/5] Reusing existing PyInstaller bundle (${VERSION}, ${ARCH}) ==="
else
    echo "=== [1/5] Building PyInstaller bundle (${VERSION}, ${ARCH}) ==="
    pyinstaller --clean --noconfirm "$PROJECT_DIR/omnitool-studio.spec"
fi

if [[ ! -x "$DIST_BUNDLE/OmniToolStudio" ]]; then
    echo "Error: Expected binary not found at $DIST_BUNDLE/OmniToolStudio" >&2
    exit 1
fi

echo "=== [2/5] Running frozen binary smoke test ==="
"$DIST_BUNDLE/OmniToolStudio" --version
if [[ "${OMNITOOL_SKIP_GUI_SMOKE:-0}" == "1" ]]; then
    echo "Skipping GUI smoke test (OMNITOOL_SKIP_GUI_SMOKE=1)."
else
    QT_QPA_PLATFORM=offscreen "$DIST_BUNDLE/OmniToolStudio" --smoke-test
fi

echo "=== [3/5] Staging Debian package directory ==="
rm -rf "$STAGE_DIR"
mkdir -p \
    "$STAGE_DIR/DEBIAN" \
    "$STAGE_DIR/opt/omnitool-studio" \
    "$STAGE_DIR/usr/bin" \
    "$STAGE_DIR/usr/share/applications" \
    "$STAGE_DIR/usr/share/metainfo" \
    "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps" \
    "$STAGE_DIR/usr/share/icons/hicolor/256x256/apps" \
    "$STAGE_DIR/usr/share/doc/${APP_NAME_PKG}"

# Copy PyInstaller onedir bundle into /opt/omnitool-studio
cp -a "$DIST_BUNDLE/." "$STAGE_DIR/opt/omnitool-studio/"

# Normalize permissions inside /opt/omnitool-studio
find "$STAGE_DIR/opt/omnitool-studio" -type d -exec chmod 755 {} +
find "$STAGE_DIR/opt/omnitool-studio" -type f ! -perm /111 -exec chmod 644 {} +
find "$STAGE_DIR/opt/omnitool-studio" -type f -perm /111 -exec chmod 755 {} +
chmod 755 "$STAGE_DIR/opt/omnitool-studio/OmniToolStudio"

# CLI launcher in /usr/bin
cat > "$STAGE_DIR/usr/bin/omnitool-studio" <<'EOF'
#!/bin/sh
exec /opt/omnitool-studio/OmniToolStudio "$@"
EOF
chmod 755 "$STAGE_DIR/usr/bin/omnitool-studio"

# Desktop entry in /usr/share/applications
cat > "$STAGE_DIR/usr/share/applications/omnitool-studio.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Name=OmniTool Studio
GenericName=Offline Media & File Utility
Comment=All-in-One Offline Media & File Utility for Linux
Exec=/usr/bin/omnitool-studio %U
Icon=omnitool-studio
Terminal=false
Type=Application
Categories=Utility;AudioVideoEditing;FileTools;
Keywords=ffmpeg;audio;video;image;pdf;archive;converter;compressor;
StartupNotify=true
StartupWMClass=omnitool-studio
EOF
chmod 644 "$STAGE_DIR/usr/share/applications/omnitool-studio.desktop"
if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$STAGE_DIR/usr/share/applications/omnitool-studio.desktop"
fi

# AppStream metainfo (provides MIT license & rich metadata to GNOME/Zorin Software Center)
METAINFO_SRC="$PROJECT_DIR/resources/io.github.cyrus_hackman.omnitool_studio.metainfo.xml"
METAINFO_DST="$STAGE_DIR/usr/share/metainfo/io.github.cyrus_hackman.omnitool_studio.metainfo.xml"
cp "$METAINFO_SRC" "$METAINFO_DST"
chmod 644 "$METAINFO_DST"
if command -v appstreamcli >/dev/null 2>&1; then
    appstreamcli validate --no-net "$METAINFO_DST"
fi

# Install SVG icon and render a 256x256 PNG icon using QtSvg
cp "$PROJECT_DIR/resources/icon.svg" \
    "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps/omnitool-studio.svg"
chmod 644 "$STAGE_DIR/usr/share/icons/hicolor/scalable/apps/omnitool-studio.svg"

QT_QPA_PLATFORM=offscreen python - "$PROJECT_DIR/resources/icon.svg" \
    "$STAGE_DIR/usr/share/icons/hicolor/256x256/apps/omnitool-studio.png" <<'PYEOF'
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

app = QApplication([])
renderer = QSvgRenderer(sys.argv[1])
if not renderer.isValid():
    raise RuntimeError(f"Invalid SVG icon: {sys.argv[1]}")
img = QImage(256, 256, QImage.Format_ARGB32)
img.fill(Qt.transparent)
painter = QPainter(img)
renderer.render(painter)
painter.end()
if not img.save(sys.argv[2], "PNG"):
    raise RuntimeError(f"Failed to save PNG icon: {sys.argv[2]}")
PYEOF
chmod 644 "$STAGE_DIR/usr/share/icons/hicolor/256x256/apps/omnitool-studio.png"

# Debian copyright file
cat > "$STAGE_DIR/usr/share/doc/${APP_NAME_PKG}/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: OmniTool Studio
Upstream-Contact: Cyrus Hackman <cyrusapenteng11@gmail.com>
Source: https://github.com/Cyrus-Hackman/OmniTool-Studio

Files: *
Copyright: 2024-2026 Cyrus Hackman <cyrusapenteng11@gmail.com>
License: MIT
 Permission is hereby granted, free of charge, to any person obtaining a copy
 of this software and associated documentation files (the "Software"), to deal
 in the Software without restriction, including without limitation the rights
 to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 copies of the Software, and to permit persons to whom the Software is
 furnished to do so, subject to the following conditions:
 .
 The above copyright notice and this permission notice shall be included in all
 copies or substantial portions of the Software.
 .
 THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 SOFTWARE.
EOF
chmod 644 "$STAGE_DIR/usr/share/doc/${APP_NAME_PKG}/copyright"

echo "=== [4/5] Writing DEBIAN control & maintainer scripts ==="
INSTALLED_SIZE="$(du -sk "$STAGE_DIR" --exclude=DEBIAN | cut -f1)"

cat > "$STAGE_DIR/DEBIAN/control" <<EOF
Package: ${APP_NAME_PKG}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_SIZE}
Maintainer: Cyrus Hackman <cyrusapenteng11@gmail.com>
Homepage: https://github.com/Cyrus-Hackman/OmniTool-Studio
Depends: ffmpeg, sox, libsox-fmt-all, p7zip-full | 7zip, poppler-utils, qpdf, tesseract-ocr, libmagic1t64 | libmagic1, libsndfile1, libportaudio2, libgl1, libegl1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-xinerama0, libxcb-icccm4, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xfixes0, libdbus-1-3, xdg-utils
Recommends: flac, lame, vorbis-tools, opus-tools, gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, gstreamer1.0-libav, libreoffice
Description: All-in-one offline media and file utility for Linux
 OmniTool Studio is a fast, offline, local-first desktop utility built with
 Python 3 and PySide6 for Zorin OS, Ubuntu, and Debian-based Linux distributions.
 .
 Includes Audio Tools, Video Compressor/Cutter/Converter (H.264/HEVC/AV1),
 Image Tools, Archive Manager (ZIP/7Z/TAR), Universal File Converter,
 PDF & OCR Tools, File Manager, Duplicate Finder, Batch Renamer, and more.
EOF
chmod 644 "$STAGE_DIR/DEBIAN/control"

cat > "$STAGE_DIR/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e

if [ "$1" = "configure" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
    fi
fi

exit 0
EOF
chmod 755 "$STAGE_DIR/DEBIAN/postinst"

cat > "$STAGE_DIR/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e

if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
    fi
fi

exit 0
EOF
chmod 755 "$STAGE_DIR/DEBIAN/postrm"

echo "=== [5/5] Building .deb archive (xz compression) ==="
# Ensure strict Debian permissions across the entire staging tree (including DEBIAN/)
find "$STAGE_DIR" -type d -exec chmod 755 {} +
chmod 755 "$STAGE_DIR/DEBIAN" "$STAGE_DIR/DEBIAN/postinst" "$STAGE_DIR/DEBIAN/postrm"
chmod 644 "$STAGE_DIR/DEBIAN/control"
rm -f "$DEB_OUT"
dpkg-deb --root-owner-group -Zxz --build "$STAGE_DIR" "$DEB_OUT"

echo ""
echo "Debian package built successfully:"
echo "  File: $DEB_OUT"
echo "  Size: $(du -h "$DEB_OUT" | cut -f1)"
echo "Inspect with:  dpkg-deb --info $DEB_OUT"
echo "Install with:  sudo apt install $DEB_OUT"
