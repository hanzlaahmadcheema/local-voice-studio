/**
 * Main Application Orchestrator & Client-Side Router
 * Local Voice Studio Single-Page Application (SPA)
 */
import { API } from "./api.js";
import { DashboardView } from "./views/dashboard.js";
import { RecordView } from "./views/record.js";
import { TranscribeView } from "./views/transcribe.js";
import { EditorView } from "./views/editor.js";
import { ModelsView } from "./views/models.js";
import { SettingsView } from "./views/settings.js";

const routes = {
  "#dashboard": DashboardView,
  "#record": RecordView,
  "#transcribe": TranscribeView,
  "#editor": EditorView,
  "#models": ModelsView,
  "#settings": SettingsView,
};

let currentView = null;

// Global Audio Player Element
const globalAudio = new Audio();
let isPlaying = false;

async function navigate() {
  const hash = window.location.hash || "#dashboard";
  const viewModule = routes[hash] || DashboardView;

  // Cleanup active view
  if (currentView && typeof currentView.destroy === "function") {
    currentView.destroy();
  }

  // Update navigation link states
  document.querySelectorAll(".nav-link").forEach((link) => {
    if (link.getAttribute("href") === hash) {
      link.classList.add("active");
    } else {
      link.classList.remove("active");
    }
  });

  const container = document.getElementById("view-content");
  currentView = viewModule;
  await viewModule.init(container);
}

// Global hook to pass transcript data between views
window.activeTranscript = null;
window.setActiveTranscript = function (result) {
  window.activeTranscript = result;
  if (EditorView.currentResult !== undefined) {
    EditorView.loadTranscript(result);
  }
};

window.loadTranscriptToEditor = async function (recordId) {
  try {
    const record = await API.getHistoryRecord(recordId);
    window.setActiveTranscript(record);
    window.location.hash = "#editor";
  } catch (err) {
    alert("Failed to load transcript: " + err.message);
  }
};

window.seekAudioPlayer = function (timestampSec) {
  globalAudio.currentTime = timestampSec;
  if (!isPlaying) {
    globalAudio.play().then(() => {
      isPlaying = true;
      updatePlayBtnIcon();
    }).catch(() => {});
  }
};

function updatePlayBtnIcon() {
  const btn = document.getElementById("player-play-btn");
  if (!btn) return;
  if (isPlaying) {
    btn.innerHTML = `<svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>`;
  } else {
    btn.innerHTML = `<svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>`;
  }
}

function initAudioTransport() {
  const playBtn = document.getElementById("player-play-btn");
  const scrubber = document.getElementById("player-scrubber-slider");
  const timeDisplay = document.getElementById("player-time-display");

  playBtn.addEventListener("click", () => {
    if (!globalAudio.src) return;
    if (isPlaying) {
      globalAudio.pause();
      isPlaying = false;
    } else {
      globalAudio.play().then(() => {
        isPlaying = true;
      }).catch((e) => console.warn("Audio play failed:", e));
    }
    updatePlayBtnIcon();
  });

  globalAudio.addEventListener("timeupdate", () => {
    if (!globalAudio.duration) return;
    scrubber.value = (globalAudio.currentTime / globalAudio.duration) * 100;
    timeDisplay.textContent = `${formatTime(globalAudio.currentTime)} / ${formatTime(globalAudio.duration)}`;
  });

  globalAudio.addEventListener("ended", () => {
    isPlaying = false;
    updatePlayBtnIcon();
  });

  scrubber.addEventListener("input", (e) => {
    if (globalAudio.duration) {
      globalAudio.currentTime = (e.target.value / 100) * globalAudio.duration;
    }
  });
}

function formatTime(sec) {
  if (!sec || isNaN(sec)) return "00:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
}

async function initHeader() {
  try {
    const config = await API.getConfig();
    if (config.theme) {
      document.documentElement.setAttribute("data-theme", config.theme);
    }
  } catch (_) {}

  const themeToggle = document.getElementById("btn-theme-toggle");
  themeToggle.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme");
    const next = current === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    API.updateConfig({ theme: next }).catch(() => {});
  });
}

// App Bootstrap
window.addEventListener("DOMContentLoaded", () => {
  initHeader();
  initAudioTransport();
  window.addEventListener("hashchange", navigate);
  navigate();
});
