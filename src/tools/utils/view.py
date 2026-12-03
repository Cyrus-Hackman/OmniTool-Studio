"""Extra Utilities UI Suite: File Renamer, Duplicate Finder, Splitter/Joiner, Checksums, Metadata, Folder Analyzer, QR, Text & Color Picker."""

import threading
from pathlib import Path
from typing import List

import humanize
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
    QTabWidget, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)
from send2trash import send2trash

from src.core.file_safety import managed_temp_dir, resolve_safe_output
from src.core.settings import Settings
from src.tools.utils import engine as util_engine
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class UtilitiesView(QWidget):
    """9-in-1 Desktop Utilities Suite."""

    _dup_done = Signal(list)
    _dup_status = Signal(str)
    _dup_failed = Signal(str)
    _folder_done = Signal(dict)
    _folder_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dup_done.connect(self._populate_dups, Qt.QueuedConnection)
        self._dup_status.connect(self._on_dup_status, Qt.QueuedConnection)
        self._dup_failed.connect(self._on_dup_failed, Qt.QueuedConnection)
        self._folder_done.connect(self._populate_folder_stats, Qt.QueuedConnection)
        self._folder_failed.connect(self._on_folder_failed, Qt.QueuedConnection)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "Everyday Utilities",
            "Batch Renamer, Duplicate Finder, File Splitter/Joiner, Checksums, Metadata Inspector, Folder Analyzer, QR, Text & Color Picker.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_renamer_tab(), "File Renamer")
        self.tabs.addTab(self._build_dup_tab(), "Duplicate Finder")
        self.tabs.addTab(self._build_split_tab(), "Split / Join")
        self.tabs.addTab(self._build_checksum_tab(), "Checksums")
        self.tabs.addTab(self._build_meta_tab(), "Metadata")
        self.tabs.addTab(self._build_folder_tab(), "Folder Analyzer")
        self.tabs.addTab(self._build_qr_tab(), "QR Generator")
        self.tabs.addTab(self._build_text_tab(), "Text Tools")
        self.tabs.addTab(self._build_color_tab(), "Color Picker")
        root.addWidget(self.tabs, 1)

    def select_tab(self, idx: int):
        if 0 <= idx < self.tabs.count():
            self.tabs.setCurrentIndex(idx)

    # ---- A. File Renamer ----
    def _build_renamer_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._ren_files: List[str] = []
        drop = DropZone("Drop multiple files to batch rename", exts=None, multiple=True)
        drop.files_dropped.connect(self._add_ren_files)
        lay.addWidget(drop)

        form = QHBoxLayout()
        self._ren_find = QLineEdit(); self._ren_find.setPlaceholderText("Find text")
        self._ren_rep = QLineEdit(); self._ren_rep.setPlaceholderText("Replace with")
        self._ren_pre = QLineEdit(); self._ren_pre.setPlaceholderText("Prefix")
        self._ren_suf = QLineEdit(); self._ren_suf.setPlaceholderText("Suffix")
        self._ren_num = QCheckBox("Sequential #")
        self._ren_date = QCheckBox("Prepend Date")
        for inp in (self._ren_find, self._ren_rep, self._ren_pre, self._ren_suf):
            inp.textChanged.connect(self._update_ren_preview)
            form.addWidget(inp)
        self._ren_num.toggled.connect(self._update_ren_preview)
        self._ren_date.toggled.connect(self._update_ren_preview)
        form.addWidget(self._ren_num)
        form.addWidget(self._ren_date)
        lay.addLayout(form)

        self._ren_table = QTableWidget(0, 2)
        self._ren_table.setHorizontalHeaderLabels(["Current Filename", "New Filename Preview"])
        self._ren_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        lay.addWidget(self._ren_table, 1)

        btn_row = QHBoxLayout()
        b_clr = QPushButton("Clear List")
        b_clr.clicked.connect(lambda: (self._ren_files.clear(), self._ren_table.setRowCount(0)))
        btn_row.addWidget(b_clr)
        btn_row.addStretch()
        b_go = QPushButton("Apply Batch Rename")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._apply_rename)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _add_ren_files(self, paths: List[str]):
        for p in paths:
            if p not in self._ren_files:
                self._ren_files.append(p)
        self._update_ren_preview()

    def _update_ren_preview(self):
        pairs = util_engine.preview_batch_rename(
            self._ren_files,
            self._ren_find.text(),
            self._ren_rep.text(),
            self._ren_pre.text(),
            self._ren_suf.text(),
            self._ren_num.isChecked(),
            prepend_date=self._ren_date.isChecked(),
        )
        self._ren_pairs = pairs
        self._ren_table.setRowCount(len(pairs))
        for r, (src, dst) in enumerate(pairs):
            self._ren_table.setItem(r, 0, QTableWidgetItem(src.name))
            self._ren_table.setItem(r, 1, QTableWidgetItem(dst.name))

    def _apply_rename(self):
        pairs = getattr(self, "_ren_pairs", [])
        if not pairs:
            return
        try:
            count = util_engine.apply_batch_rename(pairs)
            self._ren_files = [str(dst) for _, dst in pairs]
            self._update_ren_preview()
            Settings().add_history("File Renamer", str(pairs[0][0]), str(pairs[0][1]), "Completed", f"Renamed {count} file(s)")
            ToastBus.notify(f"Renamed {count} file(s).", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- B. Duplicate File Finder ----
    def _build_dup_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._dup_dir = FilePickerRow("Scan Folder:", is_dir=True, default_path=str(Path.home()))
        lay.addWidget(self._dup_dir)

        row = QHBoxLayout()
        b_scan = QPushButton("Scan for Duplicates (SHA-256)")
        b_scan.setObjectName("PrimaryBtn")
        b_scan.clicked.connect(self._scan_dups)
        self._dup_stat_lbl = QLabel("Never deletes files automatically. Review matches carefully before trashing.")
        self._dup_stat_lbl.setStyleSheet("color: #94A3B8;")
        row.addWidget(b_scan)
        row.addWidget(self._dup_stat_lbl, 1)
        lay.addLayout(row)

        self._dup_table = QTableWidget(0, 3)
        self._dup_table.setHorizontalHeaderLabels(["File Path", "Size", "SHA-256 (Group)"])
        self._dup_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self._dup_table.setSelectionBehavior(QTableWidget.SelectRows)
        lay.addWidget(self._dup_table, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_trash = QPushButton("Move Selected Duplicate to Trash")
        b_trash.setObjectName("DangerBtn")
        b_trash.clicked.connect(self._trash_selected_dup)
        btn_row.addWidget(b_trash)
        lay.addLayout(btn_row)
        return w

    def _scan_dups(self):
        folder = self._dup_dir.path()
        self._dup_stat_lbl.setText("Scanning folder sizes…")

        def _worker():
            try:
                res = util_engine.find_duplicate_files(folder, self._dup_status.emit)
                self._dup_done.emit(res)
            except Exception as exc:
                self._dup_failed.emit(str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(str)
    def _on_dup_status(self, status: str):
        self._dup_stat_lbl.setText(status)

    @Slot(str)
    def _on_dup_failed(self, err: str):
        self._dup_stat_lbl.setText("Scan failed.")
        ToastBus.notify(err, "error")

    @Slot(list)
    def _populate_dups(self, groups: list):
        rows = []
        for sz, digest, paths in groups:
            for p in paths:
                rows.append((str(p), humanize.naturalsize(sz, binary=True), digest[:16] + "…"))
        self._dup_table.setRowCount(len(rows))
        for r, (fp, sz_s, h_s) in enumerate(rows):
            self._dup_table.setItem(r, 0, QTableWidgetItem(fp))
            self._dup_table.setItem(r, 1, QTableWidgetItem(sz_s))
            self._dup_table.setItem(r, 2, QTableWidgetItem(h_s))
        self._dup_stat_lbl.setText(f"Found {len(groups)} duplicate group(s) ({len(rows)} files).")

    def _trash_selected_dup(self):
        rows = sorted({idx.row() for idx in self._dup_table.selectedIndexes()}, reverse=True)
        if not rows:
            return
        ans = QMessageBox.question(
            self, "Confirm Move to Trash",
            f"Move {len(rows)} selected file(s) to Trash?", QMessageBox.Yes | QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        for r in rows:
            fp = self._dup_table.item(r, 0).text()
            try:
                send2trash(fp)
                self._dup_table.removeRow(r)
            except Exception as exc:
                ToastBus.notify(str(exc), "error")
        ToastBus.notify(f"Moved {len(rows)} item(s) to Trash.", "success")

    # ---- C. File Splitter & Joiner ----
    def _build_split_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        g1 = QGroupBox("Split Large File into Chunks")
        l1 = QVBoxLayout(g1)
        self._sp_file = ""
        d1 = DropZone("Drop a large file to split", exts=None)
        d1.files_dropped.connect(lambda ps: (setattr(self, "_sp_file", ps[0]), d1.set_text(f"Selected: {Path(ps[0]).name}")))
        l1.addWidget(d1)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Chunk Size (MB):"))
        self._sp_mb = QSpinBox(); self._sp_mb.setRange(1, 4096); self._sp_mb.setValue(50)
        r1.addWidget(self._sp_mb)
        self._sp_outdir = FilePickerRow("Output Folder:", is_dir=True)
        r1.addWidget(self._sp_outdir, 1)
        b_sp = QPushButton("Split File"); b_sp.setObjectName("PrimaryBtn")
        b_sp.clicked.connect(self._run_split_file)
        r1.addWidget(b_sp)
        l1.addLayout(r1)
        lay.addWidget(g1)

        g2 = QGroupBox("Join Split Parts")
        l2 = QVBoxLayout(g2)
        self._jn_parts: List[str] = []
        d2 = DropZone("Drop .part001, .part002… files to reassemble", exts=None, multiple=True)
        self._jn_list = QListWidget(); self._jn_list.setMaximumHeight(110)
        d2.files_dropped.connect(lambda ps: [self._jn_parts.append(p) or self._jn_list.addItem(p) for p in sorted(ps) if p not in self._jn_parts])
        l2.addWidget(d2)
        l2.addWidget(self._jn_list)
        r2 = QHBoxLayout()
        self._jn_name = QLineEdit("reassembled_file")
        r2.addWidget(QLabel("Output Name:"))
        r2.addWidget(self._jn_name)
        b_jn = QPushButton("Join Parts"); b_jn.setObjectName("PrimaryBtn")
        b_jn.clicked.connect(self._run_join_parts)
        r2.addWidget(b_jn)
        l2.addLayout(r2)
        lay.addWidget(g2)
        lay.addStretch()
        return w

    def _run_split_file(self):
        if not self._sp_file:
            ToastBus.notify("Select a file to split.", "warning")
            return
        try:
            out_dir = self._sp_outdir.path() or str(Settings().ensure_output_dir())
            parts = util_engine.split_file(self._sp_file, out_dir, self._sp_mb.value())
            ToastBus.notify(f"Split into {len(parts)} part(s).", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_join_parts(self):
        if not self._jn_parts:
            ToastBus.notify("Add split part files first.", "warning")
            return
        try:
            out_p = resolve_safe_output(self._jn_parts[0], self._sp_outdir.path(), self._jn_name.text().strip() or "joined_file")
            msg = util_engine.join_split_files(self._jn_parts, str(out_p))
            ToastBus.notify(msg, "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- D. Checksum Generator ----
    def _build_checksum_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._chk_drop = DropZone("Drop a file to compute MD5, SHA-1, SHA-256, and SHA-512 checksums", exts=None)
        self._chk_drop.files_dropped.connect(self._calc_checksums)
        lay.addWidget(self._chk_drop)

        self._chk_out = QTextEdit(); self._chk_out.setReadOnly(True)
        lay.addWidget(self._chk_out, 1)

        ver_row = QHBoxLayout()
        ver_row.addWidget(QLabel("Verify against hash:"))
        self._chk_expected = QLineEdit()
        self._chk_expected.setPlaceholderText("Paste expected MD5 / SHA-1 / SHA-256 / SHA-512 hash…")
        b_ver = QPushButton("Verify")
        b_ver.setObjectName("PrimaryBtn")
        b_ver.clicked.connect(self._verify_checksum)
        self._chk_ver_lbl = QLabel("")
        ver_row.addWidget(self._chk_expected, 1)
        ver_row.addWidget(b_ver)
        ver_row.addWidget(self._chk_ver_lbl)
        lay.addLayout(ver_row)
        return w

    def _calc_checksums(self, paths: List[str]):
        try:
            res = util_engine.compute_all_checksums(paths[0])
            self._last_hashes = res
            self._chk_drop.set_text(f"Checksums: {Path(paths[0]).name}")
            self._chk_out.setPlainText("\n".join(f"{k}: {v}" for k, v in res.items()))
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _verify_checksum(self):
        exp = self._chk_expected.text().strip().lower()
        hashes = getattr(self, "_last_hashes", {})
        if not hashes or not exp:
            return
        matched = [k for k, v in hashes.items() if v.lower() == exp]
        if matched:
            self._chk_ver_lbl.setText(f"✓ MATCH ({matched[0]})")
            self._chk_ver_lbl.setStyleSheet("color: #22C55E; font-weight: 700;")
        else:
            self._chk_ver_lbl.setText("✗ MISMATCH")
            self._chk_ver_lbl.setStyleSheet("color: #EF4444; font-weight: 700;")

    # ---- E. Metadata Inspector ----
    def _build_meta_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        drop = DropZone("Drop any file to inspect size, dates, MIME type, dimensions, or duration", exts=None)
        drop.files_dropped.connect(self._show_generic_meta)
        lay.addWidget(drop)

        self._gmeta_out = QTextEdit(); self._gmeta_out.setReadOnly(True)
        lay.addWidget(self._gmeta_out, 1)
        return w

    def _show_generic_meta(self, paths: List[str]):
        try:
            info = util_engine.inspect_generic_metadata(paths[0])
            self._gmeta_out.setPlainText("\n".join(f"{k}: {v}" for k, v in info.items()))
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- F. Folder Size Analyzer ----
    def _build_folder_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._fa_dir = FilePickerRow("Folder to Analyze:", is_dir=True, default_path=str(Path.home()))
        lay.addWidget(self._fa_dir)

        row = QHBoxLayout()
        b_go = QPushButton("Analyze Folder Size")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_folder_scan)
        self._fa_summary = QLabel("Select a folder and click Analyze.")
        row.addWidget(b_go)
        row.addWidget(self._fa_summary, 1)
        lay.addLayout(row)

        self._fa_table = QTableWidget(0, 3)
        self._fa_table.setHorizontalHeaderLabels(["Subfolder / File", "Size", "Share of Total"])
        self._fa_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self._fa_table, 1)
        return w

    def _run_folder_scan(self):
        folder = self._fa_dir.path()
        self._fa_summary.setText("Analyzing…")

        def _worker():
            try:
                res = util_engine.analyze_folder_sizes(folder)
                self._folder_done.emit(res)
            except Exception as exc:
                self._folder_failed.emit(str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(str)
    def _on_folder_failed(self, err: str):
        self._fa_summary.setText("Analysis failed.")
        ToastBus.notify(err, "error")

    @Slot(dict)
    def _populate_folder_stats(self, res: dict):
        tot = max(1, res["total_size"])
        self._fa_summary.setText(
            f"Total: {humanize.naturalsize(res['total_size'], binary=True)} across {res['file_count']:,} files"
        )
        items = res["top_items"]
        self._fa_table.setRowCount(len(items))
        for r, (name, sz) in enumerate(items):
            self._fa_table.setItem(r, 0, QTableWidgetItem(name))
            self._fa_table.setItem(r, 1, QTableWidgetItem(humanize.naturalsize(sz, binary=True)))
            bar = QProgressBar()
            pct = int((sz / tot) * 100)
            bar.setRange(0, 100)
            bar.setValue(pct)
            bar.setFormat(f"{pct}%")
            self._fa_table.setCellWidget(r, 2, bar)

    # ---- G. QR Code Generator ----
    def _build_qr_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._qr_input = QLineEdit()
        self._qr_input.setPlaceholderText("Enter URL, text, Wi-Fi config, or message…")
        lay.addWidget(self._qr_input)

        self._qr_preview = QLabel("QR Code preview")
        self._qr_preview.setAlignment(Qt.AlignCenter)
        self._qr_preview.setMinimumSize(240, 240)
        self._qr_preview.setStyleSheet("border: 1px solid #2A3142; border-radius: 8px; background: #121620;")
        lay.addWidget(self._qr_preview, 1)

        btn_row = QHBoxLayout()
        b_gen = QPushButton("Generate Preview")
        b_gen.clicked.connect(self._preview_qr)
        b_png = QPushButton("Export PNG…")
        b_png.setObjectName("PrimaryBtn")
        b_png.clicked.connect(lambda: self._export_qr("png"))
        b_svg = QPushButton("Export SVG…")
        b_svg.clicked.connect(lambda: self._export_qr("svg"))
        btn_row.addStretch()
        btn_row.addWidget(b_gen)
        btn_row.addWidget(b_png)
        btn_row.addWidget(b_svg)
        lay.addLayout(btn_row)
        return w

    def _preview_qr(self):
        txt = self._qr_input.text()
        try:
            with managed_temp_dir("qr_") as tmp:
                p = tmp / "preview.png"
                util_engine.generate_qr_png(txt, str(p))
                self._qr_preview.setPixmap(QPixmap(str(p)).scaled(220, 220, Qt.KeepAspectRatio))
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _export_qr(self, fmt: str):
        txt = self._qr_input.text()
        if not txt.strip():
            ToastBus.notify("Enter text for the QR code.", "warning")
            return
        out_f, _ = QFileDialog.getSaveFileName(self, f"Save QR Code ({fmt.upper()})", str(Path.home() / f"qrcode.{fmt}"), f"*.{fmt}")
        if not out_f:
            return
        try:
            if fmt == "png":
                util_engine.generate_qr_png(txt, out_f)
            else:
                util_engine.generate_qr_svg(txt, out_f)
            ToastBus.notify(f"Saved QR code to {Path(out_f).name}", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- H. Text Utilities ----
    def _build_text_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._txt_edit = QPlainTextEdit()
        self._txt_edit.setPlaceholderText("Paste or type text here…")
        self._txt_edit.textChanged.connect(self._update_text_stats)
        lay.addWidget(self._txt_edit, 1)

        self._txt_stats = QLabel("Words: 0 | Characters: 0 | Lines: 0")
        self._txt_stats.setStyleSheet("font-weight: 600; color: #4F8EF7;")
        lay.addWidget(self._txt_stats)

        btns = QHBoxLayout()
        for label, fn in [
            ("UPPERCASE", lambda t: t.upper()),
            ("lowercase", lambda t: t.lower()),
            ("Title Case", lambda t: t.title()),
            ("Clean Whitespace", lambda t: "\n".join(" ".join(l.split()) for l in t.splitlines() if l.strip())),
            ("Remove Duplicate Lines", lambda t: "\n".join(dict.fromkeys(t.splitlines()))),
        ]:
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, f=fn: self._txt_edit.setPlainText(f(self._txt_edit.toPlainText())))
            btns.addWidget(b)
        btns.addStretch()
        lay.addLayout(btns)
        return w

    def _update_text_stats(self):
        t = self._txt_edit.toPlainText()
        words = len(t.split()) if t.strip() else 0
        lines = len(t.splitlines()) if t else 0
        self._txt_stats.setText(f"Words: {words:,} | Characters: {len(t):,} | Lines: {lines:,}")

    # ---- I. Color Picker ----
    def _build_color_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._col_swatch = QLabel()
        self._col_swatch.setFixedHeight(110)
        self._col_swatch.setStyleSheet("background-color: #4F8EF7; border-radius: 12px; border: 1px solid #2A3142;")
        lay.addWidget(self._col_swatch)

        b_pick = QPushButton("Open Color Picker Dialog…")
        b_pick.setObjectName("PrimaryBtn")
        b_pick.clicked.connect(self._pick_color)
        lay.addWidget(b_pick)

        form = QFormLayout()
        self._col_hex = QLineEdit("#4F8EF7")
        self._col_rgb = QLineEdit("rgb(79, 142, 247)")
        self._col_hsl = QLineEdit("hsl(217, 91%, 64%)")
        for lbl, ed in [("HEX:", self._col_hex), ("RGB:", self._col_rgb), ("HSL:", self._col_hsl)]:
            ed.setReadOnly(True)
            row = QHBoxLayout()
            row.addWidget(ed, 1)
            b_cp = QPushButton("Copy")
            b_cp.clicked.connect(lambda _=False, e=ed: (QGuiApplication.clipboard().setText(e.text()), ToastBus.notify("Copied to clipboard!", "info")))
            row.addWidget(b_cp)
            form.addRow(lbl, row)
        lay.addLayout(form)
        lay.addStretch()
        return w

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self._col_hex.text()), self, "Pick a Color")
        if c.isValid():
            hx = c.name().upper()
            self._col_swatch.setStyleSheet(f"background-color: {hx}; border-radius: 12px; border: 1px solid #2A3142;")
            self._col_hex.setText(hx)
            self._col_rgb.setText(f"rgb({c.red()}, {c.green()}, {c.blue()})")
            h, s, l, _ = c.getHsl()
            self._col_hsl.setText(f"hsl({max(0, h)}, {int(s / 255 * 100)}%, {int(l / 255 * 100)}%)")
