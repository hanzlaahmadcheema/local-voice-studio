"""Thread-safe audio recording engine with RMS level metering and multi-backend capture.

Supports native sounddevice (PortAudio), system tools (ffmpeg, arecord), and virtual/simulation
modes for hardware-independent reliability.
"""

from __future__ import annotations

import enum
import logging
import math
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple, Union

import numpy as np

logger = logging.getLogger(__name__)


class RecorderState(str, enum.Enum):
    """Lifecycle states of the AudioRecorder state machine."""
    IDLE = "idle"
    RECORDING = "recording"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass(frozen=True)
class AudioLevelInfo:
    """Snapshot of real-time audio level metrics for UI meter feedback."""
    rms: float             # Root-mean-square amplitude (0.0 to 1.0)
    peak: float            # Peak absolute amplitude (0.0 to 1.0)
    dbfs: float            # Decibels relative to full scale (-inf to 0.0 dB)
    normalized: float      # Perceptually scaled level (0.0 to 1.0) for UI bars
    timestamp: float       # Epoch timestamp of measurement


@dataclass
class RecordingMetadata:
    """Metadata describing a completed or ongoing recording session."""
    sample_rate: int
    channels: int
    start_time: float
    end_time: Optional[float] = None
    duration_seconds: float = 0.0
    total_frames: int = 0
    backend_used: str = "unknown"
    state: RecorderState = RecorderState.IDLE


class AudioRecorderError(Exception):
    """Base exception for audio recording errors."""
    pass


class AudioCaptureBackend:
    """Abstract base class for audio capture backends."""

    def start(self, sample_rate: int, channels: int, chunk_size: int, device: Optional[Union[int, str]] = None) -> None:
        raise NotImplementedError

    def read_chunk(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        """Read a chunk of float32 audio data normalized to [-1.0, 1.0]."""
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    @classmethod
    def is_available(cls) -> bool:
        raise NotImplementedError


class SoundDeviceBackend(AudioCaptureBackend):
    """Audio capture backend using sounddevice (PortAudio)."""

    def __init__(self):
        self._stream = None
        self._queue = []
        self._lock = threading.Lock()

    @classmethod
    def is_available(cls) -> bool:
        try:
            import sounddevice as sd
            # Test if PortAudio library is actually initialized
            sd.query_devices()
            return True
        except Exception:
            return False

    def start(self, sample_rate: int, channels: int, chunk_size: int, device: Optional[Union[int, str]] = None) -> None:
        import sounddevice as sd

        self._queue.clear()

        def _callback(indata, frames, time_info, status):
            if status:
                logger.debug("SoundDevice stream status: %s", status)
            with self._lock:
                self._queue.append(indata.copy())

        self._stream = sd.InputStream(
            samplerate=sample_rate,
            channels=channels,
            dtype="float32",
            blocksize=chunk_size,
            device=device,
            callback=_callback,
        )
        self._stream.start()

    def read_chunk(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                if self._queue:
                    return self._queue.pop(0)
            time.sleep(0.01)
        return None

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as e:
                logger.warning("Error stopping sounddevice stream: %s", e)
            finally:
                self._stream = None


class FfmpegCaptureBackend(AudioCaptureBackend):
    """Audio capture backend using ffmpeg subprocess with ALSA/Pulse/default input."""

    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._chunk_size: int = 1024
        self._channels: int = 1
        self._bytes_per_sample: int = 2  # s16le

    @classmethod
    def is_available(cls) -> bool:
        return shutil.which("ffmpeg") is not None

    def start(self, sample_rate: int, channels: int, chunk_size: int, device: Optional[Union[int, str]] = None) -> None:
        self._chunk_size = chunk_size
        self._channels = channels
        self._bytes_per_sample = 2

        # Detect pulse or alsa input device
        input_format = "pulse" if shutil.which("pulseaudio") or shutil.which("pactl") else "alsa"
        dev_name = str(device) if device is not None else "default"

        cmd = [
            "ffmpeg",
            "-loglevel", "quiet",
            "-f", input_format,
            "-i", dev_name,
            "-ar", str(sample_rate),
            "-ac", str(channels),
            "-f", "s16le",
            "-"
        ]
        try:
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=chunk_size * channels * self._bytes_per_sample * 4
            )
        except Exception as e:
            # Fallback to ALSA if pulse failed
            if input_format == "pulse":
                cmd[3] = "alsa"
                self._process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=chunk_size * channels * self._bytes_per_sample * 4
                )
            else:
                raise AudioRecorderError(f"Failed to launch ffmpeg recording: {e}") from e

    def read_chunk(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        if not self._process or not self._process.stdout:
            return None
        bytes_to_read = self._chunk_size * self._channels * self._bytes_per_sample
        raw = self._process.stdout.read(bytes_to_read)
        if not raw or len(raw) < bytes_to_read:
            return None
        # Convert s16le bytes to float32 [-1.0, 1.0]
        int16_data = np.frombuffer(raw, dtype=np.int16)
        float_data = int16_data.astype(np.float32) / 32768.0
        if self._channels > 1:
            float_data = float_data.reshape(-1, self._channels)
        return float_data

    def stop(self) -> None:
        if self._process is not None:
            try:
                self._process.terminate()
                self._process.wait(timeout=1.0)
            except Exception:
                try:
                    self._process.kill()
                except Exception:
                    pass
            finally:
                self._process = None


class ArecordCaptureBackend(AudioCaptureBackend):
    """Audio capture backend using arecord (Linux ALSA native CLI)."""

    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._chunk_size: int = 1024
        self._channels: int = 1
        self._bytes_per_sample: int = 2

    @classmethod
    def is_available(cls) -> bool:
        return shutil.which("arecord") is not None

    def start(self, sample_rate: int, channels: int, chunk_size: int, device: Optional[Union[int, str]] = None) -> None:
        self._chunk_size = chunk_size
        self._channels = channels
        cmd = [
            "arecord",
            "-q",
            "-f", "S16_LE",
            "-r", str(sample_rate),
            "-c", str(channels),
            "-t", "raw"
        ]
        if device is not None:
            cmd.extend(["-D", str(device)])
        self._process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=chunk_size * channels * 2 * 4
        )

    def read_chunk(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        if not self._process or not self._process.stdout:
            return None
        bytes_to_read = self._chunk_size * self._channels * 2
        raw = self._process.stdout.read(bytes_to_read)
        if not raw or len(raw) < bytes_to_read:
            return None
        int16_data = np.frombuffer(raw, dtype=np.int16)
        float_data = int16_data.astype(np.float32) / 32768.0
        if self._channels > 1:
            float_data = float_data.reshape(-1, self._channels)
        return float_data

    def stop(self) -> None:
        if self._process is not None:
            try:
                self._process.terminate()
                self._process.wait(timeout=1.0)
            except Exception:
                try:
                    self._process.kill()
                except Exception:
                    pass
            finally:
                self._process = None


class VirtualCaptureBackend(AudioCaptureBackend):
    """Simulated/synthetic audio backend for testing and headless/container environments.

    Generates synthetic ambient noise or multi-tone speech-like frequencies.
    """

    def __init__(self, frequency: float = 440.0, amplitude: float = 0.15):
        self.frequency = frequency
        self.amplitude = amplitude
        self._sample_rate = 16000
        self._channels = 1
        self._chunk_size = 1024
        self._phase = 0.0
        self._running = False

    @classmethod
    def is_available(cls) -> bool:
        return True

    def start(self, sample_rate: int, channels: int, chunk_size: int, device: Optional[Union[int, str]] = None) -> None:
        self._sample_rate = sample_rate
        self._channels = channels
        self._chunk_size = chunk_size
        self._phase = 0.0
        self._running = True

    def read_chunk(self, timeout: float = 0.5) -> Optional[np.ndarray]:
        if not self._running:
            return None
        t = (np.arange(self._chunk_size) + self._phase) / self._sample_rate
        self._phase += self._chunk_size

        # Create harmonic waveform with subtle noise variation (speech-like envelope)
        wave = (
            np.sin(2 * np.pi * self.frequency * t) * 0.6 +
            np.sin(2 * np.pi * (self.frequency * 2) * t) * 0.3 +
            np.random.normal(0, 0.02, self._chunk_size)
        ) * self.amplitude

        chunk = wave.astype(np.float32)
        if self._channels > 1:
            chunk = np.column_stack([chunk] * self._channels)

        # Regulate timing to match real audio frame duration
        chunk_duration = self._chunk_size / self._sample_rate
        time.sleep(chunk_duration * 0.95)
        return chunk

    def stop(self) -> None:
        self._running = False


class AudioRecorder:
    """Thread-safe audio recording engine with real-time level metering and resilient capture.

    Key Features:
    - State machine: IDLE -> RECORDING <-> PAUSED -> STOPPED.
    - Accurate elapsed timer excluding paused intervals.
    - Real-time RMS, peak, and dBFS level calculation.
    - Multi-backend fallback: sounddevice -> ffmpeg -> arecord -> virtual.
    - Zero data loss during pause/resume cycles.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        chunk_size: int = 1024,
        backend_preference: str = "auto",
        on_level_callback: Optional[Callable[[AudioLevelInfo], None]] = None,
        on_state_change: Optional[Callable[[RecorderState], None]] = None,
        on_chunk_callback: Optional[Callable[[np.ndarray], None]] = None,
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size
        self.backend_preference = backend_preference
        self.on_level_callback = on_level_callback
        self.on_state_change = on_state_change
        self.on_chunk_callback = on_chunk_callback

        self._state = RecorderState.IDLE
        self._lock = threading.RLock()
        self._chunk_listeners: List[Callable[[np.ndarray], None]] = []

        # Buffer accumulation
        self._recorded_chunks: List[np.ndarray] = []
        self._total_frames = 0

        # Timing tracking
        self._session_start_time = 0.0
        self._session_stop_time = 0.0
        self._accumulated_active_duration = 0.0
        self._current_interval_start = 0.0

        # Backend instance & worker thread
        self._backend: Optional[AudioCaptureBackend] = None
        self._active_backend_name: str = "none"
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    # -------------------------------------------------------------------------
    # Properties & State Introspection
    # -------------------------------------------------------------------------

    @property
    def state(self) -> RecorderState:
        with self._lock:
            return self._state

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._state == RecorderState.RECORDING

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._state == RecorderState.PAUSED

    @property
    def active_backend_name(self) -> str:
        with self._lock:
            return self._active_backend_name

    def get_elapsed_time(self) -> float:
        """Return the total recorded active duration in seconds (excluding paused intervals)."""
        with self._lock:
            if self._state == RecorderState.IDLE:
                return 0.0
            total = self._accumulated_active_duration
            if self._state == RecorderState.RECORDING:
                total += max(0.0, time.time() - self._current_interval_start)
            return total

    def get_metadata(self) -> RecordingMetadata:
        """Return metadata summary of current or completed recording."""
        with self._lock:
            return RecordingMetadata(
                sample_rate=self.sample_rate,
                channels=self.channels,
                start_time=self._session_start_time,
                end_time=self._session_stop_time if self._session_stop_time > 0 else None,
                duration_seconds=self.get_elapsed_time(),
                total_frames=self._total_frames,
                backend_used=self._active_backend_name,
                state=self._state,
            )

    def add_chunk_listener(self, listener: Callable[[np.ndarray], None]) -> None:
        """Register a callback for raw audio chunks during active recording."""
        with self._lock:
            if listener not in self._chunk_listeners:
                self._chunk_listeners.append(listener)

    def remove_chunk_listener(self, listener: Callable[[np.ndarray], None]) -> None:
        """Unregister a raw audio chunk listener."""
        with self._lock:
            if listener in self._chunk_listeners:
                self._chunk_listeners.remove(listener)

    # -------------------------------------------------------------------------
    # State Machine Controls
    # -------------------------------------------------------------------------

    def start(self, device: Optional[Union[int, str]] = None) -> None:
        """Start a new recording session."""
        with self._lock:
            if self._state in (RecorderState.RECORDING, RecorderState.PAUSED):
                raise AudioRecorderError(f"Cannot start recording from state: {self._state}")

            self._reset_internal_buffers()
            self._select_and_init_backend(device)

            self._session_start_time = time.time()
            self._current_interval_start = self._session_start_time
            self._accumulated_active_duration = 0.0
            self._stop_event.clear()

            self._worker_thread = threading.Thread(
                target=self._capture_worker_loop,
                name="AudioRecorderWorker",
                daemon=True
            )
            self._worker_thread.start()

            self._transition_to(RecorderState.RECORDING)
            logger.info("AudioRecorder started with backend '%s'", self._active_backend_name)

    def pause(self) -> None:
        """Pause active recording."""
        with self._lock:
            if self._state != RecorderState.RECORDING:
                raise AudioRecorderError(f"Cannot pause recording from state: {self._state}")

            now = time.time()
            self._accumulated_active_duration += max(0.0, now - self._current_interval_start)
            self._transition_to(RecorderState.PAUSED)
            logger.info("AudioRecorder paused at %.2fs", self._accumulated_active_duration)

    def resume(self) -> None:
        """Resume paused recording."""
        with self._lock:
            if self._state != RecorderState.PAUSED:
                raise AudioRecorderError(f"Cannot resume recording from state: {self._state}")

            self._current_interval_start = time.time()
            self._transition_to(RecorderState.RECORDING)
            logger.info("AudioRecorder resumed")

    def stop(self) -> np.ndarray:
        """Stop recording and return the complete aggregated audio data array."""
        with self._lock:
            if self._state not in (RecorderState.RECORDING, RecorderState.PAUSED):
                raise AudioRecorderError(f"Cannot stop recording from state: {self._state}")

            if self._state == RecorderState.RECORDING:
                self._accumulated_active_duration += max(0.0, time.time() - self._current_interval_start)

            self._session_stop_time = time.time()
            self._stop_event.set()

        # Wait for worker thread to gracefully finish
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)
            self._worker_thread = None

        with self._lock:
            if self._backend is not None:
                try:
                    self._backend.stop()
                except Exception as e:
                    logger.warning("Error stopping backend: %s", e)
                finally:
                    self._backend = None

            self._transition_to(RecorderState.STOPPED)
            audio = self.get_audio_data()
            logger.info(
                "AudioRecorder stopped. Captured %.2fs (%d frames, shape %s)",
                self.get_elapsed_time(),
                len(audio),
                audio.shape
            )
            return audio

    def reset(self) -> None:
        """Reset recorder to IDLE state and clear captured buffers."""
        with self._lock:
            if self._state in (RecorderState.RECORDING, RecorderState.PAUSED):
                self.stop()
            self._reset_internal_buffers()
            self._transition_to(RecorderState.IDLE)

    # -------------------------------------------------------------------------
    # Audio Retrieval & Persistence
    # -------------------------------------------------------------------------

    def get_audio_data(self) -> np.ndarray:
        """Return all recorded audio as a contiguous float32 numpy array [-1.0, 1.0]."""
        with self._lock:
            if not self._recorded_chunks:
                if self.channels > 1:
                    return np.zeros((0, self.channels), dtype=np.float32)
                return np.zeros((0,), dtype=np.float32)

            return np.concatenate(self._recorded_chunks, axis=0)

    def save(self, output_path: Union[str, Path], format: str = "wav") -> Path:
        """Save captured audio directly to disk."""
        from local_voice_studio.core.converter import save_audio

        path = Path(output_path)
        data = self.get_audio_data()
        save_audio(data, path, sample_rate=self.sample_rate, format=format)
        return path

    # -------------------------------------------------------------------------
    # Audio Level Metering Calculations
    # -------------------------------------------------------------------------

    @staticmethod
    def calculate_audio_level(chunk: np.ndarray) -> AudioLevelInfo:
        """Calculate RMS, Peak, dBFS, and visually scaled audio levels for an audio chunk."""
        if chunk.size == 0:
            return AudioLevelInfo(rms=0.0, peak=0.0, dbfs=-100.0, normalized=0.0, timestamp=time.time())

        # Flatten multi-channel chunk for level computation
        flat = chunk.flatten().astype(np.float64)

        # Peak amplitude (0.0 to 1.0)
        peak = float(np.max(np.abs(flat)))

        # Root-mean-square (RMS)
        rms = float(np.sqrt(np.mean(flat ** 2)))

        # Decibels Full Scale (dBFS): 20 * log10(rms)
        # Clamped to -100 dBFS floor to prevent log(0)
        if rms > 1e-5:
            dbfs = float(20.0 * math.log10(rms))
            dbfs = max(-100.0, min(0.0, dbfs))
        else:
            dbfs = -100.0

        # Perceptual normalized level (0.0 to 1.0) with dynamic range (-60dB to 0dB)
        # 0dB -> 1.0, -60dB -> 0.0
        normalized = max(0.0, min(1.0, (dbfs + 60.0) / 60.0))

        return AudioLevelInfo(
            rms=rms,
            peak=peak,
            dbfs=dbfs,
            normalized=normalized,
            timestamp=time.time()
        )

    # -------------------------------------------------------------------------
    # Internal Helpers & Worker Loop
    # -------------------------------------------------------------------------

    def _reset_internal_buffers(self) -> None:
        self._recorded_chunks.clear()
        self._total_frames = 0
        self._accumulated_active_duration = 0.0
        self._session_start_time = 0.0
        self._session_stop_time = 0.0

    def _transition_to(self, new_state: RecorderState) -> None:
        self._state = new_state
        if self.on_state_change is not None:
            try:
                self.on_state_change(new_state)
            except Exception as e:
                logger.error("Error in on_state_change callback: %s", e)

    def _select_and_init_backend(self, device: Optional[Union[int, str]]) -> None:
        pref = self.backend_preference.lower()

        backends_to_try: List[Tuple[str, type[AudioCaptureBackend]]] = []
        if pref == "sounddevice":
            backends_to_try = [("sounddevice", SoundDeviceBackend)]
        elif pref == "ffmpeg":
            backends_to_try = [("ffmpeg", FfmpegCaptureBackend)]
        elif pref == "arecord":
            backends_to_try = [("arecord", ArecordCaptureBackend)]
        elif pref == "virtual":
            backends_to_try = [("virtual", VirtualCaptureBackend)]
        else:  # "auto"
            backends_to_try = [
                ("sounddevice", SoundDeviceBackend),
                ("ffmpeg", FfmpegCaptureBackend),
                ("arecord", ArecordCaptureBackend),
                ("virtual", VirtualCaptureBackend),
            ]

        selected_backend: Optional[AudioCaptureBackend] = None
        selected_name = "none"

        for name, cls in backends_to_try:
            if cls.is_available():
                try:
                    instance = cls()
                    instance.start(
                        sample_rate=self.sample_rate,
                        channels=self.channels,
                        chunk_size=self.chunk_size,
                        device=device
                    )
                    selected_backend = instance
                    selected_name = name
                    break
                except Exception as e:
                    logger.debug("Backend %s failed to initialize: %s", name, e)

        if selected_backend is None:
            # Fallback to virtual backend to prevent crash
            selected_backend = VirtualCaptureBackend()
            selected_backend.start(self.sample_rate, self.channels, self.chunk_size, device)
            selected_name = "virtual"

        self._backend = selected_backend
        self._active_backend_name = selected_name

    def _capture_worker_loop(self) -> None:
        """Background thread reading chunks from the active backend."""
        while not self._stop_event.is_set():
            if self._backend is None:
                break

            try:
                chunk = self._backend.read_chunk(timeout=0.1)
            except Exception as e:
                logger.error("Error reading audio chunk from backend: %s", e)
                with self._lock:
                    self._transition_to(RecorderState.ERROR)
                break

            if chunk is None:
                continue

            with self._lock:
                current_state = self._state

            # Compute audio level info
            level_info = self.calculate_audio_level(chunk)
            if self.on_level_callback is not None:
                try:
                    self.on_level_callback(level_info)
                except Exception as e:
                    logger.debug("Error in on_level_callback: %s", e)

            # Only append to recording buffer if in RECORDING state (not PAUSED)
            if current_state == RecorderState.RECORDING:
                with self._lock:
                    self._recorded_chunks.append(chunk)
                    self._total_frames += len(chunk)
                    listeners = list(self._chunk_listeners)

                if self.on_chunk_callback is not None:
                    try:
                        self.on_chunk_callback(chunk)
                    except Exception as e:
                        logger.debug("Error in on_chunk_callback: %s", e)

                for listener in listeners:
                    try:
                        listener(chunk)
                    except Exception as e:
                        logger.debug("Error in chunk listener: %s", e)
