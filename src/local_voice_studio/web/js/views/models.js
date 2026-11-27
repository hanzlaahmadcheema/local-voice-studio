/**
 * View 5: Model Management Module
 */
import { API } from "../api.js";

export const ModelsView = {
  async init(container) {
    this.container = container;
    this.render();
    await this.refresh();
  },

  render() {
    this.container.innerHTML = `
      <div class="page-title-row">
        <div>
          <h1 class="page-title">Model Management</h1>
          <p class="page-subtitle">Inspect local weight status, memory residency, and 1-click model downloads.</p>
        </div>
        <div>
          <button class="btn btn-secondary" id="btn-refresh-models">
            <svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
            Refresh Catalog
          </button>
        </div>
      </div>

      <!-- Models Grid -->
      <div class="model-grid" id="models-cards-container">
        <p style="color: var(--text-muted); padding: 24px;">Loading local model catalog...</p>
      </div>
    `;

    document.getElementById("btn-refresh-models").addEventListener("click", () => this.refresh());
  },

  async refresh() {
    try {
      const models = await API.getModels();
      const container = document.getElementById("models-cards-container");

      container.innerHTML = models.map((m) => `
        <div class="model-card">
          <div>
            <div class="model-card-top">
              <div>
                <h3 class="model-card-name">${escapeHtml(m.name)}</h3>
                <span style="font-size: 0.8rem; color: var(--text-muted); font-family: var(--font-mono);">${m.key}</span>
              </div>
              <span class="model-badge ${m.loaded ? "badge-loaded" : m.downloaded ? "badge-cached" : ""}">
                ${m.loaded ? "● Resident in RAM" : m.downloaded ? "Cached Offline" : "Needs Download"}
              </span>
            </div>
            <p style="color: var(--text-secondary); font-size: 0.85rem; margin: var(--space-sm) 0;">
              ${escapeHtml(m.description)}
            </p>
            <div style="font-size: 0.8rem; color: var(--text-muted); display: flex; flex-direction: column; gap: 2px;">
              <div><strong>Params:</strong> ${m.parameters} | <strong>Disk Size:</strong> ~${m.size_mb} MB</div>
              <div><strong>Languages:</strong> ${m.languages.join(", ")}</div>
              <div><strong>License:</strong> ${m.license}</div>
            </div>
          </div>

          <div style="margin-top: var(--space-md); padding-top: var(--space-sm); border-top: 1px solid var(--border-subtle); display: flex; gap: var(--space-sm);">
            ${!m.downloaded ? `
              <button class="btn btn-primary" style="flex: 1;" onclick="window.downloadModelKey('${m.key}')">Download Weights</button>
            ` : m.loaded ? `
              <button class="btn btn-secondary" style="flex: 1;" onclick="window.unloadActiveModel()">Unload from Memory</button>
            ` : `
              <button class="btn btn-secondary" style="flex: 1;" onclick="window.loadModelKey('${m.key}')">Load into Memory</button>
            `}
          </div>
        </div>
      `).join("");
    } catch (err) {
      console.warn("Models load error:", err);
    }
  },
};

window.downloadModelKey = async function (key) {
  try {
    alert(`Initiating download for ${key}. This may take a minute depending on model size.`);
    await API.downloadModel(key);
    ModelsView.refresh();
  } catch (e) {
    alert("Download failed: " + e.message);
  }
};

window.loadModelKey = async function (key) {
  try {
    await API.loadModel(key);
    ModelsView.refresh();
  } catch (e) {
    alert("Load failed: " + e.message);
  }
};

window.unloadActiveModel = async function () {
  try {
    await API.unloadModel();
    ModelsView.refresh();
  } catch (e) {
    alert("Unload failed: " + e.message);
  }
};

function escapeHtml(str) {
  if (!str) return "";
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
