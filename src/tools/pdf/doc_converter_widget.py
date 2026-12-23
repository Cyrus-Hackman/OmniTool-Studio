"""Reusable Bulk & Universal Document Converter widget shared by File Converter and PDF Tools."""

from pathlib import Path
from typing import Dict, List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel,
    QListWidget, QPushButton, QVBoxLayout, QWidget,
)

from src.core.constants import SUPPORTED_DOCS, SUPPORTED_IMAGE
from src.core.file_safety import resolve_safe_output, validate_input_file
from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.tools.pdf import doc_converter, engine as pdf_engine
from src.ui.widgets.common import DropZone, FilePickerRow
from src.ui.widgets.toast import ToastBus


_TARGET_LABELS: Dict[str, str] = {
    "pdf": "PDF Document (.pdf)",
    "docx": "Word Document (.docx)",
    "odt": "OpenDocument Text (.odt)",
    "rtf": "Rich Text Format (.rtf)",
    "txt": "Plain Text (.txt)",
    "html": "HTML Web Page (.html)",
    "xlsx": "Excel Spreadsheet (.xlsx)",
    "ods": "OpenDocument Spreadsheet (.ods)",
    "csv": "CSV Table (.csv)",
    "pptx": "PowerPoint Presentation (.pptx)",
    "odp": "OpenDocument Presentation (.odp)",
    "png": "PNG Images (PDF pages)",
    "images_combined_pdf": "Images → Single Combined PDF",
}

_TARGET_ORDER = [
    "pdf", "docx", "odt", "rtf", "txt", "html",
    "xlsx", "ods", "csv", "pptx", "odp", "png",
]


class BulkDocConverterWidget(QWidget):
    """Drag-and-drop & bulk document converter supporting 10+ files in a single fast queue job."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._files: List[str] = []
        self._accepted_exts = SUPPORTED_DOCS + SUPPORTED_IMAGE
        self._build_ui()
        self._refresh_target_options()
        self._update_status_labels()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._drop = DropZone(
            "Drop documents or images here (supports bulk batches of 10+ files)",
            self._accepted_exts,
            multiple=True,
        )
        self._drop.files_dropped.connect(self.add_files)
        lay.addWidget(self._drop)

        self._list = QListWidget()
        self._list.setSelectionMode(QListWidget.ExtendedSelection)
        lay.addWidget(self._list, 1)

        ctrl_row = QHBoxLayout()
        b_add_files = QPushButton("+ Add Files…")
        b_add_files.clicked.connect(self._browse_files)
        b_add_folder = QPushButton("+ Add Folder…")
        b_add_folder.clicked.connect(self._browse_folder)
        b_remove = QPushButton("Remove Selected")
        b_remove.clicked.connect(self._remove_selected)
        b_clear = QPushButton("Clear")
        b_clear.clicked.connect(self._clear_files)

        self._count_lbl = QLabel("0 file(s) selected")
        self._count_lbl.setStyleSheet("color: #94A3B8; font-weight: 600;")

        ctrl_row.addWidget(b_add_files)
        ctrl_row.addWidget(b_add_folder)
        ctrl_row.addWidget(b_remove)
        ctrl_row.addWidget(b_clear)
        ctrl_row.addStretch()
        ctrl_row.addWidget(self._count_lbl)
        lay.addLayout(ctrl_row)

        # Target format row
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Target Format:"))
        self._target_cb = QComboBox()
        self._target_cb.setMinimumWidth(280)
        self._target_cb.currentIndexChanged.connect(self._on_target_changed)
        fmt_row.addWidget(self._target_cb)
        fmt_row.addStretch()
        lay.addLayout(fmt_row)

        # PDF-specific options (shown only when relevant)
        self._pdf_opts = QWidget()
        po_lay = QHBoxLayout(self._pdf_opts)
        po_lay.setContentsMargins(0, 0, 0, 0)
        po_lay.setSpacing(12)
        self._layout_lbl = QLabel("PDF → Word Layout:")
        self._layout_cb = QComboBox()
        self._layout_cb.addItem("Exact Page Layout (Recommended)", "exact")
        self._layout_cb.addItem(
            "LibreOffice Engine" if doc_converter.find_libreoffice() else "LibreOffice Engine (soffice not found)",
            "libreoffice",
        )
        self._layout_cb.addItem("Flowing Document (pdf2docx)", "flowing")
        self._ocr_cb = QCheckBox("Run offline Tesseract OCR if a PDF is scanned")
        po_lay.addWidget(self._layout_lbl)
        po_lay.addWidget(self._layout_cb)
        po_lay.addWidget(self._ocr_cb)
        po_lay.addStretch()
        lay.addWidget(self._pdf_opts)

        # Compatibility warning banner
        self._compat_lbl = QLabel("")
        self._compat_lbl.setStyleSheet("color: #F59E0B; font-size: 12px; font-weight: 600;")
        self._compat_lbl.setWordWrap(True)
        self._compat_lbl.setVisible(False)
        lay.addWidget(self._compat_lbl)

        # LibreOffice availability status
        self._engine_lbl = QLabel("")
        self._engine_lbl.setWordWrap(True)
        self._engine_lbl.setTextFormat(Qt.PlainText)
        if doc_converter.find_libreoffice():
            self._engine_lbl.setText(
                "✓ LibreOffice detected — full Office format conversion & fast shared-profile batching enabled."
            )
            self._engine_lbl.setStyleSheet("color: #22C55E; font-size: 12px;")
        else:
            self._engine_lbl.setText(
                "ℹ LibreOffice not found — pure-Python mode active (DOCX/TXT/MD/HTML/CSV → PDF/TXT/HTML/DOCX). "
                "Install LibreOffice for DOC, ODT, RTF, XLSX, XLS, ODS, PPTX, PPT, and ODP conversions."
            )
            self._engine_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        lay.addWidget(self._engine_lbl)

        self._outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._run_btn = QPushButton("Convert Documents")
        self._run_btn.setObjectName("PrimaryBtn")
        self._run_btn.clicked.connect(self._run_conversion)
        btn_row.addWidget(self._run_btn)
        lay.addLayout(btn_row)

    def add_files(self, paths: List[str]):
        """Add unique valid document/image paths to the batch list."""
        added = 0
        for raw in paths:
            p = Path(raw)
            if not p.is_file():
                continue
            if p.suffix.lower() not in self._accepted_exts:
                continue
            resolved = str(p.resolve())
            if resolved not in self._files:
                self._files.append(resolved)
                self._list.addItem(resolved)
                added += 1
        if added:
            self._refresh_target_options()
            self._update_status_labels()

    def _browse_files(self):
        patterns = " ".join(f"*{e}" for e in self._accepted_exts)
        filt = f"Supported Documents & Images ({patterns});;All Files (*)"
        files, _ = QFileDialog.getOpenFileNames(self, "Add Documents to Convert", str(Path.home()), filt)
        if files:
            self.add_files(files)

    def _browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add Folder of Documents", str(Path.home()))
        if not folder:
            return
        d = Path(folder)
        doc_exts = set(SUPPORTED_DOCS)
        found = sorted(
            str(p) for p in d.iterdir()
            if p.is_file() and p.suffix.lower() in doc_exts
        )
        if not found:
            ToastBus.notify(f"No supported documents found in {d.name}.", "warning")
            return
        before = len(self._files)
        self.add_files(found)
        added = len(self._files) - before
        ToastBus.notify(f"Added {added} document(s) from {d.name}.", "info")

    def _remove_selected(self):
        rows = sorted((self._list.row(it) for it in self._list.selectedItems()), reverse=True)
        for r in rows:
            self._list.takeItem(r)
            if 0 <= r < len(self._files):
                self._files.pop(r)
        if rows:
            self._refresh_target_options()
            self._update_status_labels()

    def _clear_files(self):
        self._files.clear()
        self._list.clear()
        self._refresh_target_options()
        self._update_status_labels()

    def _refresh_target_options(self):
        """Show only technically valid target formats for the currently selected files."""
        prev = self._target_cb.currentData()
        self._target_cb.blockSignals(True)
        self._target_cb.clear()

        if not self._files:
            for code in _TARGET_ORDER:
                self._target_cb.addItem(_TARGET_LABELS[code], code)
            self._target_cb.addItem(_TARGET_LABELS["images_combined_pdf"], "images_combined_pdf")
        else:
            valid_union = set()
            has_images = False
            for f in self._files:
                ext = Path(f).suffix.lower()
                if ext in SUPPORTED_IMAGE:
                    has_images = True
                valid_union.update(doc_converter.compatible_targets_for(ext))

            for code in _TARGET_ORDER:
                if code in valid_union:
                    self._target_cb.addItem(_TARGET_LABELS[code], code)
            if has_images:
                self._target_cb.addItem(_TARGET_LABELS["images_combined_pdf"], "images_combined_pdf")

        # Preserve previous target if still valid
        if prev is not None:
            idx = self._target_cb.findData(prev)
            if idx >= 0:
                self._target_cb.setCurrentIndex(idx)
        self._target_cb.blockSignals(False)

    def _on_target_changed(self):
        self._update_status_labels()

    def _update_status_labels(self):
        n = len(self._files)
        self._count_lbl.setText(f"{n} file(s) selected")

        fmt = self._target_cb.currentData()
        has_pdf = any(Path(f).suffix.lower() == ".pdf" for f in self._files)
        show_layout = (fmt == "docx") and (has_pdf or n == 0)
        show_ocr = (fmt in ("docx", "txt")) and (has_pdf or n == 0)
        self._layout_lbl.setVisible(show_layout)
        self._layout_cb.setVisible(show_layout)
        self._ocr_cb.setVisible(show_ocr)
        self._pdf_opts.setVisible(show_layout or show_ocr)

        if n == 0 or not fmt:
            self._compat_lbl.setVisible(False)
            self._run_btn.setText("Convert Documents")
            return

        if fmt == "images_combined_pdf":
            img_count = sum(1 for f in self._files if Path(f).suffix.lower() in SUPPORTED_IMAGE)
            skipped = n - img_count
            if skipped > 0:
                self._compat_lbl.setText(
                    f"⚠ {skipped} non-image file(s) will be skipped. Only the {img_count} image(s) will be combined into a single PDF."
                )
                self._compat_lbl.setVisible(True)
            else:
                self._compat_lbl.setVisible(False)
            self._run_btn.setText(f"Combine {img_count} Image(s) → PDF")
            return

        compat = [f for f in self._files if doc_converter.is_conversion_supported(Path(f).suffix, fmt)]
        incompat = [f for f in self._files if f not in compat]
        if incompat:
            exts = sorted({Path(f).suffix.lower() for f in incompat})
            self._compat_lbl.setText(
                f"⚠ {len(incompat)} selected file(s) ({', '.join(exts)}) cannot convert to {fmt.upper()} "
                f"and will be skipped ({len(compat)} compatible)."
            )
            self._compat_lbl.setVisible(True)
        else:
            self._compat_lbl.setVisible(False)

        self._run_btn.setText(
            f"Convert {len(compat)} Document → {fmt.upper()}"
            if len(compat) == 1
            else f"Convert {len(compat)} Documents → {fmt.upper()}"
        )

    def _run_conversion(self):
        if not self._files:
            ToastBus.notify("Add at least one document first.", "warning")
            return
        fmt = self._target_cb.currentData()
        if not fmt:
            ToastBus.notify("Select a valid target format.", "warning")
            return

        try:
            out_dir_path = Path(self._outdir.path()) if self._outdir.path() else Settings().ensure_output_dir()
            out_dir_path.mkdir(parents=True, exist_ok=True)

            if fmt == "images_combined_pdf":
                imgs = [
                    str(validate_input_file(f))
                    for f in self._files
                    if Path(f).suffix.lower() in SUPPORTED_IMAGE
                ]
                if not imgs:
                    ToastBus.notify("Images → Single Combined PDF requires image files.", "error")
                    return
                out_p = resolve_safe_output(
                    imgs[0], out_dir_path, "converted_images.pdf",
                    active_outputs=self._queue.active_output_paths(),
                )
                self._queue.enqueue(
                    f"Combine {len(imgs)} Image(s) → PDF",
                    "Document Converter",
                    imgs[0],
                    str(out_p),
                    lambda ctx, ims=list(imgs), op=str(out_p): pdf_engine.images_to_pdf(ims, op),
                )
                ToastBus.notify(f"Queued Images → PDF ({len(imgs)} image(s)).", "success")
                return

            batch = list(self._files)
            compat_count = sum(
                1 for f in batch if doc_converter.is_conversion_supported(Path(f).suffix, fmt)
            )
            if compat_count == 0:
                ToastBus.notify(f"None of the selected files can convert to {fmt.upper()}.", "error")
                return

            layout_mode = self._layout_cb.currentData() or "exact"
            use_ocr = self._ocr_cb.isChecked()
            label = (
                f"Convert {Path(batch[0]).name} → {fmt.upper()}"
                if len(batch) == 1
                else f"Bulk Convert {len(batch)} docs → {fmt.upper()}"
            )
            out_hint = (
                str(resolve_safe_output(batch[0], out_dir_path, f"{Path(batch[0]).stem}.{fmt}"))
                if len(batch) == 1 and fmt != "png"
                else str(out_dir_path)
            )

            def _worker(
                ctx,
                paths=batch,
                od=str(out_dir_path),
                tf=fmt,
                lm=layout_mode,
                ocr=use_ocr,
            ):
                res = doc_converter.bulk_convert_documents(
                    paths, od, tf, pdf_layout_mode=lm, use_ocr=ocr, ctx=ctx
                )
                summary = res.summary(tf)
                if res.succeeded == 0 and res.failures:
                    raise RuntimeError(summary)
                return summary

            self._queue.enqueue(label, "Document Converter", batch[0], out_hint, _worker)
            ToastBus.notify(f"Queued conversion of {len(batch)} document(s) → {fmt.upper()}.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")
