#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo "=== Installing OmniTool Studio on Zorin OS ==="

# 1. Ensure virtual environment and Python dependencies
if [[ ! -d ".venv" ]]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

if ! .venv/bin/python -c "import PySide6, PIL, fitz, pdf2docx, docx, mutagen, py7zr, qrcode, psutil" 2>/dev/null; then
    echo "Installing Python dependencies..."
    .venv/bin/python -m pip install --upgrade pip setuptools wheel
    .venv/bin/pip install -r requirements.txt
else
    echo "Python virtual environment & core packages already present."
fi

# 2. Install CLI launcher into ~/.local/bin/omnitool-studio
BIN_DIR="$HOME/.local/bin"
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/omnitool-studio" <<EOF
#!/usr/bin/env bash
exec "$PROJECT_DIR/.venv/bin/python" "$PROJECT_DIR/main.py" "\$@"
EOF
chmod +x "$BIN_DIR/omnitool-studio"

# 3. Install icon into user hicolor icon theme
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
mkdir -p "$ICON_DIR"
cp "$PROJECT_DIR/resources/icon.svg" "$ICON_DIR/omnitool-studio.svg"

# 4. Install .desktop entry into ~/.local/share/applications/
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
cat > "$APP_DIR/omnitool-studio.desktop" <<EOF
[Desktop Entry]
Name=OmniTool Studio
Comment=All-in-One Offline Media & File Utility for Linux
Exec=$BIN_DIR/omnitool-studio %U
Icon=$ICON_DIR/omnitool-studio.svg
Terminal=false
Type=Application
Categories=AudioVideo;Utility;FileTools;
StartupNotify=true
StartupWMClass=omnitool-studio
EOF
chmod +x "$APP_DIR/omnitool-studio.desktop"

# 5. Install AppStream metainfo into ~/.local/share/metainfo/
META_DIR="$HOME/.local/share/metainfo"
mkdir -p "$META_DIR"
cp "$PROJECT_DIR/resources/io.github.cyrus_hackman.omnitool_studio.metainfo.xml" \
    "$META_DIR/io.github.cyrus_hackman.omnitool_studio.metainfo.xml"

# Refresh desktop menu & icon caches if utilities exist
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APP_DIR" || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
fi

echo ""
echo "Installation complete!"
echo "  - App Menu: Search 'OmniTool Studio' in your Zorin OS menu"
echo "  - CLI:      $BIN_DIR/omnitool-studio"
echo "  - Desktop:  $APP_DIR/omnitool-studio.desktop"
