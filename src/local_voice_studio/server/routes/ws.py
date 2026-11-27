"""WebSocket endpoints for real-time VU audio levels and live job progress notifications."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from local_voice_studio.core.recorder import AudioLevelInfo
from local_voice_studio.server.job_queue import TranscriptionJob, get_job_queue
from local_voice_studio.server.record_service import get_record_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ws", tags=["WebSockets"])


class ConnectionManager:
    """Manages active WebSocket client connections."""

    def __init__(self):
        self.job_connections: Set[WebSocket] = set()
        self.live_connections: Set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect_jobs(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.job_connections.add(websocket)

    def disconnect_jobs(self, websocket: WebSocket) -> None:
        self.job_connections.discard(websocket)

    async def connect_live(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.live_connections.add(websocket)

    def disconnect_live(self, websocket: WebSocket) -> None:
        self.live_connections.discard(websocket)

    def broadcast_job_event(self, job: TranscriptionJob) -> None:
        """Thread-safe event broadcast to all job WebSocket subscribers."""
        payload = json.dumps({
            "event": "job_update",
            "job": job.to_dict(),
        })

        if not self.job_connections:
            return

        dead_connections: Set[WebSocket] = set()
        for ws in list(self.job_connections):
            try:
                if self._loop and self._loop.is_running():
                    asyncio.run_coroutine_threadsafe(ws.send_text(payload), self._loop)
            except Exception:
                dead_connections.add(ws)

        for ws in dead_connections:
            self.job_connections.discard(ws)

    def broadcast_audio_level(self, level: AudioLevelInfo) -> None:
        """Thread-safe level broadcast to all live VU meter subscribers."""
        payload = json.dumps({
            "event": "audio_level",
            "rms": round(level.rms, 4),
            "peak": round(level.peak, 4),
            "dbfs": round(level.dbfs, 2),
            "normalized": round(level.normalized, 4),
            "timestamp": level.timestamp,
        })

        if not self.live_connections:
            return

        dead_connections: Set[WebSocket] = set()
        for ws in list(self.live_connections):
            try:
                if self._loop and self._loop.is_running():
                    asyncio.run_coroutine_threadsafe(ws.send_text(payload), self._loop)
            except Exception:
                dead_connections.add(ws)

        for ws in dead_connections:
            self.live_connections.discard(ws)

    def broadcast_transcript_event(self, event_data: dict) -> None:
        """Thread-safe live transcript broadcast to all live subscribers."""
        payload = json.dumps(event_data)

        if not self.live_connections:
            return

        dead_connections: Set[WebSocket] = set()
        for ws in list(self.live_connections):
            try:
                if self._loop and self._loop.is_running():
                    asyncio.run_coroutine_threadsafe(ws.send_text(payload), self._loop)
            except Exception:
                dead_connections.add(ws)

        for ws in dead_connections:
            self.live_connections.discard(ws)


manager = ConnectionManager()

# Hook job updates into WebSocket broadcaster
_job_queue = get_job_queue()
_job_queue.add_listener(manager.broadcast_job_event)

# Hook recording audio levels and live transcription into WebSocket broadcaster
_record_service = get_record_service()
_record_service.add_level_listener(manager.broadcast_audio_level)
_record_service.live_transcriber.add_transcript_listener(manager.broadcast_transcript_event)


@router.websocket("/jobs")
async def ws_jobs(websocket: WebSocket):
    """WebSocket stream for real-time job progress, state changes, and completion events."""
    manager.set_loop(asyncio.get_running_loop())
    await manager.connect_jobs(websocket)
    try:
        # Send initial ping confirmation
        await websocket.send_text(json.dumps({"event": "connected", "channel": "jobs"}))
        while True:
            # Keep connection open; receive optional client heartbeat/ping
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text(json.dumps({"event": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect_jobs(websocket)
    except Exception as e:
        logger.debug("WS Jobs connection terminated: %s", e)
        manager.disconnect_jobs(websocket)


@router.websocket("/live")
async def ws_live(websocket: WebSocket):
    """WebSocket stream for real-time microphone VU audio levels and live transcription updates."""
    manager.set_loop(asyncio.get_running_loop())
    await manager.connect_live(websocket)
    try:
        await websocket.send_text(json.dumps({"event": "connected", "channel": "live"}))
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text(json.dumps({"event": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect_live(websocket)
    except Exception as e:
        logger.debug("WS Live connection terminated: %s", e)
        manager.disconnect_live(websocket)
