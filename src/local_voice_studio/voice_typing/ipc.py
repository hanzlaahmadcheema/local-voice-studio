"""Inter-Process Communication (IPC) Socket Server and Client for Voice Typing.

Provides high-speed Unix domain socket and loopback communications between the CLI
(`local-voice voice-typing toggle`), desktop hotkeys, and the background daemon.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import socket
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from local_voice_studio.voice_typing.service import (
    VoiceTypingService,
    get_voice_typing_service,
)

logger = logging.getLogger(__name__)


def get_default_socket_path() -> Path:
    """Determine the platform-appropriate Unix socket or communication path."""
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_dir and os.path.isdir(runtime_dir):
        base = Path(runtime_dir) / "local-voice-studio"
    else:
        base = Path.home() / ".cache" / "local-voice-studio"
    base.mkdir(parents=True, exist_ok=True)
    try:
        base.chmod(0o700)
    except Exception:
        pass
    return base / "voice-typing.sock"


class VoiceTypingIPCServer:
    """Threaded Unix domain socket server handling toggle and status signals."""

    def __init__(
        self,
        service: Optional[VoiceTypingService] = None,
        socket_path: Optional[Path] = None,
    ):
        self.service = service or get_voice_typing_service()
        self.socket_path = socket_path or get_default_socket_path()
        self._running = False
        self._server_sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Start listening for IPC connections in a daemon thread."""
        if self._running:
            return

        if platform.system() != "Windows":
            # Clean up stale socket file if it exists, probing first (DEFECT-006)
            if self.socket_path.exists():
                probe_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                probe_sock.settimeout(0.1)
                try:
                    probe_sock.connect(str(self.socket_path))
                    probe_sock.close()
                    raise RuntimeError(f"Another VoiceTyping daemon is already running on {self.socket_path}")
                except (ConnectionRefusedError, FileNotFoundError):
                    try:
                        self.socket_path.unlink()
                    except Exception as e:
                        logger.debug("Failed to remove stale socket: %s", e)
                except Exception as e:
                    if isinstance(e, RuntimeError):
                        raise
                    logger.debug("Socket probe error: %s", e)
                    try:
                        self.socket_path.unlink()
                    except Exception:
                        pass

            self._server_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._server_sock.bind(str(self.socket_path))
            try:
                self.socket_path.chmod(0o600)
            except Exception:
                pass
            self._server_sock.listen(5)
        else:
            # On Windows fallback to loopback TCP socket with SO_REUSEADDR (DEFECT-012)
            self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_sock.bind(("127.0.0.1", 18001))
            self._server_sock.listen(5)

        self._running = True
        self._thread = threading.Thread(
            target=self._listen_loop,
            name="VoiceTypingIPCServer",
            daemon=True,
        )
        self._thread.start()
        logger.info("VoiceTypingIPCServer started on %s", self.socket_path)

    def stop(self) -> None:
        """Stop IPC server and close socket."""
        self._running = False
        if self._server_sock:
            try:
                self._server_sock.close()
            except Exception:
                pass
            self._server_sock = None

        if platform.system() != "Windows" and self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except Exception:
                pass

    def _listen_loop(self) -> None:
        while self._running and self._server_sock:
            try:
                conn, _ = self._server_sock.accept()
                threading.Thread(
                    target=self._handle_client,
                    args=(conn,),
                    daemon=True,
                ).start()
            except Exception:
                if not self._running:
                    break

    def _handle_client(self, conn: socket.socket) -> None:
        with conn:
            try:
                data = conn.recv(4096)
                if not data:
                    return

                try:
                    req = json.loads(data.decode("utf-8"))
                except json.JSONDecodeError:
                    cmd_str = data.decode("utf-8").strip().lower()
                    req = {"command": cmd_str}

                cmd = req.get("command", "").lower()
                resp = self._dispatch_command(cmd, req)
                conn.sendall(json.dumps(resp).encode("utf-8"))
            except Exception as e:
                logger.debug("IPC client handling error: %s", e)

    def _dispatch_command(self, cmd: str, req: Dict[str, Any]) -> Dict[str, Any]:
        if cmd == "toggle":
            self.service.toggle()
            return {
                "status": "ok",
                "action": "toggled",
                "state": self.service.state.value,
            }
        elif cmd == "start":
            self.service.start_listening()
            return {
                "status": "ok",
                "action": "started",
                "state": self.service.state.value,
            }
        elif cmd == "stop":
            threading.Thread(target=self.service.stop_and_transcribe, daemon=True).start()
            return {
                "status": "ok",
                "action": "stopping",
                "state": self.service.state.value,
            }
        elif cmd == "status":
            return {
                "status": "ok",
                "state": self.service.state.value,
                "model": self.service.model_key,
                "language": self.service.language or "auto",
                "error": self.service.error_message,
            }
        elif cmd == "history":
            return {
                "status": "ok",
                "history": self.service.get_recent_history(),
            }
        else:
            return {"status": "error", "message": f"Unknown command '{cmd}'"}


class VoiceTypingIPCClient:
    """Client for dispatching signals to the running background Voice Typing Daemon."""

    def __init__(self, socket_path: Optional[Path] = None):
        self.socket_path = socket_path or get_default_socket_path()

    def send_command(self, command: str, timeout: float = 2.0) -> Dict[str, Any]:
        """Send command to daemon and return parsed JSON response."""
        system = platform.system()
        sock = None
        try:
            if system != "Windows":
                if not self.socket_path.exists():
                    return {
                        "status": "error",
                        "message": f"Voice typing daemon is not running (socket {self.socket_path} not found)",
                    }
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(str(self.socket_path))
            else:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                sock.connect(("127.0.0.1", 18001))

            payload = json.dumps({"command": command}).encode("utf-8")
            sock.sendall(payload)

            raw_resp = sock.recv(8192)
            if not raw_resp:
                return {"status": "error", "message": "Empty response from daemon"}

            return json.loads(raw_resp.decode("utf-8"))

        except (ConnectionRefusedError, FileNotFoundError) as e:
            return {
                "status": "error",
                "message": f"Voice typing daemon is not running: {e}",
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Failed to communicate with voice typing daemon: {e}",
            }
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

    def toggle(self) -> Dict[str, Any]:
        return self.send_command("toggle")

    def start(self) -> Dict[str, Any]:
        return self.send_command("start")

    def stop(self) -> Dict[str, Any]:
        return self.send_command("stop")

    def status(self) -> Dict[str, Any]:
        return self.send_command("status")
