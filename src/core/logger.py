"""Structured logging configuration for OmniTool Studio."""

import logging
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path
from platformdirs import user_data_dir
from src.core.constants import APP_ID
from src.core.platform_utils import current_user_id


def _fallback_log_dir() -> Path:
    return Path(tempfile.gettempdir()) / f"omnitool-studio-{current_user_id()}" / "logs"


def setup_logger(name: str = "omnitool") -> logging.Logger:
    """Configure and return the application logger."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    try:
        log_dir = Path(user_data_dir(APP_ID)) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_dir = _fallback_log_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "omnitool.log"

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


logger = setup_logger()


def get_log_file_path() -> Path:
    p = Path(user_data_dir(APP_ID)) / "logs" / "omnitool.log"
    if p.exists():
        return p
    return _fallback_log_dir() / "omnitool.log"
