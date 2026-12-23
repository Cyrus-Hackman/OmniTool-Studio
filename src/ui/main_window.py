"""Main Desktop Window with sidebar navigation, header bar, stacked modules, and toast notifications."""

import sys
from pathlib import Path
from typing import Dict

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from src.core.constants import (
    APP_NAME, APP_VERSION, HEADER_HEIGHT, MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH, SIDEBAR_WIDTH, SUPPORTED_DOCS,
)
from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.tools.audio.view import AudioToolsView
from src.tools.files.archive_view import ArchiveToolsView
from src.tools.files.converter_view import UniversalConverterView
from src.tools.files.manager_view import FileManagerView
from src.tools.image.view import ImageToolsView
from src.tools.pdf.view import PdfToolsView
from src.tools.utils.view import UtilitiesView
from src.tools.video.view import VideoToolsView
from src.ui.theme import build_stylesheet
from src.ui.views.dashboard_view import DashboardView
from src.ui.views.history_view import HistoryView
from src.ui.views.queue_view import QueueView
from src.ui.views.settings_view import SettingsView
from src.ui.widgets.common import ToastBanner
from src.ui.widgets.toast import ToastBus


class MainWindow(QMainWindow):
    """OmniTool Studio primary desktop window."""

    def __init__(self):
        super().__init__()
        self._settings = Settings()
        self._queue = ProcessingQueue.instance()
        self._nav_buttons: Dict[str, QPushButton] = {}
        self._pages: Dict[str, QWidget] = {}

        self.setWindowTitle(f"{APP_NAME} — Offline Media & File Utility")
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.resize(1320, 840)

        base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
        icon_name = "icon.ico" if sys.platform == "win32" else "icon.svg"
        icon_path = base_dir / "resources" / icon_name
        if not icon_path.exists():
            icon_path = base_dir / "resources" / "icon.svg"
        if not icon_path.exists():
            icon_path = Path("/usr/share/icons/hicolor/scalable/apps/omnitool-studio.svg")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._build_ui()
        self._apply_theme(self._settings.get("theme", "dark"))

        # Connect signals with QueuedConnection so background worker emissions run on GUI thread
        ToastBus.instance().toast_requested.connect(self._show_toast, Qt.QueuedConnection)
        self._queue.job_finished.connect(self._on_job_finished, Qt.QueuedConnection)
        self._queue.queue_changed.connect(self._update_queue_badge, Qt.QueuedConnection)

        start_page = self._settings.get("start_page", "dashboard")
        self.navigate_to(start_page if start_page in self._pages else "dashboard")

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("MainContent")
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ---- Sidebar ----
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(12, 16, 12, 14)
        sb_lay.setSpacing(4)

        brand = QLabel("⚡ OmniTool Studio")
        brand.setStyleSheet("font-size: 16px; font-weight: 800; padding: 4px 8px 12px 8px;")
        sb_lay.addWidget(brand)

        nav_items = [
            ("dashboard", "🏠  Dashboard"),
            ("audio", "🎵  Audio Tools"),
            ("video", "🎬  Video Tools"),
            ("image", "🖼️  Image Tools"),
            ("archive", "📦  File Compressor"),
            ("converter", "🔄  File Converter"),
            ("pdf", "📄  PDF Tools"),
            ("file_manager", "📁  File Manager"),
            ("utilities", "🧰  Utilities"),
            ("queue", "⏳  Processing Queue"),
            ("history", "📜  History"),
            ("settings", "⚙️  Settings"),
        ]

        for key, label in nav_items:
            if key == "queue":
                sb_lay.addSpacing(10)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.navigate_to(k))
            sb_lay.addWidget(btn)
            self._nav_buttons[key] = btn

        sb_lay.addStretch()
        ver_lbl = QLabel(f"v{APP_VERSION} • 100% Offline")
        ver_lbl.setStyleSheet("font-size: 11px; color: #64748B; padding: 6px 8px;")
        sb_lay.addWidget(ver_lbl)
        root_layout.addWidget(sidebar)

        # ---- Right Column: Header + Stacked Pages ----
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        header = QWidget()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(HEADER_HEIGHT)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(24, 0, 24, 0)

        self._header_title = QLabel("Dashboard")
        self._header_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        h_lay.addWidget(self._header_title)
        h_lay.addStretch()

        self._queue_pill = QPushButton("Queue: Idle")
        self._queue_pill.clicked.connect(lambda: self.navigate_to("queue"))
        h_lay.addWidget(self._queue_pill)

        self._theme_btn = QPushButton("🌙 / ☀️")
        self._theme_btn.setToolTip("Toggle Dark / Light Theme")
        self._theme_btn.clicked.connect(self._toggle_theme)
        h_lay.addWidget(self._theme_btn)
        r_lay.addWidget(header)

        self._stack = QStackedWidget()
        r_lay.addWidget(self._stack, 1)
        root_layout.addWidget(right, 1)

        # ---- Instantiate Pages ----
        self._dash_view = DashboardView()
        self._dash_view.navigate_requested.connect(self.navigate_to)

        self._audio_view = AudioToolsView()
        self._video_view = VideoToolsView()
        self._image_view = ImageToolsView()
        self._archive_view = ArchiveToolsView()
        self._converter_view = UniversalConverterView()
        self._pdf_view = PdfToolsView()
        self._fm_view = FileManagerView()
        self._fm_view.open_in_tool.connect(self._route_from_file_manager)
        self._utils_view = UtilitiesView()
        self._queue_view = QueueView()
        self._history_view = HistoryView()
        self._settings_view = SettingsView()
        self._settings_view.theme_changed.connect(self._apply_theme)
        self._settings_view.settings_saved.connect(self._refresh_output_dirs)

        pages_map = {
            "dashboard": self._dash_view,
            "audio": self._audio_view,
            "video": self._video_view,
            "image": self._image_view,
            "archive": self._archive_view,
            "converter": self._converter_view,
            "pdf": self._pdf_view,
            "file_manager": self._fm_view,
            "utilities": self._utils_view,
            "queue": self._queue_view,
            "history": self._history_view,
            "settings": self._settings_view,
        }
        for key, widget in pages_map.items():
            self._pages[key] = widget
            self._stack.addWidget(widget)

        # Toast overlay
        self._toast = ToastBanner(self)

    def navigate_to(self, page_key: str, subtab_index: int = -1):
        if page_key not in self._pages:
            return
        widget = self._pages[page_key]
        self._stack.setCurrentWidget(widget)

        if subtab_index >= 0 and hasattr(widget, "select_tab"):
            widget.select_tab(subtab_index)

        if page_key == "history":
            self._history_view.refresh()
        elif page_key == "dashboard":
            self._dash_view.refresh()

        titles = {
            "dashboard": "Dashboard",
            "audio": "Audio Tools",
            "video": "Video Tools",
            "image": "Image Tools",
            "archive": "File Compressor & Archive Manager",
            "converter": "Universal File Converter",
            "pdf": "PDF & Document Tools",
            "file_manager": "File Manager",
            "utilities": "Utilities",
            "queue": "Processing Queue",
            "history": "Processing History",
            "settings": "Settings & Environment",
        }
        self._header_title.setText(titles.get(page_key, APP_NAME))

        for k, btn in self._nav_buttons.items():
            btn.setProperty("active", k == page_key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _route_from_file_manager(self, page_key: str, file_path: str):
        subtab = 3 if (page_key == "converter" and Path(file_path).suffix.lower() in SUPPORTED_DOCS) else -1
        self.navigate_to(page_key, subtab_index=subtab)
        if subtab == 3 and hasattr(self._converter_view, "_doc_converter"):
            self._converter_view._doc_converter.add_files([file_path])
            ToastBus.notify(f"Loaded {Path(file_path).name} in Document Converter", "info")
        else:
            ToastBus.notify(f"Opened {page_key} — drop or select {Path(file_path).name}", "info")

    def _toggle_theme(self):
        cur = self._settings.get("theme", "dark")
        nxt = "light" if cur == "dark" else "dark"
        self._settings.set("theme", nxt)
        self._apply_theme(nxt)

    def _apply_theme(self, theme: str):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_stylesheet(theme))

    def _refresh_output_dirs(self):
        """Refresh every FilePickerRow across all tool views after Settings are saved.

        Walks all descendant widgets of every tool page and calls
        ``refresh_from_settings()`` on any ``FilePickerRow`` found, so the new
        output directory is immediately reflected without restarting the app.
        """
        from src.ui.widgets.common import FilePickerRow
        for widget in self._pages.values():
            for picker in widget.findChildren(FilePickerRow):
                picker.refresh_from_settings()

    @Slot(str, str)
    def _show_toast(self, message: str, kind: str):
        self._toast.show_message(message, kind)

    @Slot(str, bool, str)
    def _on_job_finished(self, _job_id: str, success: bool, msg: str):
        if not self._settings.get_bool("notifications", True):
            return
        if success:
            self._toast.show_message(f"Completed: {msg}", "success")
        else:
            self._toast.show_message(f"Failed: {msg[:120]}", "error")

    @Slot()
    def _update_queue_badge(self):
        st = self._queue.stats()
        active = st["running"] + st["queued"]
        if active > 0:
            self._nav_buttons["queue"].setText(f"⏳  Processing Queue ({active})")
            self._queue_pill.setText(f"Queue: {st['running']} running, {st['queued']} queued")
        else:
            self._nav_buttons["queue"].setText("⏳  Processing Queue")
            self._queue_pill.setText("Queue: Idle")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_toast") and self._toast.isVisible():
            self._toast._reposition()
