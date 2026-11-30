"""Reusable UI widgets: Card, DropZone, FilePickerRow, SectionTitle, and Toast notifications."""

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget, QFileDialog, QGraphicsOpacityEffect,
)

from src.core.settings import Settings


class Card(QFrame):
    """Styled container card with rounded corners and consistent padding."""

    def __init__(self, parent=None, padding: int = 16):
        super().__init__(parent)
        self.setObjectName("Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(padding, padding, padding, padding)
        self._layout.setSpacing(10)

    def body_layout(self) -> QVBoxLayout:
        return self._layout


class SectionHeader(QWidget):
    """Consistent page or section title + subtitle."""

    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(2)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(lbl_title)

        if subtitle:
            lbl_sub = QLabel(subtitle)
            lbl_sub.setStyleSheet("font-size: 13px; color: #94A3B8;")
            lbl_sub.setWordWrap(True)
            layout.addWidget(lbl_sub)


class DropZone(QFrame):
    """Drag-and-drop file/folder zone that also opens a file dialog on click."""

    files_dropped = Signal(list)  # list[str]

    def __init__(
        self,
        title: str = "Drag & drop files here or click to browse",
        exts: Optional[List[str]] = None,
        multiple: bool = False,
        accept_dirs: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(92)
        self._exts = [e.lower() for e in (exts or [])]
        self._multiple = multiple
        self._accept_dirs = accept_dirs

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(4)

        self._icon_lbl = QLabel("📂")
        self._icon_lbl.setAlignment(Qt.AlignCenter)
        self._icon_lbl.setStyleSheet("font-size: 24px; border: none; background: transparent;")

        self._title_lbl = QLabel(title)
        self._title_lbl.setAlignment(Qt.AlignCenter)
        self._title_lbl.setStyleSheet("font-size: 13px; font-weight: 600; border: none; background: transparent;")

        hint = ", ".join(self._exts) if self._exts else ("Folders or files" if accept_dirs else "All supported files")
        self._hint_lbl = QLabel(hint)
        self._hint_lbl.setAlignment(Qt.AlignCenter)
        self._hint_lbl.setStyleSheet("font-size: 11px; color: #64748B; border: none; background: transparent;")

        layout.addWidget(self._icon_lbl)
        layout.addWidget(self._title_lbl)
        layout.addWidget(self._hint_lbl)

    def set_text(self, text: str):
        self._title_lbl.setText(text)

    def _matches(self, path_str: str) -> bool:
        p = Path(path_str)
        if p.is_dir():
            return self._accept_dirs
        if not self._exts:
            return True
        return p.suffix.lower() in self._exts

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if any(self._matches(u) for u in urls):
                event.acceptProposedAction()
                self.setProperty("dragOver", True)
                self.style().unpolish(self)
                self.style().polish(self)
                return
        event.ignore()

    def dragLeaveEvent(self, event):
        self.setProperty("dragOver", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent):
        self.setProperty("dragOver", False)
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [
            u.toLocalFile() for u in event.mimeData().urls()
            if u.isLocalFile() and self._matches(u.toLocalFile())
        ]
        if paths:
            if not self._multiple:
                paths = [paths[0]]
            self.files_dropped.emit(paths)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.browse()

    def browse(self):
        if self._accept_dirs and not self._exts:
            d = QFileDialog.getExistingDirectory(self, "Select Folder", str(Path.home()))
            if d:
                self.files_dropped.emit([d])
            return

        filt = "All Files (*)"
        if self._exts:
            patterns = " ".join(f"*{e}" for e in self._exts)
            filt = f"Supported Files ({patterns});;All Files (*)"

        if self._multiple:
            files, _ = QFileDialog.getOpenFileNames(self, "Select Files", str(Path.home()), filt)
            if files:
                self.files_dropped.emit(files)
        else:
            f, _ = QFileDialog.getOpenFileName(self, "Select File", str(Path.home()), filt)
            if f:
                self.files_dropped.emit([f])


class FilePickerRow(QWidget):
    """Label + QLineEdit + Browse button for choosing a file or folder."""

    path_changed = Signal(str)

    def __init__(
        self,
        label: str = "Output Folder:",
        is_dir: bool = True,
        default_path: str = "",
        file_filter: str = "All Files (*)",
        parent=None,
    ):
        super().__init__(parent)
        self._is_dir = is_dir
        self._filter = file_filter

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        lbl = QLabel(label)
        lbl.setMinimumWidth(110)
        _initial = default_path or (Settings().get("output_dir", str(Path.home() / "OmniTool-Output")) if is_dir else "")
        self.edit = QLineEdit(_initial)
        self.edit.setPlaceholderText("Click Browse… or type a folder path")
        self.edit.textChanged.connect(self.path_changed.emit)

        btn = QPushButton("Browse…")
        btn.clicked.connect(self._browse)

        layout.addWidget(lbl)
        layout.addWidget(self.edit, 1)
        layout.addWidget(btn)

        # For directory pickers, add a quick "open in file manager" button.
        if is_dir:
            btn_open = QPushButton("📂")
            btn_open.setFixedWidth(36)
            btn_open.setToolTip("Open this folder in the file manager")
            btn_open.clicked.connect(self.open_in_file_manager)
            layout.addWidget(btn_open)

    def path(self) -> str:
        return self.edit.text().strip()

    def set_path(self, p: str):
        self.edit.setText(p)

    def refresh_from_settings(self):
        """Update the displayed path to the current Settings output_dir value.

        Only refreshes when the field is a directory picker **and** the user has not
        typed a custom path that differs from the previous default (i.e. the field
        still matches a *previous* default).  This avoids clobbering a path the user
        typed manually during the session.
        """
        if not self._is_dir:
            return
        self.edit.setText(Settings().get("output_dir", str(Path.home() / "OmniTool-Output")))

    def open_in_file_manager(self):
        """Open the currently shown directory in the system file manager."""
        import subprocess
        target = self.path() or str(Path.home())
        try:
            subprocess.Popen(["xdg-open", target])
        except Exception as exc:
            from src.ui.widgets.toast import ToastBus
            ToastBus.notify(f"Cannot open folder: {exc}", "error")

    def _browse(self):
        start = self.path() or str(Path.home())
        if self._is_dir:
            chosen = QFileDialog.getExistingDirectory(self, "Select Directory", start)
        else:
            chosen, _ = QFileDialog.getOpenFileName(self, "Select File", start, self._filter)
        if chosen:
            self.edit.setText(chosen)


class ToastBanner(QFrame):
    """Floating toast notification widget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVisible(False)
        self.setFixedHeight(44)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        self._label = QLabel()
        self._label.setStyleSheet("font-weight: 600; color: #FFFFFF; background: transparent; border: none;")
        layout.addWidget(self._label)

        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, kind: str = "info", duration_ms: int = 3500):
        colors = {
            "info": "#2563EB",
            "success": "#16A34A",
            "warning": "#D97706",
            "error": "#DC2626",
        }
        bg = colors.get(kind, "#2563EB")
        self.setStyleSheet(f"background-color: {bg}; border-radius: 10px; border: none;")
        self._label.setText(text)
        self.adjustSize()
        self._reposition()
        self.setVisible(True)
        self.raise_()
        self._timer.start(duration_ms)

    def _reposition(self):
        if self.parent():
            pw = self.parent().width()
            ph = self.parent().height()
            w = max(280, min(520, self._label.sizeHint().width() + 40))
            self.setFixedWidth(w)
            self.move(pw - w - 24, ph - self.height() - 24)
