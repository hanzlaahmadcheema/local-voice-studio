"""Unit and integration tests for Local Voice Studio FastAPI backend, REST endpoints, and WebSockets."""

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from local_voice_studio.config.manager import SettingsManager
from local_voice_studio.core.converter import save_audio
from local_voice_studio.models.base import ModelRegistry
from local_voice_studio.models.mock_engine import MockTranscriptionEngine
from local_voice_studio.server.app import app
from local_voice_studio.server.job_queue import JobStatus, get_job_queue
from local_voice_studio.storage.history import HistoryRepository, get_history_repository

# Ensure mock engine registered
ModelRegistry.register_engine("mock-engine", MockTranscriptionEngine)


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Fixture providing an isolated TestClient with sandboxed config and database paths."""
    test_config_path = tmp_path / "test_config.json"
    test_db_path = tmp_path / "test_history.db"

    # Configure isolated test settings
    sm = SettingsManager(config_path=test_config_path)
    sm.update_config({
        "default_model": "mock-engine",
        "storage_dir": str(tmp_path),
        "recordings_dir": str(tmp_path / "recordings"),
        "audio_backend": "virtual",
    })
    monkeypatch.setattr("local_voice_studio.config.manager._global_settings_manager", sm)

    # Configure isolated history repo
    repo = HistoryRepository(db_path=test_db_path)
    monkeypatch.setattr("local_voice_studio.storage.history._global_history_repo", repo)

    with TestClient(app) as test_client:
        yield test_client

    repo.close()


@pytest.fixture
def sample_wav_file(tmp_path):
    """Generate a clean synthetic WAV file for transcription tests."""
    import numpy as np
    audio_path = tmp_path / "sample_speech.wav"
    samples = np.zeros(16000, dtype=np.float32)  # 1 second of silence
    save_audio(samples, audio_path, sample_rate=16000, format="wav")
    return audio_path


# -------------------------------------------------------------------------
# Root & System API Tests
# -------------------------------------------------------------------------

def test_root_endpoint(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Local Voice Studio" in res.text
    assert "<!DOCTYPE html>" in res.text

    api_res = client.get("/api")
    assert api_res.status_code == 200
    data = api_res.json()
    assert data["name"] == "Local Voice Studio"
    assert data["status"] == "online"
    assert data["air_gapped"] is True


def test_system_health(client):
    res = client.get("/api/v1/system/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_system_info(client):
    res = client.get("/api/v1/system/info")
    assert res.status_code == 200
    data = res.json()
    assert data["service"] == "local-voice-studio"
    assert data["air_gapped"] is True
    assert "memory" in data
    assert "cpu_count" in data
    assert data["cpu_count"] >= 1
    assert "cuda" in data


def test_system_root_alias(client):
    """Test that /api/v1/system and /api/v1/system/ cleanly return system info (BUG-QA-001)."""
    res1 = client.get("/api/v1/system")
    assert res1.status_code == 200
    assert res1.json()["service"] == "local-voice-studio"

    res2 = client.get("/api/v1/system/")
    assert res2.status_code == 200
    assert res2.json()["service"] == "local-voice-studio"


def test_system_devices(client):
    res = client.get("/api/v1/system/devices")
    assert res.status_code == 200
    devices = res.json()
    assert isinstance(devices, list)
    assert len(devices) >= 1
    assert "name" in devices[0]


# -------------------------------------------------------------------------
# Configuration API Tests
# -------------------------------------------------------------------------

def test_config_lifecycle(client):
    # 1. Get initial config
    res = client.get("/api/v1/config")
    assert res.status_code == 200
    cfg = res.json()
    assert cfg["default_model"] == "mock-engine"
    assert cfg["theme"] == "dark"

    # 2. Update config
    update_res = client.put("/api/v1/config", json={
        "theme": "light",
        "default_model": "whisper-small",
        "threads": 6,
    })
    assert update_res.status_code == 200
    updated_cfg = update_res.json()
    assert updated_cfg["theme"] == "light"
    assert updated_cfg["default_model"] == "whisper-small"
    assert updated_cfg["threads"] == 6

    # Verify persistence via GET
    get_again = client.get("/api/v1/config")
    assert get_again.json()["theme"] == "light"

    # 3. Validation error on invalid theme / device
    invalid_res = client.put("/api/v1/config", json={"theme": "neon-glow"})
    assert invalid_res.status_code == 422

    # 4. Reset config
    reset_res = client.post("/api/v1/config/reset")
    assert reset_res.status_code == 200
    reset_cfg = reset_res.json()
    assert reset_cfg["theme"] == "dark"
    assert reset_cfg["default_model"] == "whisper-large-v3-turbo"


# -------------------------------------------------------------------------
# Models API Tests
# -------------------------------------------------------------------------

def test_models_catalog_and_lifecycle(client):
    # List models
    res = client.get("/api/v1/models")
    assert res.status_code == 200
    models = res.json()
    assert len(models) >= 5
    keys = [m["key"] for m in models]
    assert "whisper-tiny" in keys
    assert "mock-engine" in keys

    # Specific model details
    res_mock = client.get("/api/v1/models/mock-engine")
    assert res_mock.status_code == 200
    mock_data = res_mock.json()
    assert mock_data["name"] == "Mock Transcription Engine"

    # Non-existent model
    res_404 = client.get("/api/v1/models/non-existent-xyz")
    assert res_404.status_code == 404

    # Load mock model
    load_res = client.post("/api/v1/models/load", json={"model_key": "mock-engine"})
    assert load_res.status_code == 200
    assert load_res.json()["is_loaded"] is True

    # Unload model
    unload_res = client.post("/api/v1/models/unload")
    assert unload_res.status_code == 200
    assert unload_res.json()["is_loaded"] is False

    # Download mock model
    dl_res = client.post("/api/v1/models/download", json={"model_key": "mock-engine"})
    assert dl_res.status_code == 200
    assert dl_res.json()["success"] is True


# -------------------------------------------------------------------------
# Synchronous & Asynchronous Transcription API Tests
# -------------------------------------------------------------------------

def test_transcribe_synchronous_upload(client, sample_wav_file):
    with open(sample_wav_file, "rb") as f:
        res = client.post(
            "/api/v1/transcribe",
            files={"file": ("speech.wav", f, "audio/wav")},
            data={"model": "mock-engine", "language": "en", "async_job": "false"},
        )
    assert res.status_code == 200
    data = res.json()
    assert "text" in data
    assert "Local Voice Studio" in data["text"]
    assert "segments" in data
    assert len(data["segments"]) >= 1
    assert data["history_id"] is not None


def test_transcribe_synchronous_path(client, sample_wav_file):
    res = client.post(
        "/api/v1/transcribe/path",
        json={
            "audio_path": str(sample_wav_file),
            "model": "mock-engine",
            "language": "ur",
            "beam_size": 1,
            "async_job": False,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "لوکل وائس اسٹوڈیو" in data["text"]
    assert data["language"] == "ur"
    assert data["history_id"] is not None


def test_transcribe_async_upload_and_job_lifecycle(client, sample_wav_file):
    with open(sample_wav_file, "rb") as f:
        res = client.post(
            "/api/v1/transcribe",
            files={"file": ("speech.wav", f, "audio/wav")},
            data={"model": "mock-engine", "language": "en", "async_job": "true"},
        )
    assert res.status_code == 200
    data = res.json()
    assert "job_id" in data
    job_id = data["job_id"]
    assert data["status"] in (JobStatus.QUEUED.value, JobStatus.PROCESSING.value)

    # Poll job status
    deadline = time.time() + 5.0
    completed = False
    while time.time() < deadline:
        job_res = client.get(f"/api/v1/jobs/{job_id}")
        assert job_res.status_code == 200
        job_data = job_res.json()
        if job_data["status"] == JobStatus.COMPLETED.value:
            completed = True
            assert job_data["result"] is not None
            assert "Local Voice Studio" in job_data["result"]["text"]
            assert job_data["history_id"] is not None
            break
        time.sleep(0.1)

    assert completed, "Background transcription job did not complete within timeout"


def test_job_cancel_endpoint(client, sample_wav_file):
    job_queue = get_job_queue()
    job = job_queue.submit_job(sample_wav_file, model_name="mock-engine")

    cancel_res = client.post(f"/api/v1/jobs/{job.id}/cancel")
    assert cancel_res.status_code in (200, 400)  # 200 if cancelled in time, 400 if already finished


def test_jobs_list_and_clear(client, sample_wav_file):
    res = client.get("/api/v1/jobs")
    assert res.status_code == 200
    jobs = res.json()
    assert isinstance(jobs, list)

    del_res = client.delete("/api/v1/jobs")
    assert del_res.status_code == 200
    assert "cleared_count" in del_res.json()


# -------------------------------------------------------------------------
# History Storage & FTS Search API Tests
# -------------------------------------------------------------------------

def test_history_crud_and_export(client):
    repo = get_history_repository()
    # Seed records
    rec1 = repo.add_record(
        audio_path="/tmp/urdu_meeting.wav",
        duration=15.0,
        model_name="whisper-small",
        language="ur",
        text="یہ ایک اردو میٹنگ کا آڈیو ریکارڈ ہے۔",
        segments=[{"id": 0, "start": 0.0, "end": 15.0, "text": "یہ ایک اردو میٹنگ کا آڈیو ریکارڈ ہے۔"}],
    )
    repo.add_record(
        audio_path="/tmp/english_keynote.wav",
        duration=30.0,
        model_name="whisper-tiny",
        language="en",
        text="Welcome to the keynote speech about artificial intelligence and voice processing.",
        segments=[{"id": 0, "start": 0.0, "end": 30.0, "text": "Welcome to the keynote speech."}],
    )

    # 1. List history
    list_res = client.get("/api/v1/history?limit=10")
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert list_data["total"] >= 2
    assert len(list_data["records"]) >= 2

    # 2. Search history
    search_res = client.get("/api/v1/history/search?q=keynote")
    assert search_res.status_code == 200
    search_data = search_res.json()
    assert search_data["count"] >= 1
    assert "artificial intelligence" in search_data["records"][0]["text"]

    # Search Urdu
    search_ur = client.get("/api/v1/history/search?q=میٹنگ")
    assert search_ur.status_code == 200
    assert search_ur.json()["count"] >= 1

    # 3. Get single record
    get_res = client.get(f"/api/v1/history/{rec1.id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == rec1.id

    # 4. Export record
    srt_res = client.get(f"/api/v1/history/{rec1.id}/export?format=srt")
    assert srt_res.status_code == 200
    assert "00:00:00,000 --> 00:00:15,000" in srt_res.text

    vtt_res = client.get(f"/api/v1/history/{rec1.id}/export?format=vtt")
    assert vtt_res.status_code == 200
    assert "WEBVTT" in vtt_res.text

    txt_res = client.get(f"/api/v1/history/{rec1.id}/export?format=txt")
    assert txt_res.status_code == 200
    assert "اردو میٹنگ" in txt_res.text

    # 5. Delete record
    del_res = client.delete(f"/api/v1/history/{rec1.id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/v1/history/{rec1.id}").status_code == 404

    # 6. Clear history
    clear_res = client.delete("/api/v1/history")
    assert clear_res.status_code == 200
    assert client.get("/api/v1/history").json()["total"] == 0


# -------------------------------------------------------------------------
# Recording API Tests (Virtual Backend)
# -------------------------------------------------------------------------

def test_recording_api_lifecycle(client):
    # Initial status
    status_res = client.get("/api/v1/record/status")
    assert status_res.status_code == 200
    assert status_res.json()["state"] == "idle"

    # Start recording
    start_res = client.post("/api/v1/record/start", json={"backend": "virtual", "sample_rate": 16000})
    assert start_res.status_code == 200
    assert start_res.json()["state"] == "recording"

    # Pause recording
    pause_res = client.post("/api/v1/record/pause")
    assert pause_res.status_code == 200
    assert pause_res.json()["state"] == "paused"

    # Resume recording
    resume_res = client.post("/api/v1/record/resume")
    assert resume_res.status_code == 200
    assert resume_res.json()["state"] == "recording"

    # Stop recording
    stop_res = client.post("/api/v1/record/stop", json={"format": "wav"})
    assert stop_res.status_code == 200
    stop_data = stop_res.json()
    assert stop_data["status"] == "stopped"
    assert Path(stop_data["output_path"]).is_file()


# -------------------------------------------------------------------------
# WebSocket Endpoints Tests
# -------------------------------------------------------------------------

def test_websocket_jobs_stream(client):
    with client.websocket_connect("/api/v1/ws/jobs") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "connected"
        assert msg["channel"] == "jobs"

        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"


def test_websocket_live_stream(client):
    with client.websocket_connect("/api/v1/ws/live") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "connected"
        assert msg["channel"] == "live"

        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"
