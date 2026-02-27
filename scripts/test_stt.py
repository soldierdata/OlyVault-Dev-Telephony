#!/usr/bin/env python3
"""Test the STT service independently with sample audio."""

import asyncio
import sys

import httpx


async def test_stt_health():
    """Check STT service health."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get("http://localhost:8001/health")
        print(f"STT Health: {response.json()}")
        return response.status_code == 200


async def test_stt_transcribe(audio_path: str | None = None):
    """Test transcription with an audio file or generated test audio."""
    import io
    import numpy as np

    if audio_path:
        with open(audio_path, "rb") as f:
            audio_data = f.read()
        filename = audio_path
    else:
        # Generate 2 seconds of silence as a basic test
        import soundfile as sf

        sample_rate = 16000
        duration = 2.0
        samples = np.zeros(int(sample_rate * duration), dtype=np.float32)
        buf = io.BytesIO()
        sf.write(buf, samples, sample_rate, format="WAV")
        buf.seek(0)
        audio_data = buf.read()
        filename = "test_silence.wav"

    async with httpx.AsyncClient(timeout=30.0) as client:
        files = {"file": (filename, audio_data, "audio/wav")}
        response = await client.post("http://localhost:8001/transcribe", files=files)
        result = response.json()
        print(f"Transcription result: {result}")
        return result


async def main():
    """Run STT tests."""
    print("\n=== STT Service Test ===\n")

    healthy = await test_stt_health()
    if not healthy:
        print("STT service is not healthy. Exiting.")
        sys.exit(1)

    audio_path = sys.argv[1] if len(sys.argv) > 1 else None
    await test_stt_transcribe(audio_path)

    print("\n=== STT Test Complete ===\n")


if __name__ == "__main__":
    asyncio.run(main())
