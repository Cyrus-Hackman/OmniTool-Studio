"""Universal File Converter Center organized strictly by compatible format categories."""

from pathlib import Path
from typing import List

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QListWidget, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)

from src.core.constants import (
    ARCHIVE_FORMATS, AUDIO_FORMATS, IMAGE_FORMATS,
    SUPPORTED_AUDIO, SUPPORTED_IMAGE, SUPPORTED_PDF, SUPPORTED_VIDEO,
    VIDEO_FORMATS,
)
from src.core.file_safety import resolve_safe_output, validate_input_file
from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.tools.audio import engine as audio_engine
from src.tools.files import archive_engine
from src.tools.image import engine as img_engine
from src.tools.video import engine as video_engine
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class UniversalConverterView(QWidget):
    """Category-driven File Converter ensuring only valid, supported conversions are exposed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "Universal File Converter",
            "Convert Audio, Video, Images, Documents, and Archives between compatible formats using dedicated processing engines.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_category_tab("Audio", SUPPORTED_AUDIO, AUDIO_FORMATS), "Audio")
        self.tabs.addTab(self._build_category_tab("Video", SUPPORTED_VIDEO, VIDEO_FORMATS), "Video")
        self.tabs.addTab(self._build_category_tab("Image", SUPPORTED_IMAGE, IMAGE_FORMATS), "Images")
        self.tabs.addTab(self._build_doc_tab(), "Documents")
        self.tabs.addTab(self._build_category_tab("Archive", [".zip", ".7z", ".tar", ".gz", ".bz2", ".xz"], ARCHIVE_FORMATS), "Archives")
        root.addWidget(self.tabs, 1)

    def _build_category_tab(self, cat: str, in_exts: List[str], out_formats: List[str]) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        files_store: List[str] = []
        drop = DropZone(f"Drop {cat.lower()} files to convert", in_exts, multiple=True)
        list_w = QListWidget()
        drop.files_dropped.connect(lambda ps: [files_store.append(p) or list_w.addItem(p) for p in ps if p not in files_store])
        lay.addWidget(drop)
        lay.addWidget(list_w, 1)

        row = QHBoxLayout()
        b_clr = QPushButton("Clear")
        b_clr.clicked.connect(lambda: (files_store.clear(), list_w.clear()))
        row.addWidget(b_clr)

        row.addWidget(QLabel(f"Target {cat} Format:"))
        fmt_combo = QComboBox()
        fmt_combo.addItems(out_formats)
        row.addWidget(fmt_combo)
        row.addStretch()
        lay.addLayout(row)

        outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton(f"Convert {cat} Files")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(lambda: self._run_cat(cat, files_store, fmt_combo.currentText(), outdir.path()))
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _run_cat(self, cat: str, files: List[str], fmt: str, out_dir: str):
        if not files:
            ToastBus.notify(f"Add at least one {cat.lower()} file.", "warning")
            return
        queued = 0
        for p_str in files:
            try:
                in_p = validate_input_file(p_str)
                out_p = resolve_safe_output(in_p, out_dir, f"{in_p.stem}.{fmt}", active_outputs=self._queue.active_output_paths())
                if cat == "Audio":
                    self._queue.enqueue(
                        f"Convert {in_p.name} → {fmt.upper()}", "File Converter (Audio)", str(in_p), str(out_p),
                        lambda ctx, ip=str(in_p), op=str(out_p), f=fmt: audio_engine.convert_audio(ip, op, f, ctx=ctx),
                    )
                elif cat == "Video":
                    vc = "libvpx-vp9" if fmt == "webm" else "libx264"
                    ac = "libopus" if fmt == "webm" else "aac"
                    self._queue.enqueue(
                        f"Convert {in_p.name} → {fmt.upper()}", "File Converter (Video)", str(in_p), str(out_p),
                        lambda ctx, ip=str(in_p), op=str(out_p), v=vc, a=ac: video_engine.convert_video(ip, op, v, a, ctx=ctx),
                    )
                elif cat == "Image":
                    self._queue.enqueue(
                        f"Convert {in_p.name} → {fmt.upper()}", "File Converter (Image)", str(in_p), str(out_p),
                        lambda ctx, ip=str(in_p), op=str(out_p), f=fmt: img_engine.process_image(ip, op, f),
                    )
                elif cat == "Archive":
                    self._queue.enqueue(
                        f"Repack {in_p.name} → {fmt.upper()}", "File Converter (Archive)", str(in_p), str(out_p),
                        lambda ctx, ip=str(in_p), op=str(out_p), f=fmt: archive_engine.repack_archive(ip, op, f, ctx=ctx),
                    )
                queued += 1
            except Exception as exc:
                ToastBus.notify(str(exc), "error")
        if queued:
            ToastBus.notify(f"Queued {queued} {cat.lower()} conversion job(s).", "success")

    def _build_doc_tab(self) -> QWidget:
        from src.tools.pdf import engine as pdf_engine

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        doc_files: List[str] = []
        drop = DropZone("Drop PDF files (to convert to Word, PNG, or text) OR Image files (to convert to PDF)", SUPPORTED_PDF + SUPPORTED_IMAGE, multiple=True)
        list_w = QListWidget()
        drop.files_dropped.connect(lambda ps: [doc_files.append(p) or list_w.addItem(p) for p in ps if p not in doc_files])
        lay.addWidget(drop)
        lay.addWidget(list_w, 1)

        row = QHBoxLayout()
        b_clr = QPushButton("Clear")
        b_clr.clicked.connect(lambda: (doc_files.clear(), list_w.clear()))
        row.addWidget(b_clr)
        row.addWidget(QLabel("Conversion Mode:"))
        mode_cb = QComboBox()
        mode_cb.addItems([
            "Images → Single PDF",
            "PDF → Word Document (.docx)",
            "PDF → PNG Pages",
            "PDF → Plain Text (.txt)",
        ])
        row.addWidget(mode_cb)
        row.addStretch()
        lay.addLayout(row)

        outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(outdir)

        def _run_docs():
            if not doc_files:
                ToastBus.notify("Add files first.", "warning")
                return
            try:
                mode = mode_cb.currentIndex()
                out_dir_path = Path(outdir.path()) if outdir.path() else Settings().ensure_output_dir()
                if mode == 0:
                    imgs = [str(validate_input_file(f)) for f in doc_files if Path(f).suffix.lower() in SUPPORTED_IMAGE]
                    if not imgs:
                        ToastBus.notify("Images → PDF requires image files.", "error")
                        return
                    out_p = resolve_safe_output(imgs[0], out_dir_path, "converted_images.pdf", active_outputs=self._queue.active_output_paths())
                    self._queue.enqueue(
                        "Images → PDF", "Document Converter", imgs[0], str(out_p),
                        lambda ctx, ims=list(imgs), op=str(out_p): pdf_engine.images_to_pdf(ims, op),
                    )
                elif mode == 1:
                    pdfs = [str(validate_input_file(f, [".pdf"])) for f in doc_files if Path(f).suffix.lower() == ".pdf"]
                    if not pdfs:
                        ToastBus.notify("PDF → Word requires PDF files.", "error")
                        return
                    for pf in pdfs:
                        out_p = resolve_safe_output(pf, out_dir_path, f"{Path(pf).stem}.docx", active_outputs=self._queue.active_output_paths())
                        self._queue.enqueue(
                            f"PDF → Word: {Path(pf).name}", "Document Converter", pf, str(out_p),
                            lambda ctx, ip=pf, op=str(out_p): pdf_engine.pdf_to_word(ip, op, ctx=ctx),
                        )
                elif mode == 2:
                    pdfs = [str(validate_input_file(f, [".pdf"])) for f in doc_files if Path(f).suffix.lower() == ".pdf"]
                    if not pdfs:
                        ToastBus.notify("PDF → PNG requires PDF files.", "error")
                        return
                    for pf in pdfs:
                        dest = out_dir_path / f"{Path(pf).stem}_pages"
                        self._queue.enqueue(
                            f"PDF → PNG: {Path(pf).name}", "Document Converter", pf, str(dest),
                            lambda ctx, ip=pf, dp=str(dest): pdf_engine.pdf_to_images(ip, dp),
                        )
                else:
                    pdfs = [str(validate_input_file(f, [".pdf"])) for f in doc_files if Path(f).suffix.lower() == ".pdf"]
                    if not pdfs:
                        ToastBus.notify("PDF → Text requires PDF files.", "error")
                        return
                    for pf in pdfs:
                        out_p = resolve_safe_output(pf, out_dir_path, f"{Path(pf).stem}.txt", active_outputs=self._queue.active_output_paths())
                        self._queue.enqueue(
                            f"PDF → TXT: {Path(pf).name}", "Document Converter", pf, str(out_p),
                            lambda ctx, ip=pf, op=str(out_p): pdf_engine.extract_text_to_file(ip, op),
                        )
                ToastBus.notify("Queued document conversion job(s).", "success")
            except Exception as exc:
                ToastBus.notify(str(exc), "error")

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton("Convert Documents")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(_run_docs)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w
