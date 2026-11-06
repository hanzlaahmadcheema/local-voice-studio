"""Unit tests for transcript export formatting (TXT, SRT, VTT, JSON) and Unicode handling."""

import json
import pytest

from local_voice_studio.core.exporter import TranscriptExporter, format_timestamp
from local_voice_studio.models.base import (
    TranscriptionResult,
    TranscriptionSegment,
    WordTiming,
)


@pytest.fixture
def sample_result_en():
    """Sample English transcription result with segments and word timings."""
    return TranscriptionResult(
        text="Hello world. Welcome to Local Voice Studio.",
        segments=[
            TranscriptionSegment(
                id=1,
                start=0.0,
                end=1.5,
                text="Hello world.",
                words=[
                    WordTiming("Hello", 0.0, 0.7, 0.98),
                    WordTiming("world.", 0.7, 1.5, 0.99),
                ],
            ),
            TranscriptionSegment(
                id=2,
                start=1.6,
                end=3.8,
                text="Welcome to Local Voice Studio.",
                words=[
                    WordTiming("Welcome", 1.6, 2.0, 0.95),
                    WordTiming("to", 2.0, 2.2, 0.99),
                    WordTiming("Local", 2.2, 2.7, 0.97),
                    WordTiming("Voice", 2.7, 3.1, 0.98),
                    WordTiming("Studio.", 3.1, 3.8, 0.99),
                ],
            ),
        ],
        language="en",
        duration=3.8,
        processing_time=0.45,
        real_time_factor=0.118,
        model_name="whisper-large-v3-turbo",
        device="cpu",
    )


@pytest.fixture
def sample_result_ur():
    """Sample Urdu transcription result verifying right-to-left Perso-Arabic unicode encoding."""
    return TranscriptionResult(
        text="یہ ایک ٹیسٹ آڈیو ہے۔ لوکل وائس اسٹوڈیو بہترین ہے۔",
        segments=[
            TranscriptionSegment(
                id=1,
                start=0.0,
                end=2.0,
                text="یہ ایک ٹیسٹ آڈیو ہے۔",
                words=[
                    WordTiming("یہ", 0.0, 0.3),
                    WordTiming("ایک", 0.3, 0.6),
                    WordTiming("ٹیسٹ", 0.6, 1.1),
                    WordTiming("آڈیو", 1.1, 1.6),
                    WordTiming("ہے۔", 1.6, 2.0),
                ],
            ),
            TranscriptionSegment(
                id=2,
                start=2.1,
                end=4.5,
                text="لوکل وائس اسٹوڈیو بہترین ہے۔",
                words=[
                    WordTiming("لوکل", 2.1, 2.6),
                    WordTiming("وائس", 2.6, 3.0),
                    WordTiming("اسٹوڈیو", 3.0, 3.6),
                    WordTiming("بہترین", 3.6, 4.1),
                    WordTiming("ہے۔", 4.1, 4.5),
                ],
            ),
        ],
        language="ur",
        duration=4.5,
        processing_time=0.62,
        real_time_factor=0.137,
        model_name="whisper-large-v3-turbo",
        device="cpu",
    )


def test_format_timestamp():
    # Exactly 0
    assert format_timestamp(0.0, ",") == "00:00:00,000"
    assert format_timestamp(0.0, ".") == "00:00:00.000"

    # 65.432 seconds = 1 minute 5 seconds 432 milliseconds
    assert format_timestamp(65.432, ",") == "00:01:05,432"
    assert format_timestamp(65.432, ".") == "00:01:05.432"

    # 3661.050 seconds = 1 hour 1 minute 1 second 50 milliseconds
    assert format_timestamp(3661.05, ",") == "01:01:01,050"


def test_export_txt(sample_result_en, tmp_path):
    txt_path = tmp_path / "transcript.txt"
    content = TranscriptExporter.to_txt(sample_result_en, include_timestamps=False, output_path=txt_path)
    assert "Hello world. Welcome to Local Voice Studio." in content
    assert txt_path.read_text(encoding="utf-8") == content

    # Test with timestamps
    content_ts = TranscriptExporter.to_txt(sample_result_en, include_timestamps=True)
    assert "[00:00:00.000 --> 00:00:01.500] Hello world." in content_ts


def test_export_srt(sample_result_en, tmp_path):
    srt_path = tmp_path / "subtitles.srt"
    content = TranscriptExporter.to_srt(sample_result_en, output_path=srt_path)

    assert "1\n00:00:00,000 --> 00:00:01,500\nHello world." in content
    assert "2\n00:00:01,600 --> 00:00:03,800\nWelcome to Local Voice Studio." in content
    assert srt_path.is_file()


def test_export_vtt(sample_result_en, tmp_path):
    vtt_path = tmp_path / "subtitles.vtt"
    content = TranscriptExporter.to_vtt(sample_result_en, output_path=vtt_path)

    assert content.startswith("WEBVTT\n")
    assert "00:00:00.000 --> 00:00:01.500\nHello world." in content
    assert vtt_path.is_file()


def test_export_json_and_urdu_unicode(sample_result_ur, tmp_path):
    json_path = tmp_path / "urdu_transcript.json"
    content = TranscriptExporter.to_json(sample_result_ur, output_path=json_path)

    # Validate JSON deserialization
    parsed = json.loads(content)
    assert parsed["schema_version"] == "1.0.0"
    assert parsed["language"] == "ur"
    assert parsed["model_name"] == "whisper-large-v3-turbo"
    assert len(parsed["segments"]) == 2
    assert parsed["segments"][0]["text"] == "یہ ایک ٹیسٹ آڈیو ہے۔"
    assert parsed["segments"][0]["words"][0]["word"] == "یہ"

    # Verify no escaped unicode like \u06... in the raw file
    raw_content = json_path.read_text(encoding="utf-8")
    assert "یہ ایک ٹیسٹ آڈیو ہے۔" in raw_content


def test_export_all_formats(sample_result_en, tmp_path):
    base_path = tmp_path / "output_bundle"
    files = TranscriptExporter.export_all(sample_result_en, base_path)

    assert set(files.keys()) == {"txt", "srt", "vtt", "json"}
    for ext, path in files.items():
        assert path.is_file()
        assert path.stat().st_size > 0
        assert path.suffix == f".{ext}"
