"""Server-side recording controller wrapping AudioRecorder with thread-safety and VU meter callbacks."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.converter import generate_recording_filename
from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
    AudioRecorderError,
    RecorderState,
)
from local_voice_studio.server.live_transcriber import (
    LiveStreamingTranscriber,
    get_live_transcriber,
)

logger = logging.getLogger(__name__)


class RecordService:
    """Manages server-side microphone audio recording sessions and live VU level streaming."""

    def __init__(
        self,
        live_transcriber: Optional[LiveStreamingTranscriber] = None,
        enable_streaming: Optional[bool] = None,
    ):
        self._lock = threading.RLock()
        self._level_listeners: List[Callable[[AudioLevelInfo], None]] = []
        self._latest_level: AudioLevelInfo = AudioLevelInfo(
            rms=0.0,
            peak=0.0,
            dbfs=-96.0,
            normalized=0.0,
            timestamp=time.time(),
        )
        self._live_transcriber = live_transcriber or get_live_transcriber()
        if enable_streaming is not None:
            self._enable_streaming = enable_streaming
        else:
            self._enable_streaming = live_transcriber is not None

        self._recorder = AudioRecorder(
            on_level_callback=self._on_audio_level,
            on_chunk_callback=self._on_audio_chunk,
        )

    @property
    def live_transcriber(self) -> LiveStreamingTranscriber:
        return self._live_transcriber

    def _on_audio_chunk(self, chunk: Any) -> None:
        if not self._enable_streaming:
            return
        try:
            self._live_transcriber.process_audio_chunk(chunk)
        except Exception as e:
            logger.debug("Error forwarding chunk to LiveStreamingTranscriber: %s", e)

    def _on_audio_level(self, level: AudioLevelInfo) -> None:
        with self._lock:
            self._latest_level = level
            listeners = list(self._level_listeners)
        for listener in listeners:
            try:
                listener(level)
            except Exception as e:
                logger.debug("Level listener callback error: %s", e)

    def add_level_listener(self, listener: Callable[[AudioLevelInfo], None]) -> None:
        with self._lock:
            if listener not in self._level_listeners:
                self._level_listeners.append(listener)

    def remove_level_listener(self, listener: Callable[[AudioLevelInfo], None]) -> None:
        with self._lock:
            if listener in self._level_listeners:
                self._level_listeners.remove(listener)

    @property
    def state(self) -> RecorderState:
        return self._recorder.state

    @property
    def current_duration(self) -> float:
        return self._recorder.get_elapsed_time()

    @property
    def current_level(self) -> AudioLevelInfo:
        with self._lock:
            return self._latest_level

    def get_status(self) -> Dict[str, Any]:
        """Return current recorder state, duration, model, and level metrics."""
        level = self.current_level
        return {
            "state": self.state.value,
            "duration_seconds": round(self.current_duration, 2),
            "level": {
                "rms": round(level.rms, 4),
                "peak": round(level.peak, 4),
                "dbfs": round(level.dbfs, 2),
                "normalized": round(level.normalized, 4),
            },
            "backend": self._recorder.active_backend_name,
            "model": self._live_transcriber.active_model_key,
            "sentences_count": len(self._live_transcriber.get_finalized_sentences()) if self._enable_streaming else 0,
        }

    def start_recording(
        self,
        device: Optional[Union[int, str]] = None,
        sample_rate: Optional[int] = None,
        channels: Optional[int] = None,
        backend: Optional[str] = None,
        model: Optional[str] = None,
        enable_streaming: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Start a new recording session."""
        with self._lock:
            config = get_settings_manager().config
            sr = sample_rate or config.sample_rate
            ch = channels or config.channels
            dev = device if device is not None else config.audio_device
            back = backend or config.audio_backend

            self._recorder.sample_rate = sr
            self._recorder.channels = ch
            self._recorder.backend_preference = back

            if enable_streaming is not None:
                self._enable_streaming = enable_streaming

            if model:
                self._live_transcriber.set_model(model)
            if self._enable_streaming:
                self._live_transcriber.start()

            self._recorder.start(device=dev)
            return self.get_status()

    def pause_recording(self) -> Dict[str, Any]:
        """Pause active recording."""
        with self._lock:
            self._recorder.pause()
            if self._enable_streaming:
                self._live_transcriber.pause()
            return self.get_status()

    def resume_recording(self) -> Dict[str, Any]:
        """Resume paused recording."""
        with self._lock:
            self._recorder.resume()
            if self._enable_streaming:
                self._live_transcriber.resume()
            return self.get_status()

    def stop_recording(
        self,
        output_path: Optional[Union[str, Path]] = None,
        format: str = "wav",
    ) -> Dict[str, Any]:
        """Stop recording and save audio file to disk."""
        with self._lock:
            config = get_settings_manager().config
            recordings_dir = Path(config.recordings_dir).resolve()
            recordings_dir.mkdir(parents=True, exist_ok=True)

            if output_path is not None:
                candidate = Path(output_path)
                resolved = candidate.resolve() if candidate.is_absolute() else (recordings_dir / candidate).resolve()
                if not resolved.is_relative_to(recordings_dir):
                    raise AudioRecorderError(
                        f"Security violation: output_path must reside within recordings_dir ({recordings_dir})"
                    )
                save_dest = resolved
            else:
                save_dest = generate_recording_filename(
                    prefix="recording",
                    ext=format,
                    directory=recordings_dir,
                )

            duration_before_stop = self.current_duration
            self._recorder.stop()
            saved_path = self._recorder.save(output_path=save_dest, format=format)
            meta = self._recorder.get_metadata()

            finalized_sentences: List[str] = []
            live_transcript: str = ""

            if self._enable_streaming:
                finalized_sentences = self._live_transcriber.stop()
                live_transcript = " ".join(finalized_sentences).strip()

                # Automatic fallback: if zero sentences captured from streaming but audio was recorded
                if len(finalized_sentences) == 0 and duration_before_stop >= 0.5:
                    try:
                        from local_voice_studio.server.model_service import get_model_service

                        model_svc = get_model_service()
                        model_key = self._live_transcriber.active_model_key
                        if getattr(self._live_transcriber, "_engine_override", None) is not None:
                            engine = self._live_transcriber._engine_override
                        elif model_svc.is_loaded and model_svc.current_model_key == model_key:
                            engine = model_svc.get_loaded_engine()
                        else:
                            engine = model_svc.load_model(model_key)

                        if engine is not None:
                            res = engine.transcribe(saved_path)
                            recovered: List[str] = []

                            # Extract from segments if available
                            if getattr(res, "segments", None):
                                for seg in res.segments:
                                    seg_txt = getattr(seg, "text", "").strip()
                                    if seg_txt:
                                        recovered.append(seg_txt)

                            # Otherwise split result.text by punctuation
                            if not recovered and getattr(res, "text", None):
                                import re

                                parts = [p.strip() for p in re.split(r"[.?!।\n]+", res.text) if p.strip()]
                                if parts:
                                    recovered = parts
                                elif res.text.strip():
                                    recovered = [res.text.strip()]

                            if recovered:
                                finalized_sentences = recovered
                                live_transcript = (
                                    res.text.strip() if getattr(res, "text", None) else " ".join(finalized_sentences).strip()
                                )
                                logger.info(
                                    "Fallback file transcription executed for %s, recovered %d sentences",
                                    saved_path.name,
                                    len(finalized_sentences),
                                )
                    except Exception as e:
                        logger.warning("Fallback file transcription failed for %s: %s", saved_path, e)

            return {
                "status": "stopped",
                "output_path": str(saved_path),
                "filename": saved_path.name,
                "duration_seconds": round(duration_before_stop, 3),
                "sample_rate": meta.sample_rate,
                "channels": meta.channels,
                "backend_used": meta.backend_used,
                "finalized_sentences": finalized_sentences,
                "live_transcript": live_transcript,
                "model": self._live_transcriber.active_model_key,
            }


_global_record_service: Optional[RecordService] = None
_record_lock = threading.Lock()


def get_record_service() -> RecordService:
    """Retrieve or initialize the global RecordService instance."""
    global _global_record_service
    with _record_lock:
        if _global_record_service is None:
            _global_record_service = RecordService()
        return _global_record_service
