"""Watched Folder Auto-Transcription Service.

Monitors designated directory for incoming audio files and automatically transcribes
them using local speech models, exporting transcripts in TXT, SRT, VTT, or JSON.
"""

from __future__ import annotations

import logging
from pathlib import Path
import threading
from typing import Callable, Dict, List, Optional, Set, Union

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.exporter import TranscriptExporter
from local_voice_studio.models.base import ModelRegistry, TranscriptionResult
from local_voice_studio.storage.history import get_history_repository

logger = logging.getLogger(__name__)

SUPPORTED_AUDIO_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".flac",
    ".ogg",
    ".m4a",
    ".aac",
    ".webm",
    ".opus",
}


class AudioFolderWatcher:
    """Threaded filesystem watcher that auto-transcribes newly dropped audio files."""

    def __init__(
        self,
        watch_dir: Union[str, Path],
        output_dir: Optional[Union[str, Path]] = None,
        model: str = "whisper-large-v3-turbo",
        language: Optional[str] = None,
        export_format: str = "txt",
        poll_interval: float = 2.0,
        recursive: bool = False,
        timestamps: bool = True,
        offline: bool = False,
        device: str = "auto",
        compute_type: str = "auto",
        save_to_history: bool = True,
        on_file_detected: Optional[Callable[[Path], None]] = None,
        on_transcription_complete: Optional[Callable[[Path, TranscriptionResult], None]] = None,
        on_error: Optional[Callable[[Path, Exception], None]] = None,
    ):
        self.watch_dir = Path(watch_dir).resolve()
        self.output_dir = Path(output_dir).resolve() if output_dir else None
        self.model = model
        self.language = language
        self.export_format = export_format.lower()
        self.poll_interval = max(0.2, float(poll_interval))
        self.recursive = recursive
        self.timestamps = timestamps
        self.offline = offline
        self.device = device
        self.compute_type = compute_type
        self.save_to_history = save_to_history

        self.on_file_detected = on_file_detected
        self.on_transcription_complete = on_transcription_complete
        self.on_error = on_error

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._processed_files: Set[str] = set()
        self._file_sizes: Dict[str, int] = {}
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        """Check if background watcher thread is active."""
        return self._thread is not None and self._thread.is_alive()

    def start(self, daemon: bool = True) -> None:
        """Start directory polling in background thread."""
        with self._lock:
            if self.is_running:
                logger.warning("Watcher is already running for %s", self.watch_dir)
                return

            if not self.watch_dir.exists():
                self.watch_dir.mkdir(parents=True, exist_ok=True)

            if self.output_dir and not self.output_dir.exists():
                self.output_dir.mkdir(parents=True, exist_ok=True)

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name=f"WatcherThread-{self.watch_dir.name}",
                daemon=daemon,
            )
            self._thread.start()
            logger.info("Started AudioFolderWatcher on '%s' (poll interval: %.1fs)", self.watch_dir, self.poll_interval)

    def stop(self, timeout: float = 5.0) -> None:
        """Signal background thread to stop and wait for join."""
        with self._lock:
            if not self.is_running or self._thread is None:
                return

            logger.info("Stopping AudioFolderWatcher on '%s'...", self.watch_dir)
            self._stop_event.set()
            self._thread.join(timeout=timeout)
            self._thread = None

    def _is_file_ready(self, file_path: Path) -> bool:
        """Verify that an audio file is complete and not actively being written."""
        try:
            if not file_path.is_file():
                return False

            size1 = file_path.stat().st_size
            if size1 == 0:
                return False

            path_str = str(file_path)
            prev_size = self._file_sizes.get(path_str)

            if prev_size is None or prev_size != size1:
                # File size is changing or first time seen; update tracking
                self._file_sizes[path_str] = size1
                return False

            # Size is unchanged since previous check
            return True
        except (OSError, PermissionError):
            return False

    def scan_once(self) -> List[Path]:
        """Perform a single polling scan and transcribe any newly discovered audio files."""
        if not self.watch_dir.is_dir():
            return []

        discovered: List[Path] = []
        iterator = self.watch_dir.rglob("*") if self.recursive else self.watch_dir.iterdir()

        for candidate in iterator:
            if not candidate.is_file():
                continue

            if candidate.suffix.lower() not in SUPPORTED_AUDIO_EXTENSIONS:
                continue

            # Ignore temporary/hidden files
            if candidate.name.startswith(".") or candidate.name.startswith("~"):
                continue

            path_key = str(candidate.resolve())
            if path_key in self._processed_files:
                continue

            # Check if output transcript already exists before reprocessing
            target_out_dir = self.output_dir or candidate.parent
            default_transcript = target_out_dir / f"{candidate.stem}.txt"
            if default_transcript.is_file() and default_transcript.stat().st_size > 0:
                self._processed_files.add(path_key)
                continue

            # Check if file has finished writing
            if not self._is_file_ready(candidate):
                continue

            discovered.append(candidate)

        processed_this_scan: List[Path] = []
        for audio_file in discovered:
            if self._stop_event.is_set():
                break

            try:
                if self.on_file_detected:
                    self.on_file_detected(audio_file)

                result = self._transcribe_file(audio_file)
                self._export_result(audio_file, result)

                if self.save_to_history:
                    self._record_history(audio_file, result)

                self._processed_files.add(str(audio_file.resolve()))
                self._file_sizes.pop(str(audio_file), None)
                processed_this_scan.append(audio_file)

                if self.on_transcription_complete:
                    self.on_transcription_complete(audio_file, result)

            except Exception as exc:
                logger.error("Watcher failed to process '%s': %s", audio_file, exc, exc_info=True)
                if self.on_error:
                    self.on_error(audio_file, exc)

        return processed_this_scan

    def _transcribe_file(self, audio_file: Path) -> TranscriptionResult:
        """Instantiate engine, load model, and transcribe file."""
        engine = ModelRegistry.create_engine(self.model)
        if not engine.is_available() and self.model != "mock-engine":
            engine = ModelRegistry.create_engine("mock-engine")

        config = get_settings_manager().config
        dev = self.device if self.device != "auto" else config.device
        comp = self.compute_type if self.compute_type != "auto" else config.compute_type

        engine.load(
            model_key=self.model,
            device=dev,
            compute_type=comp,
            local_files_only=self.offline,
        )
        try:
            return engine.transcribe(
                audio_path=audio_file,
                language=None if self.language in ("auto", None) else self.language,
            )
        finally:
            engine.unload()

    def _export_result(self, audio_file: Path, result: TranscriptionResult) -> Dict[str, Path]:
        """Export transcription result to disk according to configured format."""
        target_dir = self.output_dir or audio_file.parent
        target_dir.mkdir(parents=True, exist_ok=True)
        base_name = target_dir / audio_file.stem

        if self.export_format == "all":
            return TranscriptExporter.export_all(
                result=result,
                base_output_path=base_name,
                include_txt_timestamps=self.timestamps,
            )

        out_path = target_dir / f"{audio_file.stem}.{self.export_format}"
        final_path = TranscriptExporter.export(
            result=result,
            output_path=out_path,
            format=self.export_format,
            include_timestamps=self.timestamps,
        )
        return {self.export_format: final_path}

    def _record_history(self, audio_file: Path, result: TranscriptionResult) -> None:
        """Persist transcription record in SQLite history database."""
        try:
            repo = get_history_repository()
            repo.add_record(
                audio_path=str(audio_file.resolve()),
                duration=result.duration,
                model_name=self.model,
                language=result.language,
                text=result.text,
                segments=[s.to_dict() for s in result.segments],
                processing_time=result.processing_time,
                real_time_factor=result.real_time_factor,
            )
        except Exception as e:
            logger.warning("Could not persist history record for '%s': %s", audio_file, e)

    def _run_loop(self) -> None:
        """Main polling loop executed on background thread."""
        logger.info("Watcher loop active for directory: %s", self.watch_dir)
        while not self._stop_event.is_set():
            try:
                self.scan_once()
            except Exception as e:
                logger.error("Error during watcher scan loop: %s", e, exc_info=True)

            self._stop_event.wait(self.poll_interval)
        logger.info("Watcher loop terminated for directory: %s", self.watch_dir)
