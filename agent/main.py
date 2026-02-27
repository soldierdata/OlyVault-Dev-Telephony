"""Entry point for the dental AI voice agent.

Starts the SIP listener, initializes all services, and runs
the voice agent pipeline. Also exposes a health check endpoint.
"""

import asyncio
import logging
import signal
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from config import load_config
from agent.pipeline import VoiceAgentPipeline
from agent.sip_handler import SIPCallHandler
from scheduling.factory import create_scheduling_backend
from sms.sender import SMSSender
from sms.config import SMSConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [AGENT] %(levelname)s %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# Global service references
_config = None
_scheduling = None
_sms_sender = None
_sip_handler = None
_pipeline = None
_healthy = False


async def initialize_services() -> None:
    """Initialize all backend services."""
    global _config, _scheduling, _sms_sender, _pipeline, _sip_handler, _healthy

    logger.info("=== Dental AI Voice Agent Starting ===")

    # Load configuration
    _config = load_config()
    logging.getLogger().setLevel(_config.log_level)

    # Initialize scheduling backend
    logger.info("Initializing scheduling backend: %s", _config.scheduling_backend)
    _scheduling = create_scheduling_backend()
    await _scheduling.initialize()
    logger.info("Scheduling backend ready")

    # Initialize SMS sender
    logger.info("Initializing SMS sender: %s", _config.sms_provider)
    _sms_sender = SMSSender(SMSConfig())
    try:
        await _sms_sender.initialize()
        logger.info("SMS sender ready")
    except Exception as e:
        logger.warning("SMS sender initialization failed (non-fatal): %s", e)

    # Create voice pipeline
    _pipeline = VoiceAgentPipeline(
        config=_config,
        scheduling=_scheduling,
        sms_sender=_sms_sender,
    )
    logger.info("Voice pipeline assembled")

    # Start SIP handler
    _sip_handler = SIPCallHandler(config=_config, pipeline=_pipeline)
    # SIP handler runs on a separate port via WebSocket
    # The main FastAPI app handles health checks on port 8000
    asyncio.create_task(_start_sip_server())

    _healthy = True
    logger.info("=== All services initialized — ready for calls ===")


async def _start_sip_server() -> None:
    """Start the SIP WebSocket server in the background."""
    global _sip_handler
    try:
        await _sip_handler.start(host="0.0.0.0", port=5060)
        # Keep the server running
        while True:
            await asyncio.sleep(3600)
    except Exception as e:
        logger.error("SIP server error: %s", e)


async def shutdown_services() -> None:
    """Gracefully shut down all services."""
    global _scheduling, _sms_sender, _sip_handler, _healthy

    logger.info("Shutting down services...")
    _healthy = False

    if _sip_handler:
        await _sip_handler.stop()
    if _sms_sender:
        await _sms_sender.close()
    if _scheduling:
        await _scheduling.close()

    logger.info("All services shut down")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI lifespan manager — initialize on start, cleanup on stop."""
    await initialize_services()
    yield
    await shutdown_services()


# FastAPI app for health checks and API endpoints
app = FastAPI(
    title="Dental AI Voice Agent",
    description="HIPAA-compliant AI voice agent for dental offices",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check() -> JSONResponse:
    """Health check endpoint for Docker and monitoring."""
    if not _healthy:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "message": "Services not ready"},
        )

    return JSONResponse(
        content={
            "status": "healthy",
            "scheduling_backend": _config.scheduling_backend if _config else "unknown",
            "sip_provider": _config.sip.provider if _config else "unknown",
            "ollama_model": _config.ai.ollama_model if _config else "unknown",
            "active_calls": len(_sip_handler._active_calls) if _sip_handler else 0,
        }
    )


@app.get("/status")
async def status() -> JSONResponse:
    """Detailed status endpoint."""
    return JSONResponse(
        content={
            "healthy": _healthy,
            "config": {
                "practice": _config.office.practice_name if _config else "",
                "scheduling": _config.scheduling_backend if _config else "",
                "sip": _config.sip.provider if _config else "",
                "sms": _config.sms_provider if _config else "",
                "llm": _config.ai.ollama_model if _config else "",
            },
            "active_calls": len(_sip_handler._active_calls) if _sip_handler else 0,
        }
    )


def main() -> None:
    """Run the agent server."""
    uvicorn.run(
        "agent.main:app",
        host="0.0.0.0",
        port=8000,
        log_level="info",
        workers=1,  # Single worker for state management
    )


if __name__ == "__main__":
    main()
