"""CLI integration tests using Click's CliRunner."""

import numpy as np
from click.testing import CliRunner
import pytest

from local_voice_studio.cli.main import cli
from local_voice_studio.core.converter import save_audio


@pytest.fixture
def test_audio_file(tmp_path):
    """Generate a valid test audio file."""
    audio_path = tmp_path / "test_sample.wav"
    data = (0.3 * np.sin(np.linspace(0, 2 * np.pi * 440, 16000))).astype(np.float32)
    save_audio(data, audio_path, sample_rate=16000, format="wav")
    return audio_path


def test_cli_help():
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Local Voice Studio" in result.output
    assert "record" in result.output
    assert "transcribe" in result.output
    assert "batch" in result.output
    assert "models" in result.output


def test_cli_models_list():
    runner = CliRunner()
    result = runner.invoke(cli, ["models", "list"])
    assert result.exit_code == 0
    assert "whisper-large-v3-turbo" in result.output
    assert "parakeet-ctc-0.6b" in result.output


def test_cli_models_info():
    runner = CliRunner()
    result = runner.invoke(cli, ["models", "info", "whisper-large-v3-turbo"])
    assert result.exit_code == 0
    assert "Whisper Large-v3 Turbo" in result.output
    assert "MIT" in result.output


def test_cli_info():
    runner = CliRunner()
    result = runner.invoke(cli, ["info"])
    assert result.exit_code == 0
    assert "System Diagnostic" in result.output


def test_cli_record_virtual(tmp_path):
    runner = CliRunner()
    out_file = tmp_path / "rec.wav"
    result = runner.invoke(
        cli,
        ["record", "-d", "0.5", "-b", "virtual", "-f", "wav", "-o", str(out_file), "-q"]
    )
    assert result.exit_code == 0
    assert out_file.is_file()
    assert out_file.stat().st_size > 0


def test_cli_transcribe_quiet(test_audio_file):
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["transcribe", str(test_audio_file), "-m", "mock-engine", "-l", "en", "-q"]
    )
    assert result.exit_code == 0
    assert "Local Voice Studio" in result.output


def test_cli_transcribe_urdu_json(test_audio_file, tmp_path):
    runner = CliRunner()
    out_json = tmp_path / "out_ur.json"
    result = runner.invoke(
        cli,
        ["transcribe", str(test_audio_file), "-m", "mock-engine", "-l", "ur", "-f", "json", "-o", str(out_json)]
    )
    assert result.exit_code == 0
    assert out_json.is_file()
    content = out_json.read_text(encoding="utf-8")
    assert "یہ لوکل وائس اسٹوڈیو" in content


def test_cli_batch(tmp_path):
    # Create two audio files
    file1 = tmp_path / "file1.wav"
    file2 = tmp_path / "file2.wav"
    data = np.zeros(8000, dtype=np.float32)
    save_audio(data, file1, sample_rate=16000, format="wav")
    save_audio(data, file2, sample_rate=16000, format="wav")

    out_dir = tmp_path / "transcripts"
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["batch", str(tmp_path), "-o", str(out_dir), "-m", "mock-engine", "-f", "txt"]
    )
    assert result.exit_code == 0
    assert (out_dir / "file1.txt").is_file()
    assert (out_dir / "file2.txt").is_file()
