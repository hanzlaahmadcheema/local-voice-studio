/**
 * View 1: Dashboard View Module
 */
import { API } from "../api.js";

export const DashboardView = {
  pollInterval: null,

  async init(container) {
    this.container = container;
    this.render();
    await this.refresh();
    this.startPolling();
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">Dashboard</h1>
          <p class="page-subtitle">Host system telemetry, active speech model, and recent activity.</p>
        </div>
        <div>
          <button class="btn btn-secondary" id="btn-refresh-dashboard">
            <svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
            Refresh
          </button>
        </div>
      </div>

      <!-- Telemetry Cards -->
      <div class="telemetry-grid">
        <div class="telemetry-card">
          <div class="telemetry-label">Active Speech Model</div>
          <div class="telemetry-val" id="telemetry-model">Checking...</div>
          <p style="font-size: 0.8rem; color: var(--text-muted);" id="telemetry-model-sub">Status: Initializing</p>
        </div>

        <div class="telemetry-card">
          <div class="telemetry-label">Host CPU Load</div>
          <div class="telemetry-val" id="telemetry-cpu">-- %</div>
          <div class="progress-bar-container">
            <div class="progress-bar-fill" id="telemetry-cpu-bar" style="width: 0%;"></div>
          </div>
          <p style="font-size: 0.8rem; color: var(--text-muted); margin-top: 6px;" id="telemetry-cpu-sub">-- Cores</p>
        </div>

        <div class="telemetry-card">
          <div class="telemetry-label">System RAM</div>
          <div class="telemetry-val" id="telemetry-ram">-- GB</div>
          <div class="progress-bar-container">
            <div class="progress-bar-fill" id="telemetry-ram-bar" style="width: 0%;"></div>
          </div>
          <p style="font-size: 0.8rem; color: var(--text-muted); margin-top: 6px;" id="telemetry-ram-sub">-- GB Available</p>
        </div>

        <div class="telemetry-card">
          <div class="telemetry-label">AI Accelerator</div>
          <div class="telemetry-val" id="telemetry-cuda">CPU</div>
          <p style="font-size: 0.8rem; color: var(--text-muted);" id="telemetry-cuda-sub">AVX2 Vectorization</p>
        </div>
      </div>

      <!-- Quick Action Launchers -->
      <div class="action-launchers">
        <div class="launcher-card" id="launch-record">
          <div class="launcher-icon">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>
          </div>
          <div>
            <h3 style="font-size: 1.05rem; font-weight: 600;">Start Live Recording</h3>
            <p style="color: var(--text-secondary); font-size: 0.85rem; margin-top: 4px;">Instant microphone capture with 60 FPS meter ballistics.</p>
          </div>
        </div>

        <div class="launcher-card" id="launch-transcribe">
          <div class="launcher-icon">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
          </div>
          <div>
            <h3 style="font-size: 1.05rem; font-weight: 600;">Transcribe Audio Files</h3>
            <p style="color: var(--text-secondary); font-size: 0.85rem; margin-top: 4px;">Drag and drop recordings for batch speech-to-text decoding.</p>
          </div>
        </div>

        <div class="launcher-card" id="launch-models">
          <div class="launcher-icon">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18"/><path d="M9 21V9"/></svg>
          </div>
          <div>
            <h3 style="font-size: 1.05rem; font-weight: 600;">Model Manager</h3>
            <p style="color: var(--text-secondary); font-size: 0.85rem; margin-top: 4px;">Inspect and download local Whisper & Parakeet weights.</p>
          </div>
        </div>
      </div>

      <!-- Recent Transcriptions Table -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Recent Transcriptions</h2>
          <div style="display: flex; gap: var(--space-sm);">
            <input type="text" id="history-search-input" class="form-control" placeholder="Search past transcripts..." style="width: 240px; padding: 4px 10px; font-size: 0.8rem;">
          </div>
        </div>
        <div style="overflow-x: auto;">
          <table class="data-table">
            <thead>
              <tr>
                <th>Audio File</th>
                <th>Duration</th>
                <th>Model</th>
                <th>Lang</th>
                <th>Created At</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody id="dashboard-history-tbody">
              <tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 24px;">Loading recent history...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    `;

    // Event listeners
    document.getElementById("btn-refresh-dashboard").addEventListener("click", () => this.refresh());
    document.getElementById("launch-record").addEventListener("click", () => window.location.hash = "#record");
    document.getElementById("launch-transcribe").addEventListener("click", () => window.location.hash = "#transcribe");
    document.getElementById("launch-models").addEventListener("click", () => window.location.hash = "#models");

    const searchInput = document.getElementById("history-search-input");
    searchInput.addEventListener("input", (e) => {
      const q = e.target.value.trim();
      this.searchHistory(q);
    });
  },

  async refresh() {
    try {
      const [sysInfo, modelsData, historyData] = await Promise.all([
        API.getSystemInfo(),
        API.getModels(),
        API.getHistory(10),
      ]);

      // Update CPU & RAM
      document.getElementById("telemetry-cpu").textContent = `${Math.round(sysInfo.cpu_percent)}%`;
      document.getElementById("telemetry-cpu-bar").style.width = `${Math.min(100, Math.round(sysInfo.cpu_percent))}%`;
      document.getElementById("telemetry-cpu-sub").textContent = `${sysInfo.cpu_count} Logical Threads`;

      const ramUsedGb = (sysInfo.memory.total_mb - sysInfo.memory.available_mb) / 1024;
      const ramTotalGb = sysInfo.memory.total_mb / 1024;
      document.getElementById("telemetry-ram").textContent = `${ramUsedGb.toFixed(1)} GB`;
      document.getElementById("telemetry-ram-bar").style.width = `${sysInfo.memory.used_percent}%`;
      document.getElementById("telemetry-ram-sub").textContent = `${(sysInfo.memory.available_mb / 1024).toFixed(1)} GB Available of ${ramTotalGb.toFixed(0)} GB`;

      // Update CUDA
      if (sysInfo.cuda && sysInfo.cuda.available) {
        document.getElementById("telemetry-cuda").textContent = "NVIDIA CUDA";
        document.getElementById("telemetry-cuda-sub").textContent = sysInfo.cuda.device || "GPU Active";
      } else {
        document.getElementById("telemetry-cuda").textContent = "CPU (INT8)";
        document.getElementById("telemetry-cuda-sub").textContent = "AVX2 SIMD Optimizations";
      }

      // Update Active Model
      const loadedModel = modelsData.find((m) => m.loaded);
      if (loadedModel) {
        document.getElementById("telemetry-model").textContent = loadedModel.name;
        document.getElementById("telemetry-model-sub").textContent = `Resident in Memory (${loadedModel.parameters})`;
      } else {
        document.getElementById("telemetry-model").textContent = "None Loaded";
        document.getElementById("telemetry-model-sub").textContent = "Loads dynamically on request";
      }

      this.renderHistoryTable(historyData.records);
    } catch (err) {
      console.warn("Dashboard refresh error:", err);
    }
  },

  async searchHistory(query) {
    if (!query) {
      const res = await API.getHistory(10);
      this.renderHistoryTable(res.records);
      return;
    }
    try {
      const res = await API.searchHistory(query, 10);
      this.renderHistoryTable(res.records);
    } catch (e) {
      console.warn("Search error:", e);
    }
  },

  renderHistoryTable(records) {
    const tbody = document.getElementById("dashboard-history-tbody");
    if (!records || records.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 24px;">No past transcriptions found. Record or upload audio to start.</td></tr>`;
      return;
    }

    tbody.innerHTML = records.map((r) => `
      <tr>
        <td><strong>${escapeHtml(r.audio_filename)}</strong></td>
        <td>${formatDuration(r.duration)}</td>
        <td><span class="badge">${escapeHtml(r.model_name)}</span></td>
        <td><span class="badge">${escapeHtml(r.language.toUpperCase())}</span></td>
        <td>${new Date(r.created_at).toLocaleDateString()}</td>
        <td>
          <button class="btn btn-secondary" style="padding: 2px 8px; font-size: 0.75rem;" onclick="window.loadTranscriptToEditor('${r.id}')">Open</button>
          <a class="btn btn-secondary" style="padding: 2px 8px; font-size: 0.75rem;" href="/api/v1/history/${r.id}/export?format=srt" download>SRT</a>
        </td>
      </tr>
    `).join("");
  },

  startPolling() {
    this.stopPolling();
    this.pollInterval = setInterval(() => this.refresh(), 3000);
  },

  stopPolling() {
    if (this.pollInterval) {
      clearInterval(this.pollInterval);
      this.pollInterval = null;
    }
  },

  destroy() {
    this.stopPolling();
  },
};

function formatDuration(sec) {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
}

function escapeHtml(str) {
  if (!str) return "";
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
