/**
 * Local Voice Studio - REST API & WebSocket Client
 * 100% Localhost Communication (127.0.0.1:8000)
 */

export const API = {
  baseUrl: "/api/v1",

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const headers = options.headers || {};
    if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    try {
      const response = await fetch(url, { ...options, headers });
      if (!response.ok) {
        let errMessage = `HTTP ${response.status} ${response.statusText}`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) {
            errMessage = typeof errData.detail === "string" ? errData.detail : JSON.stringify(errData.detail);
          }
        } catch (_) {}
        throw new Error(errMessage);
      }
      const contentType = response.headers.get("content-type");
      if (contentType && contentType.includes("application/json")) {
        return await response.json();
      }
      return await response.text();
    } catch (err) {
      console.error(`API Error [${endpoint}]:`, err);
      throw err;
    }
  },

  // System
  getSystemInfo() { return this.request("/system/info"); },
  getSystemDevices() { return this.request("/system/devices"); },
  getHealth() { return this.request("/system/health"); },

  // Config
  getConfig() { return this.request("/config"); },
  updateConfig(updates) { return this.request("/config", { method: "PUT", body: JSON.stringify(updates) }); },
  resetConfig() { return this.request("/config/reset", { method: "POST" }); },

  // Models
  getModels() { return this.request("/models"); },
  getModel(modelKey) { return this.request(`/models/${modelKey}`); },
  loadModel(modelKey, device = "auto", computeType = "auto") {
    return this.request("/models/load", {
      method: "POST",
      body: JSON.stringify({ model_key: modelKey, device, compute_type: computeType }),
    });
  },
  unloadModel() { return this.request("/models/unload", { method: "POST" }); },
  downloadModel(modelKey) {
    return this.request("/models/download", {
      method: "POST",
      body: JSON.stringify({ model_key: modelKey }),
    });
  },

  // Transcribe
  transcribeFile(formData) {
    return this.request("/transcribe", { method: "POST", body: formData });
  },
  transcribePath(payload) {
    return this.request("/transcribe/path", { method: "POST", body: JSON.stringify(payload) });
  },

  // Jobs
  getJobs(limit = 50, status = null) {
    const q = status ? `?limit=${limit}&status=${status}` : `?limit=${limit}`;
    return this.request(`/jobs${q}`);
  },
  getJob(jobId) { return this.request(`/jobs/${jobId}`); },
  cancelJob(jobId) { return this.request(`/jobs/${jobId}/cancel`, { method: "POST" }); },
  clearJobs() { return this.request("/jobs", { method: "DELETE" }); },

  // Recording
  getRecordStatus() { return this.request("/record/status"); },
  getLiveModel() { return this.request("/record/model"); },
  setLiveModel(model) {
    return this.request("/record/model", { method: "POST", body: JSON.stringify({ model }) });
  },
  startRecording(opts = {}) {
    return this.request("/record/start", { method: "POST", body: JSON.stringify(opts) });
  },
  pauseRecording() { return this.request("/record/pause", { method: "POST" }); },
  resumeRecording() { return this.request("/record/resume", { method: "POST" }); },
  stopRecording(opts = {}) {
    return this.request("/record/stop", { method: "POST", body: JSON.stringify(opts) });
  },

  // History
  getHistory(limit = 50, offset = 0, model = null, language = null) {
    let q = `?limit=${limit}&offset=${offset}`;
    if (model) q += `&model=${encodeURIComponent(model)}`;
    if (language) q += `&language=${encodeURIComponent(language)}`;
    return this.request(`/history${q}`);
  },
  searchHistory(query, limit = 50) {
    return this.request(`/history/search?q=${encodeURIComponent(query)}&limit=${limit}`);
  },
  getHistoryRecord(id) { return this.request(`/history/${id}`); },
  deleteHistoryRecord(id) { return this.request(`/history/${id}`, { method: "DELETE" }); },
  clearHistory() { return this.request("/history", { method: "DELETE" }); },

  // WebSockets
  connectJobsWS(onMessage) {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/api/v1/ws/jobs`);
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (onMessage) onMessage(data);
      } catch (e) {
        console.debug("WS parse error", e);
      }
    };
    return ws;
  },

  connectLiveWS(onMessage) {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/api/v1/ws/live`);
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (onMessage) onMessage(data);
      } catch (e) {
        console.debug("WS parse error", e);
      }
    };
    return ws;
  },
};
