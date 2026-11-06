"""Audio format conversion, encoding, metadata extraction, and file management.

Supports WAV, MP3, FLAC, and OGG/Opus with automatic soundfile and ffmpeg integration.
"""

from __future__ import annotations

import datetime
import json
import logging
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union

import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)

SUPPORTED_FORMATS = ("wav", "mp3", "flac", "ogg", "opus", "m4a", "aac", "webm")
DEFAULT_SAMPLE_RATE = 16000
DEFAULT_BITRATE = "192k"


class AudioConversionError(Exception):
    """Exception raised when audio conversion or saving fails."""
    pass


@dataclass
class AudioMetadata:
    """Detailed structural metadata of an audio file."""
    path: str
    format: str
    duration_seconds: float
    sample_rate: int
    channels: int
    bit_depth: Optional[int]
    file_size_bytes: int

    @property
    def human_readable_duration(self) -> str:
        minutes, seconds = divmod(self.duration_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{int(hours):02d}:{int(minutes):02d}:{seconds:05.2f}"
        return f"{int(minutes):02d}:{seconds:05.2f}"


def get_audio_metadata(audio_path: Union[str, Path]) -> AudioMetadata:
    """Extract audio metadata using soundfile, falling back to ffprobe."""
    path = Path(audio_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    file_size = path.stat().st_size
    ext = path.suffix.lower().lstrip(".")

    # Try soundfile first
    try:
        info = sf.info(str(path))
        # Determine bit depth from subtype (e.g. PCM_16 -> 16, PCM_24 -> 24)
        bit_depth = None
        if "16" in info.subtype:
            bit_depth = 16
        elif "24" in info.subtype:
            bit_depth = 24
        elif "32" in info.subtype or "FLOAT" in info.subtype:
            bit_depth = 32

        return AudioMetadata(
            path=str(path),
            format=info.format.lower(),
            duration_seconds=float(info.duration),
            sample_rate=int(info.samplerate),
            channels=int(info.channels),
            bit_depth=bit_depth,
            file_size_bytes=file_size,
        )
    except Exception as sf_err:
        logger.debug("soundfile failed to inspect %s (%s); trying ffprobe fallback", path, sf_err)

    # Fallback to ffprobe
    if shutil.which("ffprobe"):
        try:
            cmd = [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration,size,format_name:stream=sample_rate,channels,bits_per_sample",
                "-of", "json",
                str(path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            probe = json.loads(result.stdout)
            streams = probe.get("streams", [{}])
            stream = streams[0] if streams else {}
            fmt = probe.get("format", {})

            duration = float(fmt.get("duration", 0.0))
            sample_rate = int(stream.get("sample_rate", 16000))
            channels = int(stream.get("channels", 1))
            bits = stream.get("bits_per_sample")
            bit_depth = int(bits) if bits and str(bits).isdigit() else None

            return AudioMetadata(
                path=str(path),
                format=ext,
                duration_seconds=duration,
                sample_rate=sample_rate,
                channels=channels,
                bit_depth=bit_depth,
                file_size_bytes=file_size,
            )
        except Exception as probe_err:
            raise AudioConversionError(f"ffprobe failed to probe {path}: {probe_err}") from probe_err

    raise AudioConversionError(f"Unable to read audio metadata for {path}")


def validate_audio_file(audio_path: Union[str, Path]) -> bool:
    """Check if file exists, is non-empty, and can be read as a valid audio stream."""
    path = Path(audio_path)
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        get_audio_metadata(path)
        return True
    except Exception:
        return False


def save_audio(
    audio_data: np.ndarray,
    output_path: Union[str, Path],
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    format: str = "wav",
    bitrate: str = DEFAULT_BITRATE,
) -> Path:
    """Save an in-memory numpy array (float32 or int16) to audio file.

    Supports WAV, FLAC, OGG directly via soundfile, and MP3 via ffmpeg.
    """
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    fmt = format.lower().lstrip(".")

    # Ensure audio array is valid float32 [-1.0, 1.0] or int16
    data = np.asarray(audio_data)
    if data.dtype == np.float64:
        data = data.astype(np.float32)

    # For empty data, provide minimal silent sample
    if data.size == 0:
        data = np.zeros((sample_rate // 10,), dtype=np.float32)

    # If saving to WAV, FLAC, or OGG, use soundfile directly
    if fmt in ("wav", "flac", "ogg"):
        try:
            subtype = None
            if fmt == "wav":
                subtype = "PCM_16"
            elif fmt == "flac":
                subtype = "PCM_16"
            elif fmt == "ogg":
                subtype = "VORBIS"
            sf.write(str(out), data, sample_rate, subtype=subtype, format=fmt.upper())
            return out
        except Exception as e:
            logger.debug("soundfile write failed (%s); trying ffmpeg fallback", e)

    # Fallback to writing temporary WAV using secure NamedTemporaryFile, then converting via ffmpeg (AUD-004)
    import tempfile

    with tempfile.NamedTemporaryFile(
        suffix=".wav",
        prefix=f".{out.stem}_tmp_",
        dir=out.parent,
        delete=False,
    ) as tmp_file:
        temp_wav = Path(tmp_file.name)

    try:
        sf.write(str(temp_wav), data, sample_rate, subtype="PCM_16", format="WAV")
        convert_audio(
            input_path=temp_wav,
            output_path=out,
            target_format=fmt,
            sample_rate=sample_rate,
            bitrate=bitrate,
        )
        return out
    finally:
        if temp_wav.exists():
            temp_wav.unlink(missing_ok=True)


def convert_audio(
    input_path: Union[str, Path],
    output_path: Union[str, Path],
    target_format: Optional[str] = None,
    sample_rate: Optional[int] = None,
    channels: Optional[int] = None,
    bitrate: Optional[str] = None,
) -> Path:
    """Convert an existing audio file to another format, sample rate, or channel layout."""
    inp = Path(input_path).resolve()
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    if not inp.is_file():
        raise FileNotFoundError(f"Input audio file not found: {inp}")

    fmt = (target_format or out.suffix.lstrip(".")).lower()
    if not fmt:
        fmt = "wav"

    # If formats match and no resampling/channel modifications requested, direct copy
    if inp.suffix.lower().lstrip(".") == fmt and sample_rate is None and channels is None and bitrate is None:
        if inp != out:
            shutil.copy2(inp, out)
        return out

    # Check ffmpeg availability
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        cmd = [ffmpeg_bin, "-y", "-i", str(inp)]

        if sample_rate is not None:
            cmd.extend(["-ar", str(sample_rate)])
        if channels is not None:
            cmd.extend(["-ac", str(channels)])

        # Format-specific codec and bitrate arguments
        if fmt == "mp3":
            cmd.extend(["-c:a", "libmp3lame", "-b:a", bitrate or DEFAULT_BITRATE])
        elif fmt in ("ogg", "opus"):
            cmd.extend(["-c:a", "libopus", "-b:a", bitrate or "128k"])
        elif fmt == "flac":
            cmd.extend(["-c:a", "flac"])
        elif fmt == "wav":
            cmd.extend(["-c:a", "pcm_s16le"])
        elif fmt in ("m4a", "aac"):
            cmd.extend(["-c:a", "aac", "-b:a", bitrate or DEFAULT_BITRATE])

        cmd.append(str(out))

        try:
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            return out
        except subprocess.CalledProcessError as e:
            logger.warning("ffmpeg conversion failed: %s; trying soundfile fallback", e.stderr)

    # Fallback to soundfile for lossless conversions
    if fmt in ("wav", "flac", "ogg"):
        try:
            data, sr = sf.read(str(inp), dtype="float32")
            if channels == 1 and data.ndim > 1:
                data = np.mean(data, axis=1)
            elif channels == 2 and data.ndim == 1:
                data = np.column_stack([data, data])

            target_sr = sample_rate or sr
            if target_sr != sr:
                # Basic linear interpolation for sample rate conversion if scipy not present
                new_len = int(len(data) * target_sr / sr)
                indices = np.linspace(0, len(data) - 1, new_len)
                data = np.interp(indices, np.arange(len(data)), data).astype(np.float32)

            save_audio(data, out, sample_rate=target_sr, format=fmt)
            return out
        except Exception as sf_err:
            raise AudioConversionError(
                f"Conversion from {inp.suffix} to {fmt} failed via both ffmpeg and soundfile: {sf_err}"
            ) from sf_err

    raise AudioConversionError(
        f"Conversion to {fmt} requires ffmpeg, which is either unavailable or returned an error."
    )


def generate_recording_filename(
    prefix: str = "recording",
    ext: str = "wav",
    directory: Optional[Union[str, Path]] = None,
) -> Path:
    """Generate a clean, sanitized timestamped filename: prefix_YYYYMMDD_HHMMSS.<ext>.

    Remediates AUD-002: Prevents path traversal via prefix or ext parameters.
    """
    import re

    raw_prefix = Path(prefix).name
    clean_prefix = re.sub(r"[^a-zA-Z0-9_\-]", "_", raw_prefix)
    if not clean_prefix:
        clean_prefix = "recording"

    clean_ext = re.sub(r"[^a-zA-Z0-9]", "", ext.lower().lstrip("."))
    if not clean_ext:
        clean_ext = "wav"

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{clean_prefix}_{timestamp}.{clean_ext}"

    if directory:
        dir_path = Path(directory).resolve()
        dir_path.mkdir(parents=True, exist_ok=True)
        final_path = (dir_path / filename).resolve()
        if not final_path.is_relative_to(dir_path):
            raise ValueError(f"Path traversal detected in generated recording path: {final_path}")
        return final_path

    return Path(filename)

