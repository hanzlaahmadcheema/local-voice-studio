/**
 * View 2: Live Recording Studio with 60 FPS Canvas VU Meter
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
    this.initCanvasMeter();
    this.connectLiveWS();
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">Live Recording Studio</h1>
          <p class="page-subtitle">Real-time local microphone capture with calibrated 60 FPS audio ballistics.</p>
        </div>
        <div>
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

      <!-- Real-Time Streaming Transcript Output -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Live Transcript Preview</h2>
          <span style="font-size: 0.8rem; color: var(--text-muted);" id="live-stream-status">Waiting for audio capture...</span>
        </div>
        <div class="live-transcript-box" id="live-stream-box">
          <p style="color: var(--text-muted); font-style: italic;">Microphone capture will stream live transcription tokens here in real-time...</p>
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
      select.innerHTML = devices.map((d) => `
        <option value="${d.id}" ${d.is_default ? "selected" : ""}>
          ${d.name} (${d.max_input_channels} ch)
        </option>
      `).join("");
    } catch (err) {
      console.warn("Device load error:", err);
    }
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
        const deviceVal = deviceSelect ? deviceSelect.value : null;
        const srVal = srSelect ? parseInt(srSelect.value, 10) : 16000;

        await API.startRecording({
          device: deviceVal || undefined,
          sample_rate: srVal,
        });

        this.state = "recording";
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

      // Show in preview
      const streamBox = document.getElementById("live-stream-box");
      streamBox.innerHTML = `
        <div style="color: var(--status-success); font-weight: 600; margin-bottom: 8px;">
          ✓ Audio saved successfully: ${res.filename} (${res.duration_seconds}s)
        </div>
        <p style="color: var(--text-secondary); font-size: 0.85rem;">Saved to: <code>${res.output_path}</code></p>
      `;
      document.getElementById("btn-open-workspace").style.display = "inline-flex";

      // Trigger automatic transcription
      this.transcribeSavedFile(res.output_path);
    } catch (err) {
      alert("Failed to stop recording: " + err.message);
    }
  },

  async transcribeSavedFile(audioPath) {
    const statusText = document.getElementById("live-stream-status");
    if (statusText) statusText.textContent = "Transcribing recorded audio...";

    try {
      const result = await API.transcribePath({
        audio_path: audioPath,
        async_job: false,
      });

      const streamBox = document.getElementById("live-stream-box");
      const isUrdu = result.language === "ur";
      streamBox.innerHTML = `
        <div style="color: var(--status-success); font-weight: 600; margin-bottom: 8px;">
          ✓ Transcription Complete [${result.language.toUpperCase()}]
        </div>
        <div class="${isUrdu ? "urdu-text" : ""}" style="background-color: var(--bg-surface); padding: 12px; border-radius: var(--radius-md); border: 1px solid var(--border-subtle);">
          ${escapeHtml(result.text)}
        </div>
      `;

      if (window.setActiveTranscript) {
        window.setActiveTranscript(result);
      }
    } catch (err) {
      console.warn("Auto-transcribe error:", err);
    }
  },

  discardRecording() {
    if (confirm("Discard current recording session?")) {
      this.stopTimer();
      API.stopRecording().catch(() => {});
      this.state = "idle";
      this.elapsedSeconds = 0;
      document.getElementById("record-timer").textContent = "00:00:00";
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
