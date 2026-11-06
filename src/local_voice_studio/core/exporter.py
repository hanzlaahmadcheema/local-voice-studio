"""Transcript export pipeline generating TXT, SRT, VTT, and structured JSON outputs.

Includes full Unicode support for Urdu and non-Latin scripts, and precise millisecond timecodes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from local_voice_studio.models.base import TranscriptionResult


def format_timestamp(seconds: float, decimal_separator: str = ",") -> str:
    """Format seconds into HH:MM:SS,mmm (SRT) or HH:MM:SS.mmm (VTT).

    Args:
        seconds: Time in seconds (e.g., 65.432)
        decimal_separator: ',' for SRT, '.' for VTT

    Returns:
        Formatted timecode string (e.g., '00:01:05,432')
    """
    if seconds < 0:
        seconds = 0.0

    total_milliseconds = int(round(seconds * 1000.0))
    hours, remainder = divmod(total_milliseconds, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)

    return f"{hours:02d}:{minutes:02d}:{secs:02d}{decimal_separator}{millis:03d}"


class TranscriptExporter:
    """Formatter and exporter for transcription results into TXT, SRT, VTT, and JSON."""

    @classmethod
    def to_txt(
        cls,
        result: TranscriptionResult,
        include_timestamps: bool = False,
        output_path: Optional[Union[str, Path]] = None,
    ) -> str:
        """Convert transcription result to plain text."""
        if not include_timestamps:
            content = result.text.strip() + "\n"
        else:
            lines: List[str] = []
            for seg in result.segments:
                start_tc = format_timestamp(seg.start, decimal_separator=".")
                end_tc = format_timestamp(seg.end, decimal_separator=".")
                lines.append(f"[{start_tc} --> {end_tc}] {seg.text.strip()}")
            content = "\n".join(lines) + "\n"

        if output_path is not None:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        return content

    @classmethod
    def to_srt(
        cls,
        result: TranscriptionResult,
        output_path: Optional[Union[str, Path]] = None,
    ) -> str:
        """Convert transcription result to SubRip (.srt) subtitle format."""
        blocks: List[str] = []
        for idx, seg in enumerate(result.segments, start=1):
            start_tc = format_timestamp(seg.start, decimal_separator=",")
            end_tc = format_timestamp(seg.end, decimal_separator=",")
            text = seg.text.strip()
            blocks.append(f"{idx}\n{start_tc} --> {end_tc}\n{text}\n")

        content = "\n".join(blocks).strip() + "\n" if blocks else ""

        if output_path is not None:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        return content

    @classmethod
    def to_vtt(
        cls,
        result: TranscriptionResult,
        output_path: Optional[Union[str, Path]] = None,
    ) -> str:
        """Convert transcription result to WebVTT (.vtt) format."""
        blocks: List[str] = ["WEBVTT\n"]
        for idx, seg in enumerate(result.segments, start=1):
            start_tc = format_timestamp(seg.start, decimal_separator=".")
            end_tc = format_timestamp(seg.end, decimal_separator=".")
            text = seg.text.strip()
            blocks.append(f"{idx}\n{start_tc} --> {end_tc}\n{text}\n")

        content = "\n".join(blocks).strip() + "\n"

        if output_path is not None:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        return content

    @classmethod
    def to_json(
        cls,
        result: TranscriptionResult,
        output_path: Optional[Union[str, Path]] = None,
        indent: int = 2,
    ) -> str:
        """Convert transcription result to structured JSON."""
        data = {
            "schema_version": "1.0.0",
            **result.to_dict()
        }
        content = json.dumps(data, indent=indent, ensure_ascii=False) + "\n"

        if output_path is not None:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        return content

    @classmethod
    def export(
        cls,
        result: TranscriptionResult,
        output_path: Union[str, Path],
        format: Optional[str] = None,
        include_timestamps: bool = False,
    ) -> Path:
        """Export transcription result to disk using the format determined by extension or parameter."""
        path = Path(output_path).resolve()
        fmt = (format or path.suffix.lstrip(".")).lower()

        if fmt == "txt":
            cls.to_txt(result, include_timestamps=include_timestamps, output_path=path)
        elif fmt == "srt":
            cls.to_srt(result, output_path=path)
        elif fmt == "vtt":
            cls.to_vtt(result, output_path=path)
        elif fmt == "json":
            cls.to_json(result, output_path=path)
        else:
            raise ValueError(f"Unsupported transcript export format: {fmt}. Supported: txt, srt, vtt, json")

        return path

    @classmethod
    def export_all(
        cls,
        result: TranscriptionResult,
        base_output_path: Union[str, Path],
        formats: Tuple[str, ...] = ("txt", "srt", "vtt", "json"),
        include_txt_timestamps: bool = False,
    ) -> Dict[str, Path]:
        """Export transcription result into all requested formats simultaneously."""
        base = Path(base_output_path)
        if base.suffix:
            base = base.with_suffix("")

        outputs: Dict[str, Path] = {}
        for fmt in formats:
            clean_fmt = fmt.lower().lstrip(".")
            target_path = base.with_suffix(f".{clean_fmt}")
            cls.export(
                result=result,
                output_path=target_path,
                format=clean_fmt,
                include_timestamps=include_txt_timestamps if clean_fmt == "txt" else False,
            )
            outputs[clean_fmt] = target_path

        return outputs
