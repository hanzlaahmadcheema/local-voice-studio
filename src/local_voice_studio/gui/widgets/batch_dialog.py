"""Batch Transcription Queue manager dialog."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from local_voice_studio.core.converter import SUPPORTED_FORMATS
from local_voice_studio.core.exporter import TranscriptExporter
from local_voice_studio.gui.qt import (
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QThread,
    QVBoxLayout,
    Signal,
)
from local_voice_studio.models.base import ModelRegistry, TranscriptionResult


class BatchWorkerThread(QThread):
    file_started = Signal(int, str)
    file_finished = Signal(int, str, bool, str)
    batch_finished = Signal()

    def __init__(self, file_paths: List[Path], output_dir: Path, model_key: str, language: str, export_format: str):
        super().__init__()
        self.file_paths = file_paths
        self.output_dir = output_dir
        self.model_key = model_key
        self.language = language
        self.export_format = export_format
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        engine = ModelRegistry.create_engine(self.model_key)
        if not engine.is_available() and self.model_key != "mock-engine":
            engine = ModelRegistry.create_engine("mock-engine")

        try:
            engine.load(self.model_key)
        except Exception as e:
            for idx in range(len(self.file_paths)):
                self.file_finished.emit(idx, str(self.file_paths[idx]), False, f"Load error: {e}")
            self.batch_finished.emit()
            return

        try:
            for idx, p in enumerate(self.file_paths):
                if self._is_cancelled:
                    break

                self.file_started.emit(idx, str(p.name))
                try:
                    res: TranscriptionResult = engine.transcribe(
                        audio_path=p,
                        language=None if self.language == "auto" else self.language,
                    )
                    out_base = self.output_dir / p.stem
                    if self.export_format == "all":
                        TranscriptExporter.export_all(res, out_base)
                    else:
                        out_target = out_base.with_suffix(f".{self.export_format}")
                        TranscriptExporter.export(res, out_target, format=self.export_format)

                    self.file_finished.emit(idx, str(p.name), True, "Completed")
                except Exception as err:
                    self.file_finished.emit(idx, str(p.name), False, str(err))

        finally:
            engine.unload()
            self.batch_finished.emit()


class BatchQueueDialog(QDialog):
    """Dialog for queueing and sequentially transcribing multiple audio files."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Batch Audio Transcription Queue - Local Voice Studio")
        self.resize(780, 520)

        self._file_paths: List[Path] = []
        self._worker_thread: Optional[BatchWorkerThread] = None

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # Header bar
        header = QLabel("Queue audio files for automated local batch transcription.")
        header.setProperty("class", "subtext")
        layout.addWidget(header)

        # File List Table
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Filename", "Size", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table)

        # Controls grid: Destination folder, Model, Language, Format
        grid = QGridLayout()
        grid.addWidget(QLabel("Output Directory:"), 0, 0)
        self.out_dir_label = QLabel(os.path.expanduser("~/Documents/LocalVoiceStudio/Transcripts"))
        self.out_dir_label.setStyleSheet("color: #3B82F6; font-weight: 500;")
        grid.addWidget(self.out_dir_label, 0, 1)

        self.browse_dir_btn = QPushButton("Browse...")
        self.browse_dir_btn.clicked.connect(self._on_browse_output_dir)
        grid.addWidget(self.browse_dir_btn, 0, 2)

        grid.addWidget(QLabel("Model:"), 1, 0)
        self.model_combo = QComboBox()
        for m in ModelRegistry.list_models():
            self.model_combo.addItem(f"{m.name} ({m.parameters})", m.key)
        grid.addWidget(self.model_combo, 1, 1, 1, 2)

        grid.addWidget(QLabel("Export Format:"), 2, 0)
        self.format_combo = QComboBox()
        for f in ["txt", "srt", "vtt", "json", "all"]:
            self.format_combo.addItem(f.upper(), f)
        grid.addWidget(self.format_combo, 2, 1, 1, 2)

        layout.addLayout(grid)

        # Overall Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        # Action Buttons
        btn_layout = QHBoxLayout()
        self.add_files_btn = QPushButton("Add Audio Files...")
        self.add_files_btn.clicked.connect(self._on_add_files)
        btn_layout.addWidget(self.add_files_btn)

        self.clear_btn = QPushButton("Clear Queue")
        self.clear_btn.clicked.connect(self._on_clear_queue)
        btn_layout.addWidget(self.clear_btn)

        btn_layout.addStretch()

        self.start_btn = QPushButton("Start Batch Process")
        self.start_btn.setProperty("class", "primary-btn")
        self.start_btn.clicked.connect(self._on_start_batch)
        btn_layout.addWidget(self.start_btn)

        layout.addLayout(btn_layout)

    def _on_browse_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Output Directory", str(Path.home()))
        if dir_path:
            self.out_dir_label.setText(dir_path)

    def _on_add_files(self):
        formats = " ".join([f"*.{fmt}" for fmt in SUPPORTED_FORMATS])
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Audio Files for Batch Queue",
            str(Path.home()),
            f"Audio Files ({formats})"
        )
        for f in files:
            p = Path(f)
            if p not in self._file_paths:
                self._file_paths.append(p)
                row = self.table.rowCount()
                self.table.insertRow(row)
                self.table.setItem(row, 0, QTableWidgetItem(p.name))
                sz_kb = p.stat().st_size / 1024.0
                self.table.setItem(row, 1, QTableWidgetItem(f"{sz_kb:.1f} KB"))
                self.table.setItem(row, 2, QTableWidgetItem("Queued"))

    def _on_clear_queue(self):
        self._file_paths.clear()
        self.table.setRowCount(0)
        self.progress_bar.setValue(0)

    def _on_start_batch(self):
        if not self._file_paths:
            QMessageBox.information(self, "Empty Queue", "Please add at least one audio file to the queue.")
            return

        out_dir = Path(self.out_dir_label.text()).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

        model_key = self.model_combo.currentData()
        export_fmt = self.format_combo.currentData()

        self.start_btn.setEnabled(False)
        self.add_files_btn.setEnabled(False)
        self.clear_btn.setEnabled(False)

        self._worker_thread = BatchWorkerThread(
            file_paths=self._file_paths,
            output_dir=out_dir,
            model_key=model_key,
            language="auto",
            export_format=export_fmt,
        )
        self._worker_thread.file_started.connect(self._on_file_started)
        self._worker_thread.file_finished.connect(self._on_file_finished)
        self._worker_thread.batch_finished.connect(self._on_batch_complete)
        self._worker_thread.start()

    def _on_file_started(self, row: int, filename: str):
        self.table.setItem(row, 2, QTableWidgetItem("Processing..."))

    def _on_file_finished(self, row: int, filename: str, success: bool, message: str):
        status_text = "Done" if success else f"Failed ({message})"
        item = QTableWidgetItem(status_text)
        self.table.setItem(row, 2, item)

        completed = row + 1
        pct = int((completed / len(self._file_paths)) * 100)
        self.progress_bar.setValue(pct)

    def _on_batch_complete(self):
        self.start_btn.setEnabled(True)
        self.add_files_btn.setEnabled(True)
        self.clear_btn.setEnabled(True)
        QMessageBox.information(self, "Batch Complete", "All files in queue have been processed.")
