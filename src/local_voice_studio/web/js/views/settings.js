/**
 * View 6: Settings & Hardware Configuration Module
 */
import { API } from "../api.js";

export const SettingsView = {
  currentConfig: null,

  async init(container) {
    this.container = container;
    this.render();
    await this.loadSettings();
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">Settings</h1>
          <p class="page-subtitle">Unified configuration for speech recognition, audio capture, storage, and themes.</p>
        </div>
        <div style="display: flex; gap: var(--space-sm);">
          <button class="btn btn-secondary" id="btn-reset-settings">Reset to Defaults</button>
          <button class="btn btn-primary" id="btn-save-settings">Save Changes</button>
        </div>
      </div>

      <!-- Settings Cards -->
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: var(--space-lg);">
        <!-- Speech & Inference Settings -->
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Inference & Speech Engine</h2>
          </div>
          <div class="form-group">
            <label class="form-label">Default Transcription Model</label>
            <select id="cfg-default-model" class="form-control">
              <option value="whisper-tiny">Whisper Tiny (~75 MB)</option>
              <option value="whisper-base">Whisper Base (~150 MB)</option>
              <option value="whisper-small">Whisper Small (~500 MB)</option>
              <option value="whisper-large-v3-turbo" selected>Whisper Large-v3 Turbo (~1.6 GB)</option>
              <option value="parakeet-ctc-0.6b">Parakeet Unified EN 0.6B</option>
              <option value="mock-engine">Mock Engine</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Compute Device</label>
            <select id="cfg-device" class="form-control">
              <option value="auto">Auto Detect (GPU if available, else CPU)</option>
              <option value="cpu">CPU (AVX2 Vectorization)</option>
              <option value="cuda">NVIDIA CUDA GPU</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Compute Quantization / Precision</label>
            <select id="cfg-compute-type" class="form-control">
              <option value="auto">Auto (INT8 on CPU, FP16 on GPU)</option>
              <option value="int8">INT8 Quantized (Low RAM)</option>
              <option value="float16">Float16 (Half Precision)</option>
              <option value="float32">Float32 (Full Precision)</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">CPU Thread Allocation</label>
            <input type="number" id="cfg-threads" class="form-control" min="1" max="128" value="4">
          </div>
          <div class="form-group" style="display: flex; gap: var(--space-md); align-items: center; margin-top: var(--space-md);">
            <label style="display: flex; align-items: center; gap: 8px; font-size: 0.875rem; cursor: pointer;">
              <input type="checkbox" id="cfg-vad-filter">
              Silero VAD Silence Suppression
            </label>
            <label style="display: flex; align-items: center; gap: 8px; font-size: 0.875rem; cursor: pointer;">
              <input type="checkbox" id="cfg-word-timestamps">
              Word-Level Timestamps
            </label>
          </div>
        </div>

        <!-- Privacy & Storage Settings -->
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Air-Gap & Storage Paths</h2>
          </div>
          <div class="form-group">
            <label style="display: flex; align-items: center; gap: 8px; font-size: 0.875rem; cursor: pointer; margin-bottom: 12px;">
              <input type="checkbox" id="cfg-offline">
              <strong>Strict Offline Air-Gap Mode</strong> (local_files_only=True)
            </label>
            <p style="color: var(--text-muted); font-size: 0.8rem;">When enabled, completely blocks all external network lookups to Hugging Face Hub.</p>
          </div>
          <div class="form-group">
            <label class="form-label">Recordings Output Directory</label>
            <input type="text" id="cfg-recordings-dir" class="form-control">
          </div>
          <div class="form-group">
            <label class="form-label">Model Weights Cache Directory</label>
            <input type="text" id="cfg-models-dir" class="form-control">
          </div>
          <div class="form-group">
            <label class="form-label">Persistent Database Directory</label>
            <input type="text" id="cfg-storage-dir" class="form-control">
          </div>
        </div>

        <!-- Interface & Appearance -->
        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Interface & Theme</h2>
          </div>
          <div class="form-group">
            <label class="form-label">Studio Color Theme</label>
            <select id="cfg-theme" class="form-control">
              <option value="dark">Studio Dark (#0F1115 Obsidian - Default)</option>
              <option value="light">Studio Light (High Ambient Contrast)</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Local Server Binding Port</label>
            <input type="number" id="cfg-server-port" class="form-control" value="8000">
          </div>
        </div>
      </div>
    `;

    document.getElementById("btn-save-settings").addEventListener("click", () => this.saveSettings());
    document.getElementById("btn-reset-settings").addEventListener("click", () => this.resetSettings());
    document.getElementById("cfg-theme").addEventListener("change", (e) => {
      document.documentElement.setAttribute("data-theme", e.target.value);
    });
  },

  async loadSettings() {
    try {
      const cfg = await API.getConfig();
      this.currentConfig = cfg;

      document.getElementById("cfg-default-model").value = cfg.default_model || "whisper-large-v3-turbo";
      document.getElementById("cfg-device").value = cfg.device || "auto";
      document.getElementById("cfg-compute-type").value = cfg.compute_type || "auto";
      document.getElementById("cfg-threads").value = cfg.threads || 4;
      document.getElementById("cfg-vad-filter").checked = !!cfg.vad_filter;
      document.getElementById("cfg-word-timestamps").checked = !!cfg.word_timestamps;
      document.getElementById("cfg-offline").checked = !!cfg.offline;
      document.getElementById("cfg-recordings-dir").value = cfg.recordings_dir || "";
      document.getElementById("cfg-models-dir").value = cfg.models_dir || "";
      document.getElementById("cfg-storage-dir").value = cfg.storage_dir || "";
      document.getElementById("cfg-theme").value = cfg.theme || "dark";
      document.getElementById("cfg-server-port").value = cfg.server_port || 8000;

      document.documentElement.setAttribute("data-theme", cfg.theme || "dark");
    } catch (err) {
      console.warn("Settings load error:", err);
    }
  },

  async saveSettings() {
    const updates = {
      default_model: document.getElementById("cfg-default-model").value,
      device: document.getElementById("cfg-device").value,
      compute_type: document.getElementById("cfg-compute-type").value,
      threads: parseInt(document.getElementById("cfg-threads").value, 10),
      vad_filter: document.getElementById("cfg-vad-filter").checked,
      word_timestamps: document.getElementById("cfg-word-timestamps").checked,
      offline: document.getElementById("cfg-offline").checked,
      recordings_dir: document.getElementById("cfg-recordings-dir").value,
      models_dir: document.getElementById("cfg-models-dir").value,
      storage_dir: document.getElementById("cfg-storage-dir").value,
      theme: document.getElementById("cfg-theme").value,
      server_port: parseInt(document.getElementById("cfg-server-port").value, 10),
    };

    try {
      await API.updateConfig(updates);
      alert("Configuration updated and saved successfully!");
    } catch (err) {
      alert("Failed to save settings: " + err.message);
    }
  },

  async resetSettings() {
    if (confirm("Reset all settings to default configuration?")) {
      try {
        await API.resetConfig();
        await this.loadSettings();
        alert("Configuration reset to initial defaults.");
      } catch (err) {
        alert("Reset failed: " + err.message);
      }
    }
  },
};
