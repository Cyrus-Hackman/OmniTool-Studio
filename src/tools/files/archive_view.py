"""File Compressor & Archive Manager UI."""

from pathlib import Path
from typing import Dict, List

import humanize
from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QListWidget, QPushButton, QSlider, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core.constants import ARCHIVE_FORMATS, SUPPORTED_ARCHIVE
from src.core.file_safety import resolve_safe_output
from src.core.platform_utils import open_path
from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.tools.files import archive_engine
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class ArchiveToolsView(QWidget):
    """Archive Compressor and Extractor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._pending_open_dirs: Dict[str, Path] = {}
        self._queue.job_finished.connect(self._on_extract_job_finished, Qt.QueuedConnection)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "File Compressor & Archive Manager",
            "Create and extract ZIP, 7Z, TAR, TAR.GZ, TAR.BZ2, and TAR.XZ archives with password protection and content inspection.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_compress_tab(), "Create Archive")
        self.tabs.addTab(self._build_extract_tab(), "Inspect & Extract")
        self.tabs.addTab(self._build_batch_extract_tab(), "Batch Extract")
        root.addWidget(self.tabs, 1)

    def select_tab(self, idx: int):
        if 0 <= idx < self.tabs.count():
            self.tabs.setCurrentIndex(idx)

    # ---- Tab 1: Compress ----
    def _build_compress_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._comp_items: List[str] = []
        drop = DropZone("Drop files or folders to compress", exts=None, multiple=True, accept_dirs=True)
        drop.files_dropped.connect(self._add_comp_items)
        lay.addWidget(drop)

        btn_add_row = QHBoxLayout()
        b_add_f = QPushButton("+ Add Files…")
        b_add_f.clicked.connect(self._browse_add_files)
        b_add_d = QPushButton("+ Add Folder…")
        b_add_d.clicked.connect(self._browse_add_dir)
        b_rm = QPushButton("Remove Selected")
        b_rm.clicked.connect(self._rm_comp_item)
        b_clr = QPushButton("Clear All")
        b_clr.clicked.connect(lambda: (self._comp_items.clear(), self._comp_list.clear()))
        for b in (b_add_f, b_add_d, b_rm, b_clr):
            btn_add_row.addWidget(b)
        btn_add_row.addStretch()
        lay.addLayout(btn_add_row)

        self._comp_list = QListWidget()
        lay.addWidget(self._comp_list, 1)

        form = QFormLayout()
        self._arc_name = QLineEdit("archive")
        form.addRow("Archive Name:", self._arc_name)

        self._arc_fmt = QComboBox()
        self._arc_fmt.addItems(ARCHIVE_FORMATS)
        form.addRow("Archive Format:", self._arc_fmt)

        lvl_row = QHBoxLayout()
        self._arc_lvl = QSlider(Qt.Horizontal)
        self._arc_lvl.setRange(0, 9)
        self._arc_lvl.setValue(6)
        self._arc_lvl_lbl = QLabel("6 (Balanced)")
        self._arc_lvl.valueChanged.connect(lambda v: self._arc_lvl_lbl.setText(f"{v}"))
        lvl_row.addWidget(self._arc_lvl, 1)
        lvl_row.addWidget(self._arc_lvl_lbl)
        form.addRow("Compression Level:", lvl_row)

        self._arc_pwd = QLineEdit()
        self._arc_pwd.setEchoMode(QLineEdit.Password)
        self._arc_pwd.setPlaceholderText("Optional password (ZIP / 7Z)")
        form.addRow("Password:", self._arc_pwd)
        lay.addLayout(form)

        self._arc_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._arc_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton("Create Archive")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_compress)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _add_comp_items(self, paths: List[str]):
        for p in paths:
            if p not in self._comp_items:
                self._comp_items.append(p)
                self._comp_list.addItem(p)

    def _browse_add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files", str(Path.home()))
        if files:
            self._add_comp_items(files)

    def _browse_add_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Select Folder", str(Path.home()))
        if d:
            self._add_comp_items([d])

    def _rm_comp_item(self):
        r = self._comp_list.currentRow()
        if r >= 0:
            self._comp_list.takeItem(r)
            self._comp_items.pop(r)

    def _run_compress(self):
        if not self._comp_items:
            ToastBus.notify("Add at least one file or folder.", "warning")
            return
        try:
            fmt = self._arc_fmt.currentText()
            base = self._arc_name.text().strip() or "archive"
            if base.lower().endswith(f".{fmt.lower()}"):
                base = base[:-(len(fmt) + 1)]
            out_p = resolve_safe_output(
                None, self._arc_outdir.path(), f"{base}.{fmt}",
                active_outputs=self._queue.active_output_paths(),
            )
            items = list(self._comp_items)
            lvl = self._arc_lvl.value()
            pwd = self._arc_pwd.text()
            self._queue.enqueue(
                f"Create {fmt.upper()}: {out_p.name}", "Archive Compressor", items[0], str(out_p),
                lambda ctx: archive_engine.compress_archive(items, str(out_p), fmt, lvl, pwd, ctx),
            )
            ToastBus.notify("Queued archive creation job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 2: Inspect & Extract ----
    def _build_extract_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._ext_arc_path = ""
        self._ext_drop = DropZone("Drop an archive (ZIP, 7Z, TAR, TAR.GZ, TAR.BZ2, TAR.XZ, RAR) to inspect & extract", SUPPORTED_ARCHIVE)
        self._ext_drop.files_dropped.connect(self._load_archive)
        lay.addWidget(self._ext_drop)

        pwd_row = QHBoxLayout()
        pwd_row.addWidget(QLabel("Password (if encrypted):"))
        self._ext_pwd = QLineEdit()
        self._ext_pwd.setEchoMode(QLineEdit.Password)
        pwd_row.addWidget(self._ext_pwd)
        b_reload = QPushButton("Reload Contents")
        b_reload.clicked.connect(lambda: self._load_archive([self._ext_arc_path]) if self._ext_arc_path else None)
        pwd_row.addWidget(b_reload)
        lay.addLayout(pwd_row)

        self._ext_table = QTableWidget(0, 3)
        self._ext_table.setHorizontalHeaderLabels(["Entry Path", "Original Size", "Packed Size"])
        self._ext_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self._ext_table.setSelectionBehavior(QTableWidget.SelectRows)
        lay.addWidget(self._ext_table, 1)

        self._ext_outdir = FilePickerRow("Extract To:", is_dir=True)
        lay.addWidget(self._ext_outdir)

        self._ext_open_after = QCheckBox("Automatically open destination folder after extraction")
        lay.addWidget(self._ext_open_after)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_sel = QPushButton("Extract Selected Files")
        b_sel.clicked.connect(lambda: self._run_extract(selected_only=True))
        b_all = QPushButton("Extract All")
        b_all.setObjectName("PrimaryBtn")
        b_all.clicked.connect(lambda: self._run_extract(selected_only=False))
        btn_row.addWidget(b_sel)
        btn_row.addWidget(b_all)
        lay.addLayout(btn_row)
        return w

    def _load_archive(self, paths: List[str]):
        self._ext_arc_path = paths[0]
        p = Path(self._ext_arc_path)
        self._ext_drop.set_text(f"Archive: {p.name}")
        try:
            entries = archive_engine.list_archive_contents(self._ext_arc_path, self._ext_pwd.text())
            self._ext_table.setRowCount(len(entries))
            for row, ent in enumerate(entries):
                self._ext_table.setItem(row, 0, QTableWidgetItem(ent.name))
                self._ext_table.setItem(row, 1, QTableWidgetItem(humanize.naturalsize(ent.size, binary=True)))
                self._ext_table.setItem(row, 2, QTableWidgetItem(humanize.naturalsize(ent.compressed_size, binary=True)))
        except Exception as exc:
            ToastBus.notify(f"Could not read archive: {exc}", "error")

    def _run_extract(self, selected_only: bool):
        if not self._ext_arc_path:
            ToastBus.notify("Load an archive first.", "warning")
            return
        selected = None
        if selected_only:
            rows = {idx.row() for idx in self._ext_table.selectedIndexes()}
            if not rows:
                ToastBus.notify("Select at least one entry from the table.", "warning")
                return
            selected = [self._ext_table.item(r, 0).text() for r in sorted(rows)]

        arc_p = Path(self._ext_arc_path)
        base_out = Path(self._ext_outdir.path()) if self._ext_outdir.path() else Settings().ensure_output_dir()
        dest = base_out / arc_p.stem
        pwd = self._ext_pwd.text()
        open_after = self._ext_open_after.isChecked()

        jid = self._queue.enqueue(
            f"Extract: {arc_p.name}", "Archive Extractor", str(arc_p), str(dest),
            lambda ctx: archive_engine.extract_archive(str(arc_p), str(dest), pwd, selected, ctx),
        )
        if open_after:
            self._pending_open_dirs[jid] = dest
        ToastBus.notify("Queued archive extraction.", "success")

    @Slot(str, bool, str)
    def _on_extract_job_finished(self, done_id: str, ok: bool, _msg: str):
        dest = self._pending_open_dirs.pop(done_id, None)
        if dest and ok and dest.exists():
            try:
                open_path(dest)
            except Exception as exc:
                ToastBus.notify(f"Could not open folder: {exc}", "error")

    # ---- Tab 3: Batch Extract ----
    def _build_batch_extract_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._bext_files: List[str] = []
        drop = DropZone("Drop multiple archives for batch extraction", SUPPORTED_ARCHIVE, multiple=True)
        drop.files_dropped.connect(lambda ps: [self._bext_files.append(p) or self._bext_list.addItem(p) for p in ps if p not in self._bext_files])
        lay.addWidget(drop)

        self._bext_list = QListWidget()
        lay.addWidget(self._bext_list, 1)

        self._bext_outdir = FilePickerRow("Extract All To:", is_dir=True)
        lay.addWidget(self._bext_outdir)

        btn_row = QHBoxLayout()
        b_clr = QPushButton("Clear")
        b_clr.clicked.connect(lambda: (self._bext_files.clear(), self._bext_list.clear()))
        btn_row.addWidget(b_clr)
        btn_row.addStretch()
        b_go = QPushButton("Extract All Archives")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_batch_extract)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _run_batch_extract(self):
        if not self._bext_files:
            ToastBus.notify("Add at least one archive.", "warning")
            return
        base_out = Path(self._bext_outdir.path()) if self._bext_outdir.path() else Settings().ensure_output_dir()
        for p_str in self._bext_files:
            arc_p = Path(p_str)
            dest = base_out / arc_p.stem
            self._queue.enqueue(
                f"Extract: {arc_p.name}", "Batch Archive Extractor", str(arc_p), str(dest),
                lambda ctx, ip=str(arc_p), dp=str(dest): archive_engine.extract_archive(ip, dp, ctx=ctx),
            )
        ToastBus.notify(f"Queued {len(self._bext_files)} extraction job(s).", "success")
