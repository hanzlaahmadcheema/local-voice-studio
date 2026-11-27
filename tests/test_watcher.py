"""Tests for the Watched Folder Auto-Transcription Service."""

from pathlib import Path
import time
from unittest.mock import MagicMock, patch
from click.testing import CliRunner
import numpy as np
import pytest

from local_voice_studio.cli.main import cli
from local_voice_studio.core.converter import save_audio
from local_voice_studio.models.base import TranscriptionResult, TranscriptionSegment
from local_voice_studio.services.watcher import AudioFolderWatcher


@pytest.fixture
def mock_transcription_result():
    return TranscriptionResult(
        text="Watched folder audio transcribed successfully.",
        language="en",
        duration=2.5,
        processing_time=0.4,
        real_time_factor=0.16,
        segments=[
            TranscriptionSegment(id=0, start=0.0, end=2.5, text="Watched folder audio transcribed successfully.")
        ],
        model_name="mock-engine",
    )


@pytest.fixture
def create_sample_wav():
    def _create(path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (0.2 * np.sin(np.linspace(0, 2 * np.pi * 440, 16000))).astype(np.float32)
        save_audio(data, path, sample_rate=16000, format="wav")
        return path
    return _create


def test_watcher_initialization(tmp_path):
    """Test watcher initialization and property access."""
    watch_dir = tmp_path / "watch"
    out_dir = tmp_path / "transcripts"
    watcher = AudioFolderWatcher(
        watch_dir=watch_dir,
        output_dir=out_dir,
        model="whisper-tiny",
        poll_interval=1.0,
    )
    assert watcher.watch_dir == watch_dir.resolve()
    assert watcher.output_dir == out_dir.resolve()
    assert watcher.model == "whisper-tiny"
    assert watcher.poll_interval == 1.0
    assert not watcher.is_running


def test_watcher_scan_and_transcribe(tmp_path, create_sample_wav, mock_transcription_result):
    """Test discovering and transcribing new audio files in watch directory."""
    watch_dir = tmp_path / "watch"
    out_dir = tmp_path / "out"
    audio_file = watch_dir / "sample_1.wav"
    create_sample_wav(audio_file)

    detected_files = []
    completed_files = []

    def on_detected(p):
        detected_files.append(p)

    def on_complete(p, r):
        completed_files.append((p, r))

    watcher = AudioFolderWatcher(
        watch_dir=watch_dir,
        output_dir=out_dir,
        model="mock-engine",
        export_format="txt",
        on_file_detected=on_detected,
        on_transcription_complete=on_complete,
    )

    with patch("local_voice_studio.models.base.ModelRegistry.create_engine") as mock_engine_factory:
        mock_engine = MagicMock()
        mock_engine.is_available.return_value = True
        mock_engine.transcribe.return_value = mock_transcription_result
        mock_engine_factory.return_value = mock_engine

        # Scan 1: Discovers file, notes size
        scan1 = watcher.scan_once()
        # On first scan, size stability check registers size
        # Scan 2: File size unchanged -> ready for processing
        scan2 = watcher.scan_once()

        processed = scan1 + scan2
        assert len(processed) == 1
        assert processed[0] == audio_file

        # Verify output transcript was written
        transcript_path = out_dir / "sample_1.txt"
        assert transcript_path.is_file()
        assert "Watched folder audio transcribed successfully." in transcript_path.read_text(encoding="utf-8")

        # Verify callbacks fired
        assert audio_file in detected_files
        assert len(completed_files) == 1

        # Subsequent scan should not re-process
        scan3 = watcher.scan_once()
        assert len(scan3) == 0


def test_watcher_ignores_non_audio_and_hidden(tmp_path):
    """Verify non-audio files and hidden files are ignored."""
    watch_dir = tmp_path / "watch"
    watch_dir.mkdir(parents=True, exist_ok=True)

    # Create dummy non-audio files
    (watch_dir / "document.pdf").write_text("dummy", encoding="utf-8")
    (watch_dir / "script.py").write_text("print('hi')", encoding="utf-8")
    (watch_dir / ".hidden.wav").write_bytes(b"dummy")
    (watch_dir / "temp.tmp").write_bytes(b"temp")

    watcher = AudioFolderWatcher(watch_dir=watch_dir, model="mock-engine")
    processed = watcher.scan_once()
    assert len(processed) == 0


def test_watcher_export_all_formats(tmp_path, create_sample_wav, mock_transcription_result):
    """Test export_format='all' produces TXT, SRT, VTT, and JSON."""
    watch_dir = tmp_path / "watch"
    out_dir = tmp_path / "out"
    audio_file = watch_dir / "clip.wav"
    create_sample_wav(audio_file)

    watcher = AudioFolderWatcher(
        watch_dir=watch_dir,
        output_dir=out_dir,
        model="mock-engine",
        export_format="all",
    )

    with patch("local_voice_studio.models.base.ModelRegistry.create_engine") as mock_engine_factory:
        mock_engine = MagicMock()
        mock_engine.is_available.return_value = True
        mock_engine.transcribe.return_value = mock_transcription_result
        mock_engine_factory.return_value = mock_engine

        watcher.scan_once()
        watcher.scan_once()

        for ext in [".txt", ".srt", ".vtt", ".json"]:
            exp_file = out_dir / f"clip{ext}"
            assert exp_file.is_file(), f"Missing expected export: {exp_file}"


def test_watcher_thread_lifecycle(tmp_path):
    """Test start and stop thread lifecycle."""
    watch_dir = tmp_path / "watch_thread"
    watcher = AudioFolderWatcher(watch_dir=watch_dir, poll_interval=0.2)

    assert not watcher.is_running
    watcher.start(daemon=True)
    assert watcher.is_running

    time.sleep(0.3)
    watcher.stop(timeout=2.0)
    assert not watcher.is_running


def test_cli_watch_command(tmp_path):
    """Test Click CLI invocation for watch command."""
    watch_dir = tmp_path / "cli_watch"
    watch_dir.mkdir(parents=True, exist_ok=True)

    runner = CliRunner()
    result = runner.invoke(cli, ["watch", "--help"])
    assert result.exit_code == 0
    assert "Monitor a folder for incoming audio files" in result.output
    assert "--output-dir" in result.output
    assert "--poll-interval" in result.output
