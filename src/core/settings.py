"""Application settings backed by SQLite."""

import json
import os
import sqlite3
import tempfile
import threading
from pathlib import Path
from platformdirs import user_data_dir
from src.core.constants import APP_ID
from src.core.platform_utils import current_user_id


class Settings:
    _instance = None
    _init_lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    inst = super().__new__(cls)
                    inst._init()
                    cls._instance = inst
        return cls._instance

    def _init(self):
        self._db_lock = threading.RLock()
        try:
            data_dir = Path(user_data_dir(APP_ID))
            data_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            data_dir = Path(tempfile.gettempdir()) / f"omnitool-studio-{current_user_id()}"
            data_dir.mkdir(parents=True, exist_ok=True)
        self._db_path = data_dir / "settings.db"
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._create_tables()
        self._defaults = {
            "theme": "dark",
            "output_dir": str(Path.home() / "OmniTool-Output"),
            "tmp_dir": str(Path(tempfile.gettempdir()) / f"omnitool-{current_user_id()}"),
            "cpu_threads": str(os.cpu_count() or 4),
            "hw_accel": "auto",
            "notifications": "true",
            "queue_parallel": "false",
            "audio_default_format": "mp3",
            "audio_default_bitrate": "192k",
            "video_default_codec": "h264",
            "video_default_crf": "23",
            "image_quality": "85",
            "language": "en",
            "start_page": "dashboard",
            "overwrite_policy": "rename",   # rename | skip | overwrite
            "recent_files": "[]",
            "favorite_tools": '["compress_video","cut_audio","compress_audio","convert_files"]',
        }

    def _create_tables(self):
        with self._db_lock:
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp   TEXT NOT NULL,
                    tool        TEXT NOT NULL,
                    input_path  TEXT,
                    output_path TEXT,
                    status      TEXT,
                    details     TEXT
                )
            """)
            self._conn.commit()

    def get(self, key: str, default=None):
        with self._db_lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
        if row:
            return row[0]
        return self._defaults.get(key, default)

    def set(self, key: str, value):
        with self._db_lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, str(value))
            )
            self._conn.commit()

    def get_bool(self, key: str, default=False) -> bool:
        v = self.get(key)
        if v is None:
            return default
        return v.lower() in ("true", "1", "yes")

    def get_int(self, key: str, default=0) -> int:
        try:
            return int(self.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_json(self, key: str, default=None):
        raw = self.get(key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except Exception:
            return default

    def set_json(self, key: str, value):
        self.set(key, json.dumps(value))

    def add_history(self, tool: str, input_path: str, output_path: str,
                    status: str, details: str = ""):
        from datetime import datetime
        with self._db_lock:
            self._conn.execute("""
                INSERT INTO history (timestamp, tool, input_path, output_path, status, details)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (datetime.now().isoformat(), tool, input_path, output_path, status, details))
            self._conn.commit()
            # keep recent_files list updated atomically with history insert
            recent = self.get_json("recent_files", [])
            entry = {"path": output_path or input_path, "tool": tool,
                     "time": datetime.now().isoformat()}
            recent = [r for r in recent if r.get("path") != entry["path"]]
            recent.insert(0, entry)
            self.set_json("recent_files", recent[:20])

    def get_history(self, limit=100):
        with self._db_lock:
            rows = self._conn.execute("""
                SELECT id, timestamp, tool, input_path, output_path, status, details
                FROM history ORDER BY id DESC LIMIT ?
            """, (limit,)).fetchall()
        return [{"id": r[0], "timestamp": r[1], "tool": r[2], "input": r[3],
                 "output": r[4], "status": r[5], "details": r[6]} for r in rows]

    def clear_history(self):
        with self._db_lock:
            self._conn.execute("DELETE FROM history")
            self._conn.commit()

    def ensure_output_dir(self) -> Path:
        p = Path(self.get("output_dir"))
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except OSError:
            fallback = Path(tempfile.gettempdir()) / f"omnitool-studio-{current_user_id()}" / "output"
            fallback.mkdir(parents=True, exist_ok=True)
            return fallback

    def ensure_tmp_dir(self) -> Path:
        p = Path(self.get("tmp_dir"))
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except OSError:
            fallback = Path(tempfile.gettempdir()) / f"omnitool-{current_user_id()}"
            fallback.mkdir(parents=True, exist_ok=True)
            return fallback

    def safe_output_path(self, directory: Path, name: str) -> Path:
        policy = self.get("overwrite_policy", "rename")
        target = directory / name
        if not target.exists() or policy == "overwrite":
            return target
        if policy == "skip":
            return None  # caller skips
        # rename: append counter
        stem = target.stem
        suffix = target.suffix
        i = 1
        while target.exists():
            target = directory / f"{stem}_{i}{suffix}"
            i += 1
        return target
