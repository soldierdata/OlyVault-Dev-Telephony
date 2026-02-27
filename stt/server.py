"""Faster-whisper STT microservice.

Provides both REST and WebSocket endpoints for speech-to-text transcription.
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
from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from faster_whisper import WhisperModel

from config import config

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [STT] %(levelname)s %(message)s",
)

# Global model instance — loaded once at startup
_model: WhisperModel | None = None


def load_model() -> WhisperModel:
    """Load the faster-whisper model with configured settings."""
    device = config.get_device()
    compute_type = config.get_compute_type()
    logger.info(
        "Loading Whisper model=%s device=%s compute=%s",
        config.model_size,
        device,
        compute_type,
    )
    model = WhisperModel(
        config.model_size,
        device=device,
        compute_type=compute_type,
    )
    logger.info("Whisper model loaded successfully")
    return model


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Load model on startup, cleanup on shutdown."""
    global _model
    _model = load_model()
    yield
    _model = None
    logger.info("STT service shut down")


app = FastAPI(
    title="Dental AI — STT Service",
    description="Speech-to-text microservice using faster-whisper",
    version="1.0.0",
    lifespan=lifespan,
)


def audio_bytes_to_array(audio_bytes: bytes) -> tuple[np.ndarray, int]:
    """Convert audio bytes to numpy array.

    Supports WAV, FLAC, OGG, and raw PCM (assumed 16kHz mono 16-bit).

    Args:
        audio_bytes: Raw audio file bytes.

    Returns:
        Tuple of (audio array as float32, sample rate).
    """
    try:
        buf = io.BytesIO(audio_bytes)
        data, samplerate = sf.read(buf, dtype="float32")
        if len(data.shape) > 1:
            data = data.mean(axis=1)  # Convert stereo to mono
        return data, samplerate
    except Exception:
        # Assume raw PCM: 16kHz, mono, 16-bit signed
        data = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        return data, 16000


@app.get("/health")
async def health() -> dict:
    """Health check endpoint."""
    return {
        "status": "healthy" if _model is not None else "loading",
        "model": config.model_size,
        "device": config.get_device(),
    }


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)) -> JSONResponse:
    """Transcribe an uploaded audio file.

    Args:
        file: Audio file (WAV, FLAC, OGG, or raw PCM).

    Returns:
        JSON with transcription text and segments.
    """
    if _model is None:
        return JSONResponse(
            status_code=503,
            content={"error": "Model not loaded yet"},
        )

    start_time = time.monotonic()

    audio_bytes = await file.read()
    audio_array, sample_rate = audio_bytes_to_array(audio_bytes)

    segments, info = _model.transcribe(
        audio_array,
        beam_size=config.beam_size,
        language=config.language if not config.model_size.endswith(".en") else None,
        vad_filter=config.vad_filter,
    )

    result_segments = []
    full_text_parts: list[str] = []

    for segment in segments:
        result_segments.append(
            {
                "start": round(segment.start, 3),
                "end": round(segment.end, 3),
                "text": segment.text.strip(),
                "confidence": round(segment.avg_log_prob, 4),
            }
        )
        full_text_parts.append(segment.text.strip())

    elapsed = round(time.monotonic() - start_time, 3)

    return JSONResponse(
        content={
            "text": " ".join(full_text_parts),
            "language": info.language,
            "language_probability": round(info.language_probability, 4),
            "duration_seconds": round(info.duration, 3),
            "processing_time": elapsed,
            "segments": result_segments,
        }
    )


@app.websocket("/ws/transcribe")
async def ws_transcribe(websocket: WebSocket) -> None:
    """Streaming transcription over WebSocket.

    Protocol:
        Client sends binary audio chunks (PCM 16kHz 16-bit mono).
        Server sends JSON messages with partial transcriptions.
        Client sends text "END" to finalize.
    """
    await websocket.accept()
    logger.info("WebSocket STT connection opened")

    if _model is None:
        await websocket.send_json({"error": "Model not loaded"})
        await websocket.close()
        return

    audio_buffer = bytearray()

    try:
        while True:
            message = await websocket.receive()

            if "text" in message:
                text = message["text"]
                if text.upper() == "END":
                    # Process accumulated buffer
                    if audio_buffer:
                        audio_array = (
                            np.frombuffer(bytes(audio_buffer), dtype=np.int16).astype(
                                np.float32
                            )
                            / 32768.0
                        )
                        segments, info = _model.transcribe(
                            audio_array,
                            beam_size=config.beam_size,
                            vad_filter=config.vad_filter,
                        )
                        full_text = " ".join(
                            seg.text.strip() for seg in segments
                        )
                        await websocket.send_json(
                            {
                                "type": "final",
                                "text": full_text,
                                "language": info.language,
                            }
                        )
                    break

            elif "bytes" in message:
                chunk = message["bytes"]
                audio_buffer.extend(chunk)

                # Process every ~2 seconds of audio (64000 bytes at 16kHz 16-bit)
                if len(audio_buffer) >= 64000:
                    audio_array = (
                        np.frombuffer(bytes(audio_buffer), dtype=np.int16).astype(
                            np.float32
                        )
                        / 32768.0
                    )
                    segments, _info = _model.transcribe(
                        audio_array,
                        beam_size=config.beam_size,
                        vad_filter=config.vad_filter,
                    )
                    partial_text = " ".join(
                        seg.text.strip() for seg in segments
                    )
                    await websocket.send_json(
                        {
                            "type": "partial",
                            "text": partial_text,
                        }
                    )

    except WebSocketDisconnect:
        logger.info("WebSocket STT connection closed by client")
    except Exception as e:
        logger.error("WebSocket STT error: %s", e)
        await websocket.send_json({"error": str(e)})
    finally:
        logger.info("WebSocket STT connection ended")


if __name__ == "__main__":
    uvicorn.run(
        "server:app",
        host=config.host,
        port=config.port,
        log_level="info",
    )
