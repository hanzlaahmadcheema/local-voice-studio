/**
 * View 2: Live Recording Studio with 60 FPS Canvas VU Meter & Classic Record-Save-Transcribe Flow
 */
import { API } from "../api.js";

export const RecordView = {
  state: "idle", // idle, recording, paused, stopped
  timerInterval: null,
  elapsedSeconds: 0,
  ws: null,
  animationId: null,

  // Ballistics state
  currentDb: -60.0,
  targetDb: -60.0,
  peakHoldDb: -60.0,
  peakHoldTimer: 0,

  async init(container) {
    this.container = container;
    this.render();
    await this.populateDevices();
    await this.initModelSelector();
    await this.initLanguageSelector();
    this.initCanvasMeter();
    this.connectLiveWS();
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">Live Recording Studio</h1>
          <p class="page-subtitle">Capture microphone audio, save to disk, and transcribe with Whisper.</p>
        </div>
        <div style="display: flex; gap: var(--space-sm); align-items: center; flex-wrap: wrap;">
          <div style="display: flex; align-items: center; gap: 8px; background: var(--bg-surface); padding: 4px 10px; border-radius: var(--radius-md); border: 1px solid var(--border-subtle); font-size: 0.85rem;">
            <span style="color: var(--text-muted); font-weight: 500;">Model:</span>
            <select id="live-model-select" class="form-control" style="padding: 2px 8px; height: 30px; font-size: 0.8rem; width: auto; font-weight: 600;">
              <option value="whisper-tiny">Whisper Tiny</option>
              <option value="whisper-small">Whisper Small</option>
              <option value="whisper-base">Whisper Base</option>
              <option value="whisper-large-v3-turbo" selected>Whisper Large-v3 Turbo</option>
            </select>
          </div>
          <div style="display: flex; align-items: center; gap: 8px; background: var(--bg-surface); padding: 4px 10px; border-radius: var(--radius-md); border: 1px solid var(--border-subtle); font-size: 0.85rem;">
            <span style="color: var(--text-muted); font-weight: 500;">Language:</span>
            <select id="live-lang-select" class="form-control" style="padding: 2px 8px; height: 30px; font-size: 0.8rem; width: auto; font-weight: 600;">
              <option value="auto">Auto-Detect</option>
              <option value="ur">Urdu (اردو)</option>
              <option value="en">English</option>
              <option value="es">Spanish (Español)</option>
              <option value="fr">French (Français)</option>
              <option value="de">German (Deutsch)</option>
              <option value="ar">Arabic (العربية)</option>
            </select>
          </div>
          <div style="display: flex; align-items: center; gap: 8px; background: var(--bg-surface); padding: 4px 10px; border-radius: var(--radius-md); border: 1px solid var(--border-subtle); font-size: 0.85rem;">
            <span style="color: var(--text-muted); font-weight: 500;">Speed:</span>
            <select id="live-decoding-mode" class="form-control" style="padding: 2px 8px; height: 30px; font-size: 0.8rem; width: auto; font-weight: 600;">
              <option value="1" selected>Fast (Beam 1)</option>
              <option value="5">Accurate (Beam 5)</option>
            </select>
          </div>
          <span class="status-pill" id="recording-status-badge">
            <span class="status-indicator" style="background-color: var(--text-muted);"></span>
            IDLE
          </span>
        </div>
      </div>

      <!-- Device Configuration Bar -->
      <div class="card" style="padding: 12px 18px; margin-bottom: var(--space-md);">
        <div style="display: flex; gap: var(--space-md); align-items: center; flex-wrap: wrap;">
          <div style="flex: 1; min-width: 260px;">
            <label class="form-label" style="margin-bottom: 2px;">Microphone Input Device</label>
            <select id="record-device-select" class="form-control">
              <option value="">Loading devices...</option>
            </select>
          </div>
          <div style="width: 140px;">
            <label class="form-label" style="margin-bottom: 2px;">Sampling Rate</label>
            <select id="record-sample-rate" class="form-control">
              <option value="16000" selected>16 kHz (Optimized)</option>
              <option value="44100">44.1 kHz</option>
              <option value="48000">48 kHz</option>
            </select>
          </div>
        </div>
      </div>

      <!-- Main Recording Hero Section -->
      <div class="card recording-hero">
        <div class="timer-display" id="record-timer">00:00:00</div>

        <!-- 60 FPS HTML5 Canvas VU Meter -->
        <div class="vu-meter-container">
          <canvas id="vu-meter-canvas" class="vu-canvas" width="600" height="48"></canvas>
          <div style="display: flex; justify-content: space-between; font-size: 0.75rem; color: var(--text-muted); margin-top: 4px; font-family: var(--font-mono);">
            <span>-60 dBFS</span>
            <span>-24 dBFS</span>
            <span>-12 dBFS</span>
            <span>-6 dBFS</span>
            <span>0 dBFS [CLIP]</span>
          </div>
        </div>

        <!-- Transport Controls -->
        <div class="transport-dock">
          <button class="btn btn-record" id="btn-record-main">
            <svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="12" r="10"/></svg>
            <span id="btn-record-text">Start Recording</span>
          </button>
          <button class="btn btn-secondary" id="btn-pause-main" style="display: none;">
            <svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>
            Pause
          </button>
          <button class="btn btn-secondary" id="btn-stop-main" style="display: none;">
            <svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><rect x="4" y="4" width="16" height="16" rx="2"/></svg>
            Stop & Save
          </button>
          <button class="btn btn-secondary" id="btn-discard-main" style="display: none;">
            <svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            Discard
          </button>
        </div>
      </div>

      <!-- Clean High-Clarity Transcription Output Card -->
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Transcription Output</h2>
            <p style="font-size: 0.8rem; color: var(--text-muted); margin: 0;" id="live-stream-status">Ready to record. Press 'Start Recording' to capture microphone audio.</p>
          </div>
          <span class="badge" id="live-model-badge" style="font-family: var(--font-mono); font-size: 0.75rem;">whisper-large-v3-turbo</span>
        </div>
        <div class="live-transcript-box" id="live-stream-box">
          <p style="color: var(--text-muted); font-style: italic; margin: 0;" id="live-empty-hint">Ready to record. Press 'Start Recording' to capture microphone audio.</p>
        </div>
        <div style="display: flex; gap: var(--space-sm); margin-top: var(--space-md); justify-content: flex-end;">
          <button class="btn btn-secondary" id="btn-open-workspace" style="display: none;">Open in Workspace Editor</button>
        </div>
      </div>
    `;

    // Hook buttons
    document.getElementById("btn-record-main").addEventListener("click", () => this.toggleRecord());
    document.getElementById("btn-pause-main").addEventListener("click", () => this.togglePause());
    document.getElementById("btn-stop-main").addEventListener("click", () => this.stopRecording());
    document.getElementById("btn-discard-main").addEventListener("click", () => this.discardRecording());
    document.getElementById("btn-open-workspace").addEventListener("click", () => {
      window.location.hash = "#editor";
    });
  },

  async populateDevices() {
    try {
      const devices = await API.getSystemDevices();
      const select = document.getElementById("record-device-select");
      if (select) {
        select.innerHTML = devices.map((d) => `
          <option value="${d.id}" ${d.is_default ? "selected" : ""}>
            ${d.name} (${d.max_input_channels} ch)
          </option>
        `).join("");
      }
    } catch (err) {
      console.warn("Device load error:", err);
    }
  },

  async initModelSelector() {
    const select = document.getElementById("live-model-select");
    const badge = document.getElementById("live-model-badge");
    if (!select) return;

    try {
      const res = await API.getRecordStatus();
      const currentModel = res.model || "whisper-large-v3-turbo";
      if (select.querySelector(`option[value="${currentModel}"]`)) {
        select.value = currentModel;
      }
      if (badge) badge.textContent = currentModel;
    } catch (_) {}

    select.addEventListener("change", async (e) => {
      const chosen = e.target.value;
      if (badge) badge.textContent = chosen;
      try {
        await API.setLiveModel(chosen);
      } catch (err) {
        console.warn("Failed to set live model:", err);
      }
    });
  },

  async initLanguageSelector() {
    const langSelect = document.getElementById("live-lang-select");
    if (!langSelect) return;
    try {
      const cfg = await API.getConfig();
      if (cfg && cfg.general && cfg.general.default_language) {
        const defaultLang = cfg.general.default_language;
        if (langSelect.querySelector(`option[value="${defaultLang}"]`)) {
          langSelect.value = defaultLang;
        }
      }
    } catch (_) {}
  },

  connectLiveWS() {
    if (this.ws) {
      try { this.ws.close(); } catch (_) {}
    }
    this.ws = API.connectLiveWS((data) => {
      if (data.event === "audio_level") {
        this.targetDb = data.dbfs;
      }
    });
  },

  initCanvasMeter() {
    const canvas = document.getElementById("vu-meter-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    const draw = () => {
      // 60 FPS animation loop with decay
      const attackCoeff = 0.4;
      const releaseCoeff = 0.08;

      if (this.targetDb > this.currentDb) {
        this.currentDb += (this.targetDb - this.currentDb) * attackCoeff;
      } else {
        this.currentDb += (this.targetDb - this.currentDb) * releaseCoeff;
      }

      // Peak hold logic
      if (this.currentDb > this.peakHoldDb) {
        this.peakHoldDb = this.currentDb;
        this.peakHoldTimer = 90; // ~1.5s at 60fps
      } else {
        if (this.peakHoldTimer > 0) {
          this.peakHoldTimer--;
        } else {
          this.peakHoldDb = Math.max(-60, this.peakHoldDb - 0.4);
        }
      }

      // Render meter bar
      const width = canvas.width;
      const height = canvas.height;
      ctx.clearRect(0, 0, width, height);

      // Background
      ctx.fillStyle = "#121418";
      ctx.fillRect(0, 0, width, height);

      // Convert dBFS (-60 to 0) to 0.0 - 1.0 fraction
      const frac = Math.max(0, Math.min(1, (this.currentDb + 60) / 60));
      const fillWidth = frac * width;

      // Gradient (Green -> Amber -> Red)
      const grad = ctx.createLinearGradient(0, 0, width, 0);
      grad.addColorStop(0.0, "#10B981");
      grad.addColorStop(0.8, "#F59E0B");
      grad.addColorStop(0.95, "#EF4444");
      grad.addColorStop(1.0, "#FF0033");

      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, fillWidth, height);

      // Peak hold marker
      const peakFrac = Math.max(0, Math.min(1, (this.peakHoldDb + 60) / 60));
      const peakX = peakFrac * width;
      ctx.fillStyle = "#FFFFFF";
      ctx.fillRect(Math.max(0, peakX - 2), 0, 3, height);

      this.animationId = requestAnimationFrame(draw);
    };

    if (this.animationId) cancelAnimationFrame(this.animationId);
    this.animationId = requestAnimationFrame(draw);
  },

  async toggleRecord() {
    if (this.state === "idle" || this.state === "stopped") {
      try {
        const deviceSelect = document.getElementById("record-device-select");
        const srSelect = document.getElementById("record-sample-rate");
        const modelSelect = document.getElementById("live-model-select");
        const deviceVal = deviceSelect ? deviceSelect.value : null;
        const srVal = srSelect ? parseInt(srSelect.value, 10) : 16000;
        const modelVal = modelSelect ? modelSelect.value : undefined;

        const streamBox = document.getElementById("live-stream-box");
        if (streamBox) {
          streamBox.innerHTML = `<p style="color: var(--text-muted); font-style: italic; margin: 0;">Recording in progress... Speak clearly into your microphone.</p>`;
        }
        const statusText = document.getElementById("live-stream-status");
        if (statusText) {
          statusText.textContent = "Recording in progress... Speak clearly into your microphone.";
        }
        const openBtn = document.getElementById("btn-open-workspace");
        if (openBtn) openBtn.style.display = "none";

        await API.startRecording({
          device: deviceVal || undefined,
          sample_rate: srVal,
          model: modelVal,
        });

        this.state = "recording";
        this.elapsedSeconds = 0;
        this.updateUiState();
        this.startTimer();
      } catch (err) {
        alert("Failed to start recording: " + err.message);
      }
    }
  },

  async togglePause() {
    try {
      if (this.state === "recording") {
        await API.pauseRecording();
        this.state = "paused";
        this.stopTimer();
      } else if (this.state === "paused") {
        await API.resumeRecording();
        this.state = "recording";
        this.startTimer();
      }
      this.updateUiState();
    } catch (err) {
      alert("Pause/resume error: " + err.message);
    }
  },

  async stopRecording() {
    try {
      this.stopTimer();
      const res = await API.stopRecording({ format: "wav" });
      this.state = "stopped";
      this.updateUiState();

      const modelSelect = document.getElementById("live-model-select");
      const selectedModel = (modelSelect ? modelSelect.value : "") || res.model || "whisper-large-v3-turbo";

      const streamBox = document.getElementById("live-stream-box");
      const statusText = document.getElementById("live-stream-status");

      if (statusText) {
        statusText.textContent = `Transcribing recorded audio with Whisper (${selectedModel})...`;
      }

      if (streamBox) {
        streamBox.innerHTML = `
          <div style="color: var(--status-success); font-weight: 600; margin-bottom: 8px;">
            ✓ Audio saved successfully: ${escapeHtml(res.filename || "recording.wav")} (${res.duration_seconds || this.elapsedSeconds}s)
          </div>
          <div style="color: var(--text-muted); font-size: 0.85rem; margin-bottom: 12px; font-family: var(--font-mono);">
            Path: ${escapeHtml(res.output_path || "")}
          </div>
          <div style="display: flex; align-items: center; gap: 8px; color: var(--text-secondary);">
            <span class="spinner" style="width: 16px; height: 16px; border: 2px solid var(--border-subtle); border-top-color: var(--accent); border-radius: 50%; animation: spin 1s linear infinite;"></span>
            Transcribing with Whisper (${escapeHtml(selectedModel)})...
          </div>
        `;
      }

      if (res.output_path) {
        await this.transcribeSavedFile(res.output_path);
      }
    } catch (err) {
      alert("Failed to stop recording: " + err.message);
    }
  },

  async transcribeSavedFile(audioPath) {
    const statusText = document.getElementById("live-stream-status");
    const modelSelect = document.getElementById("live-model-select");
    const selectedModel = (modelSelect ? modelSelect.value : "") || "whisper-large-v3-turbo";
    const langSelect = document.getElementById("live-lang-select");
    const selectedLang = langSelect ? (langSelect.value === "auto" ? null : langSelect.value) : null;
    const beamSelect = document.getElementById("live-decoding-mode");
    const selectedBeam = beamSelect ? parseInt(beamSelect.value, 10) : 1;

    if (statusText) {
      statusText.textContent = `Transcribing recorded audio with Whisper (${selectedModel}, Beam ${selectedBeam})...`;
    }

    try {
      const payload = {
        audio_path: audioPath,
        model: selectedModel,
        async_job: false,
        beam_size: selectedBeam,
      };
      if (selectedLang) {
        payload.language = selectedLang;
      }

      const result = await API.transcribePath(payload);

      const streamBox = document.getElementById("live-stream-box");
      const isUrdu = result.language === "ur";
      if (streamBox) {
        streamBox.innerHTML = `
          <div style="color: var(--status-success); font-weight: 600; margin-bottom: 8px;">
            ✓ Transcription Complete [${(result.language || "en").toUpperCase()}]
          </div>
          <div class="${isUrdu ? "urdu-text" : ""}" style="background-color: var(--bg-surface); padding: 12px; border-radius: var(--radius-md); border: 1px solid var(--border-subtle); white-space: pre-wrap; line-height: 1.6;">
            ${escapeHtml(result.text || "")}
          </div>
        `;
      }

      if (window.setActiveTranscript && result) {
        window.setActiveTranscript(result);
      }
      const openBtn = document.getElementById("btn-open-workspace");
      if (openBtn) {
        openBtn.style.display = "inline-flex";
      }
      if (statusText) {
        statusText.textContent = `Transcription complete [${(result.language || "en").toUpperCase()}] (${result.duration || 0}s audio)`;
      }
      return result;
    } catch (err) {
      console.warn("Auto-transcribe error:", err);
      if (statusText) {
        statusText.textContent = "Transcription error: " + err.message;
      }
      const streamBox = document.getElementById("live-stream-box");
      if (streamBox) {
        streamBox.innerHTML += `
          <div style="color: var(--status-error); margin-top: 8px;">
            Transcription failed: ${escapeHtml(err.message)}
          </div>
        `;
      }
      return null;
    }
  },

  discardRecording() {
    if (confirm("Discard current recording session?")) {
      this.stopTimer();
      API.stopRecording().catch(() => {});
      this.state = "idle";
      this.elapsedSeconds = 0;
      const timerEl = document.getElementById("record-timer");
      if (timerEl) timerEl.textContent = "00:00:00";
      const streamBox = document.getElementById("live-stream-box");
      if (streamBox) {
        streamBox.innerHTML = `<p style="color: var(--text-muted); font-style: italic; margin: 0;" id="live-empty-hint">Ready to record. Press 'Start Recording' to capture microphone audio.</p>`;
      }
      const openBtn = document.getElementById("btn-open-workspace");
      if (openBtn) openBtn.style.display = "none";
      const statusText = document.getElementById("live-stream-status");
      if (statusText) statusText.textContent = "Ready to record. Press 'Start Recording' to capture microphone audio.";
      this.updateUiState();
    }
  },

  startTimer() {
    this.stopTimer();
    this.timerInterval = setInterval(() => {
      this.elapsedSeconds++;
      const hrs = Math.floor(this.elapsedSeconds / 3600);
      const mins = Math.floor((this.elapsedSeconds % 3600) / 60);
      const secs = this.elapsedSeconds % 60;
      const fmt = `${hrs.toString().padStart(2, "0")}:${mins.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
      const timerEl = document.getElementById("record-timer");
      if (timerEl) timerEl.textContent = fmt;
    }, 1000);
  },

  stopTimer() {
    if (this.timerInterval) {
      clearInterval(this.timerInterval);
      this.timerInterval = null;
    }
  },

  updateUiState() {
    const btnRecord = document.getElementById("btn-record-main");
    const btnPause = document.getElementById("btn-pause-main");
    const btnStop = document.getElementById("btn-stop-main");
    const btnDiscard = document.getElementById("btn-discard-main");
    const badge = document.getElementById("recording-status-badge");

    if (!btnRecord) return;

    if (this.state === "recording") {
      btnRecord.style.display = "none";
      btnPause.style.display = "inline-flex";
      btnStop.style.display = "inline-flex";
      btnDiscard.style.display = "inline-flex";
      badge.innerHTML = `<span class="status-indicator pulse" style="background-color: var(--rec-red);"></span> RECORDING`;
    } else if (this.state === "paused") {
      btnRecord.style.display = "none";
      btnPause.style.display = "inline-flex";
      btnPause.innerHTML = `Resume`;
      btnStop.style.display = "inline-flex";
      btnDiscard.style.display = "inline-flex";
      badge.innerHTML = `<span class="status-indicator" style="background-color: var(--status-warning);"></span> PAUSED`;
    } else {
      btnRecord.style.display = "inline-flex";
      document.getElementById("btn-record-text").textContent = "Start Recording";
      btnPause.style.display = "none";
      btnStop.style.display = "none";
      btnDiscard.style.display = "none";
      badge.innerHTML = `<span class="status-indicator" style="background-color: var(--text-muted);"></span> IDLE`;
    }
  },

  destroy() {
    this.stopTimer();
    if (this.animationId) cancelAnimationFrame(this.animationId);
    if (this.ws) {
      try { this.ws.close(); } catch (_) {}
      this.ws = null;
    }
  },
};

function escapeHtml(str) {
  if (!str) return "";
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
