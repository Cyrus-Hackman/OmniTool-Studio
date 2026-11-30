"""Centralized Processing Queue View."""

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from src.core.queue_manager import JobStatus, ProcessingQueue
from src.ui.widgets.common import SectionHeader


class QueueView(QWidget):
    """Live Processing Queue manager with pause, resume, cancel, retry, and speed/ETA columns."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = ProcessingQueue.instance()
        self._build_ui()

        # Connect to QObject @Slot methods with QueuedConnection so worker-thread signals
        # always update QTableWidget on the GUI thread.
        self._queue.job_added.connect(self._on_job_event, Qt.QueuedConnection)
        self._queue.job_updated.connect(self._on_job_event, Qt.QueuedConnection)
        self._queue.queue_changed.connect(self.refresh, Qt.QueuedConnection)
        self.refresh()

    @Slot(str)
    def _on_job_event(self, _job_id: str):
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        root.addWidget(SectionHeader(
            "Processing Queue",
            "Monitor active and queued jobs, pause/resume FFmpeg workers, cancel running tasks, or retry failed jobs.",
        ))

        bar = QHBoxLayout()
        self._lbl_stats = QLabel("Queue idle")
        self._lbl_stats.setStyleSheet("color: #94A3B8; font-weight: 600;")
        bar.addWidget(self._lbl_stats)
        bar.addStretch()
        b_clear = QPushButton("Clear Finished Jobs")
        b_clear.clicked.connect(self._queue.clear_finished)
        bar.addWidget(b_clear)
        root.addLayout(bar)

        self._table = QTableWidget(0, 7)
        self._table.setHorizontalHeaderLabels([
            "Job", "Status", "Progress", "Speed", "ETA", "Output / Details", "Actions"
        ])
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(5, QHeaderView.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        root.addWidget(self._table, 1)

    def refresh(self):
        jobs = self._queue.jobs()
        st = self._queue.stats()
        self._lbl_stats.setText(
            f"Total: {st['total']} | Running: {st['running']} | Queued: {st['queued']} | "
            f"Completed: {st['completed']} | Failed: {st['failed']}"
        )

        self._table.setRowCount(len(jobs))
        for r, job in enumerate(jobs):
            self._table.setRowHeight(r, 42)
            self._table.setItem(r, 0, QTableWidgetItem(f"{job.title}\n({job.tool_name})"))
            self._table.setItem(r, 1, QTableWidgetItem(job.status.value))

            pbar = QProgressBar()
            pbar.setRange(0, 100)
            pbar.setValue(int(job.progress))
            pbar.setFormat(f"{job.progress:.1f}%")
            self._table.setCellWidget(r, 2, pbar)

            self._table.setItem(r, 3, QTableWidgetItem(job.speed))
            self._table.setItem(r, 4, QTableWidgetItem(job.eta))
            info_txt = job.error if job.status == JobStatus.FAILED else (job.details or job.output_path)
            self._table.setItem(r, 5, QTableWidgetItem(info_txt))

            act_w = QWidget()
            al = QHBoxLayout(act_w)
            al.setContentsMargins(4, 2, 4, 2)
            al.setSpacing(4)
            if job.status == JobStatus.RUNNING:
                bp = QPushButton("Pause")
                bp.clicked.connect(lambda _=False, jid=job.id: self._queue.pause_job(jid))
                bc = QPushButton("Cancel")
                bc.clicked.connect(lambda _=False, jid=job.id: self._queue.cancel_job(jid))
                al.addWidget(bp)
                al.addWidget(bc)
            elif job.status == JobStatus.PAUSED:
                br = QPushButton("Resume")
                br.clicked.connect(lambda _=False, jid=job.id: self._queue.resume_job(jid))
                bc = QPushButton("Cancel")
                bc.clicked.connect(lambda _=False, jid=job.id: self._queue.cancel_job(jid))
                al.addWidget(br)
                al.addWidget(bc)
            elif job.status == JobStatus.QUEUED:
                bc = QPushButton("Cancel")
                bc.clicked.connect(lambda _=False, jid=job.id: self._queue.cancel_job(jid))
                al.addWidget(bc)
            elif job.status in (JobStatus.FAILED, JobStatus.CANCELLED):
                bret = QPushButton("Retry")
                bret.clicked.connect(lambda _=False, jid=job.id: self._queue.retry_job(jid))
                al.addWidget(bret)
            self._table.setCellWidget(r, 6, act_w)
