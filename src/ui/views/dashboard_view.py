"""Dashboard home screen with quick-action cards, stats, storage/system info, queue summary, and recent files."""

import platform
import shutil
from pathlib import Path

import humanize
import psutil
from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.ui.widgets.common import Card, SectionHeader


class DashboardView(QWidget):
    """Polished Home Dashboard."""

    navigate_requested = Signal(str, int)  # page_key, subtab_index

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._settings = Settings()
        self._build_ui()

        self._queue.queue_changed.connect(self.refresh, Qt.QueuedConnection)
        self._timer = QTimer(self)
        self._timer.setInterval(4000)
        self._timer.timeout.connect(self._refresh_sys_stats)
        self._timer.start()
        self.refresh()

    def _build_ui(self):
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(18)

        lay.addWidget(SectionHeader(
            "Welcome to OmniTool Studio",
            "Offline, local-first media editing, compression, conversion, and file utilities for Linux.",
        ))

        # Top KPI / Stats Row
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self._kpi_completed = self._make_kpi_card("Completed Jobs", "0")
        self._kpi_queue = self._make_kpi_card("Active / Queued", "0")
        self._kpi_storage = self._make_kpi_card("Disk Free", "—")
        self._kpi_sys = self._make_kpi_card("CPU / RAM", "—")
        for c in (self._kpi_completed, self._kpi_queue, self._kpi_storage, self._kpi_sys):
            stats_row.addWidget(c, 1)
        lay.addLayout(stats_row)

        # Quick Actions Grid (8 cards required)
        lbl_qa = QLabel("Quick Actions")
        lbl_qa.setStyleSheet("font-size: 16px; font-weight: 700;")
        lay.addWidget(lbl_qa)

        grid = QGridLayout()
        grid.setSpacing(12)
        actions = [
            ("🎬", "Compress Video", "H.264 / H.265 / AV1 • Visually or True Lossless", "video", 0),
            ("✂️", "Cut Audio", "Waveform selection & millisecond trim", "audio", 0),
            ("🎧", "Compress Audio", "Shrink MP3, Opus, AAC with size preview", "audio", 1),
            ("🔄", "Convert Files", "Audio, Video, Image, Document & Archive", "converter", 0),
            ("🖼️", "Compress Images", "Resize, crop, optimize & strip EXIF", "image", 0),
            ("🎵", "Extract Audio", "Pull lossless or MP3 audio from video", "audio", 4),
            ("🎞️", "Merge Videos", "Combine clips with compatibility check", "video", 2),
            ("📦", "Create ZIP Archive", "Compress files & folders with encryption", "archive", 0),
        ]
        for idx, (icon, title, desc, page, tab) in enumerate(actions):
            btn = QPushButton()
            btn.setObjectName("ActionCard")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(92)
            bl = QVBoxLayout(btn)
            bl.setContentsMargins(14, 12, 14, 12)
            bl.setSpacing(4)
            top = QLabel(f"{icon}  {title}")
            top.setStyleSheet("font-size: 14px; font-weight: 700; background: transparent; border: none;")
            sub = QLabel(desc)
            sub.setStyleSheet("font-size: 12px; color: #94A3B8; background: transparent; border: none;")
            sub.setWordWrap(True)
            bl.addWidget(top)
            bl.addWidget(sub)
            btn.clicked.connect(lambda _=False, p=page, t=tab: self.navigate_requested.emit(p, t))
            grid.addWidget(btn, idx // 4, idx % 4)
        lay.addLayout(grid)

        # Favorite Tools row
        lbl_fav = QLabel("Favorite Tools")
        lbl_fav.setStyleSheet("font-size: 16px; font-weight: 700;")
        lay.addWidget(lbl_fav)
        fav_row = QHBoxLayout()
        fav_chips = [
            ("PDF Merge & Compress", "pdf", 0),
            ("Folder Size Analyzer", "utilities", 5),
            ("Duplicate File Finder", "utilities", 1),
            ("Checksum Verifier", "utilities", 3),
            ("QR Code Generator", "utilities", 6),
        ]
        for title, page, tab in fav_chips:
            b = QPushButton(f"★  {title}")
            b.clicked.connect(lambda _=False, p=page, t=tab: self.navigate_requested.emit(p, t))
            fav_row.addWidget(b)
        fav_row.addStretch()
        lay.addLayout(fav_row)

        # Bottom Split: Recent Activity & Processing Queue + System Details
        bot_row = QHBoxLayout()
        bot_row.setSpacing(14)

        recent_card = Card()
        r_head = QHBoxLayout()
        rl = QLabel("Recently Processed Files")
        rl.setStyleSheet("font-size: 14px; font-weight: 700;")
        r_head.addWidget(rl)
        r_head.addStretch()
        b_hist = QPushButton("View All History")
        b_hist.clicked.connect(lambda: self.navigate_requested.emit("history", 0))
        r_head.addWidget(b_hist)
        recent_card.body_layout().addLayout(r_head)
        self._recent_list = QListWidget()
        self._recent_list.setMinimumHeight(160)
        recent_card.body_layout().addWidget(self._recent_list)
        bot_row.addWidget(recent_card, 3)

        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        q_card = Card()
        qh = QHBoxLayout()
        ql = QLabel("Processing Queue Summary")
        ql.setStyleSheet("font-size: 14px; font-weight: 700;")
        qh.addWidget(ql)
        qh.addStretch()
        b_q = QPushButton("Open Queue")
        b_q.clicked.connect(lambda: self.navigate_requested.emit("queue", 0))
        qh.addWidget(b_q)
        q_card.body_layout().addLayout(qh)
        self._q_summary_lbl = QLabel("Idle — no jobs running.")
        self._q_summary_lbl.setStyleSheet("color: #94A3B8;")
        self._q_summary_lbl.setWordWrap(True)
        q_card.body_layout().addWidget(self._q_summary_lbl)
        right_col.addWidget(q_card)

        sys_card = Card()
        sl = QLabel("System & Storage")
        sl.setStyleSheet("font-size: 14px; font-weight: 700;")
        sys_card.body_layout().addWidget(sl)
        self._sys_detail_lbl = QLabel()
        self._sys_detail_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self._sys_detail_lbl.setWordWrap(True)
        sys_card.body_layout().addWidget(self._sys_detail_lbl)
        self._disk_bar = QProgressBar()
        sys_card.body_layout().addWidget(self._disk_bar)
        right_col.addWidget(sys_card)

        bot_row.addLayout(right_col, 2)
        lay.addLayout(bot_row)
        lay.addStretch()

        scroll.setWidget(container)

    def _make_kpi_card(self, title: str, value: str) -> Card:
        c = Card(padding=14)
        t = QLabel(title)
        t.setStyleSheet("font-size: 12px; color: #94A3B8; border: none; background: transparent;")
        v = QLabel(value)
        v.setStyleSheet("font-size: 20px; font-weight: 700; border: none; background: transparent;")
        c.body_layout().addWidget(t)
        c.body_layout().addWidget(v)
        c._val_label = v
        return c

    @Slot()
    def refresh(self):
        hist = self._settings.get_history(limit=200)
        completed_total = sum(1 for h in hist if h.get("status") == "Completed")
        self._kpi_completed._val_label.setText(str(completed_total))

        st = self._queue.stats()
        self._kpi_queue._val_label.setText(f"{st['running']} / {st['queued']}")
        if st["running"] > 0:
            self._q_summary_lbl.setText(f"Running: {st['running']} job(s) | Queued: {st['queued']} | Failed: {st['failed']}")
        elif st["queued"] > 0:
            self._q_summary_lbl.setText(f"Queued: {st['queued']} job(s) waiting.")
        else:
            self._q_summary_lbl.setText(f"Idle — {st['completed']} completed, {st['failed']} failed this session.")

        self._recent_list.clear()
        recent = self._settings.get_json("recent_files", [])
        if not recent:
            self._recent_list.addItem("No processed files yet. Try compressing a video or audio file!")
        else:
            for item in recent[:10]:
                p = Path(item.get("path", ""))
                self._recent_list.addItem(f"[{item.get('tool', '')}]  {p.name}  —  {p.parent}")

        self._refresh_sys_stats()

    def _refresh_sys_stats(self):
        out_dir = Path(self._settings.get("output_dir"))
        check_path = out_dir if out_dir.exists() else Path.home()
        usage = shutil.disk_usage(check_path)
        used_pct = int((usage.used / max(1, usage.total)) * 100)
        self._kpi_storage._val_label.setText(humanize.naturalsize(usage.free, binary=True))
        self._disk_bar.setValue(used_pct)
        self._disk_bar.setFormat(f"Disk used: {used_pct}% ({humanize.naturalsize(usage.free, binary=True)} free)")

        cpu_pct = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        self._kpi_sys._val_label.setText(f"{cpu_pct:.0f}% / {mem.percent:.0f}%")
        self._sys_detail_lbl.setText(
            f"OS: {platform.system()} {platform.release()} ({platform.machine()})\n"
            f"CPU Cores: {psutil.cpu_count(logical=True)} | RAM: {humanize.naturalsize(mem.used, binary=True)} / {humanize.naturalsize(mem.total, binary=True)}"
        )
