"""Kokoro TTS microservice.

Provides both REST and WebSocket endpoints for text-to-speech synthesis.
Runs as a standalone FastAPI service within the dental AI agent stack.
"""

import io
import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import numpy as np
import soundfile as sf
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel

from config import config

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [TTS] %(levelname)s %(message)s",
)

# Global pipeline instance — loaded once at startup
_pipeline = None


def load_pipeline():
    """Load the Kokoro TTS pipeline."""
    from kokoro import KPipeline

    logger.info("Loading Kokoro TTS pipeline lang_code=%s", config.lang_code)
    pipeline = KPipeline(lang_code=config.lang_code)
    logger.info("Kokoro TTS pipeline loaded successfully")
    return pipeline


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Load TTS pipeline on startup, cleanup on shutdown."""
    global _pipeline
    _pipeline = load_pipeline()
    yield
    _pipeline = None
    logger.info("TTS service shut down")


app = FastAPI(
    title="Dental AI — TTS Service",
    description="Text-to-speech microservice using Kokoro",
    version="1.0.0",
    lifespan=lifespan,
)


class SynthesizeRequest(BaseModel):
    """Request body for text-to-speech synthesis."""

    text: str
    voice: str | None = None
    speed: float | None = None


def audio_to_wav_bytes(audio_array: np.ndarray, sample_rate: int) -> bytes:
    """Convert a numpy audio array to WAV bytes.

    Args:
        audio_array: Audio samples as float32 numpy array.
        sample_rate: Sample rate in Hz.

    Returns:
        WAV file content as bytes.
    """
    buf = io.BytesIO()
    sf.write(buf, audio_array, sample_rate, format="WAV", subtype="PCM_16")
    buf.seek(0)
    return buf.read()


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {
        "status": "healthy" if _pipeline is not None else "loading",
        "voice": config.voice,
        "sample_rate": config.sample_rate,
    }


@app.post("/synthesize")
async def synthesize(request: SynthesizeRequest) -> Response:
    """Synthesize speech from text.

    Args:
        request: JSON body with text, optional voice and speed overrides.

    Returns:
        WAV audio file.
    """
    if _pipeline is None:
        return Response(
            content='{"error": "Pipeline not loaded yet"}',
            status_code=503,
            media_type="application/json",
        )

    start_time = time.monotonic()

    voice = request.voice or config.voice
    speed = request.speed or config.speed

    # Generate audio using Kokoro pipeline
    all_audio: list[np.ndarray] = []

    for _graphemes, _phonemes, audio_chunk in _pipeline(
        request.text, voice=voice, speed=speed
    ):
        if audio_chunk is not None:
            all_audio.append(audio_chunk)

    if not all_audio:
        return Response(
            content='{"error": "No audio generated"}',
            status_code=500,
            media_type="application/json",
        )

    # Concatenate all audio chunks
    full_audio = np.concatenate(all_audio)
    wav_bytes = audio_to_wav_bytes(full_audio, config.sample_rate)

    elapsed = round(time.monotonic() - start_time, 3)
    logger.info(
        "Synthesized %d chars in %.3fs (%.1f samples)",
        len(request.text),
        elapsed,
        len(full_audio),
    )

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={
            "X-Processing-Time": str(elapsed),
            "X-Audio-Duration": str(round(len(full_audio) / config.sample_rate, 3)),
        },
    )


@app.websocket("/ws/synthesize")
async def ws_synthesize(websocket: WebSocket) -> None:
    """Streaming TTS over WebSocket.

    Protocol:
        Client sends JSON messages: {"text": "...", "voice": optional, "speed": optional}
        Server streams back binary audio chunks (PCM 16-bit, 24kHz mono).
        Server sends JSON {"type": "done"} when synthesis is complete.
    """
    await websocket.accept()
    logger.info("WebSocket TTS connection opened")

    if _pipeline is None:
        await websocket.send_json({"error": "Pipeline not loaded"})
        await websocket.close()
        return

    try:
        while True:
            data = await websocket.receive_json()

            text = data.get("text", "")
            if not text:
                await websocket.send_json({"error": "No text provided"})
                continue

            voice = data.get("voice", config.voice)
            speed = data.get("speed", config.speed)

            # Stream audio chunks as they are generated
            chunk_count = 0
            for _graphemes, _phonemes, audio_chunk in _pipeline(
                text, voice=voice, speed=speed
            ):
                if audio_chunk is not None:
                    # Convert to 16-bit PCM bytes for streaming
                    pcm_data = (audio_chunk * 32767).astype(np.int16).tobytes()
                    await websocket.send_bytes(pcm_data)
                    chunk_count += 1

            # Signal completion
            await websocket.send_json(
                {
                    "type": "done",
                    "chunks_sent": chunk_count,
                    "sample_rate": config.sample_rate,
                }
            )

    except WebSocketDisconnect:
        logger.info("WebSocket TTS connection closed by client")
    except Exception as e:
        logger.error("WebSocket TTS error: %s", e)
        try:
            await websocket.send_json({"error": str(e)})
        except Exception:
            pass
    finally:
        logger.info("WebSocket TTS connection ended")


if __name__ == "__main__":
    uvicorn.run(
        "server:app",
        host=config.host,
        port=config.port,
        log_level="info",
    )
