"""Expanded CLI tests for local-voice covering all command groups."""

import json
from unittest.mock import patch, MagicMock
from click.testing import CliRunner
import numpy as np
import pytest

from local_voice_studio.cli.main import cli
from local_voice_studio.core.converter import save_audio
from local_voice_studio.models.base import TranscriptionResult, TranscriptionSegment


@pytest.fixture
def test_audio_file(tmp_path):
    """Generate a valid test audio file."""
    audio_path = tmp_path / "cli_test_sample.wav"
    data = (0.2 * np.sin(np.linspace(0, 2 * np.pi * 440, 16000))).astype(np.float32)
    save_audio(data, audio_path, sample_rate=16000, format="wav")
    return audio_path


def test_cli_version_and_help():
    """Test CLI root help and presence of all subcommands."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    for cmd in ["record", "transcribe", "batch", "browser", "watch", "models", "config", "system", "server", "history", "benchmark", "voice-typing", "desktop"]:
        assert cmd in result.output


def test_cli_system_info():
    """Test system info command formatted and JSON outputs."""
    runner = CliRunner()
    res_text = runner.invoke(cli, ["system", "info"])
    assert res_text.exit_code == 0
    assert "Local Voice Studio" in res_text.output
    assert "Diagnostic" in res_text.output or "System" in res_text.output

    res_json = runner.invoke(cli, ["system", "info", "--json"])
    assert res_json.exit_code == 0
    data = json.loads(res_json.output)
    assert "version" in data
    assert "os" in data
    assert "cpu_cores" in data


def test_cli_config_lifecycle(tmp_path):
    """Test config show, set, and reset subcommands."""
    runner = CliRunner()
    
    # Show
    res_show = runner.invoke(cli, ["config", "show"])
    assert res_show.exit_code == 0
    assert "Configuration" in res_show.output
    assert "default_model" in res_show.output

    # Show JSON
    res_show_json = runner.invoke(cli, ["config", "show", "--json"])
    assert res_show_json.exit_code == 0
    cfg = json.loads(res_show_json.output)
    assert "default_model" in cfg

    # Set
    res_set = runner.invoke(cli, ["config", "set", "default_model", "whisper-small"])
    assert res_set.exit_code == 0
    assert "Successfully updated 'default_model'" in res_set.output

    # Reset
    res_reset = runner.invoke(cli, ["config", "reset"])
    assert res_reset.exit_code == 0
    assert "Configuration reset to defaults" in res_reset.output


def test_cli_models_management():
    """Test models list, info, and remove."""
    runner = CliRunner()

    # List
    res_list = runner.invoke(cli, ["models", "list"])
    assert res_list.exit_code == 0
    assert "whisper-large-v3-turbo" in res_list.output
    assert "parakeet-ctc-0.6b" in res_list.output

    # List JSON
    res_list_json = runner.invoke(cli, ["models", "list", "--json"])
    assert res_list_json.exit_code == 0
    models_data = json.loads(res_list_json.output)
    assert any(m["id"] == "whisper-base" for m in models_data)

    # Info
    res_info = runner.invoke(cli, ["models", "info", "whisper-base"])
    assert res_info.exit_code == 0
    assert "Whisper Base" in res_info.output

    # Info invalid
    res_info_err = runner.invoke(cli, ["models", "info", "nonexistent-model"])
    assert res_info_err.exit_code != 0

    # Remove (mocked uninstalled model)
    res_rm = runner.invoke(cli, ["models", "remove", "whisper-base"])
    assert res_rm.exit_code == 0


def test_cli_history_operations(tmp_path):
    """Test history list and export commands."""
    runner = CliRunner()

    res_list = runner.invoke(cli, ["history", "list"])
    assert res_list.exit_code == 0

    res_list_json = runner.invoke(cli, ["history", "list", "--json"])
    assert res_list_json.exit_code == 0
    items = json.loads(res_list_json.output)
    assert isinstance(items, list)

    # Export invalid ID should fail gracefully
    res_export = runner.invoke(cli, ["history", "export", "nonexistent-id", "-o", str(tmp_path / "out.txt")])
    assert res_export.exit_code != 0


def test_cli_server_commands():
    """Test server status and stop commands."""
    runner = CliRunner()
    res_status = runner.invoke(cli, ["server", "status"])
    assert res_status.exit_code == 0
    assert "Server" in res_status.output

    res_stop = runner.invoke(cli, ["server", "stop"])
    assert res_stop.exit_code == 0


def test_cli_transcribe_standalone_json(test_audio_file):
    """Test standalone local-voice transcribe with --json output."""
    runner = CliRunner()

    mock_result = TranscriptionResult(
        text="Hello world test transcription.",
        language="en",
        duration=1.0,
        segments=[
            TranscriptionSegment(id=0, start=0.0, end=1.0, text="Hello world test transcription.")
        ],
        model_name="mock-engine",
    )

    with patch("local_voice_studio.cli.main.ModelRegistry.create_engine") as mock_factory:
        mock_engine = MagicMock()
        mock_engine.is_available.return_value = True
        mock_engine.transcribe.return_value = mock_result
        mock_factory.return_value = mock_engine

        res = runner.invoke(cli, ["transcribe", str(test_audio_file), "--json"])
        assert res.exit_code == 0
        data = json.loads(res.output)
        assert data["text"] == "Hello world test transcription."
        assert data["language"] == "en"


def test_cli_browser_command():
    """Test Click CLI invocation for browser command help."""
    runner = CliRunner()
    result = runner.invoke(cli, ["browser", "--help"])
    assert result.exit_code == 0
    assert "Start local web server and open Local Voice Studio" in result.output
    assert "--host" in result.output
    assert "--port" in result.output
    assert "--no-open" in result.output


def test_cli_benchmark_mock():
    """Test local-voice benchmark command."""
    runner = CliRunner()

    with patch("local_voice_studio.cli.main.ModelRegistry.create_engine") as mock_factory:
        mock_engine = MagicMock()
        mock_engine.is_available.return_value = True
        mock_result = TranscriptionResult(
            text="Benchmark phrase.",
            language="en",
            duration=3.0,
            segments=[],
            model_name="mock-engine",
        )
        mock_engine.transcribe.return_value = mock_result
        mock_factory.return_value = mock_engine

        res = runner.invoke(cli, ["benchmark", "-m", "mock-engine", "--json"])
        assert res.exit_code == 0
        data = json.loads(res.output)
        assert "audio_duration_seconds" in data
        assert "real_time_factor" in data


def test_cli_voice_typing_commands():
    """Test voice-typing subcommands: toggle, status, stop."""
    runner = CliRunner()

    with patch("local_voice_studio.voice_typing.ipc.VoiceTypingIPCClient.status") as mock_status:
        mock_status.return_value = {
            "status": "ok",
            "state": "idle",
            "model": "whisper-large-v3-turbo",
            "language": "auto",
        }
        res = runner.invoke(cli, ["voice-typing", "status"])
        assert res.exit_code == 0
        assert "Voice Typing Daemon Status" in res.output
        assert "IDLE" in res.output

        res_json = runner.invoke(cli, ["voice-typing", "status", "--json"])
        assert res_json.exit_code == 0
        assert '"state": "idle"' in res_json.output

    with patch("local_voice_studio.voice_typing.ipc.VoiceTypingIPCClient.toggle") as mock_toggle:
        mock_toggle.return_value = {"status": "ok", "state": "listening"}
        res = runner.invoke(cli, ["voice-typing", "toggle"])
        assert res.exit_code == 0
        assert "Voice typing toggled" in res.output
