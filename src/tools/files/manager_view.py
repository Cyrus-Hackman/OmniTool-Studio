"""Built-in Linux File Manager with safe Trash, native launch, and tool integration."""

from datetime import datetime
from pathlib import Path

import humanize
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from send2trash import send2trash

from src.core.constants import (
    SUPPORTED_ARCHIVE, SUPPORTED_AUDIO, SUPPORTED_IMAGE,
    SUPPORTED_OFFICE_TEXT, SUPPORTED_PDF, SUPPORTED_PRESENTATION,
    SUPPORTED_SPREADSHEET, SUPPORTED_VIDEO,
)
from src.core.platform_utils import open_path
from src.ui.widgets.common import SectionHeader
from src.ui.widgets.toast import ToastBus


class FileManagerView(QWidget):
    """Lightweight local File Manager with safety checks and direct tool handoff."""

    open_in_tool = Signal(str, str)  # page_key, file_path

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_dir = Path.home()
        self._build_ui()
        self._navigate(self._current_dir)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        root.addWidget(SectionHeader(
            "File Manager",
            "Browse local directories, inspect file types, move items safely to Trash, or open files in system apps.",
        ))

        nav_row = QHBoxLayout()
        b_home = QPushButton("Home")
        b_home.clicked.connect(lambda: self._navigate(Path.home()))
        b_up = QPushButton("↑ Up")
        b_up.clicked.connect(lambda: self._navigate(self._current_dir.parent))
        b_browse = QPushButton("Choose Folder…")
        b_browse.clicked.connect(self._choose_dir)
        self._path_edit = QLineEdit()
        self._path_edit.returnPressed.connect(lambda: self._navigate(Path(self._path_edit.text())))
        self._show_hidden = QCheckBox("Show Hidden")
        self._show_hidden.toggled.connect(lambda: self._navigate(self._current_dir))
        b_ref = QPushButton("Refresh")
        b_ref.clicked.connect(lambda: self._navigate(self._current_dir))

        for w_item in (b_home, b_up, b_browse, self._path_edit, self._show_hidden, b_ref):
            nav_row.addWidget(w_item)
        root.addLayout(nav_row)

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["Name", "Size", "Modified", "Type"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.cellDoubleClicked.connect(self._on_double_click)
        root.addWidget(self._table, 1)

        act_row = QHBoxLayout()
        b_open = QPushButton("Open in System App")
        b_open.clicked.connect(self._open_selected)
        b_term = QPushButton("Open Folder in File Explorer")
        b_term.clicked.connect(lambda: self._xdg_open(str(self._current_dir)))
        b_route = QPushButton("Open in OmniTool Module")
        b_route.setObjectName("PrimaryBtn")
        b_route.clicked.connect(self._route_selected)
        b_trash = QPushButton("Move to Trash")
        b_trash.setObjectName("DangerBtn")
        b_trash.clicked.connect(self._trash_selected)

        act_row.addWidget(b_open)
        act_row.addWidget(b_term)
        act_row.addStretch()
        act_row.addWidget(b_route)
        act_row.addWidget(b_trash)
        root.addLayout(act_row)

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Open Folder", str(self._current_dir))
        if d:
            self._navigate(Path(d))

    def _navigate(self, target: Path):
        target = target.expanduser()
        if not target.exists() or not target.is_dir():
            ToastBus.notify(f"Invalid directory: {target}", "error")
            return
        self._current_dir = target.resolve()
        self._path_edit.setText(str(self._current_dir))
        show_hid = self._show_hidden.isChecked()

        try:
            entries = sorted(
                self._current_dir.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
            if not show_hid:
                entries = [e for e in entries if not e.name.startswith(".")]
        except PermissionError:
            ToastBus.notify(f"Permission denied: {self._current_dir}", "error")
            return

        self._entries = entries
        self._table.setRowCount(len(entries))
        for r, p in enumerate(entries):
            prefix = "📁 " if p.is_dir() else "📄 "
            self._table.setItem(r, 0, QTableWidgetItem(prefix + p.name))
            try:
                st = p.stat()
                sz = "—" if p.is_dir() else humanize.naturalsize(st.st_size, binary=True)
                mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
            except Exception:
                sz, mtime = "?", "?"
            self._table.setItem(r, 1, QTableWidgetItem(sz))
            self._table.setItem(r, 2, QTableWidgetItem(mtime))
            kind = "Folder" if p.is_dir() else (p.suffix.upper().lstrip(".") or "File")
            self._table.setItem(r, 3, QTableWidgetItem(kind))

    def _selected_path(self) -> Path | None:
        r = self._table.currentRow()
        if r < 0 or r >= len(getattr(self, "_entries", [])):
            return None
        return self._entries[r]

    def _xdg_open(self, path: str):
        """Open file or folder with the OS default application."""
        try:
            open_path(path)
        except Exception as exc:
            ToastBus.notify(f"Could not open: {exc}", "error")

    def _on_double_click(self, row: int, _col: int):
        if 0 <= row < len(self._entries):
            p = self._entries[row]
            if p.is_dir():
                self._navigate(p)
            else:
                self._xdg_open(str(p))

    def _open_selected(self):
        p = self._selected_path()
        if p:
            self._xdg_open(str(p))

    def _route_selected(self):
        p = self._selected_path()
        if not p or p.is_dir():
            ToastBus.notify("Select a file to open in an OmniTool module.", "warning")
            return
        ext = p.suffix.lower()
        if ext in SUPPORTED_AUDIO:
            self.open_in_tool.emit("audio", str(p))
        elif ext in SUPPORTED_VIDEO:
            self.open_in_tool.emit("video", str(p))
        elif ext in SUPPORTED_IMAGE:
            self.open_in_tool.emit("image", str(p))
        elif ext in SUPPORTED_PDF:
            self.open_in_tool.emit("pdf", str(p))
        elif ext in (SUPPORTED_OFFICE_TEXT + SUPPORTED_SPREADSHEET + SUPPORTED_PRESENTATION):
            self.open_in_tool.emit("converter", str(p))
        elif ext in SUPPORTED_ARCHIVE:
            self.open_in_tool.emit("archive", str(p))
        else:
            self.open_in_tool.emit("utilities", str(p))

    def _trash_selected(self):
        p = self._selected_path()
        if not p:
            return
        ans = QMessageBox.question(
            self,
            "Confirm Move to Trash",
            f"Move '{p.name}' to the system Trash?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if ans == QMessageBox.Yes:
            try:
                send2trash(str(p))
                ToastBus.notify(f"Moved '{p.name}' to Trash.", "success")
                self._navigate(self._current_dir)
            except Exception as exc:
                ToastBus.notify(f"Failed to trash: {exc}", "error")
