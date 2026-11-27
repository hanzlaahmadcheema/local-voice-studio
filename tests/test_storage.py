"""Unit tests for SQLite HistoryRepository, FTS5 full-text search, and multi-format export."""

import pytest

from local_voice_studio.storage.history import HistoryRepository


@pytest.fixture
def history_repo(tmp_path):
    db_file = tmp_path / "test_history.db"
    repo = HistoryRepository(db_path=db_file)
    yield repo
    repo.close()


def test_history_crud(history_repo):
    # Add record
    rec = history_repo.add_record(
        audio_path="/data/audio/recording1.wav",
        duration=12.5,
        model_name="whisper-tiny",
        language="en",
        text="Testing local voice studio persistent history storage.",
        segments=[
            {"id": 0, "start": 0.0, "end": 5.0, "text": "Testing local voice studio"},
            {"id": 1, "start": 5.0, "end": 12.5, "text": "persistent history storage."},
        ],
        processing_time=1.2,
        real_time_factor=0.096,
        metadata={"device": "cpu"},
    )

    assert rec.id is not None
    assert rec.audio_filename == "recording1.wav"
    assert rec.duration == 12.5
    assert len(rec.segments) == 2

    # Get record
    fetched = history_repo.get_record(rec.id)
    assert fetched is not None
    assert fetched.id == rec.id
    assert fetched.text == rec.text

    # Count & List
    count = history_repo.count_records()
    assert count == 1

    records = history_repo.list_records(limit=10)
    assert len(records) == 1
    assert records[0].id == rec.id

    # Delete record
    deleted = history_repo.delete_record(rec.id)
    assert deleted is True
    assert history_repo.get_record(rec.id) is None
    assert history_repo.count_records() == 0


def test_history_fts_search(history_repo):
    history_repo.add_record(
        audio_path="interview_dr_smith.mp3",
        duration=60.0,
        model_name="whisper-small",
        language="en",
        text="Dr. Smith discussed quantum computing algorithms and cybersecurity protocols.",
    )
    history_repo.add_record(
        audio_path="urdu_poetry_ghazal.wav",
        duration=45.0,
        model_name="whisper-large-v3-turbo",
        language="ur",
        text="یہ میر تقی میر کی خوبصورت غزل کا ایک شعر ہے۔",
    )
    history_repo.add_record(
        audio_path="standup_meeting.wav",
        duration=120.0,
        model_name="parakeet-ctc-0.6b",
        language="en",
        text="Sprint planning and backend database indexing tasks for the project.",
    )

    # Search quantum
    results_quantum = history_repo.search_records("quantum")
    assert len(results_quantum) == 1
    assert "Dr. Smith" in results_quantum[0].text

    # Search Urdu
    results_urdu = history_repo.search_records("غزل")
    assert len(results_urdu) == 1
    assert "شعر" in results_urdu[0].text

    # Search by filename
    results_filename = history_repo.search_records("interview")
    assert len(results_filename) == 1

    # Search non-matching
    assert len(history_repo.search_records("supercalifragilistic")) == 0


def test_history_export_formats(history_repo):
    rec = history_repo.add_record(
        audio_path="sample.wav",
        duration=10.0,
        model_name="mock-engine",
        language="en",
        text="Hello world speech recognition.",
        segments=[
            {"id": 0, "start": 0.0, "end": 4.5, "text": "Hello world"},
            {"id": 1, "start": 4.5, "end": 10.0, "text": "speech recognition."},
        ],
    )

    # SRT
    srt_out = history_repo.export_record(rec.id, format="srt")
    assert "00:00:00,000 --> 00:00:04,500" in srt_out
    assert "Hello world" in srt_out

    # VTT
    vtt_out = history_repo.export_record(rec.id, format="vtt")
    assert "WEBVTT" in vtt_out
    assert "00:00:00.000 --> 00:00:04.500" in vtt_out

    # TXT
    txt_out = history_repo.export_record(rec.id, format="txt")
    assert "Hello world" in txt_out

    # JSON
    json_out = history_repo.export_record(rec.id, format="json")
    assert '"schema_version": "1.0.0"' in json_out
