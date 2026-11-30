"""OmniTool Studio entry point."""

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

# Ensure project root is importable when launched from anywhere
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.constants import APP_NAME
from src.core.logger import logger
from src.core.settings import Settings
from src.ui.main_window import MainWindow


def main():
    logger.info("Starting %s", APP_NAME)
    Settings().ensure_output_dir()
    Settings().ensure_tmp_dir()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("omnitool-studio")

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
