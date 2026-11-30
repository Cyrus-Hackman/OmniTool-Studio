#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

source .venv/bin/activate
echo "=== Building OmniTool Studio with PyInstaller ==="
pyinstaller --clean --noconfirm omnitool-studio.spec

echo "Build complete! Output located in: $PROJECT_DIR/dist/OmniToolStudio"
