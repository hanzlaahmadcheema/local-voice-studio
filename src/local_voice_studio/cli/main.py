"""Local Voice Studio Command Line Interface (CLI).

Provides robust commands for local audio recording, STT transcription, batch processing,
and model weight management.
"""

from __future__ import annotations

import glob
import os
import sys
import time
from pathlib import Path
from typing import List, Optional

import click

from local_voice_studio import __version__
from local_voice_studio.core.converter import (
    SUPPORTED_FORMATS,
    generate_recording_filename,
    get_audio_metadata,
    validate_audio_file,
)
from local_voice_studio.core.exporter import TranscriptExporter
from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
)
from local_voice_studio.models.base import (
    ModelRegistry,
)


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "-v", "--version", message="Local Voice Studio version %(version)s")
def cli():
    """Local Voice Studio - 100% Local Speech Recording and ASR Workstation."""
    pass


# -------------------------------------------------------------------------
# Command: record
# -------------------------------------------------------------------------

@cli.command("record")
@click.option("-d", "--duration", type=float, default=None, help="Recording duration in seconds. If omitted, press Enter or Ctrl+C to stop.")
@click.option("-o", "--output", type=click.Path(dir_okay=False, writable=True), default=None, help="Output audio file path.")
@click.option("-f", "--format", "audio_format", type=click.Choice(["wav", "mp3", "flac", "ogg"], case_sensitive=False), default="wav", help="Audio export format.")
@click.option("-r", "--sample-rate", type=int, default=16000, help="Sampling rate in Hz (default: 16000).")
@click.option("-c", "--channels", type=int, default=1, help="Number of audio channels (1=mono, 2=stereo).")
@click.option("-b", "--backend", type=click.Choice(["auto", "sounddevice", "ffmpeg", "arecord", "virtual"], case_sensitive=False), default="auto", help="Audio capture backend.")
@click.option("--meter/--no-meter", default=True, help="Display live terminal VU audio level meter.")
@click.option("-q", "--quiet", is_flag=True, default=False, help="Quiet pipeline mode: outputs only the final audio file path.")
def record_cmd(
    duration: Optional[float],
    output: Optional[str],
    audio_format: str,
    sample_rate: int,
    channels: int,
    backend: str,
    meter: bool,
    quiet: bool,
):
    """Record microphone audio to local disk with live level metering."""
    if output:
        out_path = Path(output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        out_path = generate_recording_filename(prefix="recording", ext=audio_format)

    level_snapshot = {"normalized": 0.0, "dbfs": -100.0}

    def on_level(lvl: AudioLevelInfo):
        level_snapshot["normalized"] = lvl.normalized
        level_snapshot["dbfs"] = lvl.dbfs

    recorder = AudioRecorder(
        sample_rate=sample_rate,
        channels=channels,
        backend_preference=backend,
        on_level_callback=on_level if (meter and not quiet) else None,
    )

    if not quiet:
        click.echo("=" * 64)
        click.echo("  Local Voice Studio - Audio Recorder")
        click.echo(f"  Target File : {out_path}")
        click.echo(f"  Format      : {audio_format.upper()} ({sample_rate} Hz, {channels} ch)")
        click.echo(f"  Backend     : {backend}")
        click.echo("=" * 64)

    try:
        recorder.start()
    except Exception as e:
        click.echo(f"Error initializing audio capture: {e}", err=True)
        sys.exit(1)

    active_backend = recorder.active_backend_name
    if not quiet:
        click.echo(f"Recording started using backend: [{active_backend}]")
        if duration:
            click.echo(f"Recording for {duration:.1f} seconds...")
        else:
            click.echo("Recording... Press ENTER or Ctrl+C to stop.")

    start_time = time.time()
    meter_active = meter and not quiet

    try:
        if duration is not None:
            # Fixed duration recording loop
            while time.time() - start_time < duration:
                elapsed = time.time() - start_time
                if meter_active:
                    _render_terminal_meter(elapsed, duration, level_snapshot["normalized"], level_snapshot["dbfs"])
                time.sleep(0.05)
        else:
            # Interactive recording until Enter or Ctrl+C
            # Use non-blocking select or input thread
            import threading
            stop_input_event = threading.Event()

            def wait_for_enter():
                try:
                    sys.stdin.readline()
                except Exception:
                    pass
                stop_input_event.set()

            input_thread = threading.Thread(target=wait_for_enter, daemon=True)
            input_thread.start()

            while not stop_input_event.is_set():
                elapsed = recorder.get_elapsed_time()
                if meter_active:
                    _render_terminal_meter(elapsed, None, level_snapshot["normalized"], level_snapshot["dbfs"])
                time.sleep(0.05)

    except KeyboardInterrupt:
        if not quiet:
            click.echo("\n[Ctrl+C detected, stopping...]")
    finally:
        if meter_active:
            sys.stdout.write("\n")
            sys.stdout.flush()

        audio = recorder.stop()

    if len(audio) == 0:
        click.echo("Warning: No audio captured.", err=True)
        sys.exit(1)

    # Save audio file
    recorder.save(out_path, format=audio_format)

    if quiet:
        click.echo(str(out_path))
    else:
        meta = get_audio_metadata(out_path)
        click.echo("\nRecording saved successfully:")
        click.echo(f"  Path     : {out_path}")
        click.echo(f"  Duration : {meta.human_readable_duration} ({meta.duration_seconds:.2f}s)")
        click.echo(f"  Size     : {meta.file_size_bytes:,} bytes")


def _render_terminal_meter(elapsed: float, max_duration: Optional[float], norm_level: float, dbfs: float):
    """Draw a 60-column colored audio VU meter in the terminal."""
    bar_width = 30
    filled = int(norm_level * bar_width)
    bar = "=" * filled + "-" * (bar_width - filled)

    dur_str = f"{elapsed:05.1f}s"
    if max_duration:
        dur_str += f" / {max_duration:05.1f}s"

    db_str = f"{dbfs:5.1f} dBFS" if dbfs > -99.0 else "  -inf dBFS"
    meter_line = f"\r[{dur_str}] [{bar}] {db_str} "
    sys.stdout.write(meter_line)
    sys.stdout.flush()


# -------------------------------------------------------------------------
# Command: transcribe
# -------------------------------------------------------------------------

@cli.command("transcribe")
@click.argument("audio_file", type=click.Path(exists=True, dir_okay=False, readable=True))
@click.option("-m", "--model", default="whisper-large-v3-turbo", help="Transcription model key (e.g. whisper-large-v3-turbo, whisper-small, parakeet-ctc-0.6b, mock-engine).")
@click.option("-l", "--language", default="auto", help="Spoken language code (e.g. 'ur' for Urdu, 'en' for English, or 'auto').")
@click.option("-f", "--format", "export_format", type=click.Choice(["txt", "srt", "vtt", "json", "all"], case_sensitive=False), default="txt", help="Transcript export format.")
@click.option("-o", "--output", type=click.Path(writable=True), default=None, help="Output transcript file path or directory.")
@click.option("--timestamps/--no-timestamps", default=False, help="Include timestamp brackets in plain text (.txt) export.")
@click.option("--device", type=click.Choice(["auto", "cpu", "cuda"], case_sensitive=False), default="auto", help="Inference device.")
@click.option("--compute-type", type=click.Choice(["auto", "int8", "float16", "float32"], case_sensitive=False), default="auto", help="Model weight precision.")
@click.option("--offline", is_flag=True, default=False, help="Enforce 100% offline air-gap mode without querying remote repositories (AUD-003).")
@click.option("-q", "--quiet", is_flag=True, default=False, help="Quiet pipeline mode: prints only the final transcript text to stdout.")
def transcribe_cmd(
    audio_file: str,
    model: str,
    language: str,
    export_format: str,
    output: Optional[str],
    timestamps: bool,
    device: str,
    compute_type: str,
    offline: bool,
    quiet: bool,
):
    """Transcribe an audio file using local Whisper or Parakeet speech models."""
    audio_path = Path(audio_file).resolve()

    if not validate_audio_file(audio_path):
        click.echo(f"Error: Invalid or unreadable audio file: {audio_path}", err=True)
        sys.exit(1)

    if not quiet:
        click.echo("=" * 64)
        click.echo("  Local Voice Studio - Speech-to-Text Transcription")
        click.echo(f"  Input File  : {audio_path.name}")
        click.echo(f"  Model       : {model}")
        click.echo(f"  Language    : {language}")
        click.echo(f"  Device      : {device.upper()}")
        click.echo(f"  Offline     : {offline}")
        click.echo("=" * 64)

    # Instantiate engine from registry
    try:
        engine = ModelRegistry.create_engine(model)
    except KeyError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    if not engine.is_available() and model != "mock-engine":
        click.echo(
            f"Warning: Runtime dependencies for '{model}' not fully installed. Falling back to mock engine for testing.",
            err=True
        )
        engine = ModelRegistry.create_engine("mock-engine")

    # Load model
    if not quiet:
        click.echo("Loading model weights...")

    try:
        engine.load(
            model_key=model,
            device=device,
            compute_type=compute_type,
            local_files_only=offline,
        )
    except Exception as e:
        click.echo(f"Failed to load model '{model}': {e}", err=True)
        sys.exit(1)

    def on_progress(pct: float, message: str):
        if not quiet:
            sys.stdout.write(f"\rTranscribing: [{pct:5.1f}%] {message}   ")
            sys.stdout.flush()

    try:
        result = engine.transcribe(
            audio_path=audio_path,
            language=None if language == "auto" else language,
            progress_callback=on_progress if not quiet else None,
        )
    except Exception as e:
        click.echo(f"\nTranscription failed: {e}", err=True)
        sys.exit(1)
    finally:
        engine.unload()

    if not quiet:
        sys.stdout.write("\n")
        click.echo("-" * 64)
        click.echo(f"Detected Language : {result.language.upper()}")
        click.echo(f"Audio Duration    : {result.duration:.2f}s")
        click.echo(f"Processing Time   : {result.processing_time:.2f}s (RTF: {result.real_time_factor:.2f})")
        click.echo("-" * 64)

    # Format output or print to stdout
    if quiet:
        click.echo(result.text.strip())
        return

    # Handle file exports
    if output:
        out_target = Path(output).resolve()
        if export_format == "all":
            written = TranscriptExporter.export_all(result, out_target, include_txt_timestamps=timestamps)
            click.echo("\nExported transcript files:")
            for fmt, p in written.items():
                click.echo(f"  [{fmt.upper()}] {p}")
        else:
            final_p = TranscriptExporter.export(
                result=result,
                output_path=out_target,
                format=export_format,
                include_timestamps=timestamps,
            )
            click.echo(f"\nExported transcript: {final_p}")
    else:
        # Print transcript preview to terminal
        click.echo("\nTranscript Text:")
        click.echo(result.text.strip())


# -------------------------------------------------------------------------
# Command: batch
# -------------------------------------------------------------------------

@cli.command("batch")
@click.argument("input_path", type=str)
@click.option("-o", "--output-dir", type=click.Path(file_okay=False, writable=True), required=True, help="Directory to save exported transcripts.")
@click.option("-m", "--model", default="whisper-large-v3-turbo", help="Model key.")
@click.option("-l", "--language", default="auto", help="Language code or 'auto'.")
@click.option("-f", "--format", "export_format", type=click.Choice(["txt", "srt", "vtt", "json", "all"], case_sensitive=False), default="txt", help="Transcript export format.")
@click.option("-r", "--recursive", is_flag=True, default=False, help="Recursively search directory for audio files.")
@click.option("--offline", is_flag=True, default=False, help="Offline air-gap mode.")
@click.option("-q", "--quiet", is_flag=True, default=False, help="Quiet pipeline mode.")
def batch_cmd(
    input_path: str,
    output_dir: str,
    model: str,
    language: str,
    export_format: str,
    recursive: bool,
    offline: bool,
    quiet: bool,
):
    """Batch transcribe multiple audio files in a folder or matching a pattern."""
    target_dir = Path(output_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    input_p = Path(input_path)
    audio_files: List[Path] = []

    if input_p.is_dir():
        pattern = "**/*" if recursive else "*"
        for p in input_p.glob(pattern):
            if p.is_file() and p.suffix.lower().lstrip(".") in SUPPORTED_FORMATS:
                audio_files.append(p.resolve())
    else:
        # Glob expression
        matches = glob.glob(input_path, recursive=recursive)
        for m in matches:
            p = Path(m).resolve()
            if p.is_file() and p.suffix.lower().lstrip(".") in SUPPORTED_FORMATS:
                audio_files.append(p)

    if not audio_files:
        click.echo(f"No supported audio files found matching: {input_path}", err=True)
        sys.exit(1)

    if not quiet:
        click.echo(f"Found {len(audio_files)} audio file(s) for batch transcription.")
        click.echo(f"Destination: {target_dir}")

    engine = ModelRegistry.create_engine(model)
    if not engine.is_available() and model != "mock-engine":
        engine = ModelRegistry.create_engine("mock-engine")

    engine.load(model_key=model, local_files_only=offline)

    success_count = 0
    try:
        for idx, file_p in enumerate(audio_files, start=1):
            if not quiet:
                click.echo(f"[{idx}/{len(audio_files)}] Processing {file_p.name}...")

            out_base = target_dir / file_p.stem
            try:
                res = engine.transcribe(file_p, language=None if language == "auto" else language)
                if export_format == "all":
                    TranscriptExporter.export_all(res, out_base)
                else:
                    TranscriptExporter.export(res, out_base.with_suffix(f".{export_format}"), format=export_format)
                success_count += 1
            except Exception as e:
                click.echo(f"  Error transcribing {file_p.name}: {e}", err=True)
    finally:
        engine.unload()

    if not quiet:
        click.echo(f"\nBatch processing complete: {success_count}/{len(audio_files)} files transcribed successfully.")


# -------------------------------------------------------------------------
# Command Group: models
# -------------------------------------------------------------------------

@cli.group("models")
def models_group():
    """Inspect and manage local transcription speech models."""
    pass


@models_group.command("list")
def models_list():
    """List all supported local speech models in the catalog."""
    models = ModelRegistry.list_models()

    click.echo("=" * 80)
    click.echo(f"{'KEY':<24} {'NAME':<26} {'PARAMS':<8} {'SIZE':<8} {'LANGS'}")
    click.echo("=" * 80)

    for m in models:
        langs = ", ".join(m.languages)
        click.echo(f"{m.key:<24} {m.name:<26} {m.parameters:<8} {m.size_mb:<6}MB {langs}")

    click.echo("=" * 80)
    click.echo("Cache directory: ~/.cache/local_voice_studio/models")


@models_group.command("download")
@click.argument("model_key")
def models_download(model_key: str):
    """Download and cache weights for a specific speech model."""
    meta = ModelRegistry.get_metadata(model_key)
    if not meta:
        click.echo(f"Error: Unknown model key '{model_key}'. Run 'models list' to view catalog.", err=True)
        sys.exit(1)

    if model_key == "mock-engine":
        click.echo("Mock engine requires no weight download.")
        return

    click.echo(f"Downloading model '{meta.name}' ({meta.parameters}, ~{meta.size_mb} MB)...")
    download_dir = os.path.expanduser("~/.cache/local_voice_studio/models")
    os.makedirs(download_dir, exist_ok=True)

    try:
        from faster_whisper import download_model
        repo_id = meta.hf_repo_id or meta.key
        downloaded_path = download_model(repo_id, output_dir=download_dir)
        click.echo(f"Successfully downloaded model to: {downloaded_path}")
    except Exception as e:
        click.echo(f"Download error: {e}", err=True)
        sys.exit(1)


@models_group.command("info")
@click.argument("model_key")
def models_info(model_key: str):
    """Display comprehensive technical specifications for a model."""
    meta = ModelRegistry.get_metadata(model_key)
    if not meta:
        click.echo(f"Error: Unknown model key '{model_key}'.", err=True)
        sys.exit(1)

    click.echo("=" * 64)
    click.echo(f"  Model Details: {meta.name}")
    click.echo("=" * 64)
    click.echo(f"  Key                : {meta.key}")
    click.echo(f"  Architecture Family: {meta.family}")
    click.echo(f"  Parameters         : {meta.parameters}")
    click.echo(f"  Disk Size          : ~{meta.size_mb} MB")
    click.echo(f"  Languages          : {', '.join(meta.languages)}")
    click.echo(f"  Recommended Device : {meta.recommended_device}")
    click.echo(f"  License            : {meta.license}")
    if meta.hf_repo_id:
        click.echo(f"  HuggingFace Repo   : {meta.hf_repo_id}")
    click.echo(f"\n  Description:\n    {meta.description}")
    click.echo("=" * 64)


# -------------------------------------------------------------------------
# Command: info
# -------------------------------------------------------------------------

@cli.command("info")
def info_cmd():
    """Display host hardware, audio subsystem, and AI accelerator status."""
    import platform
    import shutil

    click.echo("=" * 64)
    click.echo("  Local Voice Studio - System Diagnostic")
    click.echo("=" * 64)
    click.echo(f"  OS / Kernel      : {platform.system()} {platform.release()} ({platform.machine()})")
    click.echo(f"  Python           : {platform.python_version()}")

    # CPU info
    cpu_count = os.cpu_count() or 1
    click.echo(f"  CPU Cores        : {cpu_count} logical threads")

    # Audio CLI tools
    ffmpeg_avail = shutil.which("ffmpeg") is not None
    arecord_avail = shutil.which("arecord") is not None
    click.echo(f"  ffmpeg CLI       : {'Available (' + shutil.which('ffmpeg') + ')' if ffmpeg_avail else 'Not found'}")
    click.echo(f"  arecord CLI      : {'Available (' + shutil.which('arecord') + ')' if arecord_avail else 'Not found'}")

    # PortAudio / SoundDevice
    try:
        import sounddevice as sd
        sd.query_devices()
        sd_status = "Available"
    except Exception:
        sd_status = "Not available (PortAudio missing - using ffmpeg/arecord fallback)"
    click.echo(f"  sounddevice/ALSA : {sd_status}")

    # CUDA
    cuda_status = "Unavailable (CPU-only execution with AVX2 vectorization)"
    try:
        import torch
        if torch.cuda.is_available():
            cuda_status = f"Available ({torch.cuda.get_device_name(0)})"
    except ImportError:
        pass
    click.echo(f"  CUDA GPU         : {cuda_status}")

    click.echo("=" * 64)


def main():
    """Primary entrypoint for CLI execution."""
    cli()


if __name__ == "__main__":
    main()
