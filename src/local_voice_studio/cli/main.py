"""Local Voice Studio Expanded Command Line Interface (local-voice / local-voice-studio).

Provides standalone in-process and client-server execution modes for audio recording,
speech transcription, batch processing, model management, unified configuration,
history inspection, and server daemon controls.
"""

from __future__ import annotations

import glob
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, List, Optional

import click
import numpy as np

from local_voice_studio import __version__
from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.core.converter import (
    SUPPORTED_FORMATS,
    generate_recording_filename,
    get_audio_metadata,
    save_audio,
    validate_audio_file,
)
from local_voice_studio.core.exporter import TranscriptExporter
from local_voice_studio.core.recorder import (
    AudioLevelInfo,
    AudioRecorder,
)
from local_voice_studio.models.base import (
    ModelRegistry,
    TranscriptionResult,
)
from local_voice_studio.storage.history import get_history_repository


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "-v", "--version", message="Local Voice Studio %(version)s")
def cli():
    """Local Voice Studio (local-voice) - 100% Local Speech Recognition Workstation."""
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
@click.option("-q", "--quiet", is_flag=True, default=False, help="Quiet mode: outputs only final audio file path.")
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
    """Record microphone audio to local disk with real-time level metering."""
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
            while time.time() - start_time < duration:
                elapsed = time.time() - start_time
                if meter_active:
                    _render_terminal_meter(elapsed, duration, level_snapshot["normalized"], level_snapshot["dbfs"])
                time.sleep(0.05)
        else:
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
            click.echo("\n[Stopping recording...]")
    finally:
        if meter_active:
            sys.stdout.write("\n")
            sys.stdout.flush()

        audio = recorder.stop()

    if len(audio) == 0:
        click.echo("Warning: No audio captured.", err=True)
        sys.exit(1)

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
    """Draw a terminal VU meter bar."""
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
# Command: transcribe (Supports single file, batch, and --json output)
# -------------------------------------------------------------------------

@cli.command("transcribe")
@click.argument("audio_target", type=str)
@click.option("-m", "--model", default=None, help="Transcription model key (e.g. whisper-large-v3-turbo, whisper-tiny, mock-engine).")
@click.option("-l", "--language", default="auto", help="Spoken language code (e.g. 'ur' for Urdu, 'en' for English, or 'auto').")
@click.option("-f", "--format", "export_format", type=click.Choice(["txt", "srt", "vtt", "json", "all"], case_sensitive=False), default="txt", help="Transcript export format.")
@click.option("-o", "--output", type=click.Path(writable=True), default=None, help="Output transcript file path or directory.")
@click.option("--timestamps/--no-timestamps", default=False, help="Include timestamp brackets in plain text (.txt) export.")
@click.option("--device", type=click.Choice(["auto", "cpu", "cuda"], case_sensitive=False), default="auto", help="Inference device.")
@click.option("--compute-type", type=click.Choice(["auto", "int8", "float16", "float32"], case_sensitive=False), default="auto", help="Model weight precision.")
@click.option("--offline", is_flag=True, default=False, help="Enforce 100% offline air-gap mode (AUD-003).")
@click.option("--batch", is_flag=True, default=False, help="Batch transcribe multiple files matching target pattern.")
@click.option("--json", "json_output", is_flag=True, default=False, help="Output structured JSON schema v1.0.0 to stdout.")
@click.option("-q", "--quiet", is_flag=True, default=False, help="Quiet pipeline mode: prints only final transcript text to stdout.")
@click.option("--server", is_flag=True, default=False, help="Delegate execution to local background server if running.")
def transcribe_cmd(
    audio_target: str,
    model: Optional[str],
    language: str,
    export_format: str,
    output: Optional[str],
    timestamps: bool,
    device: str,
    compute_type: str,
    offline: bool,
    batch: bool,
    json_output: bool,
    quiet: bool,
    server: bool,
):
    """Transcribe an audio file or batch directory using local speech recognition."""
    config = get_settings_manager().config
    selected_model = (model or config.default_model).lower()

    # Determine if batch transcription should run
    target_path = Path(audio_target)
    is_batch = batch or target_path.is_dir() or any(char in audio_target for char in ("*", "?", "["))

    if is_batch:
        _run_batch_transcription(
            input_target=audio_target,
            output_dir=output or "./transcripts",
            model=selected_model,
            language=language,
            export_format=export_format,
            offline=offline,
            quiet=quiet or json_output,
        )
        return

    # Single file transcription
    resolved_file = target_path.resolve()
    if not validate_audio_file(resolved_file):
        click.echo(f"Error: Invalid or unreadable audio file: {resolved_file}", err=True)
        sys.exit(1)

    # Optional server delegation
    if server:
        try:
            import httpx
            server_url = f"http://{config.server_host}:{config.server_port}/api/v1/transcribe/path"
            resp = httpx.post(server_url, json={
                "audio_path": str(resolved_file),
                "model": selected_model,
                "language": None if language == "auto" else language,
                "async_job": False,
            }, timeout=120.0)
            if resp.status_code == 200:
                result_dict = resp.json()
                if json_output:
                    click.echo(json.dumps(result_dict, indent=2, ensure_ascii=False))
                elif quiet:
                    click.echo(result_dict.get("text", "").strip())
                else:
                    click.echo(result_dict.get("text", "").strip())
                return
        except Exception as srv_err:
            if not quiet and not json_output:
                click.echo(f"Server delegation failed ({srv_err}); running in-process...", err=True)

    # Standalone in-process execution
    if not quiet and not json_output:
        click.echo("=" * 64)
        click.echo("  Local Voice Studio - Speech-to-Text Transcription")
        click.echo(f"  Input File  : {resolved_file.name}")
        click.echo(f"  Model       : {selected_model}")
        click.echo(f"  Language    : {language}")
        click.echo("=" * 64)

    engine = ModelRegistry.create_engine(selected_model)
    if not engine.is_available() and selected_model != "mock-engine":
        engine = ModelRegistry.create_engine("mock-engine")

    try:
        engine.load(
            model_key=selected_model,
            device=device,
            compute_type=compute_type,
            local_files_only=offline,
        )
        result: TranscriptionResult = engine.transcribe(
            audio_path=resolved_file,
            language=None if language == "auto" else language,
        )
    finally:
        engine.unload()

    # Save to history repository
    try:
        repo = get_history_repository()
        repo.add_record(
            audio_path=str(resolved_file),
            duration=result.duration,
            model_name=selected_model,
            language=result.language,
            text=result.text,
            segments=[s.to_dict() for s in result.segments],
            processing_time=result.processing_time,
            real_time_factor=result.real_time_factor,
        )
    except Exception:
        pass

    if json_output:
        data = {
            "schema_version": "1.0.0",
            **result.to_dict(),
        }
        click.echo(json.dumps(data, indent=2, ensure_ascii=False))
        return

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
        click.echo("\nTranscript Text:")
        click.echo(result.text.strip())


def _run_batch_transcription(
    input_target: str,
    output_dir: str,
    model: str,
    language: str,
    export_format: str,
    offline: bool,
    quiet: bool,
):
    """Internal helper to transcribe multiple files in batch."""
    target_dir = Path(output_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    input_p = Path(input_target)
    audio_files: List[Path] = []

    if input_p.is_dir():
        for p in input_p.glob("*"):
            if p.is_file() and p.suffix.lower().lstrip(".") in SUPPORTED_FORMATS:
                audio_files.append(p.resolve())
    else:
        for m in glob.glob(input_target):
            p = Path(m).resolve()
            if p.is_file() and p.suffix.lower().lstrip(".") in SUPPORTED_FORMATS:
                audio_files.append(p)

    if not audio_files:
        click.echo(f"No audio files found for: {input_target}", err=True)
        sys.exit(1)

    if not quiet:
        click.echo(f"Processing batch of {len(audio_files)} files -> {target_dir}")

    engine = ModelRegistry.create_engine(model)
    if not engine.is_available() and model != "mock-engine":
        engine = ModelRegistry.create_engine("mock-engine")

    engine.load(model_key=model, local_files_only=offline)
    success = 0
    try:
        for idx, f in enumerate(audio_files, 1):
            if not quiet:
                click.echo(f"[{idx}/{len(audio_files)}] {f.name}...")
            out_base = target_dir / f.stem
            try:
                res = engine.transcribe(f, language=None if language == "auto" else language)
                if export_format == "all":
                    TranscriptExporter.export_all(res, out_base)
                else:
                    TranscriptExporter.export(res, out_base.with_suffix(f".{export_format}"), format=export_format)
                success += 1
            except Exception as e:
                click.echo(f"  Error on {f.name}: {e}", err=True)
    finally:
        engine.unload()

    if not quiet:
        click.echo(f"\nBatch complete: {success}/{len(audio_files)} files processed.")


# -------------------------------------------------------------------------
# Command: batch (Dedicated subcommand alias)
# -------------------------------------------------------------------------

@cli.command("batch")
@click.argument("input_path", type=str)
@click.option("-o", "--output-dir", type=click.Path(file_okay=False, writable=True), required=True, help="Directory to save exported transcripts.")
@click.option("-m", "--model", default="whisper-large-v3-turbo", help="Model key.")
@click.option("-l", "--language", default="auto", help="Language code or 'auto'.")
@click.option("-f", "--format", "export_format", type=click.Choice(["txt", "srt", "vtt", "json", "all"], case_sensitive=False), default="txt", help="Transcript export format.")
@click.option("--offline", is_flag=True, default=False, help="Offline air-gap mode.")
@click.option("-q", "--quiet", is_flag=True, default=False, help="Quiet pipeline mode.")
def batch_cmd(input_path: str, output_dir: str, model: str, language: str, export_format: str, offline: bool, quiet: bool):
    """Batch transcribe multiple audio files in a folder."""
    _run_batch_transcription(input_path, output_dir, model, language, export_format, offline, quiet)


# -------------------------------------------------------------------------
# Command: browser (Web UI in default browser)
# -------------------------------------------------------------------------

@cli.command("browser")
@click.option("-h", "--host", type=str, default=None, help="Host address (default: 127.0.0.1).")
@click.option("-p", "--port", type=int, default=8000, help="Server port (default: 8000).")
@click.option("--no-open", is_flag=True, default=False, help="Suppress auto-opening browser window.")
def browser_cmd(host: Optional[str], port: int, no_open: bool):
    """Start local web server and open Local Voice Studio in default browser."""
    import threading
    import webbrowser
    import uvicorn

    cfg = get_settings_manager().config
    bind_host = host or cfg.server_host or "127.0.0.1"
    bind_port = port or cfg.server_port or 8000

    url = f"http://{bind_host}:{bind_port}"
    click.echo(f"Starting Local Voice Studio Web UI at {url}...")

    if not no_open:
        timer = threading.Timer(0.8, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    uvicorn.run(
        "local_voice_studio.server.app:app",
        host=bind_host,
        port=bind_port,
        log_level="info",
        reload=False,
    )


# -------------------------------------------------------------------------
# Command: watch (Watched Folder Auto-Transcription Daemon)
# -------------------------------------------------------------------------

@cli.command("watch")
@click.argument("folder", type=click.Path(file_okay=False, exists=True, readable=True))
@click.option("-o", "--output-dir", type=click.Path(file_okay=False, writable=True), default=None, help="Directory to save exported transcripts (default: alongside audio files).")
@click.option("-m", "--model", default="whisper-large-v3-turbo", help="Model key for transcription (default: whisper-large-v3-turbo).")
@click.option("-l", "--language", default="auto", help="Language code or 'auto'.")
@click.option("-f", "--format", "export_format", type=click.Choice(["txt", "srt", "vtt", "json", "all"], case_sensitive=False), default="txt", help="Transcript export format.")
@click.option("--poll-interval", type=float, default=2.0, help="Folder polling interval in seconds (default: 2.0).")
@click.option("--offline", is_flag=True, default=False, help="Strict offline air-gap mode.")
@click.option("--timestamps/--no-timestamps", default=True, help="Include segment timestamps in text output.")
def watch_cmd(
    folder: str,
    output_dir: Optional[str],
    model: str,
    language: str,
    export_format: str,
    poll_interval: float,
    offline: bool,
    timestamps: bool,
):
    """Monitor a folder for incoming audio files and auto-transcribe them."""
    from local_voice_studio.services.watcher import AudioFolderWatcher

    watch_path = Path(folder).resolve()
    out_path = Path(output_dir).resolve() if output_dir else None

    click.echo("=" * 64)
    click.echo("  Local Voice Studio - Watched Folder Auto-Transcription")
    click.echo(f"  Watched Folder : {watch_path}")
    click.echo(f"  Output Folder  : {out_path or '(Alongside source files)'}")
    click.echo(f"  Model          : {model}")
    click.echo(f"  Language       : {language}")
    click.echo(f"  Export Format  : {export_format.upper()}")
    click.echo(f"  Poll Interval  : {poll_interval}s")
    click.echo("=" * 64)
    click.echo("Press Ctrl+C to stop watching...\n")

    def on_detected(path: Path):
        click.echo(f"[DETECTED] New audio file: {path.name}")

    def on_complete(path: Path, result: TranscriptionResult):
        click.echo(f"[COMPLETE] {path.name} -> {len(result.text)} chars ({result.duration:.1f}s audio in {result.processing_time:.2f}s)")

    def on_err(path: Path, exc: Exception):
        click.echo(f"[ERROR] Failed to transcribe {path.name}: {exc}", err=True)

    watcher = AudioFolderWatcher(
        watch_dir=watch_path,
        output_dir=out_path,
        model=model,
        language=None if language == "auto" else language,
        export_format=export_format,
        poll_interval=poll_interval,
        timestamps=timestamps,
        offline=offline,
        on_file_detected=on_detected,
        on_transcription_complete=on_complete,
        on_error=on_err,
    )

    watcher.start()
    try:
        while watcher.is_running:
            time.sleep(0.5)
    except KeyboardInterrupt:
        click.echo("\nStopping watched folder service...")
    finally:
        watcher.stop()
        click.echo("Watched folder daemon stopped.")


# -------------------------------------------------------------------------
# Command Group: models
# -------------------------------------------------------------------------

@cli.group("models")
def models_group():
    """Inspect and manage local speech models."""
    pass


@models_group.command("list")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output models catalog as JSON.")
def models_list(as_json: bool):
    """List all supported speech models in the catalog."""
    models = ModelRegistry.list_models()
    cache_dir = Path(os.path.expanduser(get_settings_manager().config.models_dir))

    if as_json:
        result = []
        for m in models:
            cached = (m.key == "mock-engine" or (cache_dir / ("models--" + (m.hf_repo_id or m.key).replace("/", "--"))).exists())
            result.append({
                "id": m.key,
                "name": m.name,
                "family": m.family,
                "parameters": m.parameters,
                "size_mb": m.size_mb,
                "languages": m.languages,
                "cached": cached,
            })
        click.echo(json.dumps(result, indent=2))
        return

    click.echo("=" * 86)
    click.echo(f"{'KEY':<24} {'NAME':<24} {'PARAMS':<8} {'SIZE':<8} {'CACHED':<8} {'LANGS'}")
    click.echo("=" * 86)

    for m in models:
        cached = "Yes" if (m.key == "mock-engine" or (cache_dir / ("models--" + (m.hf_repo_id or m.key).replace("/", "--"))).exists()) else "No"
        langs = ", ".join(m.languages)
        click.echo(f"{m.key:<24} {m.name:<24} {m.parameters:<8} {m.size_mb:<6}MB {cached:<8} {langs}")

    click.echo("=" * 86)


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
    download_dir = os.path.expanduser(get_settings_manager().config.models_dir)
    os.makedirs(download_dir, exist_ok=True)

    try:
        from faster_whisper import download_model
        repo_id = meta.hf_repo_id or meta.key
        downloaded_path = download_model(repo_id, cache_dir=download_dir)
        click.echo(f"Successfully downloaded model to: {downloaded_path}")
    except Exception as e:
        click.echo(f"Download error: {e}", err=True)
        sys.exit(1)


@models_group.command("remove")
@click.argument("model_key")
def models_remove(model_key: str):
    """Remove local cached model weights to free disk space."""
    clean_key = model_key.lower()
    meta = ModelRegistry.get_metadata(clean_key)
    if not meta:
        click.echo(f"Error: Unknown model key '{model_key}'.", err=True)
        sys.exit(1)

    cache_dir = Path(os.path.expanduser(get_settings_manager().config.models_dir))
    repo_id = meta.hf_repo_id or clean_key
    target_dir = cache_dir / ("models--" + repo_id.replace("/", "--"))

    if target_dir.is_dir():
        shutil.rmtree(target_dir, ignore_errors=True)
        click.echo(f"Successfully removed cached model files for '{meta.name}'.")
    else:
        click.echo(f"No local cached files found for '{meta.name}' in {cache_dir}.")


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
# Command Group: config
# -------------------------------------------------------------------------

@cli.group("config")
def config_group():
    """Inspect and modify unified persistent application configuration."""
    pass


@config_group.command("show")
@click.option("--json", "as_json", is_flag=True, default=False, help="Display configuration as JSON.")
def config_show(as_json: bool):
    """Display current configuration."""
    cfg = get_settings_manager().get_config()
    if as_json:
        click.echo(cfg.model_dump_json(indent=2))
        return

    click.echo("=" * 64)
    click.echo("  Local Voice Studio - Persistent Configuration")
    click.echo(f"  File: {get_settings_manager().config_path}")
    click.echo("=" * 64)
    for k, v in cfg.model_dump().items():
        click.echo(f"  {k:<20} : {v}")
    click.echo("=" * 64)


@config_group.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str):
    """Set a configuration parameter."""
    mgr = get_settings_manager()

    parsed_val: Any = value
    if value.lower() in ("true", "false"):
        parsed_val = value.lower() == "true"
    elif value.isdigit():
        parsed_val = int(value)

    try:
        updated = mgr.update_config({key: parsed_val})
        click.echo(f"Successfully updated '{key}' = {getattr(updated, key, parsed_val)}")
    except Exception as e:
        click.echo(f"Error setting configuration '{key}': {e}", err=True)
        sys.exit(1)


@config_group.command("reset")
def config_reset():
    """Reset configuration to initial factory defaults."""
    mgr = get_settings_manager()
    mgr.reset_config()
    click.echo("Configuration reset to defaults successfully.")


# -------------------------------------------------------------------------
# Command Group: system (and alias 'info')
# -------------------------------------------------------------------------

@cli.group("system")
def system_group():
    """Inspect host system and hardware capabilities."""
    pass


@system_group.command("info")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output system stats in JSON format.")
def system_info(as_json: bool):
    """Display host hardware, audio subsystem, and AI accelerator status."""
    _print_system_info(as_json)


@cli.command("info")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output system stats in JSON format.")
def info_alias(as_json: bool):
    """Display host hardware, audio subsystem, and AI accelerator status."""
    _print_system_info(as_json)


def _print_system_info(as_json: bool):
    import psutil
    cpu_count = os.cpu_count() or 1
    mem = psutil.virtual_memory()

    cuda_avail = False
    cuda_device = None
    try:
        import torch
        cuda_avail = torch.cuda.is_available()
        if cuda_avail:
            cuda_device = torch.cuda.get_device_name(0)
    except Exception:
        pass

    if as_json:
        data = {
            "version": __version__,
            "os": platform.system(),
            "cpu_cores": cpu_count,
            "ram_total_mb": round(mem.total / (1024 * 1024), 1),
            "ram_available_mb": round(mem.available / (1024 * 1024), 1),
            "cuda_available": cuda_avail,
            "cuda_device": cuda_device,
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "arecord": shutil.which("arecord") is not None,
        }
        click.echo(json.dumps(data, indent=2))
        return

    click.echo("=" * 64)
    click.echo("  Local Voice Studio - System Diagnostic")
    click.echo("=" * 64)
    click.echo(f"  OS / Platform    : {platform.system()} {platform.release()} ({platform.machine()})")
    click.echo(f"  Python           : {platform.python_version()}")
    click.echo(f"  CPU Cores        : {cpu_count} logical threads")
    click.echo(f"  RAM              : {round((mem.total - mem.available) / (1024**3), 1)} GB / {round(mem.total / (1024**3), 1)} GB")
    click.echo(f"  CUDA GPU         : {'Available (' + cuda_device + ')' if cuda_avail else 'Unavailable (CPU INT8 / AVX2)'}")
    click.echo(f"  ffmpeg CLI       : {'Available' if shutil.which('ffmpeg') else 'Not found'}")
    click.echo(f"  arecord CLI      : {'Available' if shutil.which('arecord') else 'Not found'}")
    click.echo("=" * 64)


# -------------------------------------------------------------------------
# Command Group: server
# -------------------------------------------------------------------------

@cli.group("server")
def server_group():
    """Manage local FastAPI HTTP and WebSocket backend daemon."""
    pass


@server_group.command("start")
@click.option("-p", "--port", type=int, default=None, help="Server port (default: 8000).")
@click.option("-h", "--host", type=str, default=None, help="Host address (default: 127.0.0.1).")
@click.option("-d", "--daemon", is_flag=True, default=False, help="Run server in background daemon mode.")
def server_start(port: Optional[int], host: Optional[str], daemon: bool):
    """Start the local FastAPI server."""
    cfg = get_settings_manager().config
    bind_host = host or cfg.server_host
    bind_port = port or cfg.server_port

    if daemon:
        pid_file = Path(cfg.storage_dir) / "server.pid"
        pid_file.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            sys.executable,
            "-m", "local_voice_studio.server.app",
        ]
        log_file = open(Path(cfg.storage_dir) / "server.log", "a")
        proc = subprocess.Popen(cmd, stdout=log_file, stderr=log_file, start_new_session=True)
        pid_file.write_text(str(proc.pid))
        click.echo(f"Server daemon started with PID {proc.pid} on http://{bind_host}:{bind_port}")
        return

    from local_voice_studio.server.app import start_server
    start_server(host=bind_host, port=bind_port)


@server_group.command("stop")
def server_stop():
    """Stop the running local server daemon."""
    cfg = get_settings_manager().config
    pid_file = Path(cfg.storage_dir) / "server.pid"

    if not pid_file.is_file():
        click.echo("No server PID file found. Server daemon may not be running.")
        return

    try:
        pid = int(pid_file.read_text().strip())
        os.kill(pid, signal.SIGTERM)
        pid_file.unlink(missing_ok=True)
        click.echo(f"Server process (PID {pid}) stopped.")
    except Exception as e:
        click.echo(f"Error stopping server: {e}", err=True)


@server_group.command("status")
def server_status():
    """Check running status of local server."""
    cfg = get_settings_manager().config
    url = f"http://{cfg.server_host}:{cfg.server_port}/api/v1/system/health"

    try:
        import httpx
        resp = httpx.get(url, timeout=2.0)
        if resp.status_code == 200:
            click.echo(f"Server is RUNNING on http://{cfg.server_host}:{cfg.server_port}")
            click.echo(f"Health Response: {resp.json()}")
            return
    except Exception:
        pass

    click.echo(f"Server is NOT responding at http://{cfg.server_host}:{cfg.server_port}")


# -------------------------------------------------------------------------
# Command Group: history
# -------------------------------------------------------------------------

@cli.group("history")
def history_group():
    """Inspect and export SQLite transcription history records."""
    pass


@history_group.command("list")
@click.option("-s", "--search", type=str, default=None, help="Search query filter.")
@click.option("-n", "--limit", type=int, default=20, help="Max records to display.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output records as JSON.")
def history_list(search: Optional[str], limit: int, as_json: bool):
    """List transcription history records."""
    repo = get_history_repository()
    if search:
        records = repo.search_records(search, limit=limit)
    else:
        records = repo.list_records(limit=limit)

    if as_json:
        click.echo(json.dumps([r.to_dict() for r in records], indent=2, ensure_ascii=False))
        return

    if not records:
        click.echo("No transcription history records found.")
        return

    click.echo("=" * 80)
    click.echo(f"{'ID':<38} {'DURATION':<10} {'LANG':<6} {'MODEL':<14} {'FILE'}")
    click.echo("=" * 80)
    for r in records:
        click.echo(f"{r.id:<38} {r.duration:05.1f}s     {r.language:<6} {r.model_name:<14} {r.audio_filename}")
    click.echo("=" * 80)


@history_group.command("export")
@click.argument("record_id")
@click.option("-f", "--format", "export_format", type=click.Choice(["txt", "srt", "vtt", "json"], case_sensitive=False), default="srt", help="Target export format.")
@click.option("-o", "--output", type=click.Path(writable=True), default=None, help="Output destination file path.")
def history_export(record_id: str, export_format: str, output: Optional[str]):
    """Export a past transcript record by ID."""
    repo = get_history_repository()
    try:
        content = repo.export_record(record_id, format=export_format)
        if output:
            p = Path(output).resolve()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            click.echo(f"Exported to {p}")
        else:
            click.echo(content)
    except KeyError:
        click.echo(f"Error: Record ID '{record_id}' not found.", err=True)
        sys.exit(1)


@history_group.command("clear")
def history_clear():
    """Clear all past transcription records."""
    if click.confirm("Clear all transcription history?"):
        repo = get_history_repository()
        count = repo.clear_history()
        click.echo(f"Cleared {count} record(s).")


# -------------------------------------------------------------------------
# Command: benchmark
# -------------------------------------------------------------------------

@cli.command("benchmark")
@click.option("-m", "--model", default="whisper-tiny", help="Model key to benchmark (default: whisper-tiny).")
@click.option("-d", "--duration", type=float, default=5.0, help="Simulated audio duration in seconds.")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output benchmark metrics as JSON.")
def benchmark_cmd(model: str, duration: float, as_json: bool):
    """Run an on-device speech recognition benchmark measuring RTF and throughput."""
    import tempfile

    if not as_json:
        click.echo("=" * 64)
        click.echo(f"  Local Voice Studio - Speech Engine Benchmark [{model}]")
        click.echo("=" * 64)

    # Generate synthetic audio tone in temporary file
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    sample_rate = 16000
    total_samples = int(duration * sample_rate)
    tone = np.sin(2 * np.pi * 440 * np.linspace(0, duration, total_samples)).astype(np.float32) * 0.2
    save_audio(tone, tmp_path, sample_rate=sample_rate, format="wav")

    engine = ModelRegistry.create_engine(model)
    if not engine.is_available() and model != "mock-engine":
        engine = ModelRegistry.create_engine("mock-engine")

    load_start = time.time()
    engine.load(model_key=model)
    load_time = time.time() - load_start

    trans_start = time.time()
    _ = engine.transcribe(tmp_path)
    trans_time = time.time() - trans_start
    engine.unload()

    tmp_path.unlink(missing_ok=True)

    rtf = trans_time / duration if duration > 0 else 0.0

    if as_json:
        metrics = {
            "model": model,
            "audio_duration_seconds": duration,
            "load_time_seconds": round(load_time, 3),
            "inference_time_seconds": round(trans_time, 3),
            "real_time_factor": round(rtf, 3),
            "real_time_multiple": round(1.0 / rtf, 2) if rtf > 0 else 0.0,
        }
        click.echo(json.dumps(metrics, indent=2))
        return

    click.echo(f"  Audio Duration   : {duration:.2f}s")
    click.echo(f"  Model Load Time  : {load_time:.2f}s")
    click.echo(f"  Inference Time   : {trans_time:.2f}s")
    click.echo(f"  Real-Time Factor : {rtf:.3f} (Lower is faster)")
    if rtf > 0:
        click.echo(f"  Throughput Speed : {1.0 / rtf:.1f}x real-time")
    click.echo("=" * 64)


# -------------------------------------------------------------------------
# Command Group: voice-typing & Command: desktop
# -------------------------------------------------------------------------

@cli.group("voice-typing")
def voice_typing_group():
    """System-wide voice typing daemon, IPC toggle, and status controls."""
    pass


@voice_typing_group.command("start")
@click.option("--model", "-m", default=None, help="Transcription model to use for voice typing.")
@click.option("--language", "-l", default=None, help="Default language (ISO code e.g. 'ur', 'en', or 'auto').")
def voice_typing_start(model: Optional[str], language: Optional[str]):
    """Start the background desktop voice typing daemon with system tray and HUD overlay."""
    click.echo("Starting Local Voice Studio Voice Typing Daemon...")
    from local_voice_studio.gui.desktop_daemon import run_desktop_daemon
    from local_voice_studio.voice_typing.service import VoiceTypingService

    vts = VoiceTypingService(model_key=model, language=language)
    run_desktop_daemon(service=vts)


@voice_typing_group.command("toggle")
def voice_typing_toggle():
    """Send toggle signal to the running voice typing daemon to start/stop dictation."""
    from local_voice_studio.voice_typing.ipc import VoiceTypingIPCClient

    client = VoiceTypingIPCClient()
    resp = client.toggle()
    if resp.get("status") == "ok":
        click.echo(f"Voice typing toggled. Daemon state: {resp.get('state', 'unknown')}")
    else:
        click.echo(f"Error: {resp.get('message', 'Failed to toggle voice typing')}", err=True)
        sys.exit(1)


@voice_typing_group.command("stop")
def voice_typing_stop():
    """Send stop signal to the running voice typing daemon."""
    from local_voice_studio.voice_typing.ipc import VoiceTypingIPCClient

    client = VoiceTypingIPCClient()
    resp = client.stop()
    if resp.get("status") == "ok":
        click.echo(f"Voice typing stop requested. Daemon state: {resp.get('state', 'unknown')}")
    else:
        click.echo(f"Error: {resp.get('message', 'Failed to stop voice typing')}", err=True)
        sys.exit(1)


@voice_typing_group.command("status")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output status as JSON.")
def voice_typing_status(as_json: bool):
    """Check running voice typing daemon status, state, model, and language."""
    from local_voice_studio.voice_typing.ipc import VoiceTypingIPCClient

    client = VoiceTypingIPCClient()
    resp = client.status()
    if as_json:
        click.echo(json.dumps(resp, indent=2))
        return

    if resp.get("status") == "ok":
        click.echo("=" * 50)
        click.echo("  Voice Typing Daemon Status")
        click.echo("=" * 50)
        click.echo("  Status   : RUNNING")
        click.echo(f"  State    : {resp.get('state', 'unknown').upper()}")
        click.echo(f"  Model    : {resp.get('model', 'unknown')}")
        click.echo(f"  Language : {resp.get('language', 'auto')}")
        if resp.get("error"):
            click.echo(f"  Error    : {resp.get('error')}")
        click.echo("=" * 50)
    else:
        click.echo(f"Voice Typing Daemon: NOT RUNNING ({resp.get('message', 'offline')})")
        sys.exit(1)


@cli.command("desktop")
@click.option("--model", "-m", default=None, help="Transcription model to use.")
@click.option("--language", "-l", default=None, help="Default language (e.g. 'ur', 'en').")
def desktop_cmd(model: Optional[str], language: Optional[str]):
    """Alias for 'local-voice voice-typing start': run background desktop voice typing."""
    from local_voice_studio.gui.desktop_daemon import run_desktop_daemon
    from local_voice_studio.voice_typing.service import VoiceTypingService

    vts = VoiceTypingService(model_key=model, language=language)
    run_desktop_daemon(service=vts)


def main():
    """Primary entrypoint for local-voice and local-voice-studio CLI."""
    cli()


if __name__ == "__main__":
    main()
