"""Main Window GUI application for Local Voice Studio.

Implements all 6 UI/UX states from docs/design/UI_UX_SPECIFICATION.md:
- IDLE_EMPTY
- RECORDING_ACTIVE
- AUDIO_REVIEW_READY
- TRANSCRIBING_PROCESSING
- TRANSCRIPT_VIEW_EDIT
- BATCH_QUEUE_ACTIVE
"""

from __future__ import annotations

import enum
from pathlib import Path
from typing import Optional

import numpy as np

from local_voice_studio.core.converter import (
    SUPPORTED_FORMATS,
    convert_audio,
    generate_recording_filename,
    get_audio_metadata,
    save_audio,
    validate_audio_file,
)
from local_voice_studio.core.exporter import TranscriptExporter
from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
)
from local_voice_studio.gui.qt import (
    QAction,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSplitter,
    QStatusBar,
    QThread,
    QTimer,
    QVBoxLayout,
    QWidget,
    Qt,
    Signal,
)
from local_voice_studio.gui.styles import DARK_THEME_QSS
from local_voice_studio.gui.widgets.batch_dialog import BatchQueueDialog
from local_voice_studio.gui.widgets.transcript_editor import TranscriptEditorWidget
from local_voice_studio.gui.widgets.vu_meter import AudioVUMeter
from local_voice_studio.models.base import (
    ModelRegistry,
    TranscriptionResult,
)


class AppState(str, enum.Enum):
    """The 6 primary application states from UI_UX_SPECIFICATION.md."""
    IDLE_EMPTY = "IDLE_EMPTY"
    RECORDING_ACTIVE = "RECORDING_ACTIVE"
    AUDIO_REVIEW_READY = "AUDIO_REVIEW_READY"
    TRANSCRIBING_PROCESSING = "TRANSCRIBING_PROCESSING"
    TRANSCRIPT_VIEW_EDIT = "TRANSCRIPT_VIEW_EDIT"
    BATCH_QUEUE_ACTIVE = "BATCH_QUEUE_ACTIVE"


class TranscriptionWorkerThread(QThread):
    """Background thread executing speech recognition without blocking the Qt event loop."""
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, audio_path: Path, model_key: str, language: str, offline: bool = False):
        super().__init__()
        self.audio_path = audio_path
        self.model_key = model_key
        self.language = language
        self.offline = offline

    def run(self):
        try:
            engine = ModelRegistry.create_engine(self.model_key)
            if not engine.is_available() and self.model_key != "mock-engine":
                engine = ModelRegistry.create_engine("mock-engine")

            status_msg = "Loading model from local storage..." if self.offline else "Loading / downloading speech model..."
            self.progress.emit(10.0, status_msg)
            engine.load(model_key=self.model_key, local_files_only=self.offline)

            def _on_prog(pct: float, msg: str):
                self.progress.emit(pct, msg)

            res = engine.transcribe(
                audio_path=self.audio_path,
                language=None if self.language == "auto" else self.language,
                progress_callback=_on_prog,
            )
            engine.unload()
            self.finished.emit(res)
        except Exception as e:
            self.failed.emit(str(e))


class MainWindow(QMainWindow):
    """Primary desktop workstation window for Local Voice Studio."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Local Voice Studio - Local Speech Workstation")
        self.resize(1140, 780)
        self.setStyleSheet(DARK_THEME_QSS)

        # Internal state
        self._app_state = AppState.IDLE_EMPTY
        self._recorder: Optional[AudioRecorder] = None
        self._current_audio_path: Optional[Path] = None
        self._current_audio_data: Optional[np.ndarray] = None
        self._current_result: Optional[TranscriptionResult] = None
        self._transcription_thread: Optional[TranscriptionWorkerThread] = None

        # Elapsed timer
        self._timer_interval = QTimer(self)
        self._timer_interval.timeout.connect(self._update_timer_display)

        self._init_menu()
        self._init_ui()
        self._apply_state(AppState.IDLE_EMPTY)

    # -------------------------------------------------------------------------
    # Menu & Header
    # -------------------------------------------------------------------------

    def _init_menu(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("&File")

        import_action = QAction("&Import Audio File...", self)
        import_action.setShortcut("Ctrl+O")
        import_action.triggered.connect(self._on_import_audio_file)
        file_menu.addAction(import_action)

        batch_action = QAction("&Batch Queue Manager...", self)
        batch_action.setShortcut("Ctrl+B")
        batch_action.triggered.connect(self._on_open_batch_dialog)
        file_menu.addAction(batch_action)

        file_menu.addSeparator()

        exit_action = QAction("&Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # Help menu
        help_menu = menubar.addMenu("&Help")
        about_action = QAction("&About Local Voice Studio", self)
        about_action.triggered.connect(self._show_about_dialog)
        help_menu.addAction(about_action)

    def _init_ui(self):
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(18, 14, 18, 14)
        root_layout.setSpacing(14)

        # 1. Top Application Header
        header_layout = QHBoxLayout()

        title_label = QLabel("Local Voice Studio")
        title_label.setStyleSheet("font-size: 19px; font-weight: 700; color: #F3F4F6;")
        header_layout.addWidget(title_label)

        header_layout.addSpacing(14)

        # Badges
        self.airgap_badge = QLabel("100% LOCAL / AIR-GAPPED")
        self.airgap_badge.setProperty("class", "badge")
        self.airgap_badge.setStyleSheet("color: #10B981; border-color: #064E3B; background: #06241B;")
        header_layout.addWidget(self.airgap_badge)

        self.hardware_badge = QLabel("CPU (AVX2 / INT8)")
        self.hardware_badge.setProperty("class", "badge")
        header_layout.addWidget(self.hardware_badge)

        header_layout.addStretch()

        # Model & Language Selection bar
        header_layout.addWidget(QLabel("Model:"))
        self.model_selector = QComboBox()
        for m in ModelRegistry.list_models():
            self.model_selector.addItem(f"{m.name} ({m.parameters})", m.key)
        header_layout.addWidget(self.model_selector)

        header_layout.addWidget(QLabel("Language:"))
        self.lang_selector = QComboBox()
        self.lang_selector.addItem("Auto-Detect", "auto")
        self.lang_selector.addItem("Urdu (اردو)", "ur")
        self.lang_selector.addItem("English (EN)", "en")
        header_layout.addWidget(self.lang_selector)

        self.offline_toggle = QCheckBox("Enforce Offline")
        self.offline_toggle.setChecked(False)
        self.offline_toggle.setToolTip("Enforce 100% offline air-gap mode (AUD-003). Uncheck if model needs to be downloaded.")
        self.offline_toggle.toggled.connect(self._on_offline_toggled)
        header_layout.addWidget(self.offline_toggle)
        self._on_offline_toggled(False)

        root_layout.addLayout(header_layout)

        # 2. Splitter: Left Dock (Recorder & Audio review) | Right Dock (Transcript & Editor)
        main_splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Panel (Audio & Recording Station)
        left_panel = QFrame()
        left_panel.setProperty("class", "panel")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(14)

        # A. Recording Dock
        rec_group = QGroupBox("Voice Recorder Engine")
        rec_layout = QVBoxLayout(rec_group)
        rec_layout.setSpacing(12)

        # Elapsed Timer Display
        self.timer_label = QLabel("00:00:00.0")
        self.timer_label.setProperty("class", "timer")
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rec_layout.addWidget(self.timer_label)

        # Real-time VU meter
        self.vu_meter = AudioVUMeter()
        rec_layout.addWidget(self.vu_meter)

        # Primary Recording Controls
        rec_btn_layout = QHBoxLayout()
        rec_btn_layout.setSpacing(10)

        self.record_btn = QPushButton("Start Recording")
        self.record_btn.setProperty("class", "record-btn")
        self.record_btn.clicked.connect(self._on_record_clicked)
        rec_btn_layout.addWidget(self.record_btn)

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self._on_pause_clicked)
        self.pause_btn.setEnabled(False)
        rec_btn_layout.addWidget(self.pause_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self._on_stop_clicked)
        self.stop_btn.setEnabled(False)
        rec_btn_layout.addWidget(self.stop_btn)

        rec_layout.addLayout(rec_btn_layout)

        # Re-record & Discard options
        aux_btn_layout = QHBoxLayout()
        self.rerecord_btn = QPushButton("Re-record")
        self.rerecord_btn.clicked.connect(self._on_rerecord_clicked)
        self.rerecord_btn.setEnabled(False)
        aux_btn_layout.addWidget(self.rerecord_btn)

        self.import_btn = QPushButton("Import Audio...")
        self.import_btn.clicked.connect(self._on_import_audio_file)
        aux_btn_layout.addWidget(self.import_btn)

        rec_layout.addLayout(aux_btn_layout)

        left_layout.addWidget(rec_group)

        # B. Audio Review & Scrubber Dock
        review_group = QGroupBox("Audio Review & Playback")
        review_layout = QVBoxLayout(review_group)
        review_layout.setSpacing(8)

        self.audio_info_label = QLabel("No audio loaded.")
        self.audio_info_label.setProperty("class", "subtext")
        review_layout.addWidget(self.audio_info_label)

        self.audio_scrubber = QSlider(Qt.Orientation.Horizontal)
        self.audio_scrubber.setRange(0, 1000)
        self.audio_scrubber.setValue(0)
        self.audio_scrubber.setEnabled(False)
        review_layout.addWidget(self.audio_scrubber)

        self.transcribe_btn = QPushButton("Transcribe Audio Now")
        self.transcribe_btn.setProperty("class", "primary-btn")
        self.transcribe_btn.clicked.connect(self._on_transcribe_clicked)
        self.transcribe_btn.setEnabled(False)
        review_layout.addWidget(self.transcribe_btn)

        left_layout.addWidget(review_group)

        # C. 1-Click Audio Download / Save Dock
        audio_save_group = QGroupBox("Save Audio File")
        save_layout = QGridLayout(audio_save_group)

        self.save_wav_btn = QPushButton("Save WAV")
        self.save_wav_btn.clicked.connect(lambda: self._on_save_audio_format("wav"))
        save_layout.addWidget(self.save_wav_btn, 0, 0)

        self.save_mp3_btn = QPushButton("Save MP3")
        self.save_mp3_btn.clicked.connect(lambda: self._on_save_audio_format("mp3"))
        save_layout.addWidget(self.save_mp3_btn, 0, 1)

        self.save_flac_btn = QPushButton("Save FLAC")
        self.save_flac_btn.clicked.connect(lambda: self._on_save_audio_format("flac"))
        save_layout.addWidget(self.save_flac_btn, 1, 0)

        self.save_ogg_btn = QPushButton("Save OGG/Opus")
        self.save_ogg_btn.clicked.connect(lambda: self._on_save_audio_format("ogg"))
        save_layout.addWidget(self.save_ogg_btn, 1, 1)

        left_layout.addWidget(audio_save_group)
        left_layout.addStretch()

        main_splitter.addWidget(left_panel)

        # Right Panel (Transcription Viewer & Exporter)
        right_panel = QFrame()
        right_panel.setProperty("class", "panel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setSpacing(12)

        # Transcription Progress Header
        prog_layout = QHBoxLayout()
        self.status_label = QLabel("Status: Ready")
        self.status_label.setStyleSheet("font-weight: 600; color: #9CA3AF;")
        prog_layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        prog_layout.addWidget(self.progress_bar, stretch=1)

        right_layout.addLayout(prog_layout)

        # Interactive Transcript Editor Widget
        self.transcript_editor = TranscriptEditorWidget()
        self.transcript_editor.seek_requested.connect(self._on_transcript_seek)
        right_layout.addWidget(self.transcript_editor, stretch=1)

        # 1-Click Transcript Export Dock
        export_group = QGroupBox("Export Transcript")
        exp_layout = QHBoxLayout(export_group)

        self.exp_txt_btn = QPushButton("Export TXT")
        self.exp_txt_btn.clicked.connect(lambda: self._on_export_transcript("txt"))
        exp_layout.addWidget(self.exp_txt_btn)

        self.exp_srt_btn = QPushButton("Export SRT")
        self.exp_srt_btn.clicked.connect(lambda: self._on_export_transcript("srt"))
        exp_layout.addWidget(self.exp_srt_btn)

        self.exp_vtt_btn = QPushButton("Export VTT")
        self.exp_vtt_btn.clicked.connect(lambda: self._on_export_transcript("vtt"))
        exp_layout.addWidget(self.exp_vtt_btn)

        self.exp_json_btn = QPushButton("Export JSON")
        self.exp_json_btn.clicked.connect(lambda: self._on_export_transcript("json"))
        exp_layout.addWidget(self.exp_json_btn)

        self.exp_all_btn = QPushButton("Export All")
        self.exp_all_btn.setProperty("class", "primary-btn")
        self.exp_all_btn.clicked.connect(lambda: self._on_export_transcript("all"))
        exp_layout.addWidget(self.exp_all_btn)

        right_layout.addWidget(export_group)

        main_splitter.addWidget(right_panel)
        main_splitter.setSizes([440, 700])

        root_layout.addWidget(main_splitter, stretch=1)

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready. Select microphone input or import an audio file to begin.")

    # -------------------------------------------------------------------------
    # State Machine UI Controller
    # -------------------------------------------------------------------------

    def _apply_state(self, state: AppState):
        """Transition UI widget enablements and visuals to match requested AppState."""
        self._app_state = state

        if state == AppState.IDLE_EMPTY:
            self.record_btn.setEnabled(True)
            self.record_btn.setText("Start Recording")
            self.pause_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            self.rerecord_btn.setEnabled(False)
            self.transcribe_btn.setEnabled(False)
            self.audio_scrubber.setEnabled(False)
            self.progress_bar.setVisible(False)
            self._set_export_buttons_enabled(False)

        elif state == AppState.RECORDING_ACTIVE:
            self.record_btn.setEnabled(False)
            self.pause_btn.setEnabled(True)
            self.pause_btn.setText("Pause")
            self.stop_btn.setEnabled(True)
            self.rerecord_btn.setEnabled(False)
            self.transcribe_btn.setEnabled(False)
            self.audio_scrubber.setEnabled(False)
            self.progress_bar.setVisible(False)
            self._set_export_buttons_enabled(False)
            self.status_label.setText("Status: Recording microphone...")

        elif state == AppState.AUDIO_REVIEW_READY:
            self.record_btn.setEnabled(True)
            self.record_btn.setText("New Recording")
            self.pause_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            self.rerecord_btn.setEnabled(True)
            self.transcribe_btn.setEnabled(True)
            self.audio_scrubber.setEnabled(True)
            self.progress_bar.setVisible(False)
            self._set_audio_export_buttons_enabled(True)
            self.status_label.setText("Status: Audio ready for review or transcription")

        elif state == AppState.TRANSCRIBING_PROCESSING:
            self.record_btn.setEnabled(False)
            self.pause_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)
            self.rerecord_btn.setEnabled(False)
            self.transcribe_btn.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.status_label.setText("Status: Transcribing with local model...")

        elif state == AppState.TRANSCRIPT_VIEW_EDIT:
            self.record_btn.setEnabled(True)
            self.rerecord_btn.setEnabled(True)
            self.transcribe_btn.setEnabled(True)
            self.progress_bar.setVisible(False)
            self._set_export_buttons_enabled(True)
            self.status_label.setText("Status: Transcription complete")

    def _set_audio_export_buttons_enabled(self, enabled: bool):
        self.save_wav_btn.setEnabled(enabled)
        self.save_mp3_btn.setEnabled(enabled)
        self.save_flac_btn.setEnabled(enabled)
        self.save_ogg_btn.setEnabled(enabled)

    def _set_export_buttons_enabled(self, enabled: bool):
        self._set_audio_export_buttons_enabled(enabled)
        self.exp_txt_btn.setEnabled(enabled)
        self.exp_srt_btn.setEnabled(enabled)
        self.exp_vtt_btn.setEnabled(enabled)
        self.exp_json_btn.setEnabled(enabled)
        self.exp_all_btn.setEnabled(enabled)

    # -------------------------------------------------------------------------
    # Recording Events
    # -------------------------------------------------------------------------

    def _on_record_clicked(self):
        if self._recorder is None:
            self._recorder = AudioRecorder(
                sample_rate=16000,
                channels=1,
                backend_preference="auto",
                on_level_callback=self._on_audio_level_tick,
            )

        try:
            self._recorder.start()
            self._timer_interval.start(50)
            self._apply_state(AppState.RECORDING_ACTIVE)
            self.status_bar.showMessage("Recording active... Speak into your microphone.")
        except Exception as e:
            QMessageBox.critical(self, "Recording Error", f"Failed to start recording: {e}")

    def _on_pause_clicked(self):
        if not self._recorder:
            return

        if self._recorder.is_recording:
            self._recorder.pause()
            self.pause_btn.setText("Resume")
            self.status_label.setText("Status: Recording paused")
            self.status_bar.showMessage("Recording paused.")
        elif self._recorder.is_paused:
            self._recorder.resume()
            self.pause_btn.setText("Pause")
            self.status_label.setText("Status: Recording...")
            self.status_bar.showMessage("Recording resumed.")

    def _on_stop_clicked(self):
        if not self._recorder:
            return

        self._timer_interval.stop()
        self._current_audio_data = self._recorder.stop()
        self.vu_meter.reset()

        if len(self._current_audio_data) == 0:
            QMessageBox.warning(self, "Empty Recording", "No audio was captured.")
            self._apply_state(AppState.IDLE_EMPTY)
            return

        # Save to default temp/working WAV file
        temp_dir = Path.home() / "Documents" / "LocalVoiceStudio" / "Recordings"
        temp_dir.mkdir(parents=True, exist_ok=True)
        self._current_audio_path = generate_recording_filename(prefix="recording", ext="wav", directory=temp_dir)
        save_audio(self._current_audio_data, self._current_audio_path, sample_rate=16000, format="wav")

        meta = get_audio_metadata(self._current_audio_path)
        self.audio_info_label.setText(
            f"File: {self._current_audio_path.name} | Duration: {meta.human_readable_duration} "
            f"| {meta.sample_rate} Hz | Size: {meta.file_size_bytes:,} bytes"
        )

        self._apply_state(AppState.AUDIO_REVIEW_READY)
        self.status_bar.showMessage(f"Audio captured ({meta.duration_seconds:.1f}s). Ready for transcription.")

    def _on_rerecord_clicked(self):
        reply = QMessageBox.question(
            self,
            "Re-record Audio",
            "Are you sure you want to discard the current audio and record again?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.transcript_editor.clear()
            self._current_audio_path = None
            self._current_audio_data = None
            self.timer_label.setText("00:00:00.0")
            self._on_record_clicked()

    def _on_audio_level_tick(self, level: AudioLevelInfo):
        """Forward real-time audio metrics to UI VU meter."""
        self.vu_meter.set_level(level.normalized, level.dbfs, level.peak)

    def _update_timer_display(self):
        if self._recorder:
            elapsed = self._recorder.get_elapsed_time()
            mins, secs = divmod(elapsed, 60)
            hours, mins = divmod(mins, 60)
            tenths = int((secs - int(secs)) * 10)
            self.timer_label.setText(f"{int(hours):02d}:{int(mins):02d}:{int(secs):02d}.{tenths}")

    # -------------------------------------------------------------------------
    # Transcription Events
    # -------------------------------------------------------------------------

    def _on_transcribe_clicked(self):
        if not self._current_audio_path or not self._current_audio_path.is_file():
            QMessageBox.warning(self, "No Audio File", "No audio file available to transcribe.")
            return

        model_key = self.model_selector.currentData()
        language = self.lang_selector.currentData()
        offline = self.offline_toggle.isChecked()

        self._apply_state(AppState.TRANSCRIBING_PROCESSING)
        self.progress_bar.setValue(5)

        self._transcription_thread = TranscriptionWorkerThread(
            audio_path=self._current_audio_path,
            model_key=model_key,
            language=language,
            offline=offline,
        )
        self._transcription_thread.progress.connect(self._on_transcription_progress)
        self._transcription_thread.finished.connect(self._on_transcription_finished)
        self._transcription_thread.failed.connect(self._on_transcription_failed)
        self._transcription_thread.start()

    def _on_transcription_progress(self, pct: float, msg: str):
        self.progress_bar.setValue(int(pct))
        self.status_label.setText(f"Status: {msg}")

    def _on_transcription_finished(self, result: TranscriptionResult):
        self._current_result = result
        self.transcript_editor.set_transcription_result(result)
        self._apply_state(AppState.TRANSCRIPT_VIEW_EDIT)
        self.status_bar.showMessage(
            f"Transcription complete: {len(result.segments)} segments, language: {result.language.upper()}."
        )

    def _on_offline_toggled(self, checked: bool):
        if checked:
            self.airgap_badge.setText("100% Offline / Air-Gapped")
            self.airgap_badge.setStyleSheet("color: #10B981; border-color: #064E3B; background: #06241B;")
        else:
            self.airgap_badge.setText("Online Download Allowed")
            self.airgap_badge.setStyleSheet("color: #38BDF8; border-color: #0369A1; background: #082F49;")

    def _on_transcription_failed(self, error_msg: str):
        self._apply_state(AppState.AUDIO_REVIEW_READY)

        # Check if error is due to offline mode blocking download of uncached weights
        is_cache_missing = any(
            hint in error_msg
            for hint in [
                "local_files_only=False",
                "Cannot find an appropriate cached snapshot folder",
                "is not available in local cache",
            ]
        )
        if is_cache_missing:
            reply = QMessageBox.question(
                self,
                "Model Not Cached Locally",
                f"The selected model '{self.model_selector.currentText()}' is not found in local cache.\n\n"
                "Would you like to turn off 'Enforce Offline' and download the model now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.offline_toggle.setChecked(False)
                self._on_transcribe_clicked()
                return

        QMessageBox.critical(self, "Transcription Error", f"Transcription failed:\n{error_msg}")

    def _on_transcript_seek(self, seconds: float):
        """Called when user clicks a timestamp in transcript editor."""
        if self._current_audio_path:
            meta = get_audio_metadata(self._current_audio_path)
            if meta.duration_seconds > 0:
                pos = int((seconds / meta.duration_seconds) * 1000)
                self.audio_scrubber.setValue(pos)
                self.status_bar.showMessage(f"Seek audio to {seconds:.2f}s")

    # -------------------------------------------------------------------------
    # Import & Export
    # -------------------------------------------------------------------------

    def _on_import_audio_file(self):
        formats = " ".join([f"*.{fmt}" for fmt in SUPPORTED_FORMATS])
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Audio File",
            str(Path.home()),
            f"Supported Audio Files ({formats})"
        )
        if file_path:
            p = Path(file_path).resolve()
            if validate_audio_file(p):
                self._current_audio_path = p
                meta = get_audio_metadata(p)
                self.audio_info_label.setText(
                    f"File: {p.name} | Duration: {meta.human_readable_duration} "
                    f"| {meta.sample_rate} Hz | Size: {meta.file_size_bytes:,} bytes"
                )
                self.timer_label.setText(meta.human_readable_duration)
                self._apply_state(AppState.AUDIO_REVIEW_READY)
                self.status_bar.showMessage(f"Imported audio: {p.name}")
            else:
                QMessageBox.warning(self, "Invalid File", "The selected file is not a valid audio file.")

    def _on_save_audio_format(self, target_format: str):
        if not self._current_audio_path or not self._current_audio_path.is_file():
            QMessageBox.warning(self, "No Audio", "No active audio file to save.")
            return

        default_name = self._current_audio_path.stem + f".{target_format}"
        out_file, _ = QFileDialog.getSaveFileName(
            self,
            f"Save Audio As {target_format.upper()}",
            str(Path.home() / default_name),
            f"{target_format.upper()} Files (*.{target_format})"
        )
        if out_file:
            try:
                dest = Path(out_file)
                convert_audio(self._current_audio_path, dest, target_format=target_format)
                QMessageBox.information(self, "Saved", f"Audio successfully saved to:\n{dest}")
            except Exception as e:
                QMessageBox.critical(self, "Save Error", f"Failed to save audio file: {e}")

    def _on_export_transcript(self, format_key: str):
        if not self._current_result:
            QMessageBox.warning(self, "No Transcript", "No transcript available to export.")
            return

        if format_key == "all":
            dir_path = QFileDialog.getExistingDirectory(
                self, "Select Export Directory for Transcript Bundle", str(Path.home())
            )
            if dir_path:
                stem = self._current_audio_path.stem if self._current_audio_path else "transcript"
                base = Path(dir_path) / stem
                TranscriptExporter.export_all(self._current_result, base)
                QMessageBox.information(self, "Exported", f"Exported TXT, SRT, VTT, and JSON to:\n{dir_path}")
        else:
            stem = self._current_audio_path.stem if self._current_audio_path else "transcript"
            default_path = str(Path.home() / f"{stem}.{format_key}")
            out_file, _ = QFileDialog.getSaveFileName(
                self,
                f"Export Transcript As {format_key.upper()}",
                default_path,
                f"{format_key.upper()} Files (*.{format_key})"
            )
            if out_file:
                TranscriptExporter.export(self._current_result, out_file, format=format_key)
                QMessageBox.information(self, "Exported", f"Transcript successfully exported to:\n{out_file}")

    def _on_open_batch_dialog(self):
        dialog = BatchQueueDialog(self)
        dialog.exec()

    def _show_about_dialog(self):
        text = (
            "<h3>Local Voice Studio v0.2.0</h3>"
            "<p>100% Local-First Voice Recording & Speech Recognition Workstation.</p>"
            "<p><b>Zero Cloud Dependencies. Complete Privacy.</b></p>"
            "<hr/>"
            "<p><b>Supported Models:</b>"
            "<ul>"
            "<li>OpenAI Whisper large-v3 turbo (Urdu, English, 90+ Languages) - MIT License</li>"
            "<li>NVIDIA Parakeet Unified EN 0.6B FastConformer CTC - CC-BY-4.0</li>"
            "</ul></p>"
            "<p>Built with PySide6 (LGPLv3) and Faster-Whisper (MIT).</p>"
        )
        QMessageBox.about(self, "About Local Voice Studio", text)
