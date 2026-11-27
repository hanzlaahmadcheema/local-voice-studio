/**
 * View 4: Transcript Workspace Editor (Urdu Nastaliq RTL & English)
 */
import { API } from "../api.js";

export const EditorView = {
  currentResult: null,

  async init(container) {
    this.container = container;
    this.render();
    if (window.activeTranscript) {
      this.loadTranscript(window.activeTranscript);
    }
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">Transcript Workspace</h1>
          <p class="page-subtitle">Interactive editor with timestamp chips, search/replace, and bilingual Nastaliq RTL support.</p>
        </div>
        <div style="display: flex; gap: var(--space-sm);">
          <button class="btn btn-secondary" id="btn-toggle-rtl">Toggle RTL / Nastaliq</button>
          <button class="btn btn-primary" id="btn-open-export">
            <svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
            Export Transcript
          </button>
        </div>
      </div>

      <!-- Editor Toolbar & Search -->
      <div class="editor-toolbar">
        <input type="text" id="editor-search-input" class="form-control" placeholder="Search in transcript..." style="width: 220px; padding: 4px 10px; font-size: 0.8rem;">
        <input type="text" id="editor-replace-input" class="form-control" placeholder="Replace with..." style="width: 200px; padding: 4px 10px; font-size: 0.8rem;">
        <button class="btn btn-secondary" id="btn-exec-replace" style="padding: 4px 10px; font-size: 0.8rem;">Replace</button>
        <span style="margin-left: auto; font-size: 0.8rem; color: var(--text-muted); align-self: center;" id="editor-stats-span">0 words | 0:00</span>
      </div>

      <!-- Editable Workspace Container -->
      <div class="editor-content-area" id="editor-body">
        <p style="color: var(--text-muted); font-style: italic; padding: 24px; text-align: center;">No transcript loaded. Record live audio or transcribe a file to inspect and edit segments here.</p>
      </div>

      <!-- Slide-Out Export Drawer -->
      <div class="export-drawer" id="export-drawer">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--space-md);">
          <h2 style="font-size: 1.1rem; font-weight: 700;">Export Transcript</h2>
          <button class="btn btn-secondary" id="btn-close-export" style="padding: 4px 8px;">✕</button>
        </div>
        <p style="color: var(--text-secondary); font-size: 0.85rem; margin-bottom: var(--space-lg);">Download formatted subtitle, timecode, or plain text outputs.</p>

        <div style="display: flex; flex-direction: column; gap: var(--space-md);">
          <button class="btn btn-secondary" id="btn-dl-srt" style="justify-content: flex-start; padding: 12px 16px;">
            <strong>SubRip (.SRT)</strong> — Video subtitle timecodes
          </button>
          <button class="btn btn-secondary" id="btn-dl-vtt" style="justify-content: flex-start; padding: 12px 16px;">
            <strong>WebVTT (.VTT)</strong> — Web video subtitles
          </button>
          <button class="btn btn-secondary" id="btn-dl-txt" style="justify-content: flex-start; padding: 12px 16px;">
            <strong>Plain Text (.TXT)</strong> — Clean continuous text
          </button>
          <button class="btn btn-secondary" id="btn-dl-json" style="justify-content: flex-start; padding: 12px 16px;">
            <strong>Structured JSON (.JSON)</strong> — Schema v1.0.0
          </button>
        </div>
      </div>
    `;

    document.getElementById("btn-toggle-rtl").addEventListener("click", () => {
      const area = document.getElementById("editor-body");
      area.classList.toggle("urdu-text");
    });

    document.getElementById("btn-open-export").addEventListener("click", () => {
      document.getElementById("export-drawer").classList.add("open");
    });

    document.getElementById("btn-close-export").addEventListener("click", () => {
      document.getElementById("export-drawer").classList.remove("open");
    });

    document.getElementById("btn-exec-replace").addEventListener("click", () => this.executeReplace());

    // Export formats
    document.getElementById("btn-dl-srt").addEventListener("click", () => this.downloadExport("srt"));
    document.getElementById("btn-dl-vtt").addEventListener("click", () => this.downloadExport("vtt"));
    document.getElementById("btn-dl-txt").addEventListener("click", () => this.downloadExport("txt"));
    document.getElementById("btn-dl-json").addEventListener("click", () => this.downloadExport("json"));
  },

  loadTranscript(result) {
    this.currentResult = result;
    const body = document.getElementById("editor-body");
    const stats = document.getElementById("editor-stats-span");

    if (!body) return;

    const isUrdu = result.language === "ur" || /[\u0600-\u06FF]/.test(result.text);
    if (isUrdu) {
      body.classList.add("urdu-text");
    } else {
      body.classList.remove("urdu-text");
    }

    const segments = result.segments || [];
    if (segments.length > 0) {
      body.innerHTML = segments.map((s) => `
        <div class="segment-card" data-start="${s.start}" data-end="${s.end}">
          <span class="segment-time" onclick="window.seekAudioPlayer(${s.start})">${formatTc(s.start)}</span>
          <div class="segment-text" contenteditable="true">${escapeHtml(s.text)}</div>
        </div>
      `).join("");
    } else {
      body.innerHTML = `<div contenteditable="true" style="padding: 12px;">${escapeHtml(result.text)}</div>`;
    }

    const words = result.text ? result.text.split(/\s+/).length : 0;
    stats.textContent = `${words} words | Duration: ${(result.duration || 0).toFixed(1)}s`;
  },

  executeReplace() {
    const searchVal = document.getElementById("editor-search-input").value;
    const replaceVal = document.getElementById("editor-replace-input").value;
    if (!searchVal) return;

    const body = document.getElementById("editor-body");
    const re = new RegExp(searchVal, "g");
    body.innerHTML = body.innerHTML.replace(re, replaceVal);
  },

  downloadExport(format) {
    if (!this.currentResult) {
      alert("No transcript active to export.");
      return;
    }
    const historyId = this.currentResult.history_id;
    if (historyId) {
      window.location.href = `/api/v1/history/${historyId}/export?format=${format}`;
    } else {
      // Direct client download
      let content = this.currentResult.text;
      let mime = "text/plain";
      if (format === "json") {
        content = JSON.stringify(this.currentResult, null, 2);
        mime = "application/json";
      }
      const blob = new Blob([content], { type: mime });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `transcript.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    }
    document.getElementById("export-drawer").classList.remove("open");
  },
};

function formatTc(sec) {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  const ms = Math.floor((sec % 1) * 100);
  return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}.${ms.toString().padStart(2, "0")}`;
}

function escapeHtml(str) {
  if (!str) return "";
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
