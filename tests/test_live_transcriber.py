"""Automated tests for two-pass real-time live streaming speech recognition and WebSocket events."""

from __future__ import annotations

import time
from typing import Any, Dict, List
import numpy as np
from fastapi.testclient import TestClient

from local_voice_studio.models.base import BaseTranscriptionEngine, TranscriptionResult, TranscriptionSegment
from local_voice_studio.server.app import app
from local_voice_studio.server.live_transcriber import LiveStreamingTranscriber
from local_voice_studio.server.record_service import RecordService
from local_voice_studio.server.routes.ws import manager


def _generate_speech_chunk(sample_rate: int = 16000, chunk_size: int = 1024, amplitude: float = 0.25) -> np.ndarray:
    """Generate synthetic high-amplitude audio chunk that trips speech VAD (normalized > 0.02)."""
    t = np.linspace(0, chunk_size / sample_rate, chunk_size, endpoint=False)
    # 440 Hz + harmonics
    wave = (np.sin(2 * np.pi * 440 * t) * 0.7 + np.sin(2 * np.pi * 880 * t) * 0.3) * amplitude
    return wave.astype(np.float32)


def _generate_silence_chunk(chunk_size: int = 1024) -> np.ndarray:
    """Generate near-zero audio chunk simulating silence (normalized < 0.02)."""
    return np.zeros(chunk_size, dtype=np.float32)


class DummyLiveEngine(BaseTranscriptionEngine):
    """Deterministic dummy engine simulating distinct interim vs final outputs."""

    def __init__(self):
        super().__init__()
        self.is_loaded = True
        self.current_model_key = "dummy-model"

    def load(self, model_key="dummy-model", device="cpu", compute_type="int8", local_files_only=False):
        self.is_loaded = True

    def unload(self):
        self.is_loaded = False

    def is_available(self) -> bool:
        return True

    def transcribe(
        self,
        audio_path,
        language=None,
        task="transcribe",
        progress_callback=None,
        beam_size=5,
        without_timestamps=False,
        vad_filter=True,
        word_timestamps=True,
    ) -> TranscriptionResult:
        if beam_size == 1 or without_timestamps:
            text = "live interim words"
        else:
            text = "Live finalized sentence with full punctuation."

        return TranscriptionResult(
            text=text,
            segments=[
                TranscriptionSegment(id=0, start=0.0, end=1.0, text=text)
            ],
            language="en",
            duration=1.0,
            processing_time=0.01,
            real_time_factor=0.01,
            model_name="dummy-model",
            device="cpu",
        )


def test_live_transcriber_initialization():
    engine = DummyLiveEngine()
    transcriber = LiveStreamingTranscriber(engine=engine, model_key="whisper-tiny", sync_mode=True)

    assert transcriber.active_model_key == "whisper-tiny"
    assert not transcriber.is_active
    assert not transcriber.is_paused
    assert transcriber.get_finalized_sentences() == []
    assert transcriber.get_full_transcript() == ""

    transcriber.set_model("whisper-base")
    assert transcriber.active_model_key == "whisper-base"


def test_interim_pass_emission():
    engine = DummyLiveEngine()
    events: List[Dict[str, Any]] = []

    transcriber = LiveStreamingTranscriber(
        engine=engine,
        model_key="whisper-tiny",
        speech_threshold=0.02,
        silence_threshold=0.75,
        interim_interval=0.1,  # Short interval for quick test
        min_speech_duration=0.1,
        sync_mode=True,
    )
    transcriber.add_transcript_listener(events.append)
    transcriber.start()

    # Feed 10 speech chunks (~0.64s total audio)
    for _ in range(10):
        chunk = _generate_speech_chunk()
        transcriber.process_audio_chunk(chunk)

    # Filter interim events
    interim_events = [e for e in events if e.get("is_final") is False]
    assert len(interim_events) >= 1

    first_interim = interim_events[0]
    assert first_interim["event"] == "live_transcript"
    assert first_interim["is_final"] is False
    assert first_interim["text"] == "live interim words"
    assert first_interim["model"] == "whisper-tiny"


def test_final_correction_pass_on_silence():
    engine = DummyLiveEngine()
    events: List[Dict[str, Any]] = []

    transcriber = LiveStreamingTranscriber(
        engine=engine,
        model_key="whisper-tiny",
        speech_threshold=0.02,
        silence_threshold=0.1,  # Fast 100ms threshold for test
        interim_interval=0.05,
        min_speech_duration=0.1,
        sync_mode=True,
    )
    transcriber.add_transcript_listener(events.append)
    transcriber.start()

    # 1. Feed speech
    for _ in range(6):
        transcriber.process_audio_chunk(_generate_speech_chunk())

    # 2. Wait to exceed silence threshold, then feed silence chunk
    time.sleep(0.12)
    transcriber.process_audio_chunk(_generate_silence_chunk())

    # Filter final events
    final_events = [e for e in events if e.get("is_final") is True]
    assert len(final_events) == 1

    final_event = final_events[0]
    assert final_event["event"] == "live_transcript"
    assert final_event["is_final"] is True
    assert final_event["sentence_id"] == 1
    assert final_event["text"] == "Live finalized sentence with full punctuation."
    assert final_event["model"] == "whisper-tiny"

    # Verify internal finalized sentence store
    assert len(transcriber.get_finalized_sentences()) == 1
    assert transcriber.get_finalized_sentences()[0] == "Live finalized sentence with full punctuation."
    assert transcriber.get_full_transcript() == "Live finalized sentence with full punctuation."


def test_multiple_sentences_and_stop():
    engine = DummyLiveEngine()
    events: List[Dict[str, Any]] = []

    transcriber = LiveStreamingTranscriber(
        engine=engine,
        model_key="whisper-tiny",
        speech_threshold=0.02,
        silence_threshold=0.1,
        interim_interval=0.05,
        min_speech_duration=0.1,
        sync_mode=True,
    )
    transcriber.add_transcript_listener(events.append)
    transcriber.start()

    # Sentence 1: speech + silence
    for _ in range(5):
        transcriber.process_audio_chunk(_generate_speech_chunk())
    time.sleep(0.12)
    transcriber.process_audio_chunk(_generate_silence_chunk())

    # Sentence 2: speech (no trailing silence, stopped directly)
    for _ in range(5):
        transcriber.process_audio_chunk(_generate_speech_chunk())

    sentences = transcriber.stop()
    assert len(sentences) == 2
    assert transcriber.get_full_transcript() == (
        "Live finalized sentence with full punctuation. Live finalized sentence with full punctuation."
    )


def test_pause_and_resume_lifecycle():
    engine = DummyLiveEngine()
    events: List[Dict[str, Any]] = []

    transcriber = LiveStreamingTranscriber(
        engine=engine,
        model_key="whisper-tiny",
        speech_threshold=0.02,
        sync_mode=True,
    )
    transcriber.add_transcript_listener(events.append)
    transcriber.start()

    transcriber.pause()
    assert transcriber.is_paused

    # Chunks during pause should be dropped
    for _ in range(5):
        transcriber.process_audio_chunk(_generate_speech_chunk())
    assert len(events) == 0

    transcriber.resume()
    assert not transcriber.is_paused


def test_record_service_with_live_transcription():
    from pathlib import Path

    engine = DummyLiveEngine()
    transcriber = LiveStreamingTranscriber(
        engine=engine,
        model_key="whisper-small",
        speech_threshold=0.02,
        silence_threshold=0.75,
        sync_mode=True,
    )
    service = RecordService(live_transcriber=transcriber)

    status = service.start_recording(backend="virtual", model="whisper-small")
    assert status["state"] == "recording"
    assert status["model"] == "whisper-small"

    stat = service.get_status()
    assert stat["model"] == "whisper-small"
    assert stat["sentences_count"] == 0

    stop_res = service.stop_recording(output_path="test_live_rec.wav")
    assert stop_res["status"] == "stopped"
    assert "finalized_sentences" in stop_res
    assert "live_transcript" in stop_res
    assert stop_res["model"] == "whisper-small"

    # Clean up generated test recording
    if "output_path" in stop_res:
        p = Path(stop_res["output_path"])
        if p.exists():
            p.unlink()


def test_api_record_model_endpoints():
    client = TestClient(app)

    # 1. Get current model
    res = client.get("/api/v1/record/model")
    assert res.status_code == 200
    data = res.json()
    assert "model" in data

    # 2. Update model
    res2 = client.post("/api/v1/record/model", json={"model": "whisper-small"})
    assert res2.status_code == 200
    assert res2.json()["model"] == "whisper-small"

    # Verify persistence
    res3 = client.get("/api/v1/record/model")
    assert res3.json()["model"] == "whisper-small"

    # Reset back to whisper-large-v3-turbo
    client.post("/api/v1/record/model", json={"model": "whisper-large-v3-turbo"})


def test_record_service_saved_file_fallback_on_zero_sentences():
    from pathlib import Path

    class FallbackTestEngine(BaseTranscriptionEngine):
        def __init__(self):
            super().__init__()
            self.is_loaded = True
            self.current_model_key = "dummy-fallback"

        def load(self, model_key="dummy-fallback", device="cpu", compute_type="int8", local_files_only=False):
            self.is_loaded = True

        def unload(self):
            self.is_loaded = False

        def is_available(self) -> bool:
            return True

        def transcribe(
            self,
            audio_path,
            language=None,
            task="transcribe",
            progress_callback=None,
            beam_size=5,
            without_timestamps=False,
            vad_filter=True,
            word_timestamps=True,
        ) -> TranscriptionResult:
            return TranscriptionResult(
                text="Recovered speech from saved audio file.",
                segments=[
                    TranscriptionSegment(id=0, start=0.0, end=1.0, text="Recovered speech from saved audio file.")
                ],
                language="en",
                duration=1.0,
                processing_time=0.01,
                real_time_factor=0.01,
                model_name="dummy-fallback",
                device="cpu",
            )

    engine = FallbackTestEngine()
    transcriber = LiveStreamingTranscriber(
        engine=engine,
        model_key="dummy-fallback",
        sync_mode=True,
    )
    service = RecordService(live_transcriber=transcriber)

    service.start_recording(backend="virtual", model="dummy-fallback")
    time.sleep(0.55)

    stop_res = service.stop_recording(output_path="test_fallback_rec.wav")
    assert stop_res["status"] == "stopped"
    assert len(stop_res["finalized_sentences"]) > 0
    assert stop_res["finalized_sentences"] == ["Recovered speech from saved audio file."]
    assert stop_res["live_transcript"] == "Recovered speech from saved audio file."

    if "output_path" in stop_res:
        p = Path(stop_res["output_path"])
        if p.exists():
            p.unlink()


def test_record_service_classic_record_save_flow():
    from pathlib import Path

    service = RecordService(enable_streaming=False)
    status = service.start_recording(backend="virtual", model="whisper-large-v3-turbo")
    assert status["state"] == "recording"
    assert status["model"] == "whisper-large-v3-turbo"

    stop_res = service.stop_recording(output_path="test_classic_rec.wav")
    assert stop_res["status"] == "stopped"
    assert "output_path" in stop_res
    p = Path(stop_res["output_path"])
    assert p.exists()
    assert stop_res["finalized_sentences"] == []
    p.unlink()


def test_connection_manager_live_transcript_broadcast():
    # Test that ConnectionManager formats live transcript events without crashing
    payload = {
        "event": "live_transcript",
        "text": "test broadcast",
        "is_final": True,
        "sentence_id": 1,
        "model": "whisper-tiny",
    }
    # With no active WebSocket subscribers, broadcast exits safely
    manager.broadcast_transcript_event(payload)
