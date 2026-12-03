"""Video Tools UI Suite."""

from pathlib import Path
from typing import Dict, List

import humanize
from PySide6.QtCore import Qt, QUrl, Slot
from PySide6.QtGui import QMovie
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QRadioButton,
    QScrollArea, QSlider, QSpinBox, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from src.core.constants import H264_PRESETS, SUPPORTED_VIDEO, VIDEO_FORMATS, VIDEO_RESOLUTIONS
from src.core.ffmpeg_runner import detect_working_hw_encoders, probe_media
from src.core.file_safety import check_disk_space, resolve_safe_output, validate_input_file
from src.core.queue_manager import ProcessingQueue
from src.tools.video import engine as video_engine
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class VideoToolsView(QWidget):
    """Complete Video Processing Suite."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._codecs = video_engine.available_video_codecs()
        self._hw_encoders = detect_working_hw_encoders()
        self._pending_gif_jobs: Dict[str, Path] = {}

        self._player = QMediaPlayer(self)
        self._audio_out = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_out)

        self._queue.job_finished.connect(self._on_gif_job_finished, Qt.QueuedConnection)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "Video Tools",
            "Compress, cut, merge, convert, convert to GIF, rotate, resize, capture frames, manage subtitles, and watermark videos.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_compress_tab(), "Compress")
        self.tabs.addTab(self._build_cutter_tab(), "Cut")
        self.tabs.addTab(self._build_merge_tab(), "Merge")
        self.tabs.addTab(self._build_convert_tab(), "Convert")
        self.tabs.addTab(self._build_gif_tab(), "Video → GIF")
        self.tabs.addTab(self._build_transform_tab(), "Rotate / Resize / Capture")
        self.tabs.addTab(self._build_subs_wm_tab(), "Subtitles & Watermark")
        self.tabs.addTab(self._build_meta_tab(), "Metadata Viewer")
        root.addWidget(self.tabs, 1)

    def select_tab(self, index: int):
        if 0 <= index < self.tabs.count():
            self.tabs.setCurrentIndex(index)

    # ---- Tab 1: Video Compressor ----
    def _build_compress_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._vc_path = ""
        self._vc_info = None
        self._vc_drop = DropZone("Drop a video file to compress", SUPPORTED_VIDEO)
        self._vc_drop.files_dropped.connect(self._on_vc_drop)
        lay.addWidget(self._vc_drop)

        self._vc_src_lbl = QLabel("Source details: —")
        self._vc_src_lbl.setStyleSheet("color: #94A3B8;")
        lay.addWidget(self._vc_src_lbl)

        # Compression mode differentiation
        g_mode = QGroupBox("Compression Mode")
        gm_lay = QVBoxLayout(g_mode)
        self._vc_mode_lossy = QRadioButton("Standard / Preset Lossy Compression (smaller files)")
        self._vc_mode_vis = QRadioButton("Visually Lossless Compression (high-quality lossy: virtually indistinguishable visual quality)")
        self._vc_mode_true = QRadioButton("True Lossless Compression (mathematically lossless; output may be LARGER than original)")
        self._vc_mode_lossy.setChecked(True)
        for rb in (self._vc_mode_lossy, self._vc_mode_vis, self._vc_mode_true):
            rb.toggled.connect(self._update_vc_mode_ui)
            gm_lay.addWidget(rb)
        self._vc_mode_note = QLabel("Note: Standard and Visually Lossless modes use lossy compression — they are never claimed as mathematically lossless.")
        self._vc_mode_note.setStyleSheet("font-size: 11px; color: #F59E0B;")
        self._vc_mode_note.setWordWrap(True)
        gm_lay.addWidget(self._vc_mode_note)
        lay.addWidget(g_mode)

        form = QFormLayout()
        self._vc_preset_tier = QComboBox()
        self._vc_preset_tier.addItems(["Balanced", "Maximum Quality", "Smaller File", "Custom"])
        self._vc_preset_tier.currentIndexChanged.connect(self._apply_vc_tier)
        form.addRow("Quality Preset:", self._vc_preset_tier)

        self._vc_codec = QComboBox()
        self._vc_codec.addItem("H.264 (AVC - wide compatibility)", "h264")
        if self._codecs["hevc"]:
            self._vc_codec.addItem("H.265 / HEVC (better compression)", "hevc")
        if self._codecs["av1"]:
            self._vc_codec.addItem("AV1 (highest efficiency)", "av1")
        self._vc_codec.currentIndexChanged.connect(self._update_vc_estimate)
        form.addRow("Video Codec:", self._vc_codec)

        crf_row = QHBoxLayout()
        self._vc_crf_slider = QSlider(Qt.Horizontal)
        self._vc_crf_slider.setRange(10, 42)
        self._vc_crf_slider.setValue(23)
        self._vc_crf_lbl = QLabel("23")
        self._vc_crf_slider.valueChanged.connect(self._on_vc_crf_changed)
        crf_row.addWidget(self._vc_crf_slider, 1)
        crf_row.addWidget(self._vc_crf_lbl)
        form.addRow("CRF (lower = better quality):", crf_row)

        self._vc_speed = QComboBox()
        self._vc_speed.addItems(H264_PRESETS)
        self._vc_speed.setCurrentText("medium")
        self._vc_speed.currentIndexChanged.connect(self._on_vc_speed_changed)
        form.addRow("Encoder Speed:", self._vc_speed)

        self._vc_res = QComboBox()
        for label, dims in VIDEO_RESOLUTIONS.items():
            self._vc_res.addItem(label, dims)
        self._vc_res.currentIndexChanged.connect(self._update_vc_estimate)
        form.addRow("Resolution (never upscales):", self._vc_res)

        self._vc_fps = QComboBox()
        self._vc_fps.addItem("Original (keep source FPS)", None)
        for fps_val in (60.0, 30.0, 24.0, 15.0):
            self._vc_fps.addItem(f"{int(fps_val)} fps (cap only)", fps_val)
        form.addRow("Frame Rate:", self._vc_fps)

        self._vc_abr = QComboBox()
        self._vc_abr.addItems(["64k", "96k", "128k", "192k", "256k"])
        self._vc_abr.setCurrentText("128k")
        self._vc_abr.currentTextChanged.connect(self._update_vc_estimate)
        form.addRow("Audio Bitrate:", self._vc_abr)

        self._vc_fmt = QComboBox()
        self._vc_fmt.addItems(["mp4", "mkv", "mov", "webm"])
        form.addRow("Container:", self._vc_fmt)

        hw_flat = [e for lst in self._hw_encoders.values() for e in lst]
        self._vc_hw = QCheckBox(
            f"Use hardware acceleration if available ({', '.join(hw_flat) if hw_flat else 'none detected — CPU fallback active'})"
        )
        self._vc_hw.setEnabled(bool(hw_flat))
        form.addRow("Hardware Accel:", self._vc_hw)

        lay.addLayout(form)

        self._vc_est_lbl = QLabel("Estimated output size: —")
        self._vc_est_lbl.setStyleSheet("font-weight: 600; color: #4F8EF7;")
        lay.addWidget(self._vc_est_lbl)

        self._vc_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._vc_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn = QPushButton("Compress Video")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run_vc)
        btn_row.addWidget(btn)
        lay.addLayout(btn_row)
        lay.addStretch()

        scroll.setWidget(w)
        return scroll

    def _on_vc_drop(self, paths: List[str]):
        self._vc_path = paths[0]
        p = Path(self._vc_path)
        self._vc_drop.set_text(f"Selected: {p.name}")
        try:
            info = probe_media(p)
            self._vc_info = info
            self._vc_src_lbl.setText(
                f"Original: {humanize.naturalsize(info.size_bytes, binary=True)} | "
                f"{info.width}×{info.height} @ {info.fps:.2f} fps | {info.duration:.1f}s"
            )
            self._update_vc_estimate()
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _update_vc_mode_ui(self):
        is_lossy = self._vc_mode_lossy.isChecked()
        is_true = self._vc_mode_true.isChecked()
        self._vc_crf_slider.setEnabled(is_lossy)
        self._vc_preset_tier.setEnabled(is_lossy)
        if is_true:
            self._vc_mode_note.setText(
                "True Lossless Mode: Uses CRF 0 / lossless=1 encoding. Bit-exact video, typically much LARGER file size."
            )
            self._vc_est_lbl.setText("Estimated output size: Typically larger than original in True Lossless mode.")
        elif self._vc_mode_vis.isChecked():
            self._vc_mode_note.setText(
                "Visually Lossless Mode: High-precision lossy compression (CRF 17–19, slow preset) aiming for near-identical appearance."
            )
            self._update_vc_estimate()
        else:
            self._vc_mode_note.setText(
                "Note: Standard lossy compression balances file size and visual fidelity; it is not mathematically lossless."
            )
            self._update_vc_estimate()

    def _on_vc_crf_changed(self, v: int):
        self._vc_crf_lbl.setText(str(v))
        if self._vc_preset_tier.currentIndex() != 3:
            self._vc_preset_tier.blockSignals(True)
            self._vc_preset_tier.setCurrentIndex(3)  # Custom
            self._vc_preset_tier.blockSignals(False)
        self._update_vc_estimate()

    def _on_vc_speed_changed(self, _idx: int):
        if self._vc_preset_tier.currentIndex() != 3:
            self._vc_preset_tier.blockSignals(True)
            self._vc_preset_tier.setCurrentIndex(3)  # Custom
            self._vc_preset_tier.blockSignals(False)

    def _apply_vc_tier(self, idx: int):
        self._vc_crf_slider.blockSignals(True)
        self._vc_speed.blockSignals(True)
        try:
            if idx == 0:  # Balanced
                self._vc_crf_slider.setValue(23)
                self._vc_speed.setCurrentText("medium")
            elif idx == 1:  # Maximum Quality
                self._vc_crf_slider.setValue(18)
                self._vc_speed.setCurrentText("slow")
            elif idx == 2:  # Smaller File
                self._vc_crf_slider.setValue(28)
                self._vc_speed.setCurrentText("medium")
            self._vc_crf_lbl.setText(str(self._vc_crf_slider.value()))
        finally:
            self._vc_crf_slider.blockSignals(False)
            self._vc_speed.blockSignals(False)
        self._update_vc_estimate()

    def _update_vc_estimate(self):
        if not self._vc_info or self._vc_mode_true.isChecked():
            return
        codec = self._vc_codec.currentData() or "h264"
        if self._vc_mode_vis.isChecked():
            crf = 17 if codec == "h264" else (19 if codec == "hevc" else 22)
        else:
            crf = self._vc_crf_slider.value()
        res = self._vc_res.currentData()
        scale_ratio = 1.0
        if res and self._vc_info.width > 0 and self._vc_info.height > 0:
            tw, th = res
            if (self._vc_info.height > self._vc_info.width) != (th > tw):
                tw, th = th, tw
            if tw < self._vc_info.width or th < self._vc_info.height:
                scale_ratio = min(1.0, (tw * th) / (self._vc_info.width * self._vc_info.height))
        abr = int(self._vc_abr.currentText().rstrip("k"))
        est = video_engine.estimate_compressed_size(
            self._vc_info.duration, crf, codec, self._vc_info.size_bytes, abr, scale_ratio,
            orig_bitrate_bps=self._vc_info.bit_rate,
        )
        if est:
            pct = (self._vc_info.size_bytes - est) / max(1, self._vc_info.size_bytes) * 100.0
            if est >= self._vc_info.size_bytes:
                self._vc_est_lbl.setStyleSheet("font-weight: 600; color: #F59E0B;")
                self._vc_est_lbl.setText(
                    f"Estimated output size: ~{humanize.naturalsize(est, binary=True)} "
                    f"(~{pct:+.1f}% — source is already small; raise CRF or lower resolution to shrink further)"
                )
            else:
                self._vc_est_lbl.setStyleSheet("font-weight: 600; color: #4F8EF7;")
                self._vc_est_lbl.setText(
                    f"Estimated output size: ~{humanize.naturalsize(est, binary=True)} (~{pct:+.1f}% vs original)"
                )

    def _run_vc(self):
        if not self._vc_path:
            ToastBus.notify("Select a video file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._vc_path)
            mode = "true_lossless" if self._vc_mode_true.isChecked() else (
                "visually_lossless" if self._vc_mode_vis.isChecked() else "lossy"
            )
            codec = self._vc_codec.currentData() or "h264"
            crf = self._vc_crf_slider.value()
            speed = self._vc_speed.currentText()
            res = self._vc_res.currentData()
            fps = self._vc_fps.currentData()
            abr = self._vc_abr.currentText()
            fmt = "mkv" if mode == "true_lossless" and self._vc_fmt.currentText() == "webm" else self._vc_fmt.currentText()
            if fmt == "webm" and codec in ("h264", "hevc"):
                ToastBus.notify("WebM container does not support H.264/HEVC. Choose MP4/MKV or select AV1.", "warning")
                return
            use_hw = self._vc_hw.isChecked() and mode != "true_lossless"

            out_p = resolve_safe_output(
                in_p, self._vc_outdir.path(), f"{in_p.stem}_compressed.{fmt}",
                active_outputs=self._queue.active_output_paths(),
            )
            ok, free = check_disk_space(out_p.parent)
            if not ok:
                raise RuntimeError(f"Insufficient disk space ({humanize.naturalsize(free)} free).")

            self._queue.enqueue(
                f"Compress Video: {in_p.name}", "Video Compressor", str(in_p), str(out_p),
                lambda ctx: video_engine.compress_video(
                    str(in_p), str(out_p), mode, codec, crf, speed, res, fps, abr, use_hw, ctx
                ),
            )
            ToastBus.notify("Added video compression job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 2: Video Cutter ----
    def _build_cutter_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._vcut_path = ""
        self._vcut_drop = DropZone("Drop a video file to preview and cut", SUPPORTED_VIDEO)
        self._vcut_drop.files_dropped.connect(self._load_vcut_video)
        lay.addWidget(self._vcut_drop)

        self._video_widget = QVideoWidget()
        self._video_widget.setMinimumHeight(220)
        self._video_widget.setStyleSheet("background: #000000; border-radius: 8px;")
        self._player.setVideoOutput(self._video_widget)
        lay.addWidget(self._video_widget, 1)

        play_row = QHBoxLayout()
        self._btn_vplay = QPushButton("▶ Play")
        self._btn_vplay.clicked.connect(self._toggle_vplay)
        self._vscrub = QSlider(Qt.Horizontal)
        self._vscrub.sliderMoved.connect(lambda ms: self._player.setPosition(ms))
        self._player.durationChanged.connect(lambda d: self._vscrub.setRange(0, d))
        self._player.positionChanged.connect(self._on_vpos)
        self._vtime_lbl = QLabel("0.0s / 0.0s")
        play_row.addWidget(self._btn_vplay)
        play_row.addWidget(self._vscrub, 1)
        play_row.addWidget(self._vtime_lbl)
        lay.addLayout(play_row)

        cut_row = QHBoxLayout()
        cut_row.addWidget(QLabel("Start (s):"))
        self._vcut_start = QDoubleSpinBox()
        self._vcut_start.setDecimals(2)
        self._vcut_start.setRange(0, 86400)
        cut_row.addWidget(self._vcut_start)
        b_set_s = QPushButton("Set Start = Current")
        b_set_s.clicked.connect(lambda: self._vcut_start.setValue(self._player.position() / 1000.0))
        cut_row.addWidget(b_set_s)

        cut_row.addWidget(QLabel("End (s):"))
        self._vcut_end = QDoubleSpinBox()
        self._vcut_end.setDecimals(2)
        self._vcut_end.setRange(0, 86400)
        cut_row.addWidget(self._vcut_end)
        b_set_e = QPushButton("Set End = Current")
        b_set_e.clicked.connect(lambda: self._vcut_end.setValue(self._player.position() / 1000.0))
        cut_row.addWidget(b_set_e)
        lay.addLayout(cut_row)

        self._vcut_reencode = QCheckBox("Frame-accurate re-encode (uncheck for instant lossless stream copy)")
        lay.addWidget(self._vcut_reencode)

        self._vcut_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._vcut_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn = QPushButton("Cut Video")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run_vcut)
        btn_row.addWidget(btn)
        lay.addLayout(btn_row)
        return w

    def _load_vcut_video(self, paths: List[str]):
        self._vcut_path = paths[0]
        p = Path(self._vcut_path)
        self._vcut_drop.set_text(f"Loaded: {p.name}")
        self._player.setSource(QUrl.fromLocalFile(self._vcut_path))
        try:
            info = probe_media(p)
            self._vcut_start.setMaximum(info.duration)
            self._vcut_end.setMaximum(info.duration)
            self._vcut_end.setValue(info.duration)
        except Exception:
            pass

    def _toggle_vplay(self):
        if not self._vcut_path:
            return
        if self._player.playbackState() == QMediaPlayer.PlayingState:
            self._player.pause()
            self._btn_vplay.setText("▶ Play")
        else:
            self._player.play()
            self._btn_vplay.setText("⏸ Pause")

    def _on_vpos(self, ms: int):
        if not self._vscrub.isSliderDown():
            self._vscrub.setValue(ms)
        dur = self._player.duration()
        self._vtime_lbl.setText(f"{ms / 1000.0:.1f}s / {dur / 1000.0:.1f}s")

    def _run_vcut(self):
        if not self._vcut_path:
            ToastBus.notify("Load a video first.", "warning")
            return
        try:
            in_p = validate_input_file(self._vcut_path)
            s, e = self._vcut_start.value(), self._vcut_end.value()
            reenc = self._vcut_reencode.isChecked()
            out_p = resolve_safe_output(
                in_p, self._vcut_outdir.path(), f"{in_p.stem}_cut{in_p.suffix}",
                active_outputs=self._queue.active_output_paths(),
            )
            self._queue.enqueue(
                f"Cut Video: {in_p.name}", "Video Cutter", str(in_p), str(out_p),
                lambda ctx: video_engine.cut_video(str(in_p), str(out_p), s, e, reenc, ctx),
            )
            ToastBus.notify("Added video cut job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 3: Video Merger ----
    def _build_merge_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        drop = DropZone("Drop multiple videos to merge", SUPPORTED_VIDEO, multiple=True)
        drop.files_dropped.connect(lambda ps: [self._vmerge_list.addItem(p) for p in ps])
        lay.addWidget(drop)

        self._vmerge_list = QListWidget()
        lay.addWidget(self._vmerge_list, 1)

        ctrl = QHBoxLayout()
        for txt, fn in [("Up", self._vm_up), ("Down", self._vm_down), ("Remove", self._vm_rm), ("Clear", self._vmerge_list.clear), ("Check Compatibility", self._vm_check)]:
            b = QPushButton(txt)
            b.clicked.connect(fn)
            ctrl.addWidget(b)
        ctrl.addStretch()
        lay.addLayout(ctrl)

        self._vm_compat_lbl = QLabel("Compatibility: Add clips and click Check Compatibility.")
        self._vm_compat_lbl.setStyleSheet("color: #94A3B8;")
        self._vm_compat_lbl.setWordWrap(True)
        lay.addWidget(self._vm_compat_lbl)

        self._vm_reenc = QCheckBox("Normalize resolutions & codecs (re-encode; recommended when clips differ)")
        self._vm_reenc.setChecked(True)
        lay.addWidget(self._vm_reenc)

        row = QHBoxLayout()
        row.addWidget(QLabel("Output Name:"))
        self._vm_name = QLineEdit("merged_video.mp4")
        row.addWidget(self._vm_name)
        lay.addLayout(row)

        self._vm_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._vm_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b = QPushButton("Merge Videos")
        b.setObjectName("PrimaryBtn")
        b.clicked.connect(self._run_vm)
        btn_row.addWidget(b)
        lay.addLayout(btn_row)
        return w

    def _vm_up(self):
        r = self._vmerge_list.currentRow()
        if r > 0:
            it = self._vmerge_list.takeItem(r)
            self._vmerge_list.insertItem(r - 1, it)
            self._vmerge_list.setCurrentRow(r - 1)

    def _vm_down(self):
        r = self._vmerge_list.currentRow()
        if 0 <= r < self._vmerge_list.count() - 1:
            it = self._vmerge_list.takeItem(r)
            self._vmerge_list.insertItem(r + 1, it)
            self._vmerge_list.setCurrentRow(r + 1)

    def _vm_rm(self):
        r = self._vmerge_list.currentRow()
        if r >= 0:
            self._vmerge_list.takeItem(r)

    def _vm_check(self):
        files = [self._vmerge_list.item(i).text() for i in range(self._vmerge_list.count())]
        if not files:
            ToastBus.notify("Add at least one video before checking compatibility.", "warning")
            return
        # Validate that all listed paths actually exist
        missing = [f for f in files if not Path(f).exists()]
        if missing:
            ToastBus.notify(f"{len(missing)} file(s) no longer exist on disk — remove them from the list.", "error")
            return
        try:
            ok, msg = video_engine.check_merge_compatibility(files)
            self._vm_compat_lbl.setText(msg)
            self._vm_compat_lbl.setStyleSheet(f"color: {'#22C55E' if ok else '#F59E0B'};")
            self._vm_reenc.setChecked(not ok)
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_vm(self):
        files = [self._vmerge_list.item(i).text() for i in range(self._vmerge_list.count())]
        if len(files) < 2:
            ToastBus.notify("Add at least 2 videos.", "warning")
            return
        # Validate that all listed paths actually exist before queuing
        missing = [f for f in files if not Path(f).exists()]
        if missing:
            ToastBus.notify(f"{len(missing)} file(s) no longer exist on disk — remove them first.", "error")
            return
        try:
            name = self._vm_name.text().strip() or "merged_video.mp4"
            if "." not in name:
                name += ".mp4"
            out_p = resolve_safe_output(files[0], self._vm_outdir.path(), name, active_outputs=self._queue.active_output_paths())
            reenc = self._vm_reenc.isChecked()
            self._queue.enqueue(
                f"Merge {len(files)} Videos", "Video Merger", files[0], str(out_p),
                lambda ctx: video_engine.merge_videos(files, str(out_p), reenc, ctx=ctx),
            )
            ToastBus.notify("Added video merge job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 4: Batch Video Converter ----
    def _build_convert_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._vconv_files: List[str] = []
        drop = DropZone("Drop one or more video files for batch conversion", SUPPORTED_VIDEO, multiple=True)
        drop.files_dropped.connect(self._add_vconv)
        lay.addWidget(drop)

        self._vconv_list = QListWidget()
        self._vconv_list.setMaximumHeight(130)
        lay.addWidget(self._vconv_list)

        row = QHBoxLayout()
        b_clr = QPushButton("Clear")
        b_clr.clicked.connect(lambda: (self._vconv_files.clear(), self._vconv_list.clear()))
        row.addWidget(b_clr)

        row.addWidget(QLabel("Target Format:"))
        self._vconv_fmt = QComboBox()
        self._vconv_fmt.addItems(VIDEO_FORMATS)
        row.addWidget(self._vconv_fmt)

        row.addWidget(QLabel("Video Codec:"))
        self._vconv_vc = QComboBox()
        self._vconv_vc.addItems(["libx264", "libx265", "libvpx-vp9", "copy"])
        row.addWidget(self._vconv_vc)

        row.addWidget(QLabel("Audio Codec:"))
        self._vconv_ac = QComboBox()
        self._vconv_ac.addItems(["aac", "libopus", "mp3", "copy"])
        row.addWidget(self._vconv_ac)
        row.addStretch()
        lay.addLayout(row)

        self._vconv_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._vconv_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b = QPushButton("Convert All")
        b.setObjectName("PrimaryBtn")
        b.clicked.connect(self._run_vconv)
        btn_row.addWidget(b)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _add_vconv(self, paths: List[str]):
        for p in paths:
            if p not in self._vconv_files:
                self._vconv_files.append(p)
                self._vconv_list.addItem(p)

    def _run_vconv(self):
        if not self._vconv_files:
            ToastBus.notify("Add at least one video.", "warning")
            return
        fmt = self._vconv_fmt.currentText()
        vc = self._vconv_vc.currentText()
        ac = self._vconv_ac.currentText()
        if fmt == "webm" and vc in ("libx264", "libx265"):
            ToastBus.notify("WebM requires VP9 (libvpx-vp9) or stream copy of VP8/VP9/AV1, not H.264/H.265.", "warning")
            return
        if fmt == "mp4" and vc == "libvpx-vp9" and ac == "mp3":
            ToastBus.notify("Choose AAC audio for MP4 output.", "warning")
            return
        out_dir = self._vconv_outdir.path()
        queued = 0
        for p_str in self._vconv_files:
            try:
                in_p = validate_input_file(p_str)
                out_p = resolve_safe_output(in_p, out_dir, f"{in_p.stem}.{fmt}", active_outputs=self._queue.active_output_paths())
                self._queue.enqueue(
                    f"Convert {in_p.name} → {fmt.upper()}", "Video Converter", str(in_p), str(out_p),
                    lambda ctx, ip=str(in_p), op=str(out_p), v=vc, a=ac: video_engine.convert_video(ip, op, v, a, ctx=ctx),
                )
                queued += 1
            except Exception as exc:
                ToastBus.notify(str(exc), "error")
        if queued:
            ToastBus.notify(f"Queued {queued} video conversion job(s).", "success")

    # ---- Tab 5: Video to GIF ----
    def _build_gif_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._gif_src = ""
        self._gif_drop = DropZone("Drop a video file to convert a clip to animated GIF", SUPPORTED_VIDEO)
        self._gif_drop.files_dropped.connect(self._on_gif_drop)
        lay.addWidget(self._gif_drop)

        form = QFormLayout()
        self._gif_start = QDoubleSpinBox()
        self._gif_start.setRange(0, 86400)
        self._gif_end = QDoubleSpinBox()
        self._gif_end.setRange(0, 86400)
        self._gif_end.setValue(5.0)
        self._gif_width = QSpinBox()
        self._gif_width.setRange(120, 1920)
        self._gif_width.setValue(480)
        self._gif_fps = QSpinBox()
        self._gif_fps.setRange(1, 30)
        self._gif_fps.setValue(12)
        form.addRow("Start Time (s):", self._gif_start)
        form.addRow("End Time (s):", self._gif_end)
        form.addRow("GIF Width (px):", self._gif_width)
        form.addRow("Frame Rate (fps):", self._gif_fps)
        lay.addLayout(form)

        self._gif_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._gif_outdir)

        self._gif_preview = QLabel("GIF Preview will appear here after creation")
        self._gif_preview.setAlignment(Qt.AlignCenter)
        self._gif_preview.setMinimumHeight(150)
        self._gif_preview.setStyleSheet("border: 1px solid #2A3142; border-radius: 8px; background: #121620;")
        lay.addWidget(self._gif_preview, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        b = QPushButton("Create GIF")
        b.setObjectName("PrimaryBtn")
        b.clicked.connect(self._run_gif)
        btn_row.addWidget(b)
        lay.addLayout(btn_row)
        return w

    def _on_gif_drop(self, paths: List[str]):
        self._gif_src = paths[0]
        self._gif_drop.set_text(f"Selected: {Path(self._gif_src).name}")
        try:
            info = probe_media(self._gif_src)
            self._gif_end.setValue(min(10.0, info.duration))
        except Exception:
            pass

    def _run_gif(self):
        if not self._gif_src:
            ToastBus.notify("Select a video file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._gif_src)
            out_p = resolve_safe_output(in_p, self._gif_outdir.path(), f"{in_p.stem}.gif", active_outputs=self._queue.active_output_paths())
            s, e = self._gif_start.value(), self._gif_end.value()
            w_px, fps = self._gif_width.value(), self._gif_fps.value()

            def _worker(ctx):
                return video_engine.video_to_gif(str(in_p), str(out_p), s, e, w_px, fps, ctx)

            jid = self._queue.enqueue(f"Video → GIF: {in_p.name}", "Video to GIF", str(in_p), str(out_p), _worker)
            self._pending_gif_jobs[jid] = out_p
            ToastBus.notify("Queued GIF creation job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    @Slot(str, bool, str)
    def _on_gif_job_finished(self, done_id: str, ok: bool, _msg: str):
        out_p = self._pending_gif_jobs.pop(done_id, None)
        if out_p and ok and out_p.exists():
            mov = QMovie(str(out_p), parent=self._gif_preview)
            self._gif_preview.setMovie(mov)
            mov.start()

    # ---- Tab 6: Rotate / Resize / Capture ----
    def _build_transform_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._tr_src = ""
        self._tr_drop = DropZone("Drop a video file to rotate, resize, or capture screenshots/thumbnail sheets", SUPPORTED_VIDEO)
        self._tr_drop.files_dropped.connect(lambda ps: (setattr(self, "_tr_src", ps[0]), self._tr_drop.set_text(f"Selected: {Path(ps[0]).name}")))
        lay.addWidget(self._tr_drop)

        self._tr_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._tr_outdir)

        # Rotate / Flip
        g_rot = QGroupBox("Video Rotator & Flipper")
        gr = QHBoxLayout(g_rot)
        self._rot_deg = QComboBox()
        self._rot_deg.addItem("0° (no rotation)", 0)
        self._rot_deg.addItem("90° Clockwise", 90)
        self._rot_deg.addItem("180°", 180)
        self._rot_deg.addItem("270° Clockwise", 270)
        self._rot_fh = QCheckBox("Flip Horizontal")
        self._rot_fv = QCheckBox("Flip Vertical")
        b_rot = QPushButton("Rotate / Flip")
        b_rot.setObjectName("PrimaryBtn")
        b_rot.clicked.connect(self._run_rotate)
        gr.addWidget(self._rot_deg)
        gr.addWidget(self._rot_fh)
        gr.addWidget(self._rot_fv)
        gr.addStretch()
        gr.addWidget(b_rot)
        lay.addWidget(g_rot)

        # Resizer
        g_res = QGroupBox("Video Resizer")
        gres = QHBoxLayout(g_res)
        self._res_preset = QComboBox()
        for k, v in VIDEO_RESOLUTIONS.items():
            if v:
                self._res_preset.addItem(k, v)
        self._res_preset.addItem("Custom", "custom")
        self._res_preset.currentIndexChanged.connect(self._on_res_preset)
        self._res_w = QSpinBox()
        self._res_w.setRange(16, 7680)
        self._res_w.setValue(1280)
        self._res_h = QSpinBox()
        self._res_h.setRange(16, 4320)
        self._res_h.setValue(720)
        self._res_ar = QCheckBox("Keep Aspect Ratio")
        self._res_ar.setChecked(True)
        b_res = QPushButton("Resize Video")
        b_res.setObjectName("PrimaryBtn")
        b_res.clicked.connect(self._run_resize)
        gres.addWidget(self._res_preset)
        gres.addWidget(QLabel("W:"))
        gres.addWidget(self._res_w)
        gres.addWidget(QLabel("H:"))
        gres.addWidget(self._res_h)
        gres.addWidget(self._res_ar)
        gres.addWidget(b_res)
        lay.addWidget(g_res)

        # Screenshot & Thumbnail Sheet
        g_ss = QGroupBox("Screenshot & Thumbnail Sheet")
        gss = QVBoxLayout(g_ss)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Timestamp (s):"))
        self._ss_time = QDoubleSpinBox()
        self._ss_time.setRange(0, 86400)
        r1.addWidget(self._ss_time)
        self._ss_fmt = QComboBox()
        self._ss_fmt.addItems(["png", "jpg"])
        r1.addWidget(self._ss_fmt)
        b_ss = QPushButton("Capture Frame")
        b_ss.setObjectName("PrimaryBtn")
        b_ss.clicked.connect(self._run_screenshot)
        r1.addWidget(b_ss)
        r1.addStretch()
        gss.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Thumbnail Sheet Grid — Cols:"))
        self._ts_cols = QSpinBox()
        self._ts_cols.setRange(1, 10)
        self._ts_cols.setValue(4)
        r2.addWidget(self._ts_cols)
        r2.addWidget(QLabel("Rows:"))
        self._ts_rows = QSpinBox()
        self._ts_rows.setRange(1, 10)
        self._ts_rows.setValue(3)
        r2.addWidget(self._ts_rows)
        b_ts = QPushButton("Generate Thumbnail Sheet")
        b_ts.setObjectName("PrimaryBtn")
        b_ts.clicked.connect(self._run_thumbsheet)
        r2.addWidget(b_ts)
        r2.addStretch()
        gss.addLayout(r2)
        lay.addWidget(g_ss)

        lay.addStretch()
        scroll.setWidget(w)
        return scroll

    def _on_res_preset(self):
        val = self._res_preset.currentData()
        if isinstance(val, tuple):
            self._res_w.setValue(val[0])
            self._res_h.setValue(val[1])

    def _run_rotate(self):
        if not self._tr_src:
            ToastBus.notify("Select a video first.", "warning")
            return
        try:
            in_p = validate_input_file(self._tr_src)
            deg = self._rot_deg.currentData()
            fh, fv = self._rot_fh.isChecked(), self._rot_fv.isChecked()
            out_p = resolve_safe_output(in_p, self._tr_outdir.path(), f"{in_p.stem}_rotated{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Rotate Video: {in_p.name}", "Video Rotator", str(in_p), str(out_p),
                lambda ctx: video_engine.rotate_flip_video(str(in_p), str(out_p), deg, fh, fv, ctx),
            )
            ToastBus.notify("Added rotation job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_resize(self):
        if not self._tr_src:
            ToastBus.notify("Select a video first.", "warning")
            return
        try:
            in_p = validate_input_file(self._tr_src)
            w, h = self._res_w.value(), self._res_h.value()
            ar = self._res_ar.isChecked()
            out_p = resolve_safe_output(in_p, self._tr_outdir.path(), f"{in_p.stem}_{w}x{h}{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Resize Video: {in_p.name}", "Video Resizer", str(in_p), str(out_p),
                lambda ctx: video_engine.resize_video(str(in_p), str(out_p), w, h, ar, ctx),
            )
            ToastBus.notify("Added resize job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_screenshot(self):
        if not self._tr_src:
            ToastBus.notify("Select a video first.", "warning")
            return
        try:
            in_p = validate_input_file(self._tr_src)
            fmt = self._ss_fmt.currentText()
            ts = self._ss_time.value()
            out_p = resolve_safe_output(in_p, self._tr_outdir.path(), f"{in_p.stem}_frame.{fmt}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Screenshot: {in_p.name}", "Video Screenshot", str(in_p), str(out_p),
                lambda ctx: video_engine.capture_screenshot(str(in_p), str(out_p), ts),
            )
            ToastBus.notify("Queued frame capture.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_thumbsheet(self):
        if not self._tr_src:
            ToastBus.notify("Select a video first.", "warning")
            return
        try:
            in_p = validate_input_file(self._tr_src)
            c, r = self._ts_cols.value(), self._ts_rows.value()
            out_p = resolve_safe_output(in_p, self._tr_outdir.path(), f"{in_p.stem}_sheet.jpg", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Thumbnail Sheet: {in_p.name}", "Thumbnail Sheet", str(in_p), str(out_p),
                lambda ctx: video_engine.generate_thumbnail_sheet(str(in_p), str(out_p), c, r, ctx=ctx),
            )
            ToastBus.notify("Queued thumbnail sheet.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 7: Subtitles & Watermark ----
    def _build_subs_wm_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._sw_video = ""
        self._sw_drop = DropZone("Drop a video file for subtitle operations or watermarking", SUPPORTED_VIDEO)
        self._sw_drop.files_dropped.connect(lambda ps: (setattr(self, "_sw_video", ps[0]), self._sw_drop.set_text(f"Selected: {Path(ps[0]).name}")))
        lay.addWidget(self._sw_drop)

        self._sw_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._sw_outdir)

        # Subtitles Group
        g_sub = QGroupBox("Subtitle Tools (Extract / Add / Convert)")
        gs = QVBoxLayout(g_sub)
        r_ext = QHBoxLayout()
        r_ext.addWidget(QLabel("Extract embedded subtitle as:"))
        self._sub_ext_fmt = QComboBox()
        self._sub_ext_fmt.addItems(["srt", "ass", "vtt"])
        r_ext.addWidget(self._sub_ext_fmt)
        b_ext = QPushButton("Extract Subtitles")
        b_ext.clicked.connect(self._run_sub_extract)
        r_ext.addWidget(b_ext)
        r_ext.addStretch()
        gs.addLayout(r_ext)

        self._sub_file = FilePickerRow("Subtitle File:", is_dir=False, file_filter="Subtitles (*.srt *.ass *.ssa *.vtt)")
        gs.addWidget(self._sub_file)

        r_add = QHBoxLayout()
        self._sub_burn = QCheckBox("Burn subtitles permanently into video (hardcode)")
        r_add.addWidget(self._sub_burn)
        b_add_sub = QPushButton("Add Subtitles to Video")
        b_add_sub.setObjectName("PrimaryBtn")
        b_add_sub.clicked.connect(self._run_sub_add)
        r_add.addWidget(b_add_sub)
        self._sub_conv_fmt = QComboBox()
        self._sub_conv_fmt.addItems(["srt", "ass", "vtt"])
        r_add.addWidget(self._sub_conv_fmt)
        b_conv_sub = QPushButton("Convert Subtitle File")
        b_conv_sub.clicked.connect(self._run_sub_conv)
        r_add.addWidget(b_conv_sub)
        gs.addLayout(r_add)
        lay.addWidget(g_sub)

        # Watermark Group
        g_wm = QGroupBox("Video Watermark Tool")
        gw = QFormLayout(g_wm)
        self._wm_text = QLineEdit()
        self._wm_text.setPlaceholderText("Optional watermark text (e.g., © OmniTool Studio)")
        gw.addRow("Text Watermark:", self._wm_text)

        self._wm_img = FilePickerRow("Or Image Logo:", is_dir=False, file_filter="Images (*.png *.jpg *.webp)")
        gw.addRow("Image Overlay:", self._wm_img)

        self._wm_pos = QComboBox()
        self._wm_pos.addItems(["bottom-right", "bottom-left", "top-right", "top-left", "center"])
        gw.addRow("Position:", self._wm_pos)

        self._wm_opacity = QDoubleSpinBox()
        self._wm_opacity.setRange(0.1, 1.0)
        self._wm_opacity.setSingleStep(0.1)
        self._wm_opacity.setValue(0.75)
        gw.addRow("Opacity:", self._wm_opacity)

        self._wm_size = QSpinBox()
        self._wm_size.setRange(12, 512)
        self._wm_size.setValue(32)
        gw.addRow("Text Font Size / Img Scale:", self._wm_size)

        b_wm = QPushButton("Apply Watermark to Video")
        b_wm.setObjectName("PrimaryBtn")
        b_wm.clicked.connect(self._run_wm)
        gw.addRow("", b_wm)
        lay.addWidget(g_wm)

        lay.addStretch()
        scroll.setWidget(w)
        return scroll

    def _run_sub_extract(self):
        if not self._sw_video:
            ToastBus.notify("Select a video file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._sw_video)
            fmt = self._sub_ext_fmt.currentText()
            out_p = resolve_safe_output(in_p, self._sw_outdir.path(), f"{in_p.stem}.{fmt}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Extract Subtitles: {in_p.name}", "Subtitle Extractor", str(in_p), str(out_p),
                lambda ctx: video_engine.extract_subtitles(str(in_p), str(out_p)),
            )
            ToastBus.notify("Queued subtitle extraction.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_sub_add(self):
        if not self._sw_video or not self._sub_file.path():
            ToastBus.notify("Select both a video and a subtitle file.", "warning")
            return
        try:
            in_p = validate_input_file(self._sw_video)
            sub_p = validate_input_file(self._sub_file.path())
            burn = self._sub_burn.isChecked()
            out_p = resolve_safe_output(in_p, self._sw_outdir.path(), f"{in_p.stem}_subbed{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Add Subtitles: {in_p.name}", "Subtitle Muxer", str(in_p), str(out_p),
                lambda ctx: video_engine.add_subtitles_to_video(str(in_p), str(sub_p), str(out_p), burn, ctx),
            )
            ToastBus.notify("Queued subtitle merge.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_sub_conv(self):
        if not self._sub_file.path():
            ToastBus.notify("Select a subtitle file first.", "warning")
            return
        try:
            sub_p = validate_input_file(self._sub_file.path())
            fmt = self._sub_conv_fmt.currentText()
            out_p = resolve_safe_output(sub_p, self._sw_outdir.path(), f"{sub_p.stem}.{fmt}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Convert Subtitle: {sub_p.name}", "Subtitle Converter", str(sub_p), str(out_p),
                lambda ctx: video_engine.convert_subtitle(str(sub_p), str(out_p)),
            )
            ToastBus.notify("Queued subtitle conversion.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_wm(self):
        if not self._sw_video:
            ToastBus.notify("Select a video file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._sw_video)
            txt = self._wm_text.text()
            img = self._wm_img.path()
            pos = self._wm_pos.currentText()
            op = self._wm_opacity.value()
            sz = self._wm_size.value()
            out_p = resolve_safe_output(in_p, self._sw_outdir.path(), f"{in_p.stem}_watermarked{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Watermark Video: {in_p.name}", "Video Watermark", str(in_p), str(out_p),
                lambda ctx: video_engine.watermark_video(str(in_p), str(out_p), txt, img, pos, op, sz, max(64, sz * 3), ctx),
            )
            ToastBus.notify("Queued video watermark job.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 8: Metadata Viewer ----
    def _build_meta_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        drop = DropZone("Drop a video file to inspect detailed codec, stream & container metadata", SUPPORTED_VIDEO)
        drop.files_dropped.connect(self._show_video_meta)
        lay.addWidget(drop)

        self._vmeta_text = QTextEdit()
        self._vmeta_text.setReadOnly(True)
        lay.addWidget(self._vmeta_text, 1)
        return w

    def _show_video_meta(self, paths: List[str]):
        try:
            info = probe_media(paths[0])
            lines = [
                f"File: {info.path}",
                f"Size: {humanize.naturalsize(info.size_bytes, binary=True)} ({info.size_bytes:,} bytes)",
                f"Container Format: {info.format_name}",
                f"Duration: {info.duration:.2f} s",
                f"Overall Bitrate: {info.bit_rate // 1000} kbps",
                "",
                f"--- Video Streams ({len(info.video_streams)}) ---",
            ]
            for i, vs in enumerate(info.video_streams):
                lines.append(
                    f"  Stream #{i}: codec={vs.get('codec_name')} ({vs.get('profile', '')}), "
                    f"{vs.get('width')}x{vs.get('height')}, fps={vs.get('avg_frame_rate')}, "
                    f"pix_fmt={vs.get('pix_fmt')}, bitrate={int(vs.get('bit_rate') or 0) // 1000} kbps"
                )
            lines.append("")
            lines.append(f"--- Audio Streams ({len(info.audio_streams)}) ---")
            for i, aus in enumerate(info.audio_streams):
                lines.append(
                    f"  Stream #{i}: codec={aus.get('codec_name')}, {aus.get('sample_rate')} Hz, "
                    f"{aus.get('channels')} ch, lang={aus.get('tags', {}).get('language', 'und')}, "
                    f"bitrate={int(aus.get('bit_rate') or 0) // 1000} kbps"
                )
            lines.append("")
            lines.append(f"--- Subtitle Streams ({len(info.subtitle_streams)}) ---")
            for i, ss in enumerate(info.subtitle_streams):
                lines.append(
                    f"  Stream #{i}: codec={ss.get('codec_name')}, lang={ss.get('tags', {}).get('language', 'und')}"
                )
            self._vmeta_text.setPlainText("\n".join(lines))
        except Exception as exc:
            ToastBus.notify(str(exc), "error")
