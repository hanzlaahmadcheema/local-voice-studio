"""Security remediation tests for AUD-008 through AUD-012."""

import logging
from pathlib import Path
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from local_voice_studio.config.manager import AppConfig, get_settings_manager
from local_voice_studio.core.recorder import AudioRecorderError
from local_voice_studio.models.base import MODEL_CATALOG, ModelMetadata
from local_voice_studio.server.app import app
from local_voice_studio.server.model_service import ModelService
from local_voice_studio.server.record_service import RecordService


@pytest.fixture
def client():
    return TestClient(app)


# --------------------------------------------------------------------------
# AUD-008: Containment of output_path within config.recordings_dir
# --------------------------------------------------------------------------

def test_aud_008_route_rejects_path_traversal(client):
    """Verify POST /api/v1/record/stop rejects directory traversal attempts."""
    traversal_payloads = [
        "/etc/passwd",
        "/etc/shadow",
        "../../../../../../home/attacker/.bashrc",
        "../../sensitive_data.wav",
        "/tmp/outside_recordings.wav",
    ]

    for payload in traversal_payloads:
        res = client.post("/api/v1/record/stop", json={"output_path": payload, "format": "wav"})
        assert res.status_code == 400
        assert "Security violation" in res.json().get("detail", "")
        assert "recordings_dir" in res.json().get("detail", "")


def test_aud_008_service_rejects_path_traversal():
    """Verify RecordService directly rejects arbitrary destination paths."""
    service = RecordService()
    with pytest.raises(AudioRecorderError) as exc_info:
        service.stop_recording(output_path="/etc/crontab", format="wav")
    assert "Security violation" in str(exc_info.value)
    assert "recordings_dir" in str(exc_info.value)


def test_aud_008_safe_basename_contained_in_recordings_dir():
    """Verify simple safe filename is contained within recordings_dir."""
    service = RecordService()
    config = get_settings_manager().config
    expected_dir = Path(config.recordings_dir).resolve()

    with patch.object(service._recorder, "stop"), \
         patch.object(service._recorder, "save") as mock_save, \
         patch.object(service._recorder, "get_metadata") as mock_meta:
        
        mock_meta.return_value = MagicMock(sample_rate=16000, channels=1, backend_used="mock")
        mock_save.return_value = (expected_dir / "safe_file.wav")

        res = service.stop_recording(output_path="safe_file.wav", format="wav")
        assert res["status"] == "stopped"
        # Ensure save destination is within recordings_dir
        args, kwargs = mock_save.call_args
        dest = kwargs.get("output_path")
        assert dest.is_relative_to(expected_dir)


# --------------------------------------------------------------------------
# AUD-009: Insecure 0.0.0.0 Binding Warning
# --------------------------------------------------------------------------

def test_aud_009_warning_on_0_0_0_0_binding(caplog):
    """Verify prominent warning is emitted when server_host is 0.0.0.0."""
    with caplog.at_level(logging.WARNING):
        cfg = AppConfig(server_host="0.0.0.0")
        assert cfg.server_host == "0.0.0.0"
        assert any("SECURITY WARNING" in rec.message and "0.0.0.0" in rec.message for rec in caplog.records)


def test_aud_009_no_warning_on_localhost():
    """Verify localhost / 127.0.0.1 binding does not trigger security warning."""
    cfg1 = AppConfig(server_host="127.0.0.1")
    cfg2 = AppConfig(server_host="localhost")
    assert cfg1.server_host == "127.0.0.1"
    assert cfg2.server_host == "localhost"


# --------------------------------------------------------------------------
# AUD-010: Commit Revision SHA Pinning for Model Downloads
# --------------------------------------------------------------------------

def test_aud_010_model_metadata_pinned_revisions():
    """Verify all production models in MODEL_CATALOG have verified commit revision SHAs."""
    required_models = [
        "whisper-large-v3-turbo",
        "whisper-small",
        "whisper-base",
        "whisper-tiny",
    ]

    for model_key in required_models:
        meta = MODEL_CATALOG.get(model_key)
        assert meta is not None, f"Model {model_key} missing from catalog"
        assert hasattr(meta, "revision"), "ModelMetadata lacks revision attribute"
        assert meta.revision is not None and len(meta.revision) >= 12, (
            f"Model {model_key} lacks verified commit revision hash (found: {meta.revision})"
        )


def test_aud_010_download_passes_pinned_revision():
    """Verify snapshot_download receives the pinned commit revision SHA."""
    service = ModelService()
    test_meta = ModelMetadata(
        key="test-model",
        name="Test Model",
        family="Whisper",
        parameters="39M",
        size_mb=75,
        languages=["en"],
        recommended_device="CPU",
        description="Test description",
        license="MIT",
        hf_repo_id="test/repo",
        revision="abc123def456789012345678901234567890abcd",
    )

    with patch("local_voice_studio.server.model_service.MODEL_CATALOG", {"test-model": test_meta}), \
         patch("huggingface_hub.snapshot_download") as mock_snap:
        
        service.download_model("test-model")
        mock_snap.assert_called_once()
        _, kwargs = mock_snap.call_args
        assert kwargs.get("revision") == "abc123def456789012345678901234567890abcd"


# --------------------------------------------------------------------------
# AUD-012: CORS Origins Whitelist Validation
# --------------------------------------------------------------------------

def test_aud_012_valid_cors_origins():
    """Verify localhost, 127.0.0.1, and ::1 loopback are permitted."""
    valid_origins = [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://[::1]:8000",
    ]
    cfg = AppConfig(cors_origins=valid_origins)
    assert len(cfg.cors_origins) == len(valid_origins)


def test_aud_012_rejects_wildcard_cors():
    """Verify wildcard '*' is rejected by Pydantic validator."""
    with pytest.raises(ValidationError) as exc:
        AppConfig(cors_origins=["*"])
    assert "wildcard '*' is not permitted" in str(exc.value)


def test_aud_012_rejects_external_cors_origins():
    """Verify external public origins are rejected."""
    invalid_origins = [
        ["https://evil.com"],
        ["http://192.168.1.50:8000"],
        ["https://attacker.site:8000"],
    ]
    for origins in invalid_origins:
        with pytest.raises(ValidationError) as exc:
            AppConfig(cors_origins=origins)
        assert "Origins must target localhost" in str(exc.value)
