"""Image Tools UI Suite with before-and-after live preview."""

from typing import List

import humanize
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QPushButton, QScrollArea, QSlider,
    QSpinBox, QSplitter, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from src.core.constants import IMAGE_FORMATS, SUPPORTED_IMAGE
from src.core.file_safety import resolve_safe_output, validate_input_file
from src.core.queue_manager import ProcessingQueue
from src.tools.image import engine as img_engine
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


def _pil_to_pixmap(pil_img: Image.Image) -> QPixmap:
    rgb = pil_img.convert("RGBA")
    data = rgb.tobytes("raw", "RGBA")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 4, QImage.Format_RGBA8888).copy()
    return QPixmap.fromImage(qimg)


class ImageToolsView(QWidget):
    """Complete Image Processing Suite."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._src_path = ""
        self._preview_base_img = None
        self._src_orig_dims = (0, 0)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "Image Tools",
            "Compress, convert, resize, crop, rotate, adjust, watermark, and inspect or strip EXIF metadata.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_editor_tab(), "Edit, Compress & Convert")
        self.tabs.addTab(self._build_batch_tab(), "Batch Convert & Optimize")
        self.tabs.addTab(self._build_inspector_tab(), "Metadata & EXIF Inspector")
        root.addWidget(self.tabs, 1)

    def select_tab(self, idx: int):
        if 0 <= idx < self.tabs.count():
            self.tabs.setCurrentIndex(idx)

    # ---- Tab 1: Single Image Editor / Compressor / Converter with Before & After Preview ----
    def _build_editor_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        self._ed_drop = DropZone("Drop an image (JPG, PNG, WEBP, BMP, TIFF) to edit, compress, or convert", SUPPORTED_IMAGE)
        self._ed_drop.files_dropped.connect(self._load_editor_image)
        lay.addWidget(self._ed_drop)

        split = QSplitter(Qt.Horizontal)

        # Left controls
        ctrl_scroll = QScrollArea()
        ctrl_scroll.setWidgetResizable(True)
        ctrl_w = QWidget()
        cl = QVBoxLayout(ctrl_w)
        cl.setSpacing(10)

        form = QFormLayout()
        self._ed_fmt = QComboBox()
        self._ed_fmt.addItems(["Same as Input"] + IMAGE_FORMATS)
        form.addRow("Output Format:", self._ed_fmt)

        q_row = QHBoxLayout()
        self._ed_qual = QSlider(Qt.Horizontal)
        self._ed_qual.setRange(10, 100)
        self._ed_qual.setValue(85)
        self._ed_qual_lbl = QLabel("85%")
        self._ed_qual.valueChanged.connect(lambda v: self._ed_qual_lbl.setText(f"{v}%"))
        q_row.addWidget(self._ed_qual, 1)
        q_row.addWidget(self._ed_qual_lbl)
        form.addRow("Quality (JPG/WEBP):", q_row)

        self._ed_strip_exif = QCheckBox("Strip EXIF metadata (privacy)")
        form.addRow("Privacy:", self._ed_strip_exif)
        cl.addLayout(form)

        # Resize & Crop
        g_dim = QGroupBox("Resize & Crop")
        gd = QFormLayout(g_dim)
        self._ed_resize_en = QCheckBox("Resize image")
        self._ed_resize_en.toggled.connect(self._refresh_preview)
        gd.addRow(self._ed_resize_en)
        dim_row = QHBoxLayout()
        self._ed_rw = QSpinBox()
        self._ed_rw.setRange(1, 16000)
        self._ed_rw.setValue(1280)
        self._ed_rh = QSpinBox()
        self._ed_rh.setRange(1, 16000)
        self._ed_rh.setValue(720)
        self._ed_keep_ar = QCheckBox("Keep Aspect")
        self._ed_keep_ar.setChecked(True)
        dim_row.addWidget(QLabel("W:"))
        dim_row.addWidget(self._ed_rw)
        dim_row.addWidget(QLabel("H:"))
        dim_row.addWidget(self._ed_rh)
        dim_row.addWidget(self._ed_keep_ar)
        gd.addRow("Dimensions:", dim_row)

        self._ed_crop_en = QCheckBox("Crop (L, T, R, B)")
        self._ed_crop_en.toggled.connect(self._refresh_preview)
        gd.addRow(self._ed_crop_en)
        cr_row = QHBoxLayout()
        self._ed_cl = QSpinBox(); self._ed_cl.setRange(0, 16000)
        self._ed_ct = QSpinBox(); self._ed_ct.setRange(0, 16000)
        self._ed_cr = QSpinBox(); self._ed_cr.setRange(1, 16000); self._ed_cr.setValue(800)
        self._ed_cb = QSpinBox(); self._ed_cb.setRange(1, 16000); self._ed_cb.setValue(600)
        for sp in (self._ed_cl, self._ed_ct, self._ed_cr, self._ed_cb):
            sp.valueChanged.connect(self._refresh_preview)
            cr_row.addWidget(sp)
        gd.addRow("Crop Box:", cr_row)
        cl.addWidget(g_dim)

        # Rotate & Adjust
        g_adj = QGroupBox("Rotate, Flip & Adjustments")
        ga = QFormLayout(g_adj)
        self._ed_rot = QComboBox()
        self._ed_rot.addItem("0°", 0)
        self._ed_rot.addItem("90° CW", 90)
        self._ed_rot.addItem("180°", 180)
        self._ed_rot.addItem("270° CW", 270)
        self._ed_rot.currentIndexChanged.connect(self._refresh_preview)
        ga.addRow("Rotate:", self._ed_rot)

        fl_row = QHBoxLayout()
        self._ed_fh = QCheckBox("Flip Horizontal")
        self._ed_fv = QCheckBox("Flip Vertical")
        self._ed_fh.toggled.connect(self._refresh_preview)
        self._ed_fv.toggled.connect(self._refresh_preview)
        fl_row.addWidget(self._ed_fh)
        fl_row.addWidget(self._ed_fv)
        ga.addRow("Flip:", fl_row)

        self._ed_bright = self._make_adj_slider(ga, "Brightness:")
        self._ed_cont = self._make_adj_slider(ga, "Contrast:")
        self._ed_sat = self._make_adj_slider(ga, "Saturation:")
        cl.addWidget(g_adj)

        # Watermark
        g_wm = QGroupBox("Text Watermark")
        gw = QFormLayout(g_wm)
        self._ed_wm_txt = QLineEdit()
        self._ed_wm_txt.setPlaceholderText("Optional watermark text")
        self._ed_wm_txt.textChanged.connect(self._refresh_preview)
        gw.addRow("Text:", self._ed_wm_txt)
        self._ed_wm_pos = QComboBox()
        self._ed_wm_pos.addItems(["bottom-right", "bottom-left", "top-right", "top-left", "center"])
        self._ed_wm_pos.currentIndexChanged.connect(self._refresh_preview)
        gw.addRow("Position:", self._ed_wm_pos)
        cl.addWidget(g_wm)

        self._ed_outdir = FilePickerRow("Output Folder:", is_dir=True)
        cl.addWidget(self._ed_outdir)

        btn_row = QHBoxLayout()
        b_prev = QPushButton("Refresh Preview")
        b_prev.clicked.connect(self._refresh_preview)
        b_save = QPushButton("Process & Save Image")
        b_save.setObjectName("PrimaryBtn")
        b_save.clicked.connect(self._run_editor)
        btn_row.addWidget(b_prev)
        btn_row.addWidget(b_save)
        cl.addLayout(btn_row)

        ctrl_scroll.setWidget(ctrl_w)
        split.addWidget(ctrl_scroll)

        # Right before & after preview
        prev_w = QWidget()
        pl = QVBoxLayout(prev_w)
        self._ed_info = QLabel("Load an image to view Before & After previews.")
        self._ed_info.setStyleSheet("color: #94A3B8;")
        pl.addWidget(self._ed_info)

        img_row = QHBoxLayout()
        self._lbl_before = QLabel("Before")
        self._lbl_before.setAlignment(Qt.AlignCenter)
        self._lbl_before.setMinimumSize(220, 220)
        self._lbl_before.setStyleSheet("border: 1px solid #2A3142; border-radius: 8px; background: #121620;")

        self._lbl_after = QLabel("After")
        self._lbl_after.setAlignment(Qt.AlignCenter)
        self._lbl_after.setMinimumSize(220, 220)
        self._lbl_after.setStyleSheet("border: 1px solid #2A3142; border-radius: 8px; background: #121620;")

        b_col = QVBoxLayout()
        b_col.addWidget(QLabel("Before (Original)"))
        b_col.addWidget(self._lbl_before, 1)
        a_col = QVBoxLayout()
        a_col.addWidget(QLabel("After (Live Preview)"))
        a_col.addWidget(self._lbl_after, 1)
        img_row.addLayout(b_col, 1)
        img_row.addLayout(a_col, 1)
        pl.addLayout(img_row, 1)
        split.addWidget(prev_w)
        split.setSizes([450, 500])

        lay.addWidget(split, 1)
        return w

    def _make_adj_slider(self, form: QFormLayout, label: str) -> QSlider:
        s = QSlider(Qt.Horizontal)
        s.setRange(20, 200)
        s.setValue(100)
        s.valueChanged.connect(self._refresh_preview)
        form.addRow(label, s)
        return s

    def _load_editor_image(self, paths: List[str]):
        self._src_path = paths[0]
        try:
            info = img_engine.inspect_image(self._src_path)
            self._ed_drop.set_text(f"Loaded: {info['name']}")
            self._ed_info.setText(
                f"{info['width']}×{info['height']} px | {info['format']} ({info['mode']}) | "
                f"{humanize.naturalsize(info['size_bytes'], binary=True)}"
            )
            self._ed_rw.setValue(info["width"])
            self._ed_rh.setValue(info["height"])
            self._ed_cr.setValue(info["width"])
            self._ed_cb.setValue(info["height"])

            with Image.open(self._src_path) as raw:
                before_img = ImageOps.exif_transpose(raw)
                self._src_orig_dims = (before_img.width, before_img.height)
                before_img.thumbnail((420, 420), Image.Resampling.LANCZOS)
                self._preview_base_img = before_img.copy()
                pix = _pil_to_pixmap(before_img)
            self._lbl_before.setPixmap(pix.scaled(320, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self._refresh_preview()
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _refresh_preview(self):
        if not self._src_path or self._preview_base_img is None:
            return
        try:
            img = self._preview_base_img.copy()
            ow, oh = self._src_orig_dims
            if self._ed_crop_en.isChecked() and ow > 0 and oh > 0:
                sx = img.width / ow
                sy = img.height / oh
                l = max(0, min(int(self._ed_cl.value() * sx), img.width - 1))
                t = max(0, min(int(self._ed_ct.value() * sy), img.height - 1))
                r = max(l + 1, min(int(self._ed_cr.value() * sx), img.width))
                b = max(t + 1, min(int(self._ed_cb.value() * sy), img.height))
                img = img.crop((l, t, r, b))

            rot = self._ed_rot.currentData() or 0
            if rot:
                img = img.rotate(-rot, expand=True)
            if self._ed_fh.isChecked():
                img = ImageOps.mirror(img)
            if self._ed_fv.isChecked():
                img = ImageOps.flip(img)
            b = self._ed_bright.value() / 100.0
            c = self._ed_cont.value() / 100.0
            s = self._ed_sat.value() / 100.0
            if abs(b - 1.0) > 0.01:
                img = ImageEnhance.Brightness(img).enhance(b)
            if abs(c - 1.0) > 0.01:
                img = ImageEnhance.Contrast(img).enhance(c)
            if abs(s - 1.0) > 0.01:
                img = ImageEnhance.Color(img).enhance(s)

            wm_txt = self._ed_wm_txt.text().strip()
            if wm_txt:
                base = img.convert("RGBA")
                overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
                draw = ImageDraw.Draw(overlay)
                f_sz = max(12, int(min(base.width, base.height) * 0.06))
                try:
                    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", f_sz)
                except Exception:
                    try:
                        font = ImageFont.truetype("arial.ttf", f_sz)
                    except Exception:
                        font = ImageFont.load_default(size=f_sz)
                bbox = draw.textbbox((0, 0), wm_txt, font=font)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                mg = max(6, f_sz // 2)
                pos = self._ed_wm_pos.currentText()
                xy = {
                    "top-left": (mg, mg),
                    "top-right": (base.width - tw - mg, mg),
                    "bottom-left": (mg, base.height - th - mg),
                    "bottom-right": (base.width - tw - mg, base.height - th - mg),
                    "center": ((base.width - tw) // 2, (base.height - th) // 2),
                }.get(pos, (base.width - tw - mg, base.height - th - mg))
                draw.text((xy[0] + 1, xy[1] + 1), wm_txt, font=font, fill=(0, 0, 0, 90))
                draw.text(xy, wm_txt, font=font, fill=(255, 255, 255, 180))
                img = Image.alpha_composite(base, overlay)

            pix = _pil_to_pixmap(img)
            self._lbl_after.setPixmap(pix.scaled(320, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        except Exception:
            pass

    def _run_editor(self):
        if not self._src_path:
            ToastBus.notify("Load an image first.", "warning")
            return
        try:
            in_p = validate_input_file(self._src_path)
            fmt_choice = self._ed_fmt.currentText()
            ext = in_p.suffix.lstrip(".") if fmt_choice == "Same as Input" else fmt_choice
            out_p = resolve_safe_output(
                in_p, self._ed_outdir.path(), f"{in_p.stem}_edited.{ext}",
                active_outputs=self._queue.active_output_paths(),
            )
            resize = (self._ed_rw.value(), self._ed_rh.value()) if self._ed_resize_en.isChecked() else None
            crop = (self._ed_cl.value(), self._ed_ct.value(), self._ed_cr.value(), self._ed_cb.value()) if self._ed_crop_en.isChecked() else None
            qual = self._ed_qual.value()
            keep_ar = self._ed_keep_ar.isChecked()
            rot = self._ed_rot.currentData() or 0
            fh, fv = self._ed_fh.isChecked(), self._ed_fv.isChecked()
            br = self._ed_bright.value() / 100.0
            co = self._ed_cont.value() / 100.0
            sa = self._ed_sat.value() / 100.0
            strip = self._ed_strip_exif.isChecked()
            wm_t = self._ed_wm_txt.text()
            wm_p = self._ed_wm_pos.currentText()

            self._queue.enqueue(
                f"Process Image: {in_p.name}", "Image Tools", str(in_p), str(out_p),
                lambda ctx: img_engine.process_image(
                    str(in_p), str(out_p), ext, qual, resize, keep_ar, crop, rot, fh, fv, br, co, sa, strip, wm_t, wm_p
                ),
            )
            ToastBus.notify("Added image processing job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 2: Batch Image Convert / Compress ----
    def _build_batch_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._bimg_files: List[str] = []
        drop = DropZone("Drop multiple images for batch conversion / compression / EXIF removal", SUPPORTED_IMAGE, multiple=True)
        drop.files_dropped.connect(self._add_batch_imgs)
        lay.addWidget(drop)

        self._bimg_list = QListWidget()
        lay.addWidget(self._bimg_list, 1)

        row = QHBoxLayout()
        b_clr = QPushButton("Clear")
        b_clr.clicked.connect(lambda: (self._bimg_files.clear(), self._bimg_list.clear()))
        row.addWidget(b_clr)

        row.addWidget(QLabel("Target Format:"))
        self._bimg_fmt = QComboBox()
        self._bimg_fmt.addItems(IMAGE_FORMATS)
        row.addWidget(self._bimg_fmt)

        row.addWidget(QLabel("Quality:"))
        self._bimg_qual = QSpinBox()
        self._bimg_qual.setRange(10, 100)
        self._bimg_qual.setValue(85)
        row.addWidget(self._bimg_qual)

        self._bimg_strip = QCheckBox("Strip EXIF")
        row.addWidget(self._bimg_strip)
        row.addStretch()
        lay.addLayout(row)

        self._bimg_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._bimg_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_go = QPushButton("Batch Process All")
        b_go.setObjectName("PrimaryBtn")
        b_go.clicked.connect(self._run_batch_imgs)
        btn_row.addWidget(b_go)
        lay.addLayout(btn_row)
        return w

    def _add_batch_imgs(self, paths: List[str]):
        for p in paths:
            if p not in self._bimg_files:
                self._bimg_files.append(p)
                self._bimg_list.addItem(p)

    def _run_batch_imgs(self):
        if not self._bimg_files:
            ToastBus.notify("Add at least one image.", "warning")
            return
        fmt = self._bimg_fmt.currentText()
        qual = self._bimg_qual.value()
        strip = self._bimg_strip.isChecked()
        out_dir = self._bimg_outdir.path()
        queued = 0
        for p_str in self._bimg_files:
            try:
                in_p = validate_input_file(p_str)
                out_p = resolve_safe_output(in_p, out_dir, f"{in_p.stem}.{fmt}", active_outputs=self._queue.active_output_paths())
                self._queue.enqueue(
                    f"Image → {fmt.upper()}: {in_p.name}", "Batch Image Converter", str(in_p), str(out_p),
                    lambda ctx, ip=str(in_p), op=str(out_p), f=fmt, q=qual, s=strip: img_engine.process_image(ip, op, f, q, strip_exif=s),
                )
                queued += 1
            except Exception as exc:
                ToastBus.notify(str(exc), "error")
        if queued:
            ToastBus.notify(f"Queued {queued} image job(s).", "success")

    # ---- Tab 3: Metadata & EXIF Inspector ----
    def _build_inspector_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._insp_path = ""
        drop = DropZone("Drop an image to inspect dimensions, format, and EXIF metadata", SUPPORTED_IMAGE)
        drop.files_dropped.connect(self._inspect_img)
        lay.addWidget(drop)

        self._insp_text = QTextEdit()
        self._insp_text.setReadOnly(True)
        lay.addWidget(self._insp_text, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b_strip = QPushButton("Save Clean Copy (Remove EXIF)")
        b_strip.setObjectName("PrimaryBtn")
        b_strip.clicked.connect(self._strip_exif_copy)
        btn_row.addWidget(b_strip)
        lay.addLayout(btn_row)
        return w

    def _inspect_img(self, paths: List[str]):
        self._insp_path = paths[0]
        try:
            info = img_engine.inspect_image(self._insp_path)
            lines = [
                f"File: {info['path']}",
                f"Size: {humanize.naturalsize(info['size_bytes'], binary=True)} ({info['size_bytes']:,} bytes)",
                f"Format: {info['format']} | Color Mode: {info['mode']}",
                f"Dimensions: {info['width']} × {info['height']} px",
                "",
                f"--- EXIF Metadata ({len(info['exif'])} tags) ---",
            ]
            if not info["exif"]:
                lines.append("  No EXIF metadata found.")
            else:
                for k, v in info["exif"].items():
                    lines.append(f"  {k}: {v}")
            self._insp_text.setPlainText("\n".join(lines))
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _strip_exif_copy(self):
        if not self._insp_path:
            ToastBus.notify("Load an image first.", "warning")
            return
        try:
            in_p = validate_input_file(self._insp_path)
            out_p = resolve_safe_output(in_p, None, f"{in_p.stem}_noexif{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Strip EXIF: {in_p.name}", "EXIF Remover", str(in_p), str(out_p),
                lambda ctx: img_engine.process_image(str(in_p), str(out_p), strip_exif=True),
            )
            ToastBus.notify("Queued EXIF removal job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")
