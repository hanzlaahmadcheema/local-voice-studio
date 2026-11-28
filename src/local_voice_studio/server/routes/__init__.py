"""FastAPI REST and WebSocket routers for Local Voice Studio."""

from local_voice_studio.server.routes.config import router as config_router
from local_voice_studio.server.routes.history import router as history_router
from local_voice_studio.server.routes.jobs import router as jobs_router
from local_voice_studio.server.routes.models import router as models_router
from local_voice_studio.server.routes.record import router as record_router
from local_voice_studio.server.routes.system import router as system_router
from local_voice_studio.server.routes.transcribe import router as transcribe_router
from local_voice_studio.server.routes.voice_typing import router as voice_typing_router
from local_voice_studio.server.routes.ws import router as ws_router

__all__ = [
    "system_router",
    "config_router",
    "models_router",
    "transcribe_router",
    "jobs_router",
    "record_router",
    "history_router",
    "voice_typing_router",
    "ws_router",
]
