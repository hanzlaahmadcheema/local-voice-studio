"""Faster-Whisper (CTranslate2) adapter for Whisper models (Large-v3 Turbo, Small, Base, Tiny)."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any, Callable, Optional, Union

from local_voice_studio.models.base import (
    MODEL_CATALOG,
    BaseTranscriptionEngine,
    TranscriptionResult,
    TranscriptionSegment,
    WordTiming,
)

logger = logging.getLogger(__name__)

# PyAV 14+ compatibility: faster-whisper passes 'metadata_errors' which was removed in recent PyAV versions
try:
    import av
    _orig_av_open = av.open

    def _safe_av_open(*args, **kwargs):
        kwargs.pop("metadata_errors", None)
        return _orig_av_open(*args, **kwargs)

    av.open = _safe_av_open
except Exception:
    pass


class FasterWhisperEngine(BaseTranscriptionEngine):
    """Adapter for Whisper models running on CTranslate2 / Faster-Whisper.

    Features:
    - Auto-detects CUDA vs CPU execution.
    - Default INT8 quantization on CPU for high performance.
    - Integrated Silero VAD filtering to suppress hallucinated silence tokens.
    - Word-level timestamp extraction.
    """

    def __init__(self):
        super().__init__()
        self._model = None

    @classmethod
    def is_available(cls) -> bool:
        import importlib.util
        return importlib.util.find_spec("faster_whisper") is not None


    def load(
        self,
        model_key: str = "whisper-large-v3-turbo",
        device: str = "auto",
        compute_type: str = "auto",
        local_files_only: bool = False,
    ) -> None:
        from faster_whisper import WhisperModel

        clean_key = model_key.lower()

        # Hardware auto-detection
        if device == "auto":
            try:
                import torch
                self.device = "cuda" if torch.cuda.is_available() else "cpu"
            except ImportError:
                self.device = "cpu"
        else:
            self.device = device

        if compute_type == "auto":
            self.compute_type = "float16" if self.device == "cuda" else "int8"
        else:
            self.compute_type = compute_type

        # Map to huggingface model name or alias
        meta = MODEL_CATALOG.get(clean_key)
        model_name_or_path = meta.hf_repo_id if meta and meta.hf_repo_id else clean_key

        download_root = os.path.expanduser("~/.cache/local_voice_studio/models")
        os.makedirs(download_root, exist_ok=True)

        try:
            from local_voice_studio.config.manager import get_settings_manager
            config = get_settings_manager().config
            configured_threads = getattr(config, "threads", None)
        except Exception:
            configured_threads = None
        cpu_threads = configured_threads or os.cpu_count() or 4
        logger.info(
            "Loading FasterWhisper model '%s' on %s (%s, threads=%d, local_only=%s)",
            model_name_or_path, self.device, self.compute_type, cpu_threads, local_files_only
        )

        try:
            self._model = WhisperModel(
                model_name_or_path,
                device=self.device,
                compute_type=self.compute_type,
                cpu_threads=cpu_threads,
                download_root=download_root,
                local_files_only=local_files_only,
            )
        except Exception as e:
            err_msg = str(e)
            if local_files_only and ("local_files_only=False" in err_msg or "Cannot find an appropriate cached snapshot folder" in err_msg):
                raise FileNotFoundError(
                    f"Model '{clean_key}' is not available in local cache ({download_root}). "
                    "Disable offline mode (local_files_only=False) to download model weights."
                ) from e
            raise
        self.current_model_key = clean_key
        self.is_loaded = True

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
        if not self.is_loaded or self._model is None:
            raise RuntimeError("Model is not loaded. Call load() first.")

        start_time = time.time()
        import numpy as np

        if isinstance(audio_path, np.ndarray):
            audio_input = audio_path
        else:
            audio_input = str(Path(audio_path).resolve())

        # Enforce task="transcribe" to prevent unwanted auto-translation to English
        effective_task = "transcribe" if task != "translate" else "translate"

        URDU_INITIAL_PROMPT = "یہ ایک اردو گفتگو ہے جس میں اردو زبان بولی گئی ہے۔"
        prompt = initial_prompt
        clean_lang = language.lower().strip() if language and language != "auto" else None

        if clean_lang == "ur":
            if not prompt:
                prompt = URDU_INITIAL_PROMPT
        elif clean_lang is None and hasattr(self._model, "detect_language"):
            try:
                from faster_whisper.audio import decode_audio

                if isinstance(audio_path, np.ndarray):
                    audio_arr = audio_path
                else:
                    audio_arr = decode_audio(audio_input, sampling_rate=16000)

                detected_lang, prob, all_probs = self._model.detect_language(audio_arr)
                probs_dict = dict(all_probs) if all_probs else {}
                ur_prob = probs_dict.get("ur", 0.0)
                hi_prob = probs_dict.get("hi", 0.0)

                if (detected_lang == "hi" and ur_prob > 0.05) or (detected_lang == "ur"):
                    clean_lang = "ur"
                    if not prompt:
                        prompt = URDU_INITIAL_PROMPT
                    logger.info("Language detection resolved to Urdu script (ur_prob=%.3f, hi_prob=%.3f)", ur_prob, hi_prob)
                elif all_probs and len(all_probs) >= 2:
                    top_two = [p[0] for p in all_probs[:2]]
                    if ("ur" in top_two and "hi" in top_two) or (ur_prob > 0.15 and hi_prob > 0.15):
                        clean_lang = "ur"
                        if not prompt:
                            prompt = URDU_INITIAL_PROMPT
                        logger.info("Competing Hindustani candidates (%s) normalized to Urdu script", top_two)
            except Exception as det_err:
                logger.debug("Language pre-detection exception: %s", det_err)

        transcribe_args: dict[str, Any] = {
            "language": clean_lang,
            "task": effective_task,
            "beam_size": beam_size,
            "initial_prompt": prompt,
            "condition_on_previous_text": condition_on_previous_text,
            "without_timestamps": without_timestamps,
            "vad_filter": vad_filter,
            "vad_parameters": dict(min_silence_duration_ms=500) if vad_filter else None,
            "word_timestamps": word_timestamps and not without_timestamps,
        }
        for k, v in kwargs.items():
            if k not in transcribe_args:
                transcribe_args[k] = v

        segments_gen, info = self._model.transcribe(audio_input, **transcribe_args)

        segments: list[TranscriptionSegment] = []
        full_text_parts: list[str] = []

        for seg in segments_gen:
            words = [
                WordTiming(w.word, w.start, w.end, getattr(w, "probability", 1.0))
                for w in (seg.words or [])
            ]
            segment_obj = TranscriptionSegment(
                id=seg.id,
                start=seg.start,
                end=seg.end,
                text=seg.text.strip(),
                words=words,
                avg_logprob=getattr(seg, "avg_logprob", 0.0),
                no_speech_prob=getattr(seg, "no_speech_prob", 0.0),
            )
            segments.append(segment_obj)
            full_text_parts.append(seg.text.strip())

            info_dur = getattr(info, "duration", 0.0) or 0.0
            if progress_callback and info_dur > 0:
                progress_pct = min(100.0, (seg.end / info_dur) * 100.0)
                progress_callback(progress_pct, f"Transcribing {seg.end:.1f}s / {info_dur:.1f}s")

        if progress_callback:
            progress_callback(100.0, "Transcription complete")

        elapsed = time.time() - start_time
        total_duration = getattr(info, "duration", 0.0) or 0.0
        if total_duration <= 0 and isinstance(audio_path, np.ndarray):
            total_duration = float(len(audio_path) / 16000.0)

        rtf = elapsed / total_duration if total_duration > 0 else 0.0

        # Determine reported language
        reported_lang = clean_lang or getattr(info, "language", None) or "en"
        if reported_lang == "hi":
            all_p = dict(getattr(info, "all_language_probs", None) or [])
            if all_p.get("ur", 0.0) > 0.05:
                reported_lang = "ur"

        return TranscriptionResult(
            text=" ".join(full_text_parts),
            segments=segments,
            language=reported_lang,
            duration=total_duration,
            processing_time=elapsed,
            real_time_factor=rtf,
            model_name=self.current_model_key or "whisper",
            device=self.device,
        )

    def unload(self) -> None:
        if self._model is not None:
            del self._model
            self._model = None
        self.is_loaded = False
        self.current_model_key = None
