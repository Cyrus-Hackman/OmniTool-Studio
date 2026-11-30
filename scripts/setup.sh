#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

echo "=== OmniTool Studio Setup (Zorin OS / Ubuntu) ==="

if [[ ! -d ".venv" ]]; then
    python3 -m venv .venv
fi

source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt

# Install user-local desktop launcher (no root required)
APP_DIR="$HOME/.local/share/applications"
mkdir -p "$APP_DIR"
sed "s|/home/cyrus/Desktop/OmniTool-Studio|$PROJECT_DIR|g" \
    "$PROJECT_DIR/resources/omnitool-studio.desktop" > "$APP_DIR/omnitool-studio.desktop"
chmod +x "$APP_DIR/omnitool-studio.desktop"

echo "Setup complete! Launch with: $PROJECT_DIR/.venv/bin/python $PROJECT_DIR/main.py"
