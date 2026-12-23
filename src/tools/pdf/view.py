"""PDF & Document Tools UI."""

from pathlib import Path
from typing import List

import humanize
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QPushButton, QScrollArea, QSpinBox, QTabWidget,
    QTextEdit, QVBoxLayout, QWidget,
)

from src.core.constants import SUPPORTED_IMAGE, SUPPORTED_PDF
from src.core.file_safety import resolve_safe_output, validate_input_file
from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.tools.pdf import doc_converter, engine as pdf_engine
from src.tools.pdf.doc_converter_widget import BulkDocConverterWidget
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class PdfToolsView(QWidget):
    """Complete PDF & Document Tools Suite."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._build_ui()

    def select_tab(self, index: int):
        """Switch to a specific PDF tool tab."""
        if 0 <= index < self.tabs.count():
            self.tabs.setCurrentIndex(index)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "PDF & Document Tools",
            "Merge, split, extract pages, compress, rotate, convert images & Office documents in bulk, convert PDF to Word (.docx), inspect metadata, and extract or OCR text.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_merge_tab(), "Merge PDFs")
        self.tabs.addTab(self._build_split_extract_tab(), "Split / Extract / Rotate")
        self.tabs.addTab(self._build_compress_tab(), "Compress PDF")
        self.tabs.addTab(self._build_img2pdf_tab(), "Images → PDF")
        self.tabs.addTab(self._build_pdf2word_tab(), "PDF → Word (.docx)")
        self._bulk_doc_tab = BulkDocConverterWidget()
        self.tabs.addTab(self._bulk_doc_tab, "Convert Docs (Bulk)")
        self.tabs.addTab(self._build_text_meta_tab(), "Text, OCR & Metadata")
        root.addWidget(self.tabs, 1)

    # ---- Tab 1: Merge PDFs ----
    def _build_merge_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        drop = DropZone("Drop multiple PDF files to merge", SUPPORTED_PDF, multiple=True)
        drop.files_dropped.connect(lambda ps: [self._pm_list.addItem(p) for p in ps])
        lay.addWidget(drop)

        self._pm_list = QListWidget()
        lay.addWidget(self._pm_list, 1)

        ctrl = QHBoxLayout()
        for txt, fn in [("Up", self._pm_up), ("Down", self._pm_down), ("Remove", self._pm_rm), ("Clear", self._pm_list.clear)]:
            b = QPushButton(txt)
            b.clicked.connect(fn)
            ctrl.addWidget(b)
        ctrl.addStretch()
        lay.addLayout(ctrl)

        row = QHBoxLayout()
        row.addWidget(QLabel("Output Filename:"))
        self._pm_name = QLineEdit("merged_document.pdf")
        row.addWidget(self._pm_name)
        lay.addLayout(row)

        self._pm_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._pm_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton("Merge PDFs")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_merge)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _pm_up(self):
        r = self._pm_list.currentRow()
        if r > 0:
            it = self._pm_list.takeItem(r)
            self._pm_list.insertItem(r - 1, it)
            self._pm_list.setCurrentRow(r - 1)

    def _pm_down(self):
        r = self._pm_list.currentRow()
        if 0 <= r < self._pm_list.count() - 1:
            it = self._pm_list.takeItem(r)
            self._pm_list.insertItem(r + 1, it)
            self._pm_list.setCurrentRow(r + 1)

    def _pm_rm(self):
        r = self._pm_list.currentRow()
        if r >= 0:
            self._pm_list.takeItem(r)

    def _run_merge(self):
        files = [self._pm_list.item(i).text() for i in range(self._pm_list.count())]
        if len(files) < 2:
            ToastBus.notify("Add at least 2 PDF files.", "warning")
            return
        try:
            name = self._pm_name.text().strip() or "merged_document.pdf"
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            out_p = resolve_safe_output(files[0], self._pm_outdir.path(), name, active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Merge {len(files)} PDFs", "PDF Merger", files[0], str(out_p),
                lambda ctx: pdf_engine.merge_pdfs(files, str(out_p)),
            )
            ToastBus.notify("Queued PDF merge job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 2: Split / Extract / Rotate ----
    def _build_split_extract_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._ps_path = ""
        self._ps_page_count = 0
        self._ps_drop = DropZone("Drop a PDF file to split, extract pages, or rotate", SUPPORTED_PDF)
        self._ps_drop.files_dropped.connect(self._on_ps_drop)
        lay.addWidget(self._ps_drop)

        self._ps_info = QLabel("PDF Info: —")
        self._ps_info.setStyleSheet("color: #94A3B8;")
        lay.addWidget(self._ps_info)

        self._ps_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._ps_outdir)

        # Split group
        g_split = QGroupBox("Split PDF into Chunks")
        gs = QHBoxLayout(g_split)
        gs.addWidget(QLabel("Pages per file:"))
        self._ps_chunk = QSpinBox()
        self._ps_chunk.setRange(1, 1000)
        self._ps_chunk.setValue(1)
        gs.addWidget(self._ps_chunk)
        gs.addStretch()
        b_sp = QPushButton("Split PDF")
        b_sp.setObjectName("PrimaryBtn")
        b_sp.clicked.connect(self._run_split)
        gs.addWidget(b_sp)
        lay.addWidget(g_split)

        # Custom range splitting
        g_ranges = QGroupBox("Split into Custom Page Ranges")
        grng = QVBoxLayout(g_ranges)
        range_row = QHBoxLayout()
        range_row.addWidget(QLabel("Ranges (e.g. 1-5, 6-10, 11-14):"))
        self._ps_ranges = QLineEdit()
        self._ps_ranges.setPlaceholderText("1-5, 6-10, 11-14, 15-20")
        self._ps_ranges.textChanged.connect(self._update_range_preview)
        range_row.addWidget(self._ps_ranges, 1)
        grng.addLayout(range_row)
        self._ps_ranges_preview = QListWidget()
        self._ps_ranges_preview.setMaximumHeight(110)
        grng.addWidget(self._ps_ranges_preview)
        range_options = QHBoxLayout()
        range_options.addWidget(QLabel("If files exist:"))
        self._ps_range_conflict = QComboBox()
        self._ps_range_conflict.addItem("Add a suffix (2), (3)…", False)
        self._ps_range_conflict.addItem("Overwrite existing files", True)
        range_options.addWidget(self._ps_range_conflict)
        range_options.addStretch()
        self._ps_ranges_export = QPushButton("Export Ranges")
        self._ps_ranges_export.setObjectName("PrimaryBtn")
        self._ps_ranges_export.clicked.connect(self._run_custom_split)
        range_options.addWidget(self._ps_ranges_export)
        grng.addLayout(range_options)
        lay.addWidget(g_ranges)

        # Extract group
        g_ext = QGroupBox("Extract Specific Pages")
        ge = QHBoxLayout(g_ext)
        ge.addWidget(QLabel("Pages (e.g. 1,3,5-8):"))
        self._pe_spec = QLineEdit("1")
        ge.addWidget(self._pe_spec)
        b_ex = QPushButton("Extract Pages")
        b_ex.setObjectName("PrimaryBtn")
        b_ex.clicked.connect(self._run_extract)
        ge.addWidget(b_ex)
        lay.addWidget(g_ext)

        # Rotate group
        g_rot = QGroupBox("Rotate Pages")
        gr = QHBoxLayout(g_rot)
        gr.addWidget(QLabel("Angle:"))
        self._pr_deg = QComboBox()
        self._pr_deg.addItem("90° Clockwise", 90)
        self._pr_deg.addItem("180°", 180)
        self._pr_deg.addItem("270° Clockwise", 270)
        gr.addWidget(self._pr_deg)
        gr.addWidget(QLabel("Pages ('all' or 1,3-5):"))
        self._pr_spec = QLineEdit("all")
        gr.addWidget(self._pr_spec)
        b_ro = QPushButton("Rotate PDF")
        b_ro.setObjectName("PrimaryBtn")
        b_ro.clicked.connect(self._run_rotate)
        gr.addWidget(b_ro)
        lay.addWidget(g_rot)

        lay.addStretch()
        scroll.setWidget(w)
        return scroll

    def _on_ps_drop(self, paths: List[str]):
        self._ps_path = paths[0]
        self._ps_page_count = 0
        try:
            info = pdf_engine.inspect_pdf(self._ps_path)
            self._ps_page_count = info["pages"]
            self._ps_drop.set_text(f"Loaded: {info['name']}")
            self._ps_info.setText(
                f"Total pages: {info['pages']} | Size: {humanize.naturalsize(info['size_bytes'], binary=True)} | "
                f"{'Scanned (image-based)' if info['likely_scanned'] else 'Contains selectable text'}"
            )
            self._update_range_preview()
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _update_range_preview(self, *_):
        self._ps_ranges_preview.clear()
        if not self._ps_path:
            self._ps_ranges_preview.addItem("Load a PDF to see range previews.")
            return
        try:
            ranges = pdf_engine.parse_custom_page_ranges(self._ps_ranges.text(), self._ps_page_count)
            source = Path(self._ps_path).name
            for start, end in ranges:
                name = pdf_engine.custom_split_filename(source, start, end)
                self._ps_ranges_preview.addItem(f"Pages {start}–{end} ({end - start + 1} pages) → {name}")
        except ValueError as exc:
            self._ps_ranges_preview.addItem(str(exc))
        except Exception as exc:
            self._ps_ranges_preview.addItem(str(exc))

    def _run_custom_split(self):
        if not self._ps_path:
            ToastBus.notify("Load a PDF first.", "warning")
            return
        try:
            in_p = validate_input_file(self._ps_path, [".pdf"])
            info = pdf_engine.inspect_pdf(str(in_p))
            ranges = pdf_engine.parse_custom_page_ranges(self._ps_ranges.text(), info["pages"])
            base_out = Path(self._ps_outdir.path()) if self._ps_outdir.path() else Settings().ensure_output_dir()
            out_dir = base_out / f"{in_p.stem}_pages"
            overwrite = bool(self._ps_range_conflict.currentData())

            def worker(ctx):
                files = pdf_engine.split_pdf_ranges(
                    str(in_p), str(out_dir), ranges, overwrite=overwrite,
                    progress=lambda pct: ctx.report(pct, "Files", "—"),
                )
                return f"Exported {len(files)} PDF file(s) to {out_dir}"

            self._queue.enqueue(
                f"Split {in_p.name} into {len(ranges)} ranges", "PDF Custom Range Splitter",
                str(in_p), str(out_dir), worker,
            )
            ToastBus.notify(f"Queued export of {len(ranges)} page range(s).", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_split(self):
        if not self._ps_path:
            ToastBus.notify("Load a PDF first.", "warning")
            return
        try:
            in_p = validate_input_file(self._ps_path, [".pdf"])
            base_out = Path(self._ps_outdir.path()) if self._ps_outdir.path() else Settings().ensure_output_dir()
            dest = base_out / f"{in_p.stem}_split"
            chunk = self._ps_chunk.value()
            self._queue.enqueue(
                f"Split PDF: {in_p.name}", "PDF Splitter", str(in_p), str(dest),
                lambda ctx: pdf_engine.split_pdf(str(in_p), str(dest), chunk),
            )
            ToastBus.notify("Queued PDF split job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_extract(self):
        if not self._ps_path:
            ToastBus.notify("Load a PDF first.", "warning")
            return
        try:
            in_p = validate_input_file(self._ps_path, [".pdf"])
            spec = self._pe_spec.text()
            out_p = resolve_safe_output(in_p, self._ps_outdir.path(), f"{in_p.stem}_extracted.pdf", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Extract PDF Pages: {in_p.name}", "PDF Page Extractor", str(in_p), str(out_p),
                lambda ctx: pdf_engine.extract_pdf_pages(str(in_p), str(out_p), spec),
            )
            ToastBus.notify("Queued page extraction.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_rotate(self):
        if not self._ps_path:
            ToastBus.notify("Load a PDF first.", "warning")
            return
        try:
            in_p = validate_input_file(self._ps_path, [".pdf"])
            deg = self._pr_deg.currentData()
            spec = self._pr_spec.text()
            out_p = resolve_safe_output(in_p, self._ps_outdir.path(), f"{in_p.stem}_rotated.pdf", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Rotate PDF: {in_p.name}", "PDF Rotator", str(in_p), str(out_p),
                lambda ctx: pdf_engine.rotate_pdf_pages(str(in_p), str(out_p), deg, spec),
            )
            ToastBus.notify("Queued PDF rotation.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 3: Compress PDF ----
    def _build_compress_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._pc_path = ""
        self._pc_drop = DropZone("Drop a PDF file to compress", SUPPORTED_PDF)
        self._pc_drop.files_dropped.connect(lambda ps: (setattr(self, "_pc_path", ps[0]), self._pc_drop.set_text(f"Selected: {Path(ps[0]).name}")))
        lay.addWidget(self._pc_drop)

        form = QFormLayout()
        self._pc_lvl = QComboBox()
        self._pc_lvl.addItem("Low (stream deflate & object cleanup only)", "low")
        self._pc_lvl.addItem("Medium (balanced image downsampling + deflate)", "medium")
        self._pc_lvl.addItem("High (aggressive image compression for smallest size)", "high")
        self._pc_lvl.setCurrentIndex(1)
        form.addRow("Compression Level:", self._pc_lvl)
        lay.addLayout(form)

        self._pc_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._pc_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton("Compress PDF")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_pdf_compress)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _run_pdf_compress(self):
        if not self._pc_path:
            ToastBus.notify("Select a PDF file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._pc_path, [".pdf"])
            lvl = self._pc_lvl.currentData()
            out_p = resolve_safe_output(in_p, self._pc_outdir.path(), f"{in_p.stem}_compressed.pdf", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Compress PDF: {in_p.name}", "PDF Compressor", str(in_p), str(out_p),
                lambda ctx: pdf_engine.compress_pdf(str(in_p), str(out_p), lvl),
            )
            ToastBus.notify("Queued PDF compression job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 4: Images to PDF ----
    def _build_img2pdf_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        drop = DropZone("Drop images to combine into a single PDF", SUPPORTED_IMAGE, multiple=True)
        drop.files_dropped.connect(lambda ps: [self._i2p_list.addItem(p) for p in ps])
        lay.addWidget(drop)

        self._i2p_list = QListWidget()
        lay.addWidget(self._i2p_list, 1)

        row = QHBoxLayout()
        b_clr = QPushButton("Clear")
        b_clr.clicked.connect(self._i2p_list.clear)
        row.addWidget(b_clr)
        row.addWidget(QLabel("PDF Filename:"))
        self._i2p_name = QLineEdit("images_bundle.pdf")
        row.addWidget(self._i2p_name)
        lay.addLayout(row)

        self._i2p_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._i2p_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton("Create PDF")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_i2p)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _run_i2p(self):
        imgs = [self._i2p_list.item(i).text() for i in range(self._i2p_list.count())]
        if not imgs:
            ToastBus.notify("Add at least one image.", "warning")
            return
        try:
            name = self._i2p_name.text().strip() or "images_bundle.pdf"
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            out_p = resolve_safe_output(imgs[0], self._i2p_outdir.path(), name, active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Images → PDF ({len(imgs)})", "Images to PDF", imgs[0], str(out_p),
                lambda ctx: pdf_engine.images_to_pdf(imgs, str(out_p)),
            )
            ToastBus.notify("Queued Images-to-PDF job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 5: PDF to Word (.docx) (Single or Bulk) ----
    def _build_pdf2word_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._pw_paths: List[str] = []
        self._pw_drop = DropZone(
            "Drop one or more PDF files to convert to layout-preserved Word (.docx) documents",
            SUPPORTED_PDF,
            multiple=True,
        )
        self._pw_drop.files_dropped.connect(self._on_pw_drop)
        lay.addWidget(self._pw_drop)

        self._pw_list = QListWidget()
        self._pw_list.setMaximumHeight(110)
        self._pw_list.setSelectionMode(QListWidget.ExtendedSelection)
        lay.addWidget(self._pw_list)

        list_ctrl = QHBoxLayout()
        b_pw_rm = QPushButton("Remove Selected")
        b_pw_rm.clicked.connect(self._pw_remove_selected)
        b_pw_clr = QPushButton("Clear")
        b_pw_clr.clicked.connect(self._pw_clear)
        self._pw_count = QLabel("0 PDF(s) selected")
        self._pw_count.setStyleSheet("color: #94A3B8; font-weight: 600;")
        list_ctrl.addWidget(b_pw_rm)
        list_ctrl.addWidget(b_pw_clr)
        list_ctrl.addStretch()
        list_ctrl.addWidget(self._pw_count)
        lay.addLayout(list_ctrl)

        self._pw_info = QLabel("PDF Info: —")
        self._pw_info.setStyleSheet("color: #94A3B8;")
        lay.addWidget(self._pw_info)

        self._pw_scan_warn = QLabel("")
        self._pw_scan_warn.setStyleSheet("color: #F59E0B; font-weight: 600;")
        self._pw_scan_warn.setWordWrap(True)
        self._pw_scan_warn.setVisible(False)
        lay.addWidget(self._pw_scan_warn)

        form = QFormLayout()
        self._pw_mode = QComboBox()
        self._pw_mode.addItem(
            "Exact Page Layout (Visual 1:1 + Editable Textboxes — Recommended)",
            "exact",
        )
        lo_label = (
            "LibreOffice Engine (Native Shapes & Textboxes)"
            if pdf_engine.is_libreoffice_available()
            else "LibreOffice Engine (soffice not found in PATH)"
        )
        self._pw_mode.addItem(lo_label, "libreoffice")
        self._pw_mode.addItem(
            "Flowing Document (Reflowable Paragraphs & Tables via pdf2docx)",
            "flowing",
        )
        form.addRow("Layout Mode:", self._pw_mode)

        self._pw_pages = QLineEdit("all")
        self._pw_pages.setPlaceholderText("all or e.g. 1,3,5-8 (single PDF only)")
        form.addRow("Pages ('all' or 1,3-5):", self._pw_pages)

        self._pw_name = QLineEdit("")
        self._pw_name.setPlaceholderText("Auto (<filename>.docx)")
        form.addRow("Output Filename:", self._pw_name)
        lay.addLayout(form)

        self._pw_ocr_cb = QCheckBox(
            "Run offline Tesseract OCR if PDF is scanned (makes scanned text editable)"
        )
        lay.addWidget(self._pw_ocr_cb)

        self._pw_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._pw_outdir)

        hint = QLabel(
            "• Exact Page Layout preserves complex designs (columns, banners, tables, colors, logos) 1:1 with editable text.\n"
            "• Drop multiple PDFs (e.g. 10+) to batch-convert them all to Word (.docx) automatically.\n"
            "• Flowing Document works best for simple single-column reports where you want continuous reflowing text."
        )
        hint.setStyleSheet("color: #94A3B8; font-size: 12px;")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._pw_btn = QPushButton("Convert to Word (.docx)")
        self._pw_btn.setObjectName("PrimaryBtn")
        self._pw_btn.clicked.connect(self._run_pdf2word)
        btn_row.addWidget(self._pw_btn)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _on_pw_drop(self, paths: List[str]):
        for raw in paths:
            p = Path(raw)
            if p.is_file() and p.suffix.lower() == ".pdf":
                rp = str(p.resolve())
                if rp not in self._pw_paths:
                    self._pw_paths.append(rp)
                    self._pw_list.addItem(rp)
        self._update_pw_state()

    def _pw_remove_selected(self):
        rows = sorted((self._pw_list.row(it) for it in self._pw_list.selectedItems()), reverse=True)
        for r in rows:
            self._pw_list.takeItem(r)
            if 0 <= r < len(self._pw_paths):
                self._pw_paths.pop(r)
        self._update_pw_state()

    def _pw_clear(self):
        self._pw_paths.clear()
        self._pw_list.clear()
        self._update_pw_state()

    def _update_pw_state(self):
        n = len(self._pw_paths)
        self._pw_count.setText(f"{n} PDF(s) selected")
        if n == 0:
            self._pw_drop.set_text("Drop one or more PDF files to convert to layout-preserved Word (.docx) documents")
            self._pw_info.setText("PDF Info: —")
            self._pw_scan_warn.setVisible(False)
            self._pw_name.clear()
            self._pw_name.setEnabled(True)
            self._pw_pages.setEnabled(True)
            self._pw_btn.setText("Convert to Word (.docx)")
        elif n == 1:
            p = self._pw_paths[0]
            self._pw_name.setEnabled(True)
            self._pw_pages.setEnabled(True)
            self._pw_btn.setText("Convert to Word (.docx)")
            try:
                info = pdf_engine.inspect_pdf(p)
                self._pw_drop.set_text(f"Loaded: {info['name']}")
                self._pw_name.setText(f"{Path(p).stem}.docx")
                self._pw_info.setText(
                    f"Pages: {info['pages']} | Size: {humanize.naturalsize(info['size_bytes'], binary=True)} | "
                    f"{'Scanned (image-based)' if info['likely_scanned'] else 'Contains selectable text'}"
                )
                if info["encrypted"]:
                    self._pw_scan_warn.setText(
                        "⚠ This PDF is encrypted/password-protected and cannot be converted without decryption."
                    )
                    self._pw_scan_warn.setVisible(True)
                elif info["likely_scanned"]:
                    self._pw_scan_warn.setText(
                        "⚠ This document appears to be a scanned / image-only PDF. "
                        "Enable the OCR option below to make its text editable in Word."
                    )
                    self._pw_scan_warn.setVisible(True)
                else:
                    self._pw_scan_warn.setVisible(False)
            except Exception as exc:
                ToastBus.notify(str(exc), "error")
        else:
            self._pw_drop.set_text(f"Loaded {n} PDF files for bulk Word (.docx) conversion")
            self._pw_info.setText(
                f"Bulk mode: {n} PDFs selected — all pages converted to <filename>.docx"
            )
            self._pw_scan_warn.setVisible(False)
            self._pw_name.clear()
            self._pw_name.setEnabled(False)
            self._pw_pages.setEnabled(False)
            self._pw_btn.setText(f"Convert {n} PDFs to Word (.docx)")

    def _run_pdf2word(self):
        if not self._pw_paths:
            ToastBus.notify("Select at least one PDF file first.", "warning")
            return
        try:
            use_ocr = self._pw_ocr_cb.isChecked()
            layout_mode = self._pw_mode.currentData() or "exact"

            if len(self._pw_paths) == 1:
                in_p = validate_input_file(self._pw_paths[0], [".pdf"])
                name = self._pw_name.text().strip() or f"{in_p.stem}.docx"
                if not name.lower().endswith(".docx"):
                    name += ".docx"
                spec = self._pw_pages.text().strip() or "all"
                out_p = resolve_safe_output(
                    in_p,
                    self._pw_outdir.path(),
                    name,
                    active_outputs=self._queue.active_output_paths(),
                )
                self._queue.enqueue(
                    f"PDF → Word: {in_p.name}",
                    "PDF to Word",
                    str(in_p),
                    str(out_p),
                    lambda ctx, ip=str(in_p), op=str(out_p), ps=spec, ocr=use_ocr, lm=layout_mode: pdf_engine.pdf_to_word(
                        ip, op, page_spec=ps, use_ocr_if_scanned=ocr, layout_mode=lm, ctx=ctx
                    ),
                )
                ToastBus.notify("Queued PDF → Word conversion job.", "success")
            else:
                out_dir_path = Path(self._pw_outdir.path()) if self._pw_outdir.path() else Settings().ensure_output_dir()
                out_dir_path.mkdir(parents=True, exist_ok=True)
                batch = list(self._pw_paths)

                def _bulk_worker(ctx, paths=batch, od=str(out_dir_path), ocr=use_ocr, lm=layout_mode):
                    res = doc_converter.bulk_convert_documents(
                        paths, od, "docx", pdf_layout_mode=lm, use_ocr=ocr, ctx=ctx
                    )
                    summary = res.summary("docx")
                    if res.succeeded == 0 and res.failures:
                        raise RuntimeError(summary)
                    return summary

                self._queue.enqueue(
                    f"Bulk PDF → Word ({len(batch)} files)",
                    "PDF to Word",
                    batch[0],
                    str(out_dir_path),
                    _bulk_worker,
                )
                ToastBus.notify(f"Queued bulk conversion of {len(batch)} PDFs → Word (.docx).", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 6: Extract Text, OCR & Metadata ----
    def _build_text_meta_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._pt_path = ""
        self._pt_drop = DropZone("Drop a PDF file to inspect metadata and extract text", SUPPORTED_PDF)
        self._pt_drop.files_dropped.connect(self._load_pdf_text_meta)
        lay.addWidget(self._pt_drop)

        self._pt_scan_warn = QLabel("")
        self._pt_scan_warn.setStyleSheet("color: #F59E0B; font-weight: 600;")
        self._pt_scan_warn.setWordWrap(True)
        self._pt_scan_warn.setVisible(False)
        lay.addWidget(self._pt_scan_warn)

        row = QHBoxLayout()
        self._pt_ocr_cb = QCheckBox("Run offline Tesseract OCR if PDF is scanned (image-only)")
        row.addWidget(self._pt_ocr_cb)
        b_re = QPushButton("Re-extract / Run OCR")
        b_re.setObjectName("PrimaryBtn")
        b_re.clicked.connect(lambda: self._load_pdf_text_meta([self._pt_path]) if self._pt_path else None)
        row.addWidget(b_re)
        row.addStretch()
        lay.addLayout(row)

        self._pt_out = QTextEdit()
        self._pt_out.setReadOnly(True)
        lay.addWidget(self._pt_out, 1)
        return w

    def _load_pdf_text_meta(self, paths: List[str]):
        self._pt_path = paths[0]
        try:
            info = pdf_engine.inspect_pdf(self._pt_path)
            self._pt_drop.set_text(f"Inspecting: {info['name']}")
            text, is_scanned = pdf_engine.extract_text_from_pdf(
                self._pt_path, use_ocr_if_scanned=self._pt_ocr_cb.isChecked()
            )
            if is_scanned and not self._pt_ocr_cb.isChecked():
                self._pt_scan_warn.setText(
                    "⚠ This document appears to be a scanned / image-only PDF with no selectable text layer. "
                    "It requires OCR — enable the checkbox above and click 'Re-extract / Run OCR' to extract text with Tesseract."
                )
                self._pt_scan_warn.setVisible(True)
            else:
                self._pt_scan_warn.setVisible(False)

            meta = info["metadata"]
            header = [
                f"File: {info['name']} | Pages: {info['pages']} | Size: {humanize.naturalsize(info['size_bytes'], binary=True)} | Encrypted: {info['encrypted']}",
                f"Title: {meta.get('title', '—')} | Author: {meta.get('author', '—')} | Creator: {meta.get('creator', '—')}",
                "=" * 60,
                "",
            ]
            self._pt_out.setPlainText("\n".join(header) + (text or "(No selectable text found.)"))
        except Exception as exc:
            ToastBus.notify(str(exc), "error")
