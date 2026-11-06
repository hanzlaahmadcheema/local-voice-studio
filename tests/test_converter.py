"""Unit tests for audio converter, metadata extraction, and multi-format export."""

import numpy as np
import pytest

from local_voice_studio.core.converter import (
    convert_audio,
    generate_recording_filename,
    get_audio_metadata,
    save_audio,
    validate_audio_file,
)


@pytest.fixture
def sample_sine_audio():
    """Generate 1.0 second 440Hz test sine wave at 16000Hz sample rate."""
    sr = 16000
    duration = 1.0
    t = np.linspace(0, duration, int(sr * duration), endpoint=False)
    data = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    return data, sr


def test_save_and_read_wav(sample_sine_audio, tmp_path):
    data, sr = sample_sine_audio
    wav_path = tmp_path / "test.wav"

    save_audio(data, wav_path, sample_rate=sr, format="wav")
    assert wav_path.is_file()
    assert validate_audio_file(wav_path)

    meta = get_audio_metadata(wav_path)
    assert meta.sample_rate == 16000
    assert meta.channels == 1
    assert abs(meta.duration_seconds - 1.0) < 0.05
    assert meta.bit_depth == 16


def test_save_flac_and_ogg(sample_sine_audio, tmp_path):
    data, sr = sample_sine_audio

    # FLAC
    flac_path = tmp_path / "test.flac"
    save_audio(data, flac_path, sample_rate=sr, format="flac")
    assert flac_path.is_file()
    assert validate_audio_file(flac_path)
    meta_flac = get_audio_metadata(flac_path)
    assert abs(meta_flac.duration_seconds - 1.0) < 0.05

    # OGG
    ogg_path = tmp_path / "test.ogg"
    save_audio(data, ogg_path, sample_rate=sr, format="ogg")
    assert ogg_path.is_file()
    assert validate_audio_file(ogg_path)


def test_convert_wav_to_mp3(sample_sine_audio, tmp_path):
    data, sr = sample_sine_audio
    wav_path = tmp_path / "input.wav"
    mp3_path = tmp_path / "output.mp3"

    save_audio(data, wav_path, sample_rate=sr, format="wav")
    convert_audio(wav_path, mp3_path, target_format="mp3", bitrate="192k")

    assert mp3_path.is_file()
    assert mp3_path.stat().st_size > 0
    assert validate_audio_file(mp3_path)
    meta = get_audio_metadata(mp3_path)
    assert abs(meta.duration_seconds - 1.0) < 0.15


def test_generate_recording_filename(tmp_path):
    path = generate_recording_filename(prefix="mic", ext="wav", directory=tmp_path)
    assert path.name.startswith("mic_")
    assert path.suffix == ".wav"
    assert path.parent == tmp_path


def test_invalid_file_validation(tmp_path):
    non_existent = tmp_path / "does_not_exist.wav"
    assert not validate_audio_file(non_existent)

    empty_file = tmp_path / "empty.wav"
    empty_file.touch()
    assert not validate_audio_file(empty_file)
