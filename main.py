"""OmniTool Studio entry point."""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

# Ensure project root is importable when launched from anywhere
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.constants import APP_AUTHOR, APP_NAME, APP_VERSION
from src.core.logger import logger
from src.core.platform_utils import prepend_bundled_bin_to_path
from src.core.settings import Settings
from src.ui.main_window import MainWindow


def main():
    prepend_bundled_bin_to_path()
    args = sys.argv[1:]
    if "--version" in args or "-v" in args:
        print(f"{APP_NAME} {APP_VERSION} by {APP_AUTHOR}")
        return
    if "--help" in args or "-h" in args:
        print(
            f"{APP_NAME} {APP_VERSION}\n"
            "Usage: omnitool-studio [OPTIONS]\n\n"
            "Options:\n"
            "  -h, --help        Show this help message and exit\n"
            "  -v, --version     Show version information and exit\n"
            "  --smoke-test      Initialize GUI/deps and exit (for packaging verification)\n"
        )
        return

    logger.info("Starting %s", APP_NAME)
    Settings().ensure_output_dir()
    Settings().ensure_tmp_dir()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("omnitool-studio")

    win = MainWindow()
    if "--smoke-test" in args:
        from src.core.deps import run_all_checks
        checks = run_all_checks()
        missing_py = [
            k for k, v in checks.items()
            if not v.available and k not in ("ffmpeg", "ffprobe", "7z", "tesseract", "sox", "libreoffice")
        ]
        if missing_py:
            print(f"SMOKE_TEST_FAIL: missing python packages: {missing_py}", file=sys.stderr)
            sys.exit(1)
        if win.windowIcon().isNull():
            print("SMOKE_TEST_FAIL: window icon failed to load", file=sys.stderr)
            sys.exit(1)
        print(f"SMOKE_TEST_OK: {APP_NAME} {APP_VERSION}")
        return

    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
