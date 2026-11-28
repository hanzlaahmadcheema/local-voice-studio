"""Main FastAPI application factory and ASGI server runner for Local Voice Studio."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn

from local_voice_studio import __version__
from local_voice_studio.config.manager import get_settings_manager
from local_voice_studio.server.job_queue import get_job_queue
from local_voice_studio.server.routes import (
    config_router,
    history_router,
    jobs_router,
    models_router,
    record_router,
    system_router,
    transcribe_router,
    voice_typing_router,
    ws_router,
)
from local_voice_studio.storage.history import get_history_repository

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for setup and clean teardown."""
    logger.info("Initializing Local Voice Studio backend services...")
    # Initialize config, history repository, and job queue
    get_settings_manager()
    get_history_repository()
    job_queue = get_job_queue()
    job_queue.start()

    yield

    logger.info("Shutting down Local Voice Studio backend services...")
    job_queue.stop()
    repo = get_history_repository()
    repo.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    config = get_settings_manager().config

    app = FastAPI(
        title="Local Voice Studio",
        description="Air-gapped, local-first speech-to-text recording and transcription API server.",
        version=__version__,
        lifespan=lifespan,
    )

    # Restrict CORS strictly to configured localhost origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount REST routers under /api/v1
    api_prefix = "/api/v1"
    app.include_router(system_router, prefix=api_prefix)
    app.include_router(config_router, prefix=api_prefix)
    app.include_router(models_router, prefix=api_prefix)
    app.include_router(transcribe_router, prefix=api_prefix)
    app.include_router(jobs_router, prefix=api_prefix)
    app.include_router(record_router, prefix=api_prefix)
    app.include_router(history_router, prefix=api_prefix)
    app.include_router(voice_typing_router, prefix=api_prefix)
    app.include_router(ws_router, prefix=api_prefix)

    # API status endpoint
    @app.get("/api")
    def api_endpoint() -> Dict[str, Any]:
        """API service identification and endpoints."""
        return {
            "name": "Local Voice Studio",
            "version": __version__,
            "status": "online",
            "air_gapped": True,
            "docs_url": "/docs",
            "api_v1": "/api/v1/system/info",
        }

    # Mount static Web SPA at /
    web_dir = Path(__file__).resolve().parent.parent / "web"
    if web_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(web_dir), html=True), name="web")

    return app


app = create_app()


def start_server(
    host: Optional[str] = None,
    port: Optional[int] = None,
    log_level: str = "info",
) -> None:
    """Launch the FastAPI server with uvicorn bound strictly to 127.0.0.1 by default."""
    config = get_settings_manager().config
    bind_host = host or config.server_host
    bind_port = port or config.server_port

    logger.info("Starting Local Voice Studio server on http://%s:%d", bind_host, bind_port)
    uvicorn.run(
        "local_voice_studio.server.app:app",
        host=bind_host,
        port=bind_port,
        log_level=log_level,
        reload=False,
    )


if __name__ == "__main__":
    start_server()
