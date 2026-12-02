"""Processing History View backed by SQLite."""

from pathlib import Path

from PySide6.QtWidgets import (
    QHBoxLayout, QHeaderView, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core.platform_utils import open_path
from src.core.settings import Settings
from src.ui.widgets.common import SectionHeader
from src.ui.widgets.toast import ToastBus


class HistoryView(QWidget):
    """Persistent job history viewer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._settings = Settings()
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        root.addWidget(SectionHeader(
            "Processing History",
            "Local SQLite history of completed, cancelled, and failed operations.",
        ))

        top = QHBoxLayout()
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(self.refresh)
        b_open = QPushButton("Open Output Folder")
        b_open.clicked.connect(self._open_selected_folder)
        b_clr = QPushButton("Clear History")
        b_clr.setObjectName("DangerBtn")
        b_clr.clicked.connect(self._clear_history)
        top.addWidget(b_ref)
        top.addWidget(b_open)
        top.addStretch()
        top.addWidget(b_clr)
        root.addLayout(top)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Timestamp", "Tool", "Status", "Output Path", "Details"])
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(3, QHeaderView.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        root.addWidget(self._table, 1)

    def refresh(self):
        rows = self._settings.get_history(limit=200)
        self._rows = rows
        self._table.setRowCount(len(rows))
        for r, item in enumerate(rows):
            ts = item["timestamp"].replace("T", " ")[:19]
            self._table.setItem(r, 0, QTableWidgetItem(ts))
            self._table.setItem(r, 1, QTableWidgetItem(item["tool"]))
            self._table.setItem(r, 2, QTableWidgetItem(item["status"]))
            self._table.setItem(r, 3, QTableWidgetItem(item["output"] or item["input"] or ""))
            self._table.setItem(r, 4, QTableWidgetItem(item["details"] or ""))

    def _open_selected_folder(self):
        r = self._table.currentRow()
        if r < 0 or r >= len(self._rows):
            return
        raw_p = self._rows[r]["output"] or self._rows[r]["input"] or ""
        if not raw_p:
            ToastBus.notify("No path recorded for this entry.", "warning")
            return
        p = Path(raw_p)
        folder = p if p.is_dir() else p.parent
        if folder.exists():
            try:
                open_path(folder)
            except Exception as exc:
                ToastBus.notify(f"Could not open folder: {exc}", "error")
        else:
            ToastBus.notify("Folder no longer exists.", "warning")

    def _clear_history(self):
        if QMessageBox.question(self, "Clear History", "Clear all processing history records?", QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
            self._settings.clear_history()
            self.refresh()
            ToastBus.notify("History cleared.", "info")
