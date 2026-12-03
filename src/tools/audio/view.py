"""Audio Tools view with visual waveform cutter/trimmer, compressor, converter, merger, extractor, normalizer/effects, metadata editor, and recorder."""

import threading
from pathlib import Path
from typing import List, Optional

import humanize
from PySide6.QtCore import Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QProgressBar, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from src.core.constants import AUDIO_BITRATES, AUDIO_FORMATS, AUDIO_SAMPLE_RATES, SUPPORTED_AUDIO, SUPPORTED_VIDEO
from src.core.ffmpeg_runner import probe_media
from src.core.file_safety import check_disk_space, resolve_safe_output, validate_input_file
from src.core.queue_manager import ProcessingQueue
from src.core.settings import Settings
from src.tools.audio import engine as audio_engine
from src.ui.widgets.common import DropZone, FilePickerRow, SectionHeader
from src.ui.widgets.toast import ToastBus


class WaveformWidget(QWidget):
    """Interactive waveform display with start/end selection range."""

    selection_changed = Signal(float, float)  # start_sec, end_sec

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(130)
        self._peaks: List[float] = []
        self._duration: float = 0.0
        self._start_sec: float = 0.0
        self._end_sec: float = 0.0
        self._playhead_sec: float = 0.0
        self._dragging: Optional[str] = None

    def set_data(self, peaks: List[float], duration: float):
        self._peaks = peaks
        self._duration = max(0.0, duration)
        self._start_sec = 0.0
        self._end_sec = self._duration
        self._playhead_sec = 0.0
        self.update()

    def set_selection(self, start_sec: float, end_sec: float):
        self._start_sec = max(0.0, min(start_sec, self._duration))
        self._end_sec = max(self._start_sec, min(end_sec, self._duration))
        self.update()

    def set_playhead(self, sec: float):
        self._playhead_sec = sec
        self.update()

    def _x_to_sec(self, x: float) -> float:
        if self.width() <= 0 or self._duration <= 0:
            return 0.0
        return max(0.0, min(self._duration, (x / self.width()) * self._duration))

    def _sec_to_x(self, sec: float) -> float:
        if self._duration <= 0:
            return 0.0
        return (sec / self._duration) * self.width()

    def mousePressEvent(self, event):
        if self._duration <= 0:
            return
        x = event.position().x()
        sx = self._sec_to_x(self._start_sec)
        ex = self._sec_to_x(self._end_sec)
        if abs(x - sx) < 12:
            self._dragging = "start"
        elif abs(x - ex) < 12:
            self._dragging = "end"
        else:
            self._dragging = "start" if abs(x - sx) < abs(x - ex) else "end"
            self._update_drag(x)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._update_drag(event.position().x())

    def mouseReleaseEvent(self, event):
        self._dragging = None

    def _update_drag(self, x: float):
        sec = self._x_to_sec(x)
        if self._dragging == "start":
            self._start_sec = min(sec, max(0.0, self._end_sec - 0.05))
        elif self._dragging == "end":
            self._end_sec = max(sec, min(self._duration, self._start_sec + 0.05))
        self.selection_changed.emit(self._start_sec, self._end_sec)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        p.fillRect(0, 0, w, h, QColor("#121620"))
        if not self._peaks or self._duration <= 0:
            p.setPen(QColor("#64748B"))
            p.drawText(self.rect(), Qt.AlignCenter, "Load an audio file to inspect its waveform")
            return

        sx = self._sec_to_x(self._start_sec)
        ex = self._sec_to_x(self._end_sec)
        p.fillRect(int(sx), 0, max(1, int(ex - sx)), h, QColor(79, 142, 247, 45))

        mid_y = h / 2.0
        n = len(self._peaks)
        bar_w = max(1.0, w / n)
        for i, amp in enumerate(self._peaks):
            x = i * bar_w
            in_sel = sx <= x <= ex
            p.setPen(QPen(QColor("#4F8EF7" if in_sel else "#475569"), max(1.0, bar_w * 0.7)))
            bar_h = max(2.0, amp * (h - 16))
            p.drawLine(int(x), int(mid_y - bar_h / 2), int(x), int(mid_y + bar_h / 2))

        # Selection handles
        p.setPen(QPen(QColor("#22C55E"), 2))
        p.drawLine(int(sx), 0, int(sx), h)
        p.setPen(QPen(QColor("#EF4444"), 2))
        p.drawLine(int(ex), 0, int(ex), h)

        # Playhead
        if 0 < self._playhead_sec <= self._duration:
            px = self._sec_to_x(self._playhead_sec)
            p.setPen(QPen(QColor("#F59E0B"), 2))
            p.drawLine(int(px), 0, int(px), h)


class AudioToolsView(QWidget):
    """Complete Audio Tools Suite."""

    _waveform_loaded = Signal(list, float, str)  # peaks, duration, path
    _waveform_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._recorder = audio_engine.MicrophoneRecorder()
        self._player = QMediaPlayer(self)
        self._audio_out = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_out)
        self._preview_end_ms: Optional[int] = None

        self._waveform_loaded.connect(self._on_waveform_ready, Qt.QueuedConnection)
        self._waveform_failed.connect(self._on_waveform_failed, Qt.QueuedConnection)
        self._player.positionChanged.connect(self._on_player_pos)

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        root.addWidget(SectionHeader(
            "Audio Tools",
            "Cut, trim, compress, convert, merge, normalize, edit tags, and record audio locally with FFmpeg & Mutagen.",
        ))

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_cutter_tab(), "Cut & Trim")
        self.tabs.addTab(self._build_compress_tab(), "Compress")
        self.tabs.addTab(self._build_convert_tab(), "Convert")
        self.tabs.addTab(self._build_merge_tab(), "Merge")
        self.tabs.addTab(self._build_extract_tab(), "Extract from Video")
        self.tabs.addTab(self._build_effects_tab(), "Normalize / Speed / Silence")
        self.tabs.addTab(self._build_metadata_tab(), "Metadata Editor")
        self.tabs.addTab(self._build_recorder_tab(), "Recorder")
        root.addWidget(self.tabs, 1)

    def select_tab(self, index: int):
        if 0 <= index < self.tabs.count():
            self.tabs.setCurrentIndex(index)

    # ---- Tab 1: Cutter / Trimmer ----
    def _build_cutter_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._cut_path = ""
        self._cut_drop = DropZone("Drop an audio file to cut or trim", SUPPORTED_AUDIO)
        self._cut_drop.files_dropped.connect(self._load_cut_file)
        lay.addWidget(self._cut_drop)

        self._waveform = WaveformWidget()
        self._waveform.selection_changed.connect(self._on_waveform_sel)
        lay.addWidget(self._waveform)

        ctrl_row = QHBoxLayout()
        ctrl_row.addWidget(QLabel("Start (s):"))
        self._cut_start = QDoubleSpinBox()
        self._cut_start.setDecimals(3)
        self._cut_start.setRange(0, 86400)
        self._cut_start.setSingleStep(0.1)
        self._cut_start.valueChanged.connect(self._sync_spin_to_wave)
        ctrl_row.addWidget(self._cut_start)

        ctrl_row.addWidget(QLabel("End (s):"))
        self._cut_end = QDoubleSpinBox()
        self._cut_end.setDecimals(3)
        self._cut_end.setRange(0, 86400)
        self._cut_end.setSingleStep(0.1)
        self._cut_end.valueChanged.connect(self._sync_spin_to_wave)
        ctrl_row.addWidget(self._cut_end)

        self._btn_preview = QPushButton("▶ Preview Selection")
        self._btn_preview.clicked.connect(self._toggle_preview)
        ctrl_row.addWidget(self._btn_preview)

        self._cut_mode = QComboBox()
        self._cut_mode.addItems(["Keep Selected Section (Cut)", "Remove Selected Section (Trim Middle)"])
        ctrl_row.addWidget(self._cut_mode)

        self._cut_fmt = QComboBox()
        self._cut_fmt.addItems(["Same as Input"] + AUDIO_FORMATS)
        ctrl_row.addWidget(self._cut_fmt)
        lay.addLayout(ctrl_row)

        self._cut_copy = QCheckBox("Fast stream copy when keeping section in same format (may snap to keyframes)")
        lay.addWidget(self._cut_copy)

        self._cut_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._cut_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_run = QPushButton("Process Cut / Trim")
        btn_run.setObjectName("PrimaryBtn")
        btn_run.clicked.connect(self._run_cut)
        btn_row.addWidget(btn_run)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _load_cut_file(self, paths: List[str]):
        p = paths[0]
        self._cut_path = p
        self._cut_drop.set_text(f"Loaded: {Path(p).name} (analyzing waveform…)")
        self._player.stop()

        def _worker():
            try:
                info = probe_media(p)
                peaks = audio_engine.compute_waveform_peaks(p)
                self._waveform_loaded.emit(peaks, info.duration, p)
            except Exception as exc:
                self._waveform_failed.emit(str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(list, float, str)
    def _on_waveform_ready(self, peaks: list, duration: float, path: str):
        self._cut_drop.set_text(f"Loaded: {Path(path).name} ({duration:.2f}s)")
        self._waveform.set_data(peaks, duration)
        self._cut_start.blockSignals(True)
        self._cut_end.blockSignals(True)
        self._cut_start.setMaximum(duration)
        self._cut_end.setMaximum(duration)
        self._cut_start.setValue(0.0)
        self._cut_end.setValue(duration)
        self._cut_start.blockSignals(False)
        self._cut_end.blockSignals(False)

    @Slot(str)
    def _on_waveform_failed(self, err: str):
        self._cut_drop.set_text("Drop an audio file to cut or trim")
        ToastBus.notify(err, "error")

    def _on_waveform_sel(self, s: float, e: float):
        self._cut_start.blockSignals(True)
        self._cut_end.blockSignals(True)
        self._cut_start.setValue(s)
        self._cut_end.setValue(e)
        self._cut_start.blockSignals(False)
        self._cut_end.blockSignals(False)

    def _sync_spin_to_wave(self):
        self._waveform.set_selection(self._cut_start.value(), self._cut_end.value())

    def _toggle_preview(self):
        if not self._cut_path:
            ToastBus.notify("Load an audio file first.", "warning")
            return
        if self._player.playbackState() == QMediaPlayer.PlayingState:
            self._player.stop()
            self._btn_preview.setText("▶ Preview Selection")
            return
        self._player.setSource(QUrl.fromLocalFile(self._cut_path))
        start_ms = int(self._cut_start.value() * 1000)
        self._preview_end_ms = int(self._cut_end.value() * 1000)
        self._player.setPosition(start_ms)
        self._player.play()
        self._btn_preview.setText("⏹ Stop Preview")

    def _on_player_pos(self, pos_ms: int):
        self._waveform.set_playhead(pos_ms / 1000.0)
        if self._preview_end_ms and pos_ms >= self._preview_end_ms:
            self._player.stop()
            self._btn_preview.setText("▶ Preview Selection")

    def _run_cut(self):
        if not self._cut_path:
            ToastBus.notify("Please select an audio file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._cut_path)
            s, e = self._cut_start.value(), self._cut_end.value()
            if e <= s:
                raise ValueError("End time must be greater than start time.")
            fmt_choice = self._cut_fmt.currentText()
            ext = in_p.suffix.lstrip(".") if fmt_choice == "Same as Input" else fmt_choice
            keep_mode = self._cut_mode.currentIndex() == 0
            suffix_tag = "cut" if keep_mode else "trimmed"
            out_p = resolve_safe_output(
                in_p, self._cut_outdir.path(), f"{in_p.stem}_{suffix_tag}.{ext}",
                active_outputs=self._queue.active_output_paths(),
            )
            ok, free = check_disk_space(out_p.parent)
            if not ok:
                raise RuntimeError(f"Insufficient disk space ({humanize.naturalsize(free)} free).")

            if keep_mode:
                copy_flag = self._cut_copy.isChecked()
                self._queue.enqueue(
                    f"Cut Audio: {in_p.name}", "Audio Cutter", str(in_p), str(out_p),
                    lambda ctx: audio_engine.cut_audio(str(in_p), str(out_p), s, e, ext, copy_flag, ctx),
                )
            else:
                self._queue.enqueue(
                    f"Trim Audio: {in_p.name}", "Audio Trimmer", str(in_p), str(out_p),
                    lambda ctx: audio_engine.trim_remove_middle_audio(str(in_p), str(out_p), s, e, ctx),
                )
            ToastBus.notify("Added audio job to Processing Queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 2: Compressor ----
    def _build_compress_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._comp_path = ""
        self._comp_drop = DropZone("Drop an audio file to compress", SUPPORTED_AUDIO)
        self._comp_drop.files_dropped.connect(self._on_comp_drop)
        lay.addWidget(self._comp_drop)

        self._comp_info = QLabel("Original file info: —")
        self._comp_info.setStyleSheet("color: #94A3B8;")
        lay.addWidget(self._comp_info)

        form = QFormLayout()
        self._comp_preset = QComboBox()
        self._comp_preset.addItems(["Balanced (128 kbps MP3)", "High Quality (192 kbps MP3)", "Small File (64 kbps Opus)", "Voice / Podcast (48 kbps Mono)", "Custom"])
        self._comp_preset.currentIndexChanged.connect(self._apply_comp_preset)
        form.addRow("Preset:", self._comp_preset)

        self._comp_fmt = QComboBox()
        self._comp_fmt.addItems(["mp3", "opus", "aac", "m4a", "ogg"])
        form.addRow("Format:", self._comp_fmt)

        self._comp_br = QComboBox()
        self._comp_br.addItems(AUDIO_BITRATES)
        self._comp_br.setCurrentText("128k")
        self._comp_br.currentTextChanged.connect(self._update_comp_est)
        form.addRow("Bitrate:", self._comp_br)

        self._comp_sr = QComboBox()
        self._comp_sr.addItem("Original", None)
        for sr in AUDIO_SAMPLE_RATES:
            self._comp_sr.addItem(f"{sr} Hz", sr)
        form.addRow("Sample Rate:", self._comp_sr)

        self._comp_ch = QComboBox()
        self._comp_ch.addItem("Original", None)
        self._comp_ch.addItem("Stereo (2 ch)", 2)
        self._comp_ch.addItem("Mono (1 ch)", 1)
        form.addRow("Channels:", self._comp_ch)

        lay.addLayout(form)
        self._comp_est = QLabel("Estimated output size: —")
        self._comp_est.setStyleSheet("font-weight: 600; color: #4F8EF7;")
        lay.addWidget(self._comp_est)

        self._comp_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._comp_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn = QPushButton("Compress Audio")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run_compress)
        btn_row.addWidget(btn)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _on_comp_drop(self, paths: List[str]):
        self._comp_path = paths[0]
        p = Path(self._comp_path)
        self._comp_drop.set_text(f"Selected: {p.name}")
        try:
            info = probe_media(p)
            self._comp_duration = info.duration
            self._comp_orig_size = p.stat().st_size
            self._comp_info.setText(
                f"Original: {humanize.naturalsize(self._comp_orig_size, binary=True)} | "
                f"Duration: {info.duration:.1f}s | Bitrate: {info.bit_rate // 1000} kbps"
            )
            self._update_comp_est()
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _apply_comp_preset(self, idx: int):
        presets = {
            0: ("mp3", "128k", None),
            1: ("mp3", "192k", None),
            2: ("opus", "64k", None),
            3: ("opus", "48k", 1),
        }
        if idx in presets:
            fmt, br, ch = presets[idx]
            self._comp_fmt.setCurrentText(fmt)
            self._comp_br.setCurrentText(br)
            if ch == 1:
                self._comp_ch.setCurrentIndex(2)
            else:
                self._comp_ch.setCurrentIndex(0)
        self._update_comp_est()

    def _update_comp_est(self):
        dur = getattr(self, "_comp_duration", 0.0)
        if dur <= 0:
            return
        kbps = int(self._comp_br.currentText().rstrip("k"))
        est_bytes = int((kbps * 1000 / 8) * dur)
        orig = getattr(self, "_comp_orig_size", 0)
        pct = ((orig - est_bytes) / orig * 100.0) if orig > 0 else 0.0
        self._comp_est.setText(
            f"Estimated size: ~{humanize.naturalsize(est_bytes, binary=True)} "
            f"(~{pct:+.1f}% vs original)"
        )

    def _run_compress(self):
        if not self._comp_path:
            ToastBus.notify("Please select an audio file.", "warning")
            return
        try:
            in_p = validate_input_file(self._comp_path)
            fmt = self._comp_fmt.currentText()
            br = self._comp_br.currentText()
            sr = self._comp_sr.currentData()
            ch = self._comp_ch.currentData()
            out_p = resolve_safe_output(
                in_p, self._comp_outdir.path(), f"{in_p.stem}_compressed.{fmt}",
                active_outputs=self._queue.active_output_paths(),
            )
            self._queue.enqueue(
                f"Compress Audio: {in_p.name}", "Audio Compressor", str(in_p), str(out_p),
                lambda ctx: audio_engine.compress_audio(str(in_p), str(out_p), fmt, br, sr, ch, ctx),
            )
            ToastBus.notify("Added audio compression job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 3: Batch Converter ----
    def _build_convert_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self._conv_files: List[str] = []
        drop = DropZone("Drop one or more audio files for batch conversion", SUPPORTED_AUDIO, multiple=True)
        drop.files_dropped.connect(self._add_conv_files)
        lay.addWidget(drop)

        self._conv_list = QListWidget()
        self._conv_list.setMaximumHeight(140)
        lay.addWidget(self._conv_list)

        row = QHBoxLayout()
        btn_clr = QPushButton("Clear List")
        btn_clr.clicked.connect(lambda: (self._conv_files.clear(), self._conv_list.clear()))
        row.addWidget(btn_clr)
        row.addWidget(QLabel("Target Format:"))
        self._conv_fmt = QComboBox()
        self._conv_fmt.addItems(AUDIO_FORMATS)
        row.addWidget(self._conv_fmt)
        row.addWidget(QLabel("Bitrate:"))
        self._conv_br = QComboBox()
        self._conv_br.addItems(AUDIO_BITRATES)
        self._conv_br.setCurrentText("192k")
        row.addWidget(self._conv_br)
        row.addStretch()
        lay.addLayout(row)

        self._conv_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._conv_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn = QPushButton("Convert All")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run_convert)
        btn_row.addWidget(btn)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _add_conv_files(self, paths: List[str]):
        for p in paths:
            if p not in self._conv_files:
                self._conv_files.append(p)
                self._conv_list.addItem(p)

    def _run_convert(self):
        if not self._conv_files:
            ToastBus.notify("Add at least one audio file.", "warning")
            return
        fmt = self._conv_fmt.currentText()
        br = self._conv_br.currentText()
        out_dir = self._conv_outdir.path()
        queued = 0
        for p_str in self._conv_files:
            try:
                in_p = validate_input_file(p_str)
                out_p = resolve_safe_output(
                    in_p, out_dir, f"{in_p.stem}.{fmt}",
                    active_outputs=self._queue.active_output_paths(),
                )
                self._queue.enqueue(
                    f"Convert {in_p.name} → {fmt.upper()}", "Audio Converter", str(in_p), str(out_p),
                    lambda ctx, ip=str(in_p), op=str(out_p): audio_engine.convert_audio(ip, op, fmt, br, ctx=ctx),
                )
                queued += 1
            except Exception as exc:
                ToastBus.notify(f"{Path(p_str).name}: {exc}", "error")
        if queued:
            ToastBus.notify(f"Queued {queued} audio conversion job(s).", "success")

    # ---- Tab 4: Merger ----
    def _build_merge_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        drop = DropZone("Drop multiple audio files to merge", SUPPORTED_AUDIO, multiple=True)
        drop.files_dropped.connect(self._add_merge_files)
        lay.addWidget(drop)

        self._merge_list = QListWidget()
        lay.addWidget(self._merge_list, 1)

        ord_row = QHBoxLayout()
        for label, fn in [("Move Up", self._merge_up), ("Move Down", self._merge_down), ("Remove Selected", self._merge_remove), ("Clear", self._merge_list.clear)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            ord_row.addWidget(b)
        ord_row.addStretch()
        lay.addLayout(ord_row)

        opts = QHBoxLayout()
        opts.addWidget(QLabel("Silence between tracks (s):"))
        self._merge_silence = QDoubleSpinBox()
        self._merge_silence.setRange(0.0, 30.0)
        self._merge_silence.setSingleStep(0.5)
        opts.addWidget(self._merge_silence)

        opts.addWidget(QLabel("Output Format:"))
        self._merge_fmt = QComboBox()
        self._merge_fmt.addItems(AUDIO_FORMATS)
        opts.addWidget(self._merge_fmt)

        opts.addWidget(QLabel("Output Name:"))
        self._merge_name = QLineEdit("merged_audio")
        opts.addWidget(self._merge_name)
        lay.addLayout(opts)

        self._merge_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._merge_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn = QPushButton("Merge Tracks")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run_merge)
        btn_row.addWidget(btn)
        lay.addLayout(btn_row)
        return w

    def _add_merge_files(self, paths: List[str]):
        for p in paths:
            self._merge_list.addItem(p)

    def _merge_up(self):
        row = self._merge_list.currentRow()
        if row > 0:
            item = self._merge_list.takeItem(row)
            self._merge_list.insertItem(row - 1, item)
            self._merge_list.setCurrentRow(row - 1)

    def _merge_down(self):
        row = self._merge_list.currentRow()
        if 0 <= row < self._merge_list.count() - 1:
            item = self._merge_list.takeItem(row)
            self._merge_list.insertItem(row + 1, item)
            self._merge_list.setCurrentRow(row + 1)

    def _merge_remove(self):
        row = self._merge_list.currentRow()
        if row >= 0:
            self._merge_list.takeItem(row)

    def _run_merge(self):
        files = [self._merge_list.item(i).text() for i in range(self._merge_list.count())]
        if len(files) < 2:
            ToastBus.notify("Add at least 2 tracks to merge.", "warning")
            return
        try:
            fmt = self._merge_fmt.currentText()
            raw_name = self._merge_name.text().strip() or "merged_audio"
            if raw_name.lower().endswith(f".{fmt.lower()}"):
                raw_name = raw_name[:-(len(fmt) + 1)]
            name = f"{raw_name}.{fmt}"
            out_p = resolve_safe_output(
                files[0], self._merge_outdir.path(), name,
                active_outputs=self._queue.active_output_paths(),
            )
            sil = self._merge_silence.value()
            self._queue.enqueue(
                f"Merge {len(files)} Audio Tracks", "Audio Merger", files[0], str(out_p),
                lambda ctx: audio_engine.merge_audio(files, str(out_p), sil, fmt, ctx=ctx),
            )
            ToastBus.notify("Added audio merge job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 5: Extractor ----
    def _build_extract_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._ext_video = ""
        self._ext_drop = DropZone("Drop a video file to extract its audio track", SUPPORTED_VIDEO)
        self._ext_drop.files_dropped.connect(self._on_ext_drop)
        lay.addWidget(self._ext_drop)

        self._ext_info = QLabel("Audio stream info: —")
        self._ext_info.setStyleSheet("color: #94A3B8;")
        lay.addWidget(self._ext_info)

        self._ext_preserve = QCheckBox("Preserve original audio stream without re-encoding (stream copy)")
        self._ext_preserve.setChecked(True)
        self._ext_preserve.toggled.connect(lambda c: self._ext_fmt.setEnabled(not c))
        lay.addWidget(self._ext_preserve)

        row = QHBoxLayout()
        row.addWidget(QLabel("Convert to Format:"))
        self._ext_fmt = QComboBox()
        self._ext_fmt.addItems(AUDIO_FORMATS)
        self._ext_fmt.setEnabled(False)
        row.addWidget(self._ext_fmt)
        row.addStretch()
        lay.addLayout(row)

        self._ext_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._ext_outdir)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn = QPushButton("Extract Audio")
        btn.setObjectName("PrimaryBtn")
        btn.clicked.connect(self._run_extract)
        btn_row.addWidget(btn)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _on_ext_drop(self, paths: List[str]):
        self._ext_video = paths[0]
        p = Path(self._ext_video)
        self._ext_drop.set_text(f"Video: {p.name}")
        try:
            info = probe_media(p)
            if not info.audio_streams:
                self._ext_info.setText("No audio stream found in this video.")
                self._ext_orig_codec = None
            else:
                a = info.audio_streams[0]
                codec = a.get("codec_name", "unknown")
                self._ext_orig_codec = codec
                self._ext_info.setText(f"Detected audio: {codec.upper()} | {a.get('sample_rate', '?')} Hz | {a.get('channels', '?')} ch")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_extract(self):
        if not self._ext_video:
            ToastBus.notify("Select a video file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._ext_video)
            preserve = self._ext_preserve.isChecked()
            codec_ext_map = {"aac": "m4a", "mp3": "mp3", "opus": "opus", "vorbis": "ogg", "flac": "flac", "pcm_s16le": "wav", "ac3": "ac3"}
            if preserve:
                codec = getattr(self, "_ext_orig_codec", "m4a") or "m4a"
                ext = codec_ext_map.get(codec, "mka")
            else:
                ext = self._ext_fmt.currentText()
            out_p = resolve_safe_output(
                in_p, self._ext_outdir.path(), f"{in_p.stem}_audio.{ext}",
                active_outputs=self._queue.active_output_paths(),
            )
            self._queue.enqueue(
                f"Extract Audio: {in_p.name}", "Audio Extractor", str(in_p), str(out_p),
                lambda ctx: audio_engine.extract_audio_from_video(str(in_p), str(out_p), preserve, ext, ctx=ctx),
            )
            ToastBus.notify("Added audio extraction job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 6: Normalize / Speed / Silence ----
    def _build_effects_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._fx_path = ""
        self._fx_drop = DropZone("Drop an audio file for normalization, speed change, or silence removal", SUPPORTED_AUDIO)
        self._fx_drop.files_dropped.connect(lambda ps: (setattr(self, "_fx_path", ps[0]), self._fx_drop.set_text(f"Selected: {Path(ps[0]).name}")))
        lay.addWidget(self._fx_drop)

        self._fx_outdir = FilePickerRow("Output Folder:", is_dir=True)
        lay.addWidget(self._fx_outdir)

        # Normalizer group
        g_norm = QGroupBox("Loudness Normalizer")
        gn_lay = QHBoxLayout(g_norm)
        self._norm_mode = QComboBox()
        self._norm_mode.addItems(["LUFS Loudness (EBU R128)", "Peak Normalization"])
        gn_lay.addWidget(self._norm_mode)
        gn_lay.addWidget(QLabel("Target LUFS:"))
        self._norm_lufs = QDoubleSpinBox()
        self._norm_lufs.setRange(-36.0, -5.0)
        self._norm_lufs.setValue(-16.0)
        gn_lay.addWidget(self._norm_lufs)
        gn_lay.addWidget(QLabel("Peak (dBTP):"))
        self._norm_peak = QDoubleSpinBox()
        self._norm_peak.setRange(-10.0, 0.0)
        self._norm_peak.setValue(-1.0)
        gn_lay.addWidget(self._norm_peak)
        b_norm = QPushButton("Normalize")
        b_norm.setObjectName("PrimaryBtn")
        b_norm.clicked.connect(self._run_normalize)
        gn_lay.addWidget(b_norm)
        lay.addWidget(g_norm)

        # Speed Changer group
        g_spd = QGroupBox("Audio Speed Changer")
        gs_lay = QHBoxLayout(g_spd)
        gs_lay.addWidget(QLabel("Speed Factor:"))
        self._spd_val = QDoubleSpinBox()
        self._spd_val.setRange(0.25, 4.0)
        self._spd_val.setSingleStep(0.1)
        self._spd_val.setValue(1.25)
        gs_lay.addWidget(self._spd_val)
        self._spd_pitch = QCheckBox("Preserve Pitch")
        self._spd_pitch.setChecked(True)
        gs_lay.addWidget(self._spd_pitch)
        gs_lay.addStretch()
        b_spd = QPushButton("Change Speed")
        b_spd.setObjectName("PrimaryBtn")
        b_spd.clicked.connect(self._run_speed)
        gs_lay.addWidget(b_spd)
        lay.addWidget(g_spd)

        # Silence Remover group
        g_sil = QGroupBox("Silence Remover")
        gsil_lay = QHBoxLayout(g_sil)
        gsil_lay.addWidget(QLabel("Silence Threshold (dB):"))
        self._sil_db = QDoubleSpinBox()
        self._sil_db.setRange(-80.0, -5.0)
        self._sil_db.setValue(-40.0)
        gsil_lay.addWidget(self._sil_db)
        gsil_lay.addWidget(QLabel("Min Duration (s):"))
        self._sil_dur = QDoubleSpinBox()
        self._sil_dur.setRange(0.1, 10.0)
        self._sil_dur.setSingleStep(0.1)
        self._sil_dur.setValue(0.5)
        gsil_lay.addWidget(self._sil_dur)
        gsil_lay.addStretch()
        b_sil = QPushButton("Remove Silence")
        b_sil.setObjectName("PrimaryBtn")
        b_sil.clicked.connect(self._run_silence)
        gsil_lay.addWidget(b_sil)
        lay.addWidget(g_sil)

        lay.addStretch()
        return w

    def _run_normalize(self):
        if not self._fx_path:
            ToastBus.notify("Select an audio file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._fx_path)
            out_p = resolve_safe_output(in_p, self._fx_outdir.path(), f"{in_p.stem}_normalized{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            mode = "lufs" if self._norm_mode.currentIndex() == 0 else "peak"
            lufs, peak = self._norm_lufs.value(), self._norm_peak.value()
            self._queue.enqueue(
                f"Normalize: {in_p.name}", "Audio Normalizer", str(in_p), str(out_p),
                lambda ctx: audio_engine.normalize_audio(str(in_p), str(out_p), mode, lufs, peak, ctx),
            )
            ToastBus.notify("Added normalization job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_speed(self):
        if not self._fx_path:
            ToastBus.notify("Select an audio file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._fx_path)
            spd = self._spd_val.value()
            keep_pitch = self._spd_pitch.isChecked()
            out_p = resolve_safe_output(in_p, self._fx_outdir.path(), f"{in_p.stem}_{spd:.2f}x{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Speed {spd:.2f}x: {in_p.name}", "Audio Speed Changer", str(in_p), str(out_p),
                lambda ctx: audio_engine.change_audio_speed(str(in_p), str(out_p), spd, keep_pitch, ctx),
            )
            ToastBus.notify("Added speed change job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _run_silence(self):
        if not self._fx_path:
            ToastBus.notify("Select an audio file first.", "warning")
            return
        try:
            in_p = validate_input_file(self._fx_path)
            db = self._sil_db.value()
            dur = self._sil_dur.value()
            out_p = resolve_safe_output(in_p, self._fx_outdir.path(), f"{in_p.stem}_nosilence{in_p.suffix}", active_outputs=self._queue.active_output_paths())
            self._queue.enqueue(
                f"Remove Silence: {in_p.name}", "Audio Silence Remover", str(in_p), str(out_p),
                lambda ctx: audio_engine.remove_silence(str(in_p), str(out_p), db, dur, ctx),
            )
            ToastBus.notify("Added silence removal job to queue.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 7: Metadata Editor ----
    def _build_metadata_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self._meta_path = ""
        self._meta_cover_path: Optional[str] = None
        self._meta_drop = DropZone("Drop an audio file (MP3, FLAC, M4A, OGG) to view & edit metadata", SUPPORTED_AUDIO)
        self._meta_drop.files_dropped.connect(self._load_meta)
        lay.addWidget(self._meta_drop)

        body = QHBoxLayout()
        form = QFormLayout()
        self._m_title = QLineEdit()
        self._m_artist = QLineEdit()
        self._m_album = QLineEdit()
        self._m_year = QLineEdit()
        self._m_genre = QLineEdit()
        self._m_tech = QLabel("Technical info: —")
        self._m_tech.setStyleSheet("color: #94A3B8;")
        form.addRow("Title:", self._m_title)
        form.addRow("Artist:", self._m_artist)
        form.addRow("Album:", self._m_album)
        form.addRow("Year:", self._m_year)
        form.addRow("Genre:", self._m_genre)
        form.addRow("Stream:", self._m_tech)
        body.addLayout(form, 2)

        art_col = QVBoxLayout()
        self._m_cover_lbl = QLabel("No Cover Art")
        self._m_cover_lbl.setFixedSize(160, 160)
        self._m_cover_lbl.setAlignment(Qt.AlignCenter)
        self._m_cover_lbl.setStyleSheet("border: 1px solid #2A3142; border-radius: 8px; background: #121620;")
        btn_art = QPushButton("Choose Cover Image…")
        btn_art.clicked.connect(self._pick_cover_art)
        art_col.addWidget(self._m_cover_lbl)
        art_col.addWidget(btn_art)
        art_col.addStretch()
        body.addLayout(art_col, 1)

        lay.addLayout(body)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_save = QPushButton("Save Metadata Tags")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_meta)
        btn_row.addWidget(btn_save)
        lay.addLayout(btn_row)
        lay.addStretch()
        return w

    def _load_meta(self, paths: List[str]):
        self._meta_path = paths[0]
        self._meta_cover_path = None
        self._meta_drop.set_text(f"Editing: {Path(self._meta_path).name}")
        try:
            m = audio_engine.read_audio_metadata(self._meta_path)
            self._m_title.setText(m.title)
            self._m_artist.setText(m.artist)
            self._m_album.setText(m.album)
            self._m_year.setText(m.year)
            self._m_genre.setText(m.genre)
            self._m_tech.setText(
                f"{m.codec.upper()} | {m.duration:.1f}s | {m.sample_rate} Hz | {m.channels} ch | {m.bitrate // 1000} kbps"
            )
            if m.cover_bytes:
                pix = QPixmap()
                pix.loadFromData(m.cover_bytes)
                self._m_cover_lbl.setPixmap(pix.scaled(160, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            else:
                self._m_cover_lbl.setPixmap(QPixmap())
                self._m_cover_lbl.setText("No Cover Art")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    def _pick_cover_art(self):
        f, _ = QFileDialog.getOpenFileName(self, "Select Cover Image", str(Path.home()), "Images (*.jpg *.jpeg *.png)")
        if f:
            self._meta_cover_path = f
            pix = QPixmap(f)
            self._m_cover_lbl.setPixmap(pix.scaled(160, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _save_meta(self):
        if not self._meta_path:
            ToastBus.notify("Load an audio file first.", "warning")
            return
        try:
            audio_engine.write_audio_metadata(
                self._meta_path,
                self._m_title.text(),
                self._m_artist.text(),
                self._m_album.text(),
                self._m_year.text(),
                self._m_genre.text(),
                self._meta_cover_path,
            )
            Settings().add_history("Audio Metadata Editor", self._meta_path, self._meta_path, "Completed", "Updated audio tags")
            ToastBus.notify("Audio metadata saved successfully.", "success")
        except Exception as exc:
            ToastBus.notify(str(exc), "error")

    # ---- Tab 8: Audio Recorder ----
    def _build_recorder_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        form = QFormLayout()
        self._rec_dev = QComboBox()
        self._refresh_rec_devices()
        dev_row = QHBoxLayout()
        dev_row.addWidget(self._rec_dev, 1)
        btn_ref = QPushButton("Refresh")
        btn_ref.clicked.connect(self._refresh_rec_devices)
        dev_row.addWidget(btn_ref)
        form.addRow("Input Device:", dev_row)

        self._rec_name = QLineEdit("recording")
        form.addRow("Filename:", self._rec_name)
        lay.addLayout(form)

        self._rec_outdir = FilePickerRow("Save To:", is_dir=True)
        lay.addWidget(self._rec_outdir)

        self._rec_timer_lbl = QLabel("00:00.0")
        self._rec_timer_lbl.setAlignment(Qt.AlignCenter)
        self._rec_timer_lbl.setStyleSheet("font-size: 32px; font-weight: 700; color: #4F8EF7;")
        lay.addWidget(self._rec_timer_lbl)

        self._rec_meter = QProgressBar()
        self._rec_meter.setRange(0, 100)
        self._rec_meter.setTextVisible(False)
        lay.addWidget(self._rec_meter)

        btn_row = QHBoxLayout()
        self._btn_rec_start = QPushButton("● Start Recording")
        self._btn_rec_start.setObjectName("PrimaryBtn")
        self._btn_rec_start.clicked.connect(self._start_rec)
        self._btn_rec_stop = QPushButton("■ Stop & Save")
        self._btn_rec_stop.setObjectName("DangerBtn")
        self._btn_rec_stop.setEnabled(False)
        self._btn_rec_stop.clicked.connect(self._stop_rec)
        btn_row.addStretch()
        btn_row.addWidget(self._btn_rec_start)
        btn_row.addWidget(self._btn_rec_stop)
        btn_row.addStretch()
        lay.addLayout(btn_row)
        lay.addStretch()

        self._rec_ui_timer = QTimer(self)
        self._rec_ui_timer.setInterval(80)
        self._rec_ui_timer.timeout.connect(self._update_rec_ui)
        return w

    def _refresh_rec_devices(self):
        self._rec_dev.clear()
        devs = audio_engine.list_input_devices()
        if not devs:
            self._rec_dev.addItem("No input device detected", None)
        else:
            for idx, name in devs:
                self._rec_dev.addItem(f"[{idx}] {name}", idx)

    def _start_rec(self):
        dev = self._rec_dev.currentData()
        if dev is None:
            ToastBus.notify("No microphone input device available.", "error")
            return
        try:
            raw_name = self._rec_name.text().strip() or "recording"
            if raw_name.lower().endswith(".wav"):
                raw_name = raw_name[:-4]
            name = f"{raw_name}.wav"
            out_p = resolve_safe_output(None, self._rec_outdir.path(), name)
            self._rec_out_path = str(out_p)
            self._recorder.start(self._rec_out_path, device_index=dev)
            self._btn_rec_start.setEnabled(False)
            self._btn_rec_stop.setEnabled(True)
            self._rec_ui_timer.start()
        except Exception as exc:
            ToastBus.notify(f"Failed to start recording: {exc}", "error")

    def _stop_rec(self):
        self._rec_ui_timer.stop()
        path = self._recorder.stop()
        self._btn_rec_start.setEnabled(True)
        self._btn_rec_stop.setEnabled(False)
        self._rec_meter.setValue(0)
        if path:
            Settings().add_history("Audio Recorder", "", path, "Completed", f"Saved {Path(path).name}")
            ToastBus.notify(f"Recording saved: {Path(path).name}", "success")

    def _update_rec_ui(self):
        el = self._recorder.elapsed()
        m, s = divmod(el, 60)
        self._rec_timer_lbl.setText(f"{int(m):02d}:{s:04.1f}")
        self._rec_meter.setValue(int(self._recorder.level() * 100))
