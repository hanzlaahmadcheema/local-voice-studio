"""Core modules for audio capture, conversion, and transcript export."""

from local_voice_studio.core.converter import (
    AudioConversionError,
    AudioMetadata,
    convert_audio,
    generate_recording_filename,
    get_audio_metadata,
    save_audio,
    validate_audio_file,
)
from local_voice_studio.core.exporter import (
    TranscriptExporter,
    format_timestamp,
)
from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
    AudioRecorderError,
    RecorderState,
    RecordingMetadata,
)

__all__ = [
    "AudioLevelInfo",
    "AudioRecorder",
    "AudioRecorderError",
    "RecorderState",
    "RecordingMetadata",
    "AudioConversionError",
    "AudioMetadata",
    "convert_audio",
    "generate_recording_filename",
    "get_audio_metadata",
    "save_audio",
    "validate_audio_file",
    "TranscriptExporter",
    "format_timestamp",
]
