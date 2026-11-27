"""Two-pass real-time live streaming speech recognition engine.

Implements real-time word-by-word streaming hypothesis (interim pass) during active speech
and full contextual sentence finalization and correction (final pass) upon speaker pauses/silence.
"""

from __future__ import annotations

import collections
import logging
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.recorder import AudioRecorder
from local_voice_studio.models.base import BaseTranscriptionEngine
from local_voice_studio.server.model_service import ModelService, get_model_service

logger = logging.getLogger(__name__)


class LiveStreamingTranscriber:
    """Manages two-pass real-time live streaming speech recognition with VAD segmentation."""

    def __init__(
        self,
        model_service: Optional[ModelService] = None,
        model_key: Optional[str] = None,
        sample_rate: int = 16000,
        speech_threshold: float = 0.02,
        silence_threshold: float = 0.75,
        interim_interval: float = 0.5,
        min_speech_duration: float = 0.25,
        on_transcript_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        engine: Optional[BaseTranscriptionEngine] = None,
        sync_mode: bool = False,
    ):
        self.sample_rate = sample_rate
        self.speech_threshold = speech_threshold
        self.silence_threshold = silence_threshold
        self.interim_interval = interim_interval
        self.min_speech_duration = min_speech_duration
        self.on_transcript_callback = on_transcript_callback
        self.sync_mode = sync_mode

        self._model_service = model_service
        self._model_key = model_key.lower() if model_key else None
        self._engine_override = engine

        self._lock = threading.RLock()
        self._listeners: List[Callable[[Dict[str, Any]], None]] = []

        # Session lifecycle state
        self._is_active: bool = False
        self._is_paused: bool = False

        # VAD & Utterance state machine
        self._speech_active: bool = False
        self._current_utterance_chunks: List[np.ndarray] = []
        self._pre_speech_ring_buffer: collections.deque = collections.deque(maxlen=4)
        self._last_speech_time: float = 0.0
        self._last_interim_time: float = 0.0
        self._sentence_id: int = 0
        self._finalized_sentences: List[str] = []

        # Worker inference queue & thread
        self._work_queue: queue.Queue = queue.Queue()
        self._stop_worker_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

        if not self.sync_mode:
            self._start_worker()

    def _start_worker(self) -> None:
        if self._worker_thread is None or not self._worker_thread.is_alive():
            self._stop_worker_event.clear()
            self._worker_thread = threading.Thread(
                target=self._worker_loop,
                name="LiveTranscriberWorker",
                daemon=True,
            )
            self._worker_thread.start()

    def _stop_worker(self) -> None:
        self._stop_worker_event.set()
        self._work_queue.put(None)
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
            self._worker_thread = None

    # -------------------------------------------------------------------------
    # Properties & Model Management
    # -------------------------------------------------------------------------

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._is_active

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._is_paused

    @property
    def active_model_key(self) -> str:
        """Return the model key currently selected for live transcription."""
        with self._lock:
            if self._model_key:
                return self._model_key

        ms = self._model_service or get_model_service()
        if ms.is_loaded and ms.current_model_key:
            return ms.current_model_key

        try:
            config = get_settings_manager().config
            return getattr(config, "default_model", "whisper-large-v3-turbo")
        except Exception:
            return "whisper-large-v3-turbo"

    def set_model(self, model_key: str) -> None:
        """Update the model key used for ongoing or future live transcription passes."""
        with self._lock:
            self._model_key = model_key.lower().strip()
            logger.info("LiveStreamingTranscriber active model set to '%s'", self._model_key)

    def _get_engine(self, model_key: str) -> Optional[BaseTranscriptionEngine]:
        """Resolve or load the speech recognition engine instance."""
        if self._engine_override is not None:
            return self._engine_override

        ms = self._model_service or get_model_service()
        clean_key = model_key.lower()

        if ms.is_loaded and ms.current_model_key == clean_key:
            return ms.get_loaded_engine()

        try:
            return ms.load_model(clean_key)
        except Exception as e:
            logger.error("Failed to load engine for model '%s': %s", clean_key, e)
            if ms.is_loaded:
                return ms.get_loaded_engine()
            return None

    # -------------------------------------------------------------------------
    # Listener Subscription
    # -------------------------------------------------------------------------

    def add_transcript_listener(self, listener: Callable[[Dict[str, Any]], None]) -> None:
        """Subscribe to real-time transcript events (both interim and final)."""
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_transcript_listener(self, listener: Callable[[Dict[str, Any]], None]) -> None:
        """Unsubscribe from real-time transcript events."""
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def _emit_event(self, event_data: Dict[str, Any]) -> None:
        """Broadcast live transcription payload to all listeners and callback."""
        with self._lock:
            listeners = list(self._listeners)

        if self.on_transcript_callback is not None:
            try:
                self.on_transcript_callback(event_data)
            except Exception as e:
                logger.debug("Error in on_transcript_callback: %s", e)

        for listener in listeners:
            try:
                listener(event_data)
            except Exception as e:
                logger.debug("Error in transcript listener: %s", e)

    # -------------------------------------------------------------------------
    # Session Controls
    # -------------------------------------------------------------------------

    def start(self, model_key: Optional[str] = None) -> None:
        """Begin active live streaming transcription session."""
        with self._lock:
            if model_key:
                self.set_model(model_key)
            self._is_active = True
            self._is_paused = False
            self._speech_active = False
            self._current_utterance_chunks.clear()
            self._pre_speech_ring_buffer.clear()
            self._last_speech_time = 0.0
            self._last_interim_time = 0.0
            self._sentence_id = 0
            self._finalized_sentences.clear()

        if not self.sync_mode:
            self._start_worker()

        logger.info("LiveStreamingTranscriber started with model '%s'", self.active_model_key)

    def pause(self) -> None:
        """Pause live transcription processing."""
        with self._lock:
            self._is_paused = True
            logger.info("LiveStreamingTranscriber paused")

    def resume(self) -> None:
        """Resume paused live transcription processing."""
        with self._lock:
            self._is_paused = False
            self._last_speech_time = time.time()
            logger.info("LiveStreamingTranscriber resumed")

    def stop(self) -> List[str]:
        """Stop live transcription session, finalize any trailing speech utterance, and return sentences."""
        with self._lock:
            self._is_active = False
            self._is_paused = False
            remaining_chunks = list(self._current_utterance_chunks)
            if not remaining_chunks and self._pre_speech_ring_buffer:
                remaining_chunks = list(self._pre_speech_ring_buffer)
            self._current_utterance_chunks.clear()
            self._speech_active = False
            self._pre_speech_ring_buffer.clear()
            model_key = self.active_model_key

        if remaining_chunks:
            frames_count = sum(len(c) for c in remaining_chunks)
            if (frames_count / self.sample_rate) >= min(0.1, self.min_speech_duration):
                with self._lock:
                    self._sentence_id += 1
                    s_id = self._sentence_id
                audio_complete = np.concatenate(remaining_chunks)
                self._submit_task("final", audio_complete, model_key, s_id)

        self.wait_idle(timeout=10.0)

        with self._lock:
            return list(self._finalized_sentences)

    def reset(self) -> None:
        """Reset internal buffers and sentence history to idle state."""
        with self._lock:
            self._is_active = False
            self._is_paused = False
            self._speech_active = False
            self._current_utterance_chunks.clear()
            self._pre_speech_ring_buffer.clear()
            self._last_speech_time = 0.0
            self._last_interim_time = 0.0
            self._sentence_id = 0
            self._finalized_sentences.clear()

    def get_finalized_sentences(self) -> List[str]:
        """Return list of all finalized, corrected sentences captured in session."""
        with self._lock:
            return list(self._finalized_sentences)

    def get_full_transcript(self) -> str:
        """Assemble all finalized sentences into a single coherent text string."""
        with self._lock:
            return " ".join(self._finalized_sentences).strip()

    # -------------------------------------------------------------------------
    # Audio Chunk Processing (VAD & Two-Pass State Machine)
    # -------------------------------------------------------------------------

    def process_audio_chunk(self, chunk: np.ndarray) -> None:
        """Process incoming raw audio chunk from AudioRecorder."""
        with self._lock:
            if not self._is_active or self._is_paused:
                return

        if chunk is None or chunk.size == 0:
            return

        if chunk.ndim > 1:
            chunk_mono = chunk.mean(axis=1).astype(np.float32)
        else:
            chunk_mono = chunk.astype(np.float32)

        level = AudioRecorder.calculate_audio_level(chunk_mono)
        is_speech = level.normalized > self.speech_threshold
        now = time.time()
        model_key = self.active_model_key

        if is_speech:
            with self._lock:
                if not self._speech_active:
                    self._speech_active = True
                    # Prepend pre-speech ring buffer to prevent clipping first syllable
                    self._current_utterance_chunks = list(self._pre_speech_ring_buffer)
                    self._pre_speech_ring_buffer.clear()

                self._last_speech_time = now
                self._current_utterance_chunks.append(chunk_mono)
                frames_count = sum(len(c) for c in self._current_utterance_chunks)
                duration = frames_count / self.sample_rate

                trigger_interim = (
                    duration >= self.min_speech_duration
                    and (now - self._last_interim_time) >= self.interim_interval
                )
                if trigger_interim:
                    self._last_interim_time = now
                    audio_snapshot = np.concatenate(self._current_utterance_chunks)
                    s_id = self._sentence_id + 1

            if trigger_interim:
                self._submit_task("interim", audio_snapshot, model_key, s_id)

        else:  # Silence / ambient noise
            trigger_final = False
            audio_complete = None
            s_id = 0

            with self._lock:
                if self._speech_active:
                    self._current_utterance_chunks.append(chunk_mono)
                    silence_duration = now - self._last_speech_time

                    if silence_duration >= self.silence_threshold:
                        # Speaker stopped or paused: finalize utterance
                        self._speech_active = False
                        chunks_to_finalize = list(self._current_utterance_chunks)
                        self._current_utterance_chunks.clear()

                        frames_count = sum(len(c) for c in chunks_to_finalize)
                        total_dur = frames_count / self.sample_rate

                        if total_dur >= self.min_speech_duration:
                            self._sentence_id += 1
                            s_id = self._sentence_id
                            audio_complete = np.concatenate(chunks_to_finalize)
                            trigger_final = True
                else:
                    self._pre_speech_ring_buffer.append(chunk_mono)

            if trigger_final and audio_complete is not None:
                self._submit_task("final", audio_complete, model_key, s_id)

    # -------------------------------------------------------------------------
    # Inference Task Execution
    # -------------------------------------------------------------------------

    def _submit_task(self, task_type: str, audio: np.ndarray, model_key: str, sentence_id: int) -> None:
        if self.sync_mode:
            self._process_inference_task(task_type, audio, model_key, sentence_id)
        else:
            if task_type == "interim" and self._work_queue.qsize() > 1:
                # Drop outdated interim frames under heavy load
                logger.debug("Dropping stale interim transcription frame to keep pace")
                return
            self._work_queue.put((task_type, audio, model_key, sentence_id))

    def _worker_loop(self) -> None:
        while not self._stop_worker_event.is_set():
            try:
                task = self._work_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if task is None:
                self._work_queue.task_done()
                break

            task_type, audio, model_key, sentence_id = task
            try:
                self._process_inference_task(task_type, audio, model_key, sentence_id)
            except Exception as e:
                logger.error("Error executing live inference task '%s': %s", task_type, e)
            finally:
                self._work_queue.task_done()

    def _process_inference_task(
        self,
        task_type: str,
        audio: np.ndarray,
        model_key: str,
        sentence_id: int,
    ) -> None:
        engine = self._get_engine(model_key)
        if engine is None:
            logger.warning("No engine available for model key '%s'", model_key)
            return

        try:
            if task_type == "interim":
                res = engine.transcribe(
                    audio,
                    beam_size=1,
                    without_timestamps=True,
                    vad_filter=False,
                )
                text = res.text.strip()
                if text:
                    self._emit_event({
                        "event": "live_transcript",
                        "text": text,
                        "is_final": False,
                        "model": model_key,
                    })

            elif task_type == "final":
                res = engine.transcribe(
                    audio,
                    beam_size=5,
                    without_timestamps=False,
                    vad_filter=True,
                )
                text = res.text.strip()
                if text:
                    with self._lock:
                        self._finalized_sentences.append(text)
                    self._emit_event({
                        "event": "live_transcript",
                        "text": text,
                        "is_final": True,
                        "sentence_id": sentence_id,
                        "model": model_key,
                    })
        except Exception as e:
            logger.error("Inference execution error (%s, model=%s): %s", task_type, model_key, e)

    def wait_idle(self, timeout: float = 3.0) -> bool:
        """Wait until all pending queued inference tasks are finished."""
        if self.sync_mode:
            return True
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._work_queue.unfinished_tasks == 0:
                return True
            time.sleep(0.02)
        return self._work_queue.unfinished_tasks == 0


_global_live_transcriber: Optional[LiveStreamingTranscriber] = None
_live_transcriber_lock = threading.Lock()


def get_live_transcriber() -> LiveStreamingTranscriber:
    """Retrieve or initialize the global LiveStreamingTranscriber singleton."""
    global _global_live_transcriber
    with _live_transcriber_lock:
        if _global_live_transcriber is None:
            _global_live_transcriber = LiveStreamingTranscriber()
        return _global_live_transcriber
