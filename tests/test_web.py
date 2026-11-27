"""Tests for the self-contained Browser UI (SPA) and static asset serving."""

import re
from fastapi.testclient import TestClient
import pytest

from local_voice_studio.server.app import app


@pytest.fixture
def client():
    """Create a FastAPI TestClient for the application."""
    return TestClient(app)


def test_index_html_serving(client):
    """Test that GET / serves the SPA index.html."""
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    html = response.text

    # Title & Branding
    assert "<title>Local Voice Studio" in html
    assert "Local Voice Studio" in html
    assert "Air-Gapped" in html

    # Navigation items for all 6 views
    assert 'href="#dashboard"' in html
    assert 'href="#record"' in html
    assert 'href="#transcribe"' in html
    assert 'href="#editor"' in html
    assert 'href="#models"' in html
    assert 'href="#settings"' in html

    # Main view container for SPA routing
    assert 'id="view-content"' in html

    # Audio transport player dock
    assert 'class="audio-player-dock"' in html
    assert 'id="player-scrubber-slider"' in html
    assert 'id="toast-container"' in html


def test_zero_external_cdn_dependencies(client):
    """Verify strictly 0 external CDN dependencies or remote URLs in index.html."""
    response = client.get("/")
    assert response.status_code == 200
    html = response.text

    # Check for external script src tags
    script_srcs = re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html)
    for src in script_srcs:
        assert not src.startswith("http://") and not src.startswith("https://") and not src.startswith("//"), (
            f"External script CDN detected: {src}"
        )

    # Check for external stylesheet link href tags
    css_hrefs = re.findall(r'<link[^>]+href=["\']([^"\']+)["\']', html)
    for href in css_hrefs:
        assert not href.startswith("http://") and not href.startswith("https://") and not href.startswith("//"), (
            f"External stylesheet CDN detected: {href}"
        )


def test_static_css_assets_served(client):
    """Verify CSS tokens and styles are properly served with CSS content type."""
    tokens_res = client.get("/css/tokens.css")
    assert tokens_res.status_code == 200
    assert "text/css" in tokens_res.headers.get("content-type", "")
    assert "--bg-app" in tokens_res.text

    styles_res = client.get("/css/styles.css")
    assert styles_res.status_code == 200
    assert "text/css" in styles_res.headers.get("content-type", "")
    assert "canvas" in styles_res.text.lower()


def test_static_js_modules_served(client):
    """Verify JavaScript core modules and view scripts are served."""
    modules = [
        "/js/api.js",
        "/js/app.js",
        "/js/views/dashboard.js",
        "/js/views/record.js",
        "/js/views/transcribe.js",
        "/js/views/editor.js",
        "/js/views/models.js",
        "/js/views/settings.js",
    ]
    for mod in modules:
        res = client.get(mod)
        assert res.status_code == 200, f"Module failed to load: {mod}"
        assert "javascript" in res.headers.get("content-type", "")


def test_api_status_preserved(client):
    """Verify that mounting static files at root did not obscure the /api status endpoint."""
    res = client.get("/api")
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "Local Voice Studio"
    assert data["status"] == "online"


def test_live_recording_ui_elements(client):
    """Verify record.js and styles.css contain recording view UI elements."""
    js_res = client.get("/js/views/record.js")
    assert js_res.status_code == 200
    js_text = js_res.text
    assert "live-model-select" in js_text
    assert "live-lang-select" in js_text
    assert "live-decoding-mode" in js_text
    assert "transcribeSavedFile" in js_text
    assert "btn-open-workspace" in js_text
    assert "live-stream-box" in js_text

    css_res = client.get("/css/styles.css")
    assert css_res.status_code == 200
    css_text = css_res.text
    assert ".committed-sentence" in css_text
    assert ".interim-sentence" in css_text
    assert ".typing-cursor" in css_text
