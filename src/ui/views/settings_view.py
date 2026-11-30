"""Application Settings & Dependency Diagnostics View."""

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core.constants import AUDIO_BITRATES, AUDIO_FORMATS, APP_AUTHOR, APP_EMAIL, APP_GITHUB, APP_REPO, APP_VERSION
from src.core.deps import detect_hw_acceleration, run_all_checks
from src.core.ffmpeg_runner import detect_working_hw_encoders
from src.core.logger import get_log_file_path
from src.core.settings import Settings
from src.ui.widgets.common import FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class SettingsView(QWidget):
    """Settings & System Dependency Checker."""

    theme_changed = Signal(str)
    settings_saved = Signal()   # emitted after every successful save

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings = Settings()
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
        b_log = QPushButton("Open Application Log File")

        def _open_log():
            try:
                subprocess.Popen(["xdg-open", str(get_log_file_path())])
            except Exception as exc:
                from src.ui.widgets.toast import ToastBus
                ToastBus.notify(f"Could not open log file: {exc}", "error")

        b_log.clicked.connect(_open_log)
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
        b_github = QPushButton("🐙  View on GitHub")
        b_github.clicked.connect(lambda: subprocess.Popen(["xdg-open", APP_REPO]))
        b_email = QPushButton("📧  Contact Developer")
        b_email.clicked.connect(lambda: subprocess.Popen(["xdg-open", f"mailto:{APP_EMAIL}"]))
        btn_row_about.addWidget(b_github)
        btn_row_about.addWidget(b_email)
        btn_row_about.addStretch()
        ga.addLayout(btn_row_about)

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
