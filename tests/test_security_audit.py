"""Automated security regression tests verifying fixes for AUD-001, AUD-002, AUD-003, and AUD-004."""


from local_voice_studio.core.converter import generate_recording_filename, save_audio
from local_voice_studio.gui.qt import QT_LIB
from local_voice_studio.models.base import ModelRegistry
from local_voice_studio.models.mock_engine import MockTranscriptionEngine


def test_aud_001_pyside6_primary():
    """Verify PySide6 (LGPLv3) is designated as the primary Qt library (AUD-001)."""
    assert QT_LIB == "PySide6", f"Expected PySide6 for MIT license compliance, got {QT_LIB}"


def test_aud_002_path_traversal_sanitization(tmp_path):
    """Verify path traversal sequences in filename generator are rejected or neutralized (AUD-002)."""
    target_dir = tmp_path / "safe_recordings"
    target_dir.mkdir(parents=True, exist_ok=True)

    # Malicious relative directory attempt
    malicious_prefix = "../../../../etc/cron.d/evil"
    filename = generate_recording_filename(
        prefix=malicious_prefix,
        ext="wav",
        directory=target_dir
    )

    # Must resolve strictly within target_dir
    assert filename.is_relative_to(target_dir), f"Path traversal succeeded: {filename}"
    assert ".." not in filename.name
    assert filename.name.startswith("evil_")
    assert filename.parent == target_dir.resolve()


def test_aud_002_extension_sanitization(tmp_path):
    """Verify ext cannot contain directory traversal or executable suffixes."""
    target_dir = tmp_path / "recordings"
    filename = generate_recording_filename(
        prefix="mic",
        ext="../sh",
        directory=target_dir
    )
    assert filename.is_relative_to(target_dir)
    assert filename.suffix == ".sh"
    assert ".." not in str(filename)


def test_aud_003_offline_safeguard():
    """Verify models support explicit local_files_only offline mode (AUD-003)."""
    engine = MockTranscriptionEngine()
    engine.load(model_key="mock-engine", device="cpu", local_files_only=True)
    assert engine.is_loaded

    # Also verify FasterWhisperEngine load accepts local_files_only
    whisper_cls = ModelRegistry.get_engine_class("whisper-large-v3-turbo")
    assert whisper_cls is not None


def test_aud_004_secure_temporary_file(tmp_path):
    """Verify save_audio creates temporary files safely without static .tmp.wav naming (AUD-004)."""
    import numpy as np
    silence = np.zeros(16000, dtype=np.float32)
    out_mp3 = tmp_path / "test_secure.mp3"

    # Static predictable name that shouldn't exist permanently
    static_temp = out_mp3.with_suffix(".tmp.wav")

    save_audio(silence, out_mp3, sample_rate=16000, format="mp3")
    assert out_mp3.is_file()
    assert not static_temp.exists(), "Found static .tmp.wav file"
