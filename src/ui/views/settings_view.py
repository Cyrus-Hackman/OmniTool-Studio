"""Application Settings & Dependency Diagnostics View."""

import os
import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QLabel, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core.constants import AUDIO_BITRATES, AUDIO_FORMATS, APP_AUTHOR, APP_EMAIL, APP_GITHUB, APP_REPO, APP_VERSION
from src.core.deps import detect_hw_acceleration, run_all_checks
from src.core.ffmpeg_runner import detect_working_hw_encoders
from src.core.logger import get_log_file_path
from src.core.platform_utils import open_path
from src.core.settings import Settings
from src.core.update_checker import check_latest_release
from src.ui.widgets.common import FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class _LogViewerDialog(QDialog):
    """Lightweight in-app viewer showing the tail of omnitool.log."""

    def __init__(self, log_path: Path, parent=None):
        super().__init__(parent)
        self._log_path = log_path
        self.setWindowTitle(f"Application Log — {log_path.name}")
        self.resize(820, 480)
        lay = QVBoxLayout(self)

        path_lbl = QLabel(str(log_path))
        path_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        path_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(path_lbl)

        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setStyleSheet("font-family: monospace; font-size: 12px;")
        lay.addWidget(self._text, 1)

        btn_row = QHBoxLayout()
        b_refresh = QPushButton("Refresh")
        b_refresh.clicked.connect(self._reload)
        b_open = QPushButton("Open in System App")
        b_open.clicked.connect(lambda: open_path(self._log_path))
        b_close = QPushButton("Close")
        b_close.clicked.connect(self.accept)
        btn_row.addWidget(b_refresh)
        btn_row.addWidget(b_open)
        btn_row.addStretch()
        btn_row.addWidget(b_close)
        lay.addLayout(btn_row)
        self._reload()

    def _reload(self):
        try:
            if not self._log_path.exists():
                self._text.setPlainText("(Log file does not exist yet.)")
                return
            lines = self._log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            tail = "\n".join(lines[-500:])
            self._text.setPlainText(tail or "(Log file is empty.)")
            self._text.verticalScrollBar().setValue(self._text.verticalScrollBar().maximum())
        except Exception as exc:
            self._text.setPlainText(f"Could not read log file: {exc}")


class SettingsView(QWidget):
    """Settings & System Dependency Checker."""

    theme_changed = Signal(str)
    settings_saved = Signal()   # emitted after every successful save
    _update_check_done = Signal(object)  # UpdateCheckResult

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings = Settings()
        self._update_check_done.connect(self._on_update_check_done, Qt.QueuedConnection)
        self._build_ui()
        self._load_values()
        self._refresh_deps()

    def _build_ui(self):
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(14)

        lay.addWidget(SectionHeader(
            "Settings & Environment",
            "Configure theme, output paths, overwrite policy, defaults, CPU/hardware acceleration, and verify system dependencies.",
        ))

        # Appearance & Startup
        g_app = QGroupBox("Appearance & Startup")
        fa = QFormLayout(g_app)
        self._theme_cb = QComboBox()
        self._theme_cb.addItem("Dark Theme (Default)", "dark")
        self._theme_cb.addItem("Light Theme", "light")
        fa.addRow("Theme:", self._theme_cb)

        self._start_cb = QComboBox()
        for k, label in [("dashboard", "Dashboard"), ("audio", "Audio Tools"), ("video", "Video Tools"), ("image", "Image Tools"), ("queue", "Processing Queue")]:
            self._start_cb.addItem(label, k)
        fa.addRow("Startup Page:", self._start_cb)

        self._lang_cb = QComboBox()
        self._lang_cb.addItem("English (en)", "en")
        fa.addRow("Language:", self._lang_cb)

        self._notif_cb = QCheckBox("Show toast notifications when jobs finish or fail")
        fa.addRow("Notifications:", self._notif_cb)
        lay.addWidget(g_app)

        # Directories & Safety
        g_dir = QGroupBox("Directories & File Safety")
        fd = QFormLayout(g_dir)
        self._out_dir = FilePickerRow("Default Output:", is_dir=True)
        self._tmp_dir = FilePickerRow("Temporary Dir:", is_dir=True)
        self._ow_cb = QComboBox()
        self._ow_cb.addItem("Auto-rename output (_1, _2) — safest", "rename")
        self._ow_cb.addItem("Skip if output already exists", "skip")
        self._ow_cb.addItem("Overwrite existing output files", "overwrite")
        fd.addRow(self._out_dir)
        fd.addRow(self._tmp_dir)
        fd.addRow("Filename Conflict:", self._ow_cb)
        lay.addWidget(g_dir)

        # Processing & Hardware Acceleration
        g_proc = QGroupBox("Processing Engine & Defaults")
        fp = QFormLayout(g_proc)
        self._threads = QSpinBox()
        self._threads.setRange(1, max(1, os.cpu_count() or 16))
        fp.addRow("CPU Threads:", self._threads)

        self._hw_cb = QComboBox()
        self._hw_cb.addItem("Auto-detect when enabled per job", "auto")
        self._hw_cb.addItem("Always prefer CPU software encoding", "cpu")
        fp.addRow("Hardware Acceleration:", self._hw_cb)

        self._parallel_cb = QCheckBox("Allow up to 2 concurrent jobs in Processing Queue (default: sequential)")
        fp.addRow("Queue Behavior:", self._parallel_cb)

        self._def_afmt = QComboBox(); self._def_afmt.addItems(AUDIO_FORMATS)
        self._def_abr = QComboBox(); self._def_abr.addItems(AUDIO_BITRATES)
        self._def_vcodec = QComboBox(); self._def_vcodec.addItems(["h264", "hevc", "av1"])
        self._def_crf = QSpinBox(); self._def_crf.setRange(0, 51)
        fp.addRow("Default Audio Format:", self._def_afmt)
        fp.addRow("Default Audio Bitrate:", self._def_abr)
        fp.addRow("Default Video Codec:", self._def_vcodec)
        fp.addRow("Default Video CRF:", self._def_crf)
        lay.addWidget(g_proc)

        save_row = QHBoxLayout()
        b_view_log = QPushButton("View Log")
        b_view_log.clicked.connect(self._show_log_viewer)
        b_log = QPushButton("Open Log File")

        def _open_log():
            try:
                open_path(get_log_file_path())
            except Exception as exc:
                ToastBus.notify(f"Could not open log file: {exc}", "error")

        b_log.clicked.connect(_open_log)
        save_row.addWidget(b_view_log)
        save_row.addWidget(b_log)
        save_row.addStretch()
        b_save = QPushButton("Save Settings")
        b_save.setObjectName("PrimaryBtn")
        b_save.clicked.connect(self._save_values)
        save_row.addWidget(b_save)
        lay.addLayout(save_row)

        # Dependency & Hardware Detection Panel
        g_dep = QGroupBox("System Dependencies & Hardware Acceleration Detection")
        gd = QVBoxLayout(g_dep)
        self._hw_info_lbl = QLabel()
        self._hw_info_lbl.setWordWrap(True)
        self._hw_info_lbl.setStyleSheet("color: #94A3B8;")
        gd.addWidget(self._hw_info_lbl)

        self._dep_table = QTableWidget(0, 3)
        self._dep_table.setHorizontalHeaderLabels(["Dependency", "Status", "Version / Note"])
        self._dep_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self._dep_table.setMinimumHeight(240)
        gd.addWidget(self._dep_table)

        b_recheck = QPushButton("Re-check Dependencies")
        b_recheck.clicked.connect(self._refresh_deps)
        gd.addWidget(b_recheck)
        lay.addWidget(g_dep)

        # ── About & Contact Developer ────────────────────────────────────────
        g_about = QGroupBox("About OmniTool Studio")
        ga = QVBoxLayout(g_about)
        ga.setSpacing(10)

        lbl_name = QLabel(f"<b>OmniTool Studio</b> &nbsp; v{APP_VERSION}")
        lbl_name.setStyleSheet("font-size: 15px; color: #E2E8F0;")
        ga.addWidget(lbl_name)

        lbl_desc = QLabel(
            "A professional all-in-one offline media &amp; file utility for Linux.<br/>"
            "Built with Python 3 &amp; PySide6. 100% offline — no account, no cloud, no subscription."
        )
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #94A3B8;")
        ga.addWidget(lbl_desc)

        # Divider
        div = QLabel()
        div.setFixedHeight(1)
        div.setStyleSheet("background: #334155; margin: 4px 0;")
        ga.addWidget(div)

        lbl_dev = QLabel("<b>Developer</b>")
        lbl_dev.setStyleSheet("color: #CBD5E1; font-size: 12px; margin-top: 4px;")
        ga.addWidget(lbl_dev)

        def _link_row(icon: str, label: str, url: str) -> QHBoxLayout:
            row = QHBoxLayout()
            row.setSpacing(8)
            ico = QLabel(icon)
            ico.setFixedWidth(20)
            lbl = QLabel(f'<a href="{url}" style="color:#818cf8; text-decoration:none;">{label}</a>')
            lbl.setOpenExternalLinks(True)
            lbl.setTextInteractionFlags(lbl.textInteractionFlags() | lbl.textInteractionFlags().LinksAccessibleByMouse)
            row.addWidget(ico)
            row.addWidget(lbl)
            row.addStretch()
            return row

        ga.addLayout(_link_row("👤", APP_AUTHOR, APP_GITHUB))
        ga.addLayout(_link_row("📧", APP_EMAIL, f"mailto:{APP_EMAIL}"))
        ga.addLayout(_link_row("🐙", "GitHub — OmniTool-Studio", APP_REPO))

        btn_row_about = QHBoxLayout()
        self._check_update_btn = QPushButton("Check for Updates")
        self._check_update_btn.setToolTip("Manually checks GitHub Releases (never runs automatically).")
        self._check_update_btn.clicked.connect(self._start_update_check)
        b_github = QPushButton("🐙  View on GitHub")
        b_github.clicked.connect(lambda: open_path(APP_REPO))
        b_email = QPushButton("📧  Contact Developer")
        b_email.clicked.connect(lambda: open_path(f"mailto:{APP_EMAIL}"))
        btn_row_about.addWidget(self._check_update_btn)
        btn_row_about.addWidget(b_github)
        btn_row_about.addWidget(b_email)
        btn_row_about.addStretch()
        ga.addLayout(btn_row_about)

        self._update_status_lbl = QLabel("")
        self._update_status_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self._update_status_lbl.setOpenExternalLinks(True)
        self._update_status_lbl.setVisible(False)
        ga.addWidget(self._update_status_lbl)

        lbl_copy = QLabel(f"© 2024–2026 {APP_AUTHOR}. Released under the MIT License.")
        lbl_copy.setStyleSheet("color: #475569; font-size: 11px; margin-top: 6px;")
        ga.addWidget(lbl_copy)

        lay.addWidget(g_about)

        scroll.setWidget(w)

    def _load_values(self):
        s = self._settings
        self._theme_cb.setCurrentIndex(1 if s.get("theme") == "light" else 0)
        idx = self._start_cb.findData(s.get("start_page", "dashboard"))
        if idx >= 0:
            self._start_cb.setCurrentIndex(idx)
        self._notif_cb.setChecked(s.get_bool("notifications", True))
        self._out_dir.set_path(s.get("output_dir"))
        self._tmp_dir.set_path(s.get("tmp_dir"))
        ow_idx = self._ow_cb.findData(s.get("overwrite_policy", "rename"))
        if ow_idx >= 0:
            self._ow_cb.setCurrentIndex(ow_idx)
        self._threads.setValue(s.get_int("cpu_threads", os.cpu_count() or 4))
        hw_idx = self._hw_cb.findData(s.get("hw_accel", "auto"))
        if hw_idx >= 0:
            self._hw_cb.setCurrentIndex(hw_idx)
        self._parallel_cb.setChecked(s.get_bool("queue_parallel", False))
        self._def_afmt.setCurrentText(s.get("audio_default_format", "mp3"))
        self._def_abr.setCurrentText(s.get("audio_default_bitrate", "192k"))
        self._def_vcodec.setCurrentText(s.get("video_default_codec", "h264"))
        self._def_crf.setValue(s.get_int("video_default_crf", 23))

    def _save_values(self):
        s = self._settings
        theme = self._theme_cb.currentData()
        s.set("theme", theme)
        s.set("start_page", self._start_cb.currentData())
        s.set("notifications", "true" if self._notif_cb.isChecked() else "false")
        s.set("output_dir", self._out_dir.path())
        s.set("tmp_dir", self._tmp_dir.path())
        s.set("overwrite_policy", self._ow_cb.currentData())
        s.set("cpu_threads", self._threads.value())
        s.set("hw_accel", self._hw_cb.currentData())
        s.set("queue_parallel", "true" if self._parallel_cb.isChecked() else "false")
        s.set("audio_default_format", self._def_afmt.currentText())
        s.set("audio_default_bitrate", self._def_abr.currentText())
        s.set("video_default_codec", self._def_vcodec.currentText())
        s.set("video_default_crf", self._def_crf.value())

        Path(self._out_dir.path()).mkdir(parents=True, exist_ok=True)
        Path(self._tmp_dir.path()).mkdir(parents=True, exist_ok=True)

        self.theme_changed.emit(theme)
        self.settings_saved.emit()
        ToastBus.notify("Settings saved.", "success")

    def _refresh_deps(self):
        hw_methods = detect_hw_acceleration()
        hw_encs = detect_working_hw_encoders()
        enc_flat = [e for lst in hw_encs.values() for e in lst]
        self._hw_info_lbl.setText(
            f"FFmpeg HW Accel Backends: {', '.join(hw_methods) if hw_methods else 'None'} | "
            f"Usable HW Video Encoders: {', '.join(enc_flat) if enc_flat else 'None (CPU software encoding active)'}"
        )

        deps = run_all_checks()
        self._dep_table.setRowCount(len(deps))
        for r, (name, st) in enumerate(deps.items()):
            self._dep_table.setItem(r, 0, QTableWidgetItem(name))
            self._dep_table.setItem(r, 1, QTableWidgetItem("✓ Available" if st.available else "✗ Missing"))
            self._dep_table.setItem(r, 2, QTableWidgetItem(st.version or st.note or st.path))

    def _show_log_viewer(self):
        dlg = _LogViewerDialog(get_log_file_path(), self)
        dlg.exec()

    def _start_update_check(self):
        self._check_update_btn.setEnabled(False)
        self._update_status_lbl.setText("Checking GitHub Releases…")
        self._update_status_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self._update_status_lbl.setVisible(True)

        def _worker():
            res = check_latest_release(APP_VERSION)
            self._update_check_done.emit(res)

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(object)
    def _on_update_check_done(self, result):
        self._check_update_btn.setEnabled(True)
        if not result.ok:
            self._update_status_lbl.setText(result.message)
            self._update_status_lbl.setStyleSheet("color: #F59E0B; font-size: 12px;")
        elif result.update_available:
            self._update_status_lbl.setText(
                f'{result.message} <a href="{result.release_url}" style="color:#818cf8;">Download release</a>'
            )
            self._update_status_lbl.setStyleSheet("color: #22C55E; font-size: 12px; font-weight: 600;")
            ToastBus.notify(result.message, "info")
        else:
            self._update_status_lbl.setText(result.message)
            self._update_status_lbl.setStyleSheet("color: #22C55E; font-size: 12px;")
