"""Core Voice Typing Service with Adaptive VAD and In-Memory Execution.

Manages recording lifecycle, silence detection, in-memory audio buffering,
offline Whisper transcription, text injection, and audio feedback chimes.
"""

from __future__ import annotations

import enum
import logging
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
)
from local_voice_studio.models.base import BaseTranscriptionEngine
from local_voice_studio.voice_typing.chimes import play_feedback_tone
from local_voice_studio.voice_typing.injector import TextInjector

logger = logging.getLogger(__name__)

URDU_INITIAL_PROMPT = "یہ ایک اردو گفتگو ہے جس میں اردو زبان بولی گئی ہے۔"


class VoiceTypingState(str, enum.Enum):
    """Deterministic states of the Voice Typing Engine lifecycle."""

    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    INSERTED = "inserted"
    COPIED_TO_CLIPBOARD = "copied_to_clipboard"
    ERROR = "error"


class VoiceTypingService:
    """Coordinates voice typing capture, VAD silence auto-stop, Whisper inference, and text injection."""

    def __init__(
        self,
        language: Optional[str] = None,
        model_key: Optional[str] = None,
        vad_timeout: Optional[float] = None,
        injector: Optional[TextInjector] = None,
    ):
        self._lock = threading.RLock()
        self._state: VoiceTypingState = VoiceTypingState.IDLE
        self._error_message: Optional[str] = None
        self._last_toggle_time: float = 0.0
        self._auto_stop_triggered: bool = False
        self._cancel_event = threading.Event()

        cfg = get_settings_manager().config
        self.language: Optional[str] = language or (cfg.language if cfg.language != "auto" else None)
        self.model_key: str = model_key or cfg.default_model
        self.vad_enabled: bool = getattr(cfg, "voice_typing_vad_enabled", True)
        self.vad_timeout: float = vad_timeout if vad_timeout is not None else getattr(cfg, "voice_typing_vad_timeout", 1.2)
        self.sound_feedback: bool = getattr(cfg, "voice_typing_sound_feedback", True)

        self.injector = injector or TextInjector(
            insertion_mode=getattr(cfg, "voice_typing_insertion_mode", "auto_insert"),
            restore_clipboard=getattr(cfg, "voice_typing_restore_clipboard", True),
            restore_delay_ms=getattr(cfg, "voice_typing_restore_delay_ms", 250),
        )

        # Audio capture engine
        self.recorder = AudioRecorder(
            sample_rate=16000,
            channels=1,
            backend_preference=getattr(cfg, "audio_backend", "auto"),
            on_level_callback=self._on_audio_level,
            on_state_change=self._on_recorder_state_change,
        )

        # In-memory audio buffers
        self._audio_chunks: List[np.ndarray] = []
        self._session_start_time: float = 0.0

        # Adaptive Energy VAD state
        self._speech_detected: bool = False
        self._noise_floor: float = 0.01  # Initial noise floor estimate
        self._last_speech_time: float = 0.0
        self._silence_start_time: Optional[float] = None

        # Recent history buffer (last 10 items)
        self._history: List[Dict[str, Any]] = []

        # Callbacks
        self._state_listeners: List[Callable[[VoiceTypingState, Optional[str]], None]] = []
        self._level_listeners: List[Callable[[AudioLevelInfo], None]] = []
        self._result_listeners: List[Callable[[Dict[str, Any]], None]] = []

        # Connect recorder callbacks
        self.recorder.add_chunk_listener(self._on_audio_chunk)

    @property
    def state(self) -> VoiceTypingState:
        with self._lock:
            return self._state

    @property
    def error_message(self) -> Optional[str]:
        with self._lock:
            return self._error_message

    def get_recent_history(self) -> List[Dict[str, Any]]:
        """Return the last 10 voice typing transcription records."""
        with self._lock:
            return list(self._history)

    def recopy_transcript(self, item_id: str) -> bool:
        """Re-copy a past transcript into the system clipboard by ID."""
        with self._lock:
            for item in self._history:
                if item.get("id") == item_id:
                    self.injector._set_clipboard_text(item.get("text", ""))
                    return True
        return False

    def add_state_listener(self, cb: Callable[[VoiceTypingState, Optional[str]], None]) -> None:
        with self._lock:
            if cb not in self._state_listeners:
                self._state_listeners.append(cb)

    def remove_state_listener(self, cb: Callable[[VoiceTypingState, Optional[str]], None]) -> None:
        with self._lock:
            if cb in self._state_listeners:
                self._state_listeners.remove(cb)

    def add_level_listener(self, cb: Callable[[AudioLevelInfo], None]) -> None:
        with self._lock:
            if cb not in self._level_listeners:
                self._level_listeners.append(cb)

    def remove_level_listener(self, cb: Callable[[AudioLevelInfo], None]) -> None:
        with self._lock:
            if cb in self._level_listeners:
                self._level_listeners.remove(cb)

    def add_result_listener(self, cb: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if cb not in self._result_listeners:
                self._result_listeners.append(cb)

    def remove_result_listener(self, cb: Callable[[Dict[str, Any]], None]) -> None:
        with self._lock:
            if cb in self._result_listeners:
                self._result_listeners.remove(cb)

    def _set_state(self, state: VoiceTypingState, message: Optional[str] = None) -> None:
        with self._lock:
            self._state = state
            self._error_message = message
            listeners = list(self._state_listeners)

        for cb in listeners:
            try:
                cb(state, message)
            except Exception as e:
                logger.debug("State listener callback error: %s", e)

    # -------------------------------------------------------------------------
    # Audio & VAD Processing Loop
    # -------------------------------------------------------------------------

    def _on_recorder_state_change(self, new_state: Any) -> None:
        """Handle hardware or background recording errors from AudioRecorder (DEFECT-009)."""
        from local_voice_studio.core.recorder import RecorderState

        if new_state == RecorderState.ERROR:
            logger.error("AudioRecorder entered ERROR state; transitioning VoiceTypingService to ERROR")
            with self._lock:
                self._set_state(VoiceTypingState.ERROR, "Audio recording hardware error")

    def _on_audio_level(self, info: AudioLevelInfo) -> None:
        listeners = list(self._level_listeners)
        for cb in listeners:
            try:
                cb(info)
            except Exception:
                pass

    def _on_audio_chunk(self, chunk: np.ndarray) -> None:
        if self.state != VoiceTypingState.LISTENING:
            return

        with self._lock:
            self._audio_chunks.append(chunk)

            if not self.vad_enabled:
                return

            # Compute RMS of current chunk
            rms = float(np.sqrt(np.mean(chunk**2))) if len(chunk) > 0 else 0.0
            now = time.time()

            # Dynamic speech threshold: 12 dB above noise floor
            # 12 dB factor corresponds to ~4.0x amplitude
            speech_threshold = max(self._noise_floor * 3.5, 0.015)

            if rms > speech_threshold:
                self._speech_detected = True
                self._last_speech_time = now
                self._silence_start_time = None
            else:
                # Update noise floor slowly during non-speech
                alpha = 0.95
                self._noise_floor = alpha * self._noise_floor + (1.0 - alpha) * rms

                if self._speech_detected:
                    if self._silence_start_time is None:
                        self._silence_start_time = now
                    elif (now - self._silence_start_time) >= self.vad_timeout:
                        # DEFECT-005: Prevent thread storm by flagging auto-stop and clearing silence time immediately
                        if not self._auto_stop_triggered:
                            self._auto_stop_triggered = True
                            self._silence_start_time = None
                            logger.info(
                                "VAD silence timeout (%.2fs) triggered auto-stop",
                                now - (self._last_speech_time if self._last_speech_time else now),
                            )
                            # Schedule asynchronous stop and transcribe
                            threading.Thread(
                                target=self.stop_and_transcribe,
                                name="VoiceTypingVadAutoStop",
                                daemon=True,
                            ).start()

    # -------------------------------------------------------------------------
    # Lifecycle Control
    # -------------------------------------------------------------------------

    def toggle(self) -> None:
        """Toggle voice typing: start listening if idle, stop and transcribe if listening.
        
        Fixes DEFECT-001 with 250ms debounce and synchronous TRANSCRIBING state transition.
        """
        now = time.monotonic()
        with self._lock:
            if now - self._last_toggle_time < 0.25:
                logger.debug("Toggle debounced (<250ms)")
                return
            self._last_toggle_time = now

            if self._state == VoiceTypingState.LISTENING:
                self._set_state(VoiceTypingState.TRANSCRIBING)
                self._cancel_event.clear()
                threading.Thread(target=self.stop_and_transcribe, daemon=True).start()
            elif self._state == VoiceTypingState.TRANSCRIBING:
                # Explicit cancel during active transcription
                self.cancel()
            elif self._state in (
                VoiceTypingState.IDLE,
                VoiceTypingState.INSERTED,
                VoiceTypingState.COPIED_TO_CLIPBOARD,
                VoiceTypingState.ERROR,
            ):
                self.start_listening()

    def start_listening(self) -> None:
        """Start microphone capture for voice typing dictation."""
        with self._lock:
            if self._state == VoiceTypingState.LISTENING:
                return

            self._audio_chunks = []
            self._speech_detected = False
            self._silence_start_time = None
            self._auto_stop_triggered = False
            self._cancel_event.clear()
            self._session_start_time = time.time()
            self._last_speech_time = self._session_start_time

            try:
                self.recorder.start()
                self._set_state(VoiceTypingState.LISTENING)
                if self.sound_feedback:
                    play_feedback_tone("start")
            except Exception as e:
                logger.error("Failed to start voice typing audio recorder: %s", e)
                self._set_state(VoiceTypingState.ERROR, str(e))
                if self.sound_feedback:
                    play_feedback_tone("error")

    def stop_and_transcribe(self) -> Optional[str]:
        """Stop microphone capture, transcribe in memory, and inject text."""
        with self._lock:
            if self._state not in (VoiceTypingState.LISTENING, VoiceTypingState.TRANSCRIBING):
                return None
            if self._state == VoiceTypingState.LISTENING:
                self._set_state(VoiceTypingState.TRANSCRIBING)

        if self.sound_feedback:
            play_feedback_tone("stop")

        stop_start_time = time.time()

        try:
            # Stop recorder and get raw float32 audio array
            raw_audio = None
            try:
                raw_audio = self.recorder.stop()
            except Exception as e:
                logger.debug("Recorder stop exception: %s", e)

            if raw_audio is None or len(raw_audio) == 0:
                with self._lock:
                    if self._audio_chunks:
                        raw_audio = np.concatenate(self._audio_chunks, axis=0)
                    else:
                        raw_audio = np.zeros(0, dtype=np.float32)

            duration = len(raw_audio) / 16000.0 if len(raw_audio) > 0 else 0.0

            # DEFECT-008: Check cancellation event before Whisper inference
            if self._cancel_event.is_set():
                logger.info("Voice typing cancelled before inference")
                self._set_state(VoiceTypingState.IDLE)
                self._auto_stop_triggered = False
                return ""

            if duration < 0.25:
                logger.info("Recording too short (%.2fs); skipping transcription", duration)
                self._set_state(VoiceTypingState.IDLE)
                self._auto_stop_triggered = False
                return ""

            # Perform offline Whisper transcription
            from local_voice_studio.server.model_service import get_model_service

            model_service = get_model_service()
            engine: Optional[BaseTranscriptionEngine] = model_service.get_loaded_engine()

            # DEFECT-002: Reload if no engine, engine not loaded, or current model doesn't match configured model
            if engine is None or not engine.is_loaded or model_service.current_model_key != self.model_key:
                engine = model_service.load_model(self.model_key)

            # Greedy beam=1 decoding with Urdu script anchor
            transcribe_kwargs: Dict[str, Any] = {
                "beam_size": 1,
                "condition_on_previous_text": False,
                "task": "transcribe",
            }
            if self.language:
                transcribe_kwargs["language"] = self.language
                if self.language == "ur":
                    transcribe_kwargs["initial_prompt"] = URDU_INITIAL_PROMPT
            else:
                # Auto mode: supply Urdu initial prompt as bias against auto-translation
                transcribe_kwargs["initial_prompt"] = URDU_INITIAL_PROMPT

            result = engine.transcribe(audio_path=raw_audio, **transcribe_kwargs)
            transcribed_text = (result.text or "").strip()

            # DEFECT-008: Check cancellation event before text injection
            if self._cancel_event.is_set():
                logger.info("Voice typing cancelled after inference; aborting text injection")
                self._set_state(VoiceTypingState.IDLE)
                self._auto_stop_triggered = False
                return ""

            if not transcribed_text:
                logger.info("Transcription yielded empty text")
                self._set_state(VoiceTypingState.IDLE)
                self._auto_stop_triggered = False
                return ""

            # Inject text via TextInjector
            inject_result = self.injector.inject(transcribed_text)
            status = inject_result.get("status", "inserted")
            total_latency_ms = (time.time() - stop_start_time) * 1000.0

            # Record in recent history
            history_record = {
                "id": str(uuid.uuid4()),
                "timestamp": time.time(),
                "text": transcribed_text,
                "language": result.language or self.language or "auto",
                "duration": duration,
                "latency_ms": round(total_latency_ms, 1),
                "status": status,
                "terminal": inject_result.get("terminal", False),
            }

            with self._lock:
                self._history.insert(0, history_record)
                if len(self._history) > 10:
                    self._history = self._history[:10]
                self._auto_stop_triggered = False

            # Broadcast result to listeners
            for cb in list(self._result_listeners):
                try:
                    cb(history_record)
                except Exception as e:
                    logger.debug("Result listener callback error: %s", e)

            if status == "copied_to_clipboard":
                self._set_state(VoiceTypingState.COPIED_TO_CLIPBOARD, f"Copied ({int(total_latency_ms)}ms)")
            else:
                self._set_state(VoiceTypingState.INSERTED, f"✓ Inserted ({int(total_latency_ms)}ms)")

            # Return transcribed text
            return transcribed_text

        except Exception as e:
            logger.error("Voice typing transcription failed: %s", e, exc_info=True)
            self._set_state(VoiceTypingState.ERROR, str(e))
            self._auto_stop_triggered = False
            if self.sound_feedback:
                play_feedback_tone("error")
            return None

    def cancel(self) -> None:
        """Cancel active recording or in-flight transcription."""
        with self._lock:
            self._cancel_event.set()
            if self._state in (VoiceTypingState.LISTENING, VoiceTypingState.TRANSCRIBING):
                try:
                    if self.recorder.state.value == "recording":
                        self.recorder.stop()
                except Exception:
                    pass
            self._audio_chunks = []
            self._auto_stop_triggered = False
            self._set_state(VoiceTypingState.IDLE)


# Global singleton instance
_global_voice_service: Optional[VoiceTypingService] = None
_vts_lock = threading.Lock()


def get_voice_typing_service() -> VoiceTypingService:
    """Retrieve or initialize the global VoiceTypingService instance."""
    global _global_voice_service
    with _vts_lock:
        if _global_voice_service is None:
            _global_voice_service = VoiceTypingService()
        return _global_voice_service
