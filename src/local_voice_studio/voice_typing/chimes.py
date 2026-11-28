"""In-memory synthesized audio feedback chimes for Voice Typing events.

Provides non-blocking synthesized sine-wave tones for recording start, stop,
and error alerts without external audio file dependencies.
"""

from __future__ import annotations

import logging
from typing import Literal

import numpy as np

logger = logging.getLogger(__name__)


def generate_feedback_tone(tone_type: Literal["start", "stop", "error"]) -> tuple[np.ndarray, int]:
    """Generate in-memory float32 audio samples for feedback tones.

    Returns:
        tuple of (audio_array, sample_rate)
    """
    sr = 44100
    if tone_type == "start":
        # 587.33 Hz (D5) upward prompt tone, 60ms with smooth decay
        duration = 0.06
        t = np.linspace(0, duration, int(sr * duration), endpoint=False)
        envelope = np.exp(-t * 25)
        tone = 0.25 * np.sin(2 * np.pi * 587.33 * t) * envelope
    elif tone_type == "stop":
        # 440.0 Hz (A4) downward resolution tone, 60ms with smooth decay
        duration = 0.06
        t = np.linspace(0, duration, int(sr * duration), endpoint=False)
        envelope = np.exp(-t * 25)
        tone = 0.25 * np.sin(2 * np.pi * 440.0 * t) * envelope
    else:  # error
        # 220.0 Hz double-pulse alert tone, 100ms total
        pulse_dur = 0.04
        gap_dur = 0.02
        t_pulse = np.linspace(0, pulse_dur, int(sr * pulse_dur), endpoint=False)
        pulse = 0.3 * np.sin(2 * np.pi * 220.0 * t_pulse) * np.exp(-t_pulse * 30)
        gap = np.zeros(int(sr * gap_dur), dtype=np.float32)
        tone = np.concatenate([pulse, gap, pulse])

    return tone.astype(np.float32), sr


def play_feedback_tone(tone_type: Literal["start", "stop", "error"]) -> None:
    """Asynchronously play a feedback tone without blocking the caller."""
    try:
        import sounddevice as sd

        samples, sr = generate_feedback_tone(tone_type)
        sd.play(samples, samplerate=sr)
    except Exception as e:
        logger.debug("Audio feedback tone playback skipped: %s", e)
