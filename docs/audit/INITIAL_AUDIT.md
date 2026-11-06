# Initial Security, Privacy, Licensing, and Compliance Audit
**Project:** Local Voice Studio  
**Auditor:** Auditor (`agent-155a4006-d652-4bed-813f-862abcd83fb7`)  
**Audit Date:** 2026-11-06  
**Target Codebase:** `local-voice-studio v0.1.0` (`/home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio`)  
**Status:** Audit Complete — Findings Documented with Remediation Guidance  

---

## Executive Summary

An independent security, privacy, license compliance, and architectural reliability audit was conducted on **Local Voice Studio** based on the kickoff brief, [`docs/PRODUCT_SPEC.md`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/docs/PRODUCT_SPEC.md), [`docs/ARCHITECTURE.md`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/docs/ARCHITECTURE.md), [`docs/research/MODEL_RESEARCH.md`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/docs/research/MODEL_RESEARCH.md), and the active v0.1.0 Python core implementation.

Local Voice Studio's primary architectural value proposition is **strict local-first execution with zero cloud leakage, zero telemetry, and complete air-gapped data sovereignty**. Overall, the foundational core engine exhibits high code quality, clean modular abstractions, thread-safe state machine design, and solid test coverage (22/22 unit tests passing).

However, this audit identified **critical licensing and security posture risks** that must be addressed before beta or general availability (GA) release:
1. **License Contagion Risk (Critical):** `PyQt6` (GPLv3) conflicts with the project's declared `MIT` license in [`pyproject.toml`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/pyproject.toml). Migrating to `PySide6` (LGPLv3) is required to legally preserve MIT licensing for the core repository.
2. **Path Traversal Vulnerability (High):** Unsanitized user inputs in filename prefix/extension generation can escape target directories.
3. **Air-Gap Verification & Model Cache Leaks (Medium):** Default model initialization via `faster-whisper` lacks explicit `local_files_only=True` enforcement, risking outbound network attempts or offline timeouts.
4. **Predictable Temporary File Symlink Race (Medium):** Insecure temp file generation (`.tmp.wav`) during audio conversions.
5. **Memory Exhaustion Denial of Service (Medium):** Unbounded in-memory audio chunk accumulation during extended recording sessions without disk spooling.

---

## Audit Findings Matrix

| Finding ID | Severity | Category | Title | Affected File / Component | Status |
| :--- | :---: | :---: | :--- | :--- | :---: |
| **AUD-001** | **CRITICAL** | Licensing | Copyleft license clash between PyQt6 (GPLv3) and repository MIT license | `pyproject.toml`, `docs/ARCHITECTURE.md` | Action Required |
| **AUD-002** | **HIGH** | Security | Path traversal vulnerability in filename generation & export paths | `src/local_voice_studio/core/converter.py` | Action Required |
| **AUD-003** | **MEDIUM** | Privacy/Air-Gap | HuggingFace Hub network check in offline environments | `src/local_voice_studio/models/whisper_engine.py` | Action Required |
| **AUD-004** | **MEDIUM** | Security | Predictable temporary file naming vulnerable to symlink race condition | `src/local_voice_studio/core/converter.py` | Action Required |
| **AUD-005** | **MEDIUM** | Reliability/DoS | Unbounded memory accumulation during extended recording sessions | `src/local_voice_studio/core/recorder.py` | Action Required |
| **AUD-006** | **LOW** | Security/Privacy| Audio buffer and transcript data retained in memory without secure zeroization | `src/local_voice_studio/core/recorder.py` | Recommended |
| **AUD-007** | **LOW** | Robustness | Subprocess argument injection vulnerability via device selector | `src/local_voice_studio/core/recorder.py` | Recommended |

---

## 1. Local Data Handling & Privacy Guarantees

### 1.1 Air-Gapped Operation & Network Isolation
The primary privacy mandate of Local Voice Studio is that **all recorded voice audio, acoustic features, and transcribed text must remain 100% on the local workstation**.

```mermaid
flowchart LR
    Mic[Microphone Hardware] -->|Native ALSA/Pulse| Rec[AudioRecorder Ring Buffer]
    Rec -->|In-Memory PCM| Core[StudioCore]
    Core -->|Direct Memory / Temp| Engine[Local Model Adapter]
    Engine -->|CTranslate2 / ONNX| ModelCache[(Local Model Cache ~/.cache)]
    Engine -->|Tokens & Timestamps| Exporter[TranscriptExporter]
    Exporter -->|UTF-8 Local Disk| Disk[(Local Disk: TXT, SRT, VTT, JSON)]
    
    NetCheck[Remote Internet / Cloud APIs] -.->|BLOCKED & ISOLATED| Core
    style NetCheck fill:#ffcccc,stroke:#ff0000,stroke-width:2px,stroke-dasharray: 5 5
```

#### Verification Results:
- **Telemetry & Analytics Packages:** Clean. Scanned `pyproject.toml`, `requirements.txt`, and codebase for `requests`, `urllib`, `sentry`, `posthog`, `mixpanel`, `telemetry`, or custom phone-home beacons. **Zero telemetry libraries are present.**
- **Audio Capture Data Path:** Audio samples are captured via `sounddevice` (PortAudio C-bindings) or local OS CLI pipes (`ffmpeg`, `arecord`). Audio is held in RAM (`List[np.ndarray]`) and never piped to remote sockets.
- **Exported Transcripts:** Written directly to user-specified local filesystem paths with UTF-8 encoding. No cloud syncing or external socket endpoints exist.

#### Identified Gap: AUD-003 (Hugging Face Hub Online Ping)
- **Vulnerability:** In [`whisper_engine.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/models/whisper_engine.py#L77-L83), `WhisperModel` is instantiated using:
  ```python
  self._model = WhisperModel(
      model_name_or_path,
      device=self.device,
      compute_type=self.compute_type,
      cpu_threads=cpu_threads,
      download_root=os.path.expanduser("~/.cache/local_voice_studio/models"),
  )
  ```
- **Risk:** Under default `faster-whisper` and `huggingface_hub` behavior, passing a model repository identifier (e.g., `deepdml/faster-whisper-large-v3-turbo-ct2`) attempts an HTTP `HEAD` request to `huggingface.co` to query the latest commit hash on every initialization.
  - In a true air-gapped system (network interface disabled or behind a firewall), this triggers connection retries, causing up to a 60-second blocking timeout or an unhandled connection exception.
  - In a privacy-sensitive environment, sending repo queries reveals usage metadata and timestamps to external CDNs.
- **Remediation:** 
  1. Check if the model directory already exists in `~/.cache/local_voice_studio/models/`.
  2. If the model directory is populated, pass `local_files_only=True` to `WhisperModel()`.
  3. Expose an explicit `--offline` / `offline_mode=True` configuration flag.

---

## 2. License Compatibility Matrix & Recommendations

### 2.1 Complete Dependency & Model Licensing Matrix

| Component | Upstream Maintainer | Upstream License | Distribution Type | Compatibility with MIT Repo | Compliance Notes & Requirements |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **local-voice-studio** | Project Contributors | **MIT License** | Source Code & Wheels | — | Target project license |
| **numpy** | NumPy Developers | **BSD-3-Clause** | Dynamically linked | **COMPATIBLE** | Retain copyright notice in LICENSE-3RD-PARTY |
| **soundfile** | Bastian Bechtold | **BSD-3-Clause** | Python library | **COMPATIBLE** | Wraps `libsndfile` via CFFI |
| **libsndfile** | Erik de Castro Lopo | **LGPL-2.1+** | Dynamic C library (`.so`) | **COMPATIBLE** | Dynamically loaded; allows proprietary & MIT linking |
| **pydantic** | Samuel Colvin / Pydantic | **MIT License** | Python library | **COMPATIBLE** | Retain MIT notice |
| **sounddevice** | Matthias Geier | **MIT License** | Python library | **COMPATIBLE** | Wraps PortAudio |
| **PortAudio** | PortAudio Community | **MIT-like** | Dynamic C library | **COMPATIBLE** | Retain copyright notice |
| **PyQt6** | Riverbank Computing | **GPL v3.0** *(or Commercial)* | GUI Framework | **INCOMPATIBLE** | **CRITICAL:** Strong copyleft virally forces entire app to GPLv3 |
| **PySide6 (Alternative)**| The Qt Company | **LGPL v3.0** | GUI Framework | **COMPATIBLE** | Allows MIT host application via dynamic linking |
| **faster-whisper** | SYSTRAN | **MIT License** | Inference Engine | **COMPATIBLE** | Retain MIT notice |
| **CTranslate2** | OpenNMT / SYSTRAN | **MIT License** | C++ Tensor Engine | **COMPATIBLE** | Retain MIT notice |
| **onnxruntime** | Microsoft | **MIT License** | Inference Engine | **COMPATIBLE** | Retain MIT notice |
| **Silero VAD** | Silero Team | **MIT License** | VAD Weights & Code | **COMPATIBLE** | Bundled in faster-whisper |
| **ffmpeg (system CLI)**| FFmpeg Developers | **LGPL 2.1+ / GPL 2.0+**| External Process | **COMPATIBLE** | Process-level invocation (`subprocess`) isolates licensing |
| **arecord (alsa-utils)**| ALSA Project | **GPL 2.0** | External Process | **COMPATIBLE** | Subprocess execution isolates licensing |
| **Whisper Checkpoints**| OpenAI | **MIT License** | Model Weights | **COMPATIBLE** | Commercial & personal use permitted |
| **Parakeet Checkpoints**| NVIDIA Corporation | **CC-BY-4.0** | Model Weights | **COMPATIBLE** | **Must provide attribution to NVIDIA** in GUI "About" & docs |

### 2.2 Detailed Analysis: AUD-001 (PyQt6 License Contagion)
- **The Issue:** In [`pyproject.toml`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/pyproject.toml#L11), the project defines `license = {text = "MIT"}`. However, line 53 declares:
  ```toml
  [project.optional-dependencies]
  gui = [
      "PyQt6>=6.5.0",
  ]
  ```
  Riverbank Computing licenses PyQt6 exclusively under the **GNU General Public License v3.0** (unless an expensive proprietary commercial license is purchased). Under Section 5 of the GPLv3, any work that imports and links with PyQt6 becomes a derived work and must be licensed as a whole under the terms of GPLv3. Distributing an MIT-licensed application that depends on PyQt6 without accepting GPLv3 creates immediate copyright non-compliance.
- **Recommended Solution:**
  1. **Adopt `PySide6` as the standard GUI dependency:** PySide6 is the official Qt for Python library maintained directly by The Qt Company. It is licensed under **LGPLv3**. Under LGPLv3, an application dynamically linking to PySide6 can remain under the permissive **MIT License**, provided users can replace the LGPL library.
  2. **Implement Qt Abstraction:** Use `qtpy` or an internal abstraction shim (`from local_voice_studio.gui.qt import QtCore, QtWidgets`) that tries `PySide6` first and falls back to `PyQt6` if already present in the user's environment.
  3. **Update pyproject.toml:**
     ```toml
     [project.optional-dependencies]
     gui = [
         "PySide6>=6.5.0",
     ]
     ```

### 2.3 Recommended Repository License
- **Selected Project License:** **MIT License** (or Apache 2.0).
- **Attribution Document:** A top-level `LICENSES/` directory or `LICENSE-3RD-PARTY.md` must be included in distribution packages to satisfy the attribution requirements of:
  - NVIDIA Corporation for Parakeet models (CC-BY-4.0).
  - OpenAI for Whisper models (MIT).
  - SYSTRAN / OpenNMT for Faster-Whisper / CTranslate2 (MIT).
  - Libsndfile authors (LGPL-2.1).

---

## 3. Security Posture & Vulnerability Analysis

### 3.1 AUD-002: Path Traversal Vulnerability (Severity: HIGH)
- **CWE:** CWE-22 (Improper Limitation of a Pathname to a Restricted Directory / "Path Traversal")
- **Location:** [`src/local_voice_studio/core/converter.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/core/converter.py#L274-L287)
- **Vulnerable Code:**
  ```python
  def generate_recording_filename(
      prefix: str = "recording",
      ext: str = "wav",
      directory: Optional[Union[str, Path]] = None,
  ) -> Path:
      timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
      clean_ext = ext.lower().lstrip(".")
      filename = f"{prefix}_{timestamp}.{clean_ext}"
      if directory:
          dir_path = Path(directory).resolve()
          dir_path.mkdir(parents=True, exist_ok=True)
          return dir_path / filename
      return Path(filename)
  ```
- **Reproduction Proof of Concept:**
  ```python
  from pathlib import Path
  dir_path = Path("/home/user/recordings")
  prefix = "../../../../etc/cron.d/malicious"
  timestamp = "20261106_150000"
  target = dir_path / f"{prefix}_{timestamp}.wav"
  print(target.resolve())
  # Output: /etc/cron.d/malicious_20261106_150000.wav
  ```
  If a user or external caller provides a custom filename prefix containing path traversal sequences (`../`), `dir_path / filename` resolves completely outside `directory`. When passed to `save_audio()`, this allows arbitrary file write or overwrite.
- **Remediation:**
  Sanitize the prefix and extension by extracting only the base name and rejecting path separators:
  ```python
  import re

  clean_prefix = re.sub(r'[^a-zA-Z0-9_\-]', '_', Path(prefix).name)
  clean_ext = re.sub(r'[^a-zA-Z0-9]', '', ext.lower().lstrip("."))
  filename = f"{clean_prefix}_{timestamp}.{clean_ext}"
  final_path = (dir_path / filename).resolve()
  if not final_path.is_relative_to(dir_path):
      raise ValueError("Path traversal detected in generated recording path")
  ```

---

### 3.2 AUD-004: Insecure Temporary File Handling (Severity: MEDIUM)
- **CWE:** CWE-377 (Insecure Temporary File), CWE-59 (Improper Link Resolution Before File Access / "Symlink Race")
- **Location:** [`src/local_voice_studio/core/converter.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/core/converter.py#L174-L188)
- **Vulnerable Code:**
  ```python
  # In save_audio():
  temp_wav = out.with_suffix(".tmp.wav")
  try:
      sf.write(str(temp_wav), data, sample_rate, subtype="PCM_16", format="WAV")
      convert_audio(input_path=temp_wav, output_path=out, ...)
  finally:
      if temp_wav.exists():
          temp_wav.unlink(missing_ok=True)
  ```
- **Analysis:**
  If `out` is directed to a shared directory (such as `/tmp`, `/var/tmp`, or a shared project folder), the filename `<out>.tmp.wav` is completely deterministic and predictable. A local attacker can create a symbolic link at that location pointing to a privileged file before the recording is saved. When `sf.write` runs, it will follow the symlink and overwrite the target file with audio PCM data.
- **Remediation:**
  Use Python’s secure `tempfile.NamedTemporaryFile` in the same filesystem directory:
  ```python
  import tempfile

  with tempfile.NamedTemporaryFile(
      suffix=".wav",
      prefix=f".{out.stem}_tmp_",
      dir=out.parent,
      delete=False
  ) as tmp:
      temp_wav = Path(tmp.name)
  ```

---

### 3.3 AUD-005: Unbounded In-Memory Buffer & Crash Safety (Severity: MEDIUM)
- **CWE:** CWE-400 (Uncontrolled Resource Consumption / Out-of-Memory DoS)
- **Location:** [`src/local_voice_studio/core/recorder.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/core/recorder.py#L676-L680)
- **Vulnerable Code:**
  ```python
  # In _capture_worker_loop():
  if current_state == RecorderState.RECORDING:
      with self._lock:
          self._recorded_chunks.append(chunk)
          self._total_frames += len(chunk)
  ```
- **Analysis:**
  The `_recorded_chunks` list accumulates 32-bit floating point numpy arrays continuously without any upper memory ceiling.
  - 1 hour of mono recording at 16,000 Hz = `16,000 * 4 bytes * 3,600s = ~230 MB RAM`.
  - 1 hour of stereo recording at 48,000 Hz = `48,000 * 2 channels * 4 bytes * 3,600s = ~1.38 GB RAM`.
  - If a user inadvertently leaves the recording active or pauses indefinitely without stopping, memory consumption escalates until the OS kernel triggers the Out-of-Memory (OOM) killer, terminating the entire application and permanently destroying all unwritten audio in RAM.
- **Remediation:**
  1. Add a configurable `max_recording_duration_seconds` (default: 4 hours).
  2. Implement a hybrid memory-to-disk spooling mechanism: when `_recorded_chunks` exceeds a designated memory threshold (e.g., 250 MB), automatically flush contiguous frames to an encrypted/restricted temporary scratch WAV file on disk.
  3. Ensure a `SIGINT` / `SIGTERM` signal handler triggers an automatic emergency flush of active buffers to `~/.cache/local_voice_studio/recovery/` before process exit.

---

### 3.4 AUD-006: In-Memory Data Residuals & Zeroization (Severity: LOW)
- **CWE:** CWE-226 (Sensitive Information in Resource Not Removed Before Reuse)
- **Location:** [`src/local_voice_studio/core/recorder.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/core/recorder.py#L584-L590)
- **Analysis:**
  Audio recordings often contain confidential data (dictated passwords, private meetings, legal records, medical consults). When `recorder.reset()` is called:
  ```python
  def _reset_internal_buffers(self) -> None:
      self._recorded_chunks.clear()
  ```
  Calling `.clear()` drops Python references, but does not overwrite the physical memory pages. Memory contents remain resident in unallocated heap pools until overwritten by subsequent allocations, where they can be inspected via memory dumps (`gcore`, `/proc/<pid>/mem`).
- **Remediation:**
  Provide an explicit `secure_wipe()` method that overwrites the numpy buffer arrays with zeros before clearing references:
  ```python
  def secure_wipe(self) -> None:
      with self._lock:
          for chunk in self._recorded_chunks:
              chunk.fill(0.0)
          self._recorded_chunks.clear()
          self._total_frames = 0
  ```

---

### 3.5 AUD-007: Subprocess Argument Boundary Hygiene (Severity: LOW)
- **CWE:** CWE-88 (Improper Neutralization of Argument Delimiters in a Command)
- **Location:** [`src/local_voice_studio/core/recorder.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/core/recorder.py#L160-L171) & [`converter.py`](file:///home/hanzlaahmad/OpenBot/Shared/Projects/local-voice-studio/src/local_voice_studio/core/converter.py#L219-L240)
- **Analysis:**
  Commands are properly passed as lists (`shell=False`), which protects against classic shell metacharacter injection (`|`, `;`, `&&`). However, if an end-user specifies a custom audio capture device starting with a hyphen (e.g., `--filter:a` or `-i`), ffmpeg or arecord may misinterpret the device name as an option flag.
- **Remediation:**
  In `FfmpegCaptureBackend` and `ArecordCaptureBackend`, sanitize the `device` string to ensure it contains only valid device tokens (`hw:\d+,\d+`, `pulse`, `default`, or alphanumeric names), and separate arguments using `--` where supported.

---

## 4. Release Checklist & QA Readiness Criteria

To ensure production stability, security, and compliance, the following gate criteria must be satisfied prior to tagging **v0.1.0-beta** and **v1.0.0-GA**.

```mermaid
flowchart TD
    G1[Gate 1: License & IP Compliance] --> G2[Gate 2: Security & Static Analysis]
    G2 --> G3[Gate 3: Air-Gap & Privacy Verification]
    G3 --> G4[Gate 4: Functional & Multilingual Accuracy]
    G4 --> G5[Gate 5: Performance & Resource Budgets]
    G5 --> Release[Ready for Release Tag]
```

### Gate 1: Licensing & Intellectual Property Compliance
- [ ] **PyQt6 / PySide6 Resolution:** PySide6 (LGPLv3) is designated as the primary GUI dependency in `pyproject.toml`, resolving AUD-001.
- [ ] **License Attribution File:** `LICENSE-3RD-PARTY.md` is populated in repo root, documenting OpenAI (MIT), SYSTRAN (MIT), Microsoft (MIT), and NVIDIA (CC-BY-4.0).
- [ ] **About Dialog Attributions:** GUI "About" screen renders appropriate attribution links for all bundled/downloaded models.

### Gate 2: Security & Static Analysis
- [ ] **Path Sanitization Verification:** AUD-002 resolved and covered by automated unit tests attempting path traversal injection.
- [ ] **Secure Temp Files:** AUD-004 resolved using `tempfile.NamedTemporaryFile` with restricted file permissions (`0600`).
- [ ] **Memory Ceiling / Crash Recovery:** AUD-005 implemented with configurable recording limit and crash checkpointing.
- [ ] **Static Security Scan:** `ruff check src tests` passes with 0 errors. `bandit -r src` reports 0 High/Medium severity issues.
- [ ] **Subprocess Isolation:** All subprocess executions enforce `shell=False` and strict argument whitelisting.

### Gate 3: Air-Gap & Privacy Verification
- [ ] **Network Isolation Testing:** Test execution inside a container or namespace with disabled networking (`unshare -n`):
  - Model loading functions without timeout when weights are cached.
  - Recording, audio conversion, transcription, and transcript export execute 100% offline.
- [ ] **Zero Network Leak Verification:** Run full CLI workflow under `tcpdump` / `strace` to confirm 0 DNS queries and 0 outbound TCP/UDP socket connections.
- [ ] **Zero Telemetry Guarantee:** Affirm no analytics endpoints, crash-reporters, or update pingers exist in the distributed package.

### Gate 4: Functional & Multilingual Validation
- [ ] **Core Recording State Machine:** 100% pass rate across `IDLE` -> `RECORDING` <-> `PAUSED` -> `STOPPED` state transitions without timestamp drift.
- [ ] **Audio Format Parity:** Conversion between WAV, MP3, FLAC, and OGG/Opus verified bit-accurate and playable.
- [ ] **Urdu Language Integrity:**
  - Whisper large-v3 turbo produces correct right-to-left (RTL) Perso-Arabic text output (`utf-8`).
  - No character corruption or byte order mark (BOM) stripping issues in TXT, SRT, VTT, and JSON exports.
- [ ] **Subtitle Timecode Precision:** Millisecond timecodes in `.srt` (comma separated) and `.vtt` (period separated) verified against video player standards.
- [ ] **Test Coverage:** Automated unit and integration test coverage >= 85% across all core modules.

### Gate 5: Hardware Resource & Performance Budgets
- [ ] **RAM Consumption (CPU):** Peak memory <= 2.0 GB during active `whisper-large-v3-turbo` transcription in INT8 mode on a 16 GB Linux host.
- [ ] **VRAM Consumption (CUDA):** Peak VRAM <= 2.5 GB in FP16 mode.
- [ ] **Throughput Benchmark (RTF):** Real-Time Factor <= 0.70 on baseline AMD Ryzen 5 PRO 5650U (6C/12T) for Whisper Turbo; RTF <= 0.25 for Parakeet CTC English.
- [ ] **GUI Responsiveness:** RMS level meter maintains >= 30 FPS update rate with <= 5% CPU overhead during active recording.

---

## 5. Actionable Recommendations for Development Team

1. **For Engineer (`agent-83113a2c-0243-469e-8242-ed86c887356c`):**
   - Apply path sanitization patch to `converter.py` for `generate_recording_filename()` and `save_audio()`.
   - Update `whisper_engine.py` to add `local_files_only=True` when cached weights exist or when offline mode is requested.
   - Refactor `save_audio()` to use `tempfile.NamedTemporaryFile` instead of predictable `.tmp.wav`.
   - Add a maximum recording time ceiling or rolling buffer flush in `recorder.py`.
2. **For UI/UX Design Specialist (`agent-71f645ad-ba24-419e-bdff-ee05809a4b0e`):**
   - Ensure the GUI implementation utilizes `PySide6` imports instead of `PyQt6` to protect project MIT licensing.
   - Include an "About & Legal" dialog displaying the required CC-BY-4.0 notice for NVIDIA Parakeet and MIT notices for OpenAI Whisper.
   - Display clear offline indicators showing that the application is operating air-gapped.
3. **For Browser QA Tester (`agent-49ce8d12-b37c-450c-bd4c-7fb6a9c0c8d1`):**
   - Incorporate the Gate 3 Air-Gap verification test and Gate 2 path traversal tests into `docs/qa/TEST_PLAN.md`.
   - Verify that all subtitle exports render cleanly without Unicode decoding errors in media players.

---
*Report compiled independently by Auditor (`agent-155a4006-d652-4bed-813f-862abcd83fb7`).*
