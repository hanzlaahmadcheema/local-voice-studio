/**
 * View 3: File Transcription & Batch Queue Module
 */
import { API } from "../api.js";

export const TranscribeView = {
  queue: [], // Array of { id, file, status, progress, result }
  isProcessing: false,

  async init(container) {
    this.container = container;
    this.render();
    this.initDropzone();
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">File Transcription & Batch Ingestion</h1>
          <p class="page-subtitle">Drag-and-drop audio recordings for high-speed local offline transcription.</p>
        </div>
        <div>
          <button class="btn btn-primary" id="btn-start-batch" disabled>
            <svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3" fill="currentColor"/></svg>
            Process Queue (<span id="queue-count-badge">0</span>)
          </button>
        </div>
      </div>

      <!-- Ingestion Settings Bar -->
      <div class="card" style="padding: 12px 18px; margin-bottom: var(--space-md);">
        <div style="display: flex; gap: var(--space-md); align-items: center; flex-wrap: wrap;">
          <div style="flex: 1; min-width: 220px;">
            <label class="form-label" style="margin-bottom: 2px;">Transcription Model</label>
            <select id="batch-model-select" class="form-control">
              <option value="whisper-tiny">Whisper Tiny (~75 MB, Fast)</option>
              <option value="whisper-base">Whisper Base (~150 MB)</option>
              <option value="whisper-small">Whisper Small (~500 MB)</option>
              <option value="whisper-large-v3-turbo" selected>Whisper Large-v3 Turbo (~1.6 GB, Flagship)</option>
              <option value="parakeet-ctc-0.6b">Parakeet Unified EN 0.6B (English CTC)</option>
              <option value="mock-engine">Mock Engine (Testing)</option>
            </select>
          </div>
          <div style="width: 180px;">
            <label class="form-label" style="margin-bottom: 2px;">Spoken Language</label>
            <select id="batch-lang-select" class="form-control">
              <option value="auto" selected>Auto Detect</option>
              <option value="ur">Urdu (اردو)</option>
              <option value="en">English</option>
            </select>
          </div>
        </div>
      </div>

      <!-- Drag & Drop Zone -->
      <div class="dropzone" id="audio-dropzone">
        <input type="file" id="file-input-hidden" multiple accept="audio/*,.wav,.mp3,.flac,.ogg,.m4a,.aac,.webm" style="display: none;">
        <div class="dropzone-icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
            <polyline points="17 8 12 3 7 8"/>
            <line x1="12" y1="3" x2="12" y2="15"/>
          </svg>
        </div>
        <h3 style="font-size: 1.2rem; font-weight: 600; margin-bottom: 6px;">Drop audio files here to transcribe</h3>
        <p style="color: var(--text-secondary); font-size: 0.875rem;">or click to browse local files from your computer</p>
        <div class="format-badges">
          <span class="badge">WAV</span>
          <span class="badge">MP3</span>
          <span class="badge">FLAC</span>
          <span class="badge">OGG</span>
          <span class="badge">M4A</span>
          <span class="badge">AAC</span>
          <span class="badge">WEBM</span>
        </div>
      </div>

      <!-- Batch Queue Table -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">Transcription Queue</h2>
          <button class="btn btn-secondary" id="btn-clear-queue" style="padding: 2px 8px; font-size: 0.75rem;">Clear Completed</button>
        </div>
        <div style="overflow-x: auto;">
          <table class="data-table">
            <thead>
              <tr>
                <th>#</th>
                <th>File Name</th>
                <th>Size</th>
                <th>Status</th>
                <th>Progress</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody id="batch-queue-tbody">
              <tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 24px;">No files in queue. Add recordings above.</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    `;

    document.getElementById("btn-start-batch").addEventListener("click", () => this.processQueue());
    document.getElementById("btn-clear-queue").addEventListener("click", () => this.clearCompleted());
  },

  initDropzone() {
    const dropzone = document.getElementById("audio-dropzone");
    const fileInput = document.getElementById("file-input-hidden");

    dropzone.addEventListener("click", () => fileInput.click());

    fileInput.addEventListener("change", (e) => {
      this.handleFiles(Array.from(e.target.files));
      fileInput.value = "";
    });

    ["dragenter", "dragover"].forEach((eventName) => {
      dropzone.addEventListener(eventName, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
    });

    ["dragleave", "drop"].forEach((eventName) => {
      dropzone.addEventListener(eventName, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      });
    });

    dropzone.addEventListener("drop", (e) => {
      if (e.dataTransfer && e.dataTransfer.files) {
        this.handleFiles(Array.from(e.dataTransfer.files));
      }
    });
  },

  handleFiles(files) {
    for (const f of files) {
      this.queue.push({
        id: "item-" + Math.random().toString(36).substring(2, 9),
        file: f,
        status: "queued",
        progress: 0,
        result: null,
      });
    }
    this.renderQueueTable();
  },

  renderQueueTable() {
    const tbody = document.getElementById("batch-queue-tbody");
    const countBadge = document.getElementById("queue-count-badge");
    const startBtn = document.getElementById("btn-start-batch");

    const queuedCount = this.queue.filter((item) => item.status === "queued").length;
    countBadge.textContent = queuedCount;
    startBtn.disabled = queuedCount === 0 || this.isProcessing;

    if (this.queue.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 24px;">No files in queue. Add recordings above.</td></tr>`;
      return;
    }

    tbody.innerHTML = this.queue.map((item, idx) => `
      <tr>
        <td>${idx + 1}</td>
        <td><strong>${escapeHtml(item.file.name)}</strong></td>
        <td>${(item.file.size / (1024 * 1024)).toFixed(2)} MB</td>
        <td><span class="badge badge-${item.status}">${item.status.toUpperCase()}</span></td>
        <td style="width: 180px;">
          <div class="progress-bar-container">
            <div class="progress-bar-fill" style="width: ${item.progress}%;"></div>
          </div>
        </td>
        <td>
          ${item.result ? `
            <button class="btn btn-secondary" style="padding: 2px 8px; font-size: 0.75rem;" onclick="window.viewQueueItemTranscript('${item.id}')">View</button>
          ` : `
            <button class="btn btn-secondary" style="padding: 2px 8px; font-size: 0.75rem;" onclick="window.removeQueueItem('${item.id}')">✕</button>
          `}
        </td>
      </tr>
    `).join("");
  },

  async processQueue() {
    if (this.isProcessing) return;
    this.isProcessing = true;
    document.getElementById("btn-start-batch").disabled = true;

    const modelSelect = document.getElementById("batch-model-select");
    const langSelect = document.getElementById("batch-lang-select");
    const model = modelSelect ? modelSelect.value : "whisper-large-v3-turbo";
    const language = langSelect ? langSelect.value : "auto";

    for (const item of this.queue) {
      if (item.status !== "queued") continue;

      item.status = "processing";
      item.progress = 25;
      this.renderQueueTable();

      try {
        const formData = new FormData();
        formData.append("file", item.file);
        formData.append("model", model);
        formData.append("language", language);
        formData.append("async_job", "false");

        const result = await API.transcribeFile(formData);
        item.status = "completed";
        item.progress = 100;
        item.result = result;
      } catch (err) {
        item.status = "failed";
        item.progress = 0;
        console.error("Transcription failed for:", item.file.name, err);
      }
      this.renderQueueTable();
    }

    this.isProcessing = false;
    this.renderQueueTable();
  },

  clearCompleted() {
    this.queue = this.queue.filter((item) => item.status === "queued" || item.status === "processing");
    this.renderQueueTable();
  },
};

window.removeQueueItem = function (id) {
  TranscribeView.queue = TranscribeView.queue.filter((item) => item.id !== id);
  TranscribeView.renderQueueTable();
};

window.viewQueueItemTranscript = function (id) {
  const item = TranscribeView.queue.find((i) => i.id === id);
  if (item && item.result && window.setActiveTranscript) {
    window.setActiveTranscript(item.result);
    window.location.hash = "#editor";
  }
};

function escapeHtml(str) {
  if (!str) return "";
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
