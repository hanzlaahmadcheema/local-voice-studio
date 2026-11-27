"""Deterministic mock transcription engine for offline development and CI/CD unit testing."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Optional, Union

from local_voice_studio.core.converter import get_audio_metadata
from local_voice_studio.models.base import (
    BaseTranscriptionEngine,
    TranscriptionResult,
    TranscriptionSegment,
    WordTiming,
)


class MockTranscriptionEngine(BaseTranscriptionEngine):
    """Deterministic mock transcription engine returning realistic structured results.

    Useful for offline testing, UI prototyping, and verifying export pipelines without
    downloading gigabyte model weights.
    """

    def __init__(self, custom_text: Optional[str] = None):
        super().__init__()
        self.custom_text = custom_text
        self.simulated_latency: float = 0.05

    def load(
        self,
        model_key: str = "mock-engine",
        device: str = "cpu",
        compute_type: str = "int8",
        local_files_only: bool = False,
    ) -> None:
        self.current_model_key = model_key
        self.device = device
        self.compute_type = compute_type
        self.is_loaded = True

    def unload(self) -> None:
        self.is_loaded = False
        self.current_model_key = None

    def is_available(self) -> bool:
        return True

    def transcribe(
        self,
        audio_path: Union[str, Path, Any],
        language: Optional[str] = None,
        task: str = "transcribe",
        progress_callback: Optional[Callable[[float, str], None]] = None,
        beam_size: int = 1,
        without_timestamps: bool = False,
        vad_filter: bool = True,
        word_timestamps: bool = True,
        initial_prompt: Optional[str] = None,
        condition_on_previous_text: bool = False,
        **kwargs: Any,
    ) -> TranscriptionResult:
        if not self.is_loaded:
            self.load()

        start_time = time.time()
        import numpy as np

        if isinstance(audio_path, np.ndarray):
            duration = max(0.5, len(audio_path) / 16000.0)
        else:
            path = Path(audio_path)
            try:
                meta = get_audio_metadata(path)
                duration = meta.duration_seconds
            except Exception:
                duration = 5.0

        if progress_callback:
            progress_callback(25.0, "Analyzing audio...")
            if self.simulated_latency > 0:
                time.sleep(self.simulated_latency / 2)
            progress_callback(75.0, "Decoding speech...")
            if self.simulated_latency > 0:
                time.sleep(self.simulated_latency / 2)

        # Select mock script based on target language
        lang = language.lower().strip() if language and language != "auto" else "en"
        # Hindustani resolution: resolve to Urdu script per TASK-ENG-010
        if lang == "hi" or (initial_prompt and "اردو" in initial_prompt):
            lang = "ur"

        is_interim = without_timestamps

        if self.custom_text:
            if is_interim:
                words = self.custom_text.split()
                take_count = max(1, min(len(words), max(1, int(duration * 2))))
                text = " ".join(words[:take_count]).lower().rstrip(".,!?")
            else:
                text = self.custom_text
            segments = [
                TranscriptionSegment(
                    id=0,
                    start=0.0,
                    end=duration,
                    text=text,
                    words=[WordTiming(word=w, start=0.0, end=duration) for w in text.split()],
                )
            ]
        elif lang == "ur":
            if is_interim:
                text = "یہ لوکل وائس اسٹوڈیو"
                segments = [
                    TranscriptionSegment(
                        id=0,
                        start=0.0,
                        end=duration,
                        text=text,
                        words=[
                            WordTiming("یہ", 0.0, 0.4),
                            WordTiming("لوکل", 0.4, 0.9),
                        ],
                    )
                ]
            else:
                text = "یہ لوکل وائس اسٹوڈیو کا ٹیسٹ ٹرانسکرپٹ ہے۔ تمام آواز مقامی طور پر پروسیس ہوتی ہے۔"
                segments = [
                    TranscriptionSegment(
                        id=0,
                        start=0.0,
                        end=max(1.0, duration / 2),
                        text="یہ لوکل وائس اسٹوڈیو کا ٹیسٹ ٹرانسکرپٹ ہے۔",
                        words=[
                            WordTiming("یہ", 0.0, 0.4),
                            WordTiming("لوکل", 0.4, 0.9),
                            WordTiming("وائس", 0.9, 1.3),
                            WordTiming("اسٹوڈیو", 1.3, 1.8),
                            WordTiming("کا", 1.8, 2.0),
                            WordTiming("ٹیسٹ", 2.0, 2.4),
                            WordTiming("ٹرانسکرپٹ", 2.4, 3.0),
                            WordTiming("ہے۔", 3.0, 3.4),
                        ],
                    ),
                    TranscriptionSegment(
                        id=1,
                        start=max(1.0, duration / 2),
                        end=duration,
                        text="تمام آواز مقامی طور پر پروسیس ہوتی ہے۔",
                        words=[
                            WordTiming("تمام", 3.5, 4.0),
                            WordTiming("آواز", 4.0, 4.5),
                            WordTiming("مقامی", 4.5, 5.0),
                            WordTiming("طور", 5.0, 5.4),
                            WordTiming("پر", 5.4, 5.7),
                            WordTiming("پروسیس", 5.7, 6.3),
                            WordTiming("ہوتی", 6.3, 6.8),
                            WordTiming("ہے۔", 6.8, 7.2),
                        ],
                    ),
                ]
        else:
            if is_interim:
                text = "welcome to local voice studio"
                segments = [
                    TranscriptionSegment(
                        id=0,
                        start=0.0,
                        end=duration,
                        text=text,
                        words=[
                            WordTiming("welcome", 0.0, 0.5),
                            WordTiming("to", 0.5, 0.7),
                        ],
                    )
                ]
            else:
                text = "Welcome to Local Voice Studio. All audio processing runs locally with zero cloud dependencies."
                segments = [
                    TranscriptionSegment(
                        id=0,
                        start=0.0,
                        end=max(1.0, duration / 2),
                        text="Welcome to Local Voice Studio.",
                        words=[
                            WordTiming("Welcome", 0.0, 0.5),
                            WordTiming("to", 0.5, 0.7),
                            WordTiming("Local", 0.7, 1.1),
                            WordTiming("Voice", 1.1, 1.5),
                            WordTiming("Studio.", 1.5, 2.0),
                        ],
                    ),
                    TranscriptionSegment(
                        id=1,
                        start=max(1.0, duration / 2),
                        end=duration,
                        text="All audio processing runs locally with zero cloud dependencies.",
                        words=[
                            WordTiming("All", 2.1, 2.4),
                            WordTiming("audio", 2.4, 2.8),
                            WordTiming("processing", 2.8, 3.4),
                            WordTiming("runs", 3.4, 3.7),
                            WordTiming("locally", 3.7, 4.2),
                            WordTiming("with", 4.2, 4.4),
                            WordTiming("zero", 4.4, 4.7),
                            WordTiming("cloud", 4.7, 5.0),
                            WordTiming("dependencies.", 5.0, 5.8),
                        ],
                    ),
                ]

        if progress_callback:
            progress_callback(100.0, "Complete")

        elapsed = time.time() - start_time
        rtf = elapsed / duration if duration > 0 else 0.0

        return TranscriptionResult(
            text=text,
            segments=segments,
            language=lang,
            duration=duration,
            processing_time=elapsed,
            real_time_factor=rtf,
            model_name=self.current_model_key or "mock-engine",
            device=self.device,
        )
