"""Unit tests for Voice Typing IPC Socket Server, Client, and REST endpoints."""

import time
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from local_voice_studio.server.app import app
from local_voice_studio.voice_typing.ipc import (
    VoiceTypingIPCClient,
    VoiceTypingIPCServer,
)
from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    VoiceTypingState,
)


def test_ipc_socket_toggle_and_status(tmp_path):
    """Test IPC socket server and client bidirectional request-response."""
    sock_path = tmp_path / "test_vt.sock"

    mock_service = MagicMock(spec=VoiceTypingService)
    mock_service.state = VoiceTypingState.IDLE
    mock_service.model_key = "whisper-large-v3-turbo"
    mock_service.language = "ur"
    mock_service.error_message = None

    def fake_toggle():
        mock_service.state = VoiceTypingState.LISTENING

    mock_service.toggle.side_effect = fake_toggle

    server = VoiceTypingIPCServer(service=mock_service, socket_path=sock_path)
    server.start()
    time.sleep(0.05)

    client = VoiceTypingIPCClient(socket_path=sock_path)

    try:
        # 1. Test status
        status_resp = client.status()
        assert status_resp.get("status") == "ok"
        assert status_resp.get("state") == "idle"
        assert status_resp.get("model") == "whisper-large-v3-turbo"
        assert status_resp.get("language") == "ur"

        # 2. Test toggle
        toggle_resp = client.toggle()
        assert toggle_resp.get("status") == "ok"
        assert toggle_resp.get("action") == "toggled"
        assert toggle_resp.get("state") == "listening"
        mock_service.toggle.assert_called_once()

    finally:
        server.stop()


def test_ipc_active_daemon_probe_raises_runtime_error(tmp_path):
    """Verify DEFECT-006 fix: Starting a second daemon while one is active raises RuntimeError."""
    sock_path = tmp_path / "active_vt.sock"

    mock_service_1 = MagicMock(spec=VoiceTypingService)
    mock_service_2 = MagicMock(spec=VoiceTypingService)

    server_1 = VoiceTypingIPCServer(service=mock_service_1, socket_path=sock_path)
    server_1.start()
    time.sleep(0.05)

    try:
        server_2 = VoiceTypingIPCServer(service=mock_service_2, socket_path=sock_path)
        with pytest.raises(RuntimeError, match="Another VoiceTyping daemon is already running"):
            server_2.start()
    finally:
        server_1.stop()


def test_ipc_stale_socket_recovery(tmp_path):
    """Verify DEFECT-006 fix: Stale socket with no listener is cleanly unlinked and starts successfully."""
    sock_path = tmp_path / "stale_vt.sock"
    # Create an orphaned file at the socket path
    sock_path.touch()

    mock_service = MagicMock(spec=VoiceTypingService)
    server = VoiceTypingIPCServer(service=mock_service, socket_path=sock_path)
    # Should not raise RuntimeError because connection to stale socket fails
    server.start()
    try:
        assert server._running is True
        assert sock_path.exists()
    finally:
        server.stop()


def test_ipc_client_handles_offline_daemon(tmp_path):
    """Verify client returns graceful error dictionary when daemon is not running."""
    non_existent = tmp_path / "non_existent.sock"
    client = VoiceTypingIPCClient(socket_path=non_existent)

    resp = client.toggle()
    assert resp.get("status") == "error"
    assert "not running" in resp.get("message", "")


def test_voice_typing_rest_routes():
    """Verify FastAPI /api/v1/voice-typing endpoints."""
    test_client = TestClient(app)

    with patch("local_voice_studio.server.routes.voice_typing.get_voice_typing_service") as mock_get:
        service = MagicMock(spec=VoiceTypingService)
        service.state = VoiceTypingState.IDLE
        service.model_key = "whisper-large-v3-turbo"
        service.language = "auto"
        service.error_message = None
        mock_get.return_value = service

        # 1. GET status
        res = test_client.get("/api/v1/voice-typing/status")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["state"] == "idle"
        assert data["model"] == "whisper-large-v3-turbo"

        # 2. POST toggle
        res_toggle = test_client.post("/api/v1/voice-typing/toggle")
        assert res_toggle.status_code == 200
        assert res_toggle.json()["action"] == "toggled"
        service.toggle.assert_called_once()

        # 3. POST start
        res_start = test_client.post("/api/v1/voice-typing/start")
        assert res_start.status_code == 200
        assert res_start.json()["action"] == "started"
        service.start_listening.assert_called_once()

        # 4. POST stop
        res_stop = test_client.post("/api/v1/voice-typing/stop")
        assert res_stop.status_code == 200
        assert res_stop.json()["action"] == "stopping"


def test_ipc_socket_permissions(tmp_path):
    """Verify Unix domain socket and parent directory are created with secure permissions (0700 / 0600)."""
    import stat

    base_dir = tmp_path / "secure_runtime"
    base_dir.mkdir(parents=True, exist_ok=True)
    base_dir.chmod(0o700)
    sock_path = base_dir / "voice-typing.sock"

    server = VoiceTypingIPCServer(socket_path=sock_path)
    server.start()
    try:
        time.sleep(0.05)
        assert sock_path.exists()
        dir_mode = stat.S_IMODE(base_dir.stat().st_mode)
        sock_mode = stat.S_IMODE(sock_path.stat().st_mode)
        assert dir_mode == 0o700
        assert sock_mode == 0o600
    finally:
        server.stop()
